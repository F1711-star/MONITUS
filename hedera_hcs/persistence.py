"""Lightweight local JSON persistence for incident evidence lifecycle."""

from __future__ import annotations

import json
import os
import tempfile
import threading
from copy import deepcopy
from pathlib import Path
from typing import Any

from .canonical import CanonicalEvidenceError
from .evidence import SOURCE_HEDERA_TESTNET, EvidenceContractError, EvidenceRecord

STORE_SCHEMA_VERSION = "monitus.evidence.store.v1"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_STORE_PATH = PROJECT_ROOT / "data" / "hedera" / "evidence.json"


class EvidenceStoreError(RuntimeError):
    """Raised when the evidence store cannot be read or written safely."""


class EvidenceOverwriteError(EvidenceStoreError):
    """Raised when an untrusted operation would replace valid evidence."""


class EvidenceStore:
    """Append/replace evidence versions in a single atomic JSON file.

    This is intentionally not a database: the evidence volume is small, the
    Command Center only needs the latest record per incident, and a corrupt or
    partially written file must never be silently replaced.
    """

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path is not None else DEFAULT_STORE_PATH
        self._lock = threading.RLock()
        self._publication_lock = threading.RLock()

    def _empty_document(self) -> dict[str, Any]:
        return {"schema_version": STORE_SCHEMA_VERSION, "records": []}

    def _load_unlocked(self) -> dict[str, Any]:
        if not self.path.exists():
            return self._empty_document()
        try:
            raw = self.path.read_text(encoding="utf-8")
            document = json.loads(raw)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise EvidenceStoreError(f"Cannot read evidence store at {self.path}: {exc}") from exc
        if not isinstance(document, dict):
            raise EvidenceStoreError("Evidence store root must be an object")
        if document.get("schema_version") != STORE_SCHEMA_VERSION:
            raise EvidenceStoreError("Unsupported evidence store schema version")
        records = document.get("records")
        if not isinstance(records, list):
            raise EvidenceStoreError("Evidence store records must be a list")
        for item in records:
            if not isinstance(item, dict):
                raise EvidenceStoreError("Each stored evidence record must be an object")
            try:
                EvidenceRecord.from_dict(item)
            except (EvidenceContractError, CanonicalEvidenceError) as exc:
                raise EvidenceStoreError(
                    f"Stored evidence record is invalid: {type(exc).__name__}"
                ) from exc
        return document

    def _write_unlocked(self, document: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Do not sort keys: canonical payload/envelope byte order is part of the
        # evidence contract and must survive a store/reload cycle unchanged.
        payload = json.dumps(document, ensure_ascii=False, indent=2) + "\n"
        fd, tmp_name = tempfile.mkstemp(prefix="evidence-", suffix=".json", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, self.path)
        except OSError as exc:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise EvidenceStoreError(f"Cannot write evidence store at {self.path}: {exc}") from exc

    def list_records(self) -> list[EvidenceRecord]:
        """Return all stored evidence versions, oldest first."""
        with self._lock:
            document = self._load_unlocked()
            return [EvidenceRecord.from_dict(item) for item in document["records"]]

    def get(
        self,
        incident_id: str,
        payload_hash: str | None = None,
        evidence_version: int | None = None,
    ) -> EvidenceRecord | None:
        """Return an exact evidence version, or ``None`` if absent."""
        for record in self.list_records():
            if record.incident_id != incident_id:
                continue
            if payload_hash is not None and record.payload_hash != payload_hash:
                continue
            if evidence_version is not None and record.evidence_version != evidence_version:
                continue
            return record
        return None

    @staticmethod
    def _source_priority(record: EvidenceRecord) -> int:
        """Rank genuine Hedera records above simulations for retrieval."""
        return 2 if record.source == "hedera_testnet" else 1

    def get_latest(self, incident_id: str, payload_hash: str | None = None) -> EvidenceRecord | None:
        """Return the preferred record for an incident or payload hash.

        Genuine Hedera records always outrank offline simulations, regardless of
        which version was created last. Within the same source, the highest
        evidence version wins. All versions remain independently retrievable
        through :meth:`get` and :meth:`list_records`.
        """
        matches = [
            record
            for record in self.list_records()
            if record.incident_id == incident_id
            and (payload_hash is None or record.payload_hash == payload_hash)
        ]
        if not matches:
            return None
        best_priority = max(self._source_priority(record) for record in matches)
        candidates = [record for record in matches if self._source_priority(record) == best_priority]
        return max(candidates, key=lambda record: record.evidence_version)

    def get_exact(self, incident_id: str, payload_hash: str) -> EvidenceRecord | None:
        """Deterministically select one exact incident/payload-hash record.

        Genuine Hedera records outrank simulations. Within one source, the
        highest evidence version wins; a later version therefore cannot be
        hidden by an older verified or submitted record. The status name is a
        final tie-break only for records sharing one version.
        """
        matches = [
            record
            for record in self.list_records()
            if record.incident_id == incident_id and record.payload_hash == payload_hash
        ]
        if not matches:
            return None
        status_order = {
            "mismatch": 5,
            "failed": 4,
            "submitted": 3,
            "pending": 2,
            "verified": 1,
            "simulated": 0,
        }
        return max(
            matches,
            key=lambda record: (
                self._source_priority(record),
                record.evidence_version,
                status_order.get(record.verification_status, -1),
            ),
        )

    def has_real_submission(self, incident_id: str, payload_hash: str) -> bool:
        """Return whether a real Hedera transaction was already attempted."""
        return any(
            record.incident_id == incident_id
            and record.payload_hash == payload_hash
            and record.source == "hedera_testnet"
            and record.transaction_id is not None
            for record in self.list_records()
        )

    def next_version(self, incident_id: str, payload_hash: str) -> int:
        """Return the next version number for an incident/payload-hash pair."""
        versions = [
            record.evidence_version
            for record in self.list_records()
            if record.incident_id == incident_id and record.payload_hash == payload_hash
        ]
        return max(versions, default=0) + 1

    def has_logical_publication(
        self,
        network: str,
        topic_id: str,
        incident_id: str,
        payload_hash: str,
    ) -> bool:
        """Check the proposed logical publication uniqueness key.

        Offline simulations have no network or topic and therefore never block
        a genuine publication. Any real attempt, verified or unresolved, does.
        """
        return any(
            record.network == network
            and record.topic_id == topic_id
            and record.incident_id == incident_id
            and record.payload_hash == payload_hash
            and record.source == SOURCE_HEDERA_TESTNET
            and record.transaction_id is not None
            for record in self.list_records()
        )

    def import_record(
        self,
        record: EvidenceRecord,
        *,
        allow_overwrite: bool = False,
    ) -> EvidenceRecord:
        """Import external evidence without silently replacing valid records."""
        with self._lock:
            existing = self.get(record.incident_id, record.payload_hash, record.evidence_version)
            if existing is not None and not allow_overwrite:
                if existing.source == SOURCE_HEDERA_TESTNET and record.source != SOURCE_HEDERA_TESTNET:
                    raise EvidenceOverwriteError(
                        "An offline record cannot replace genuine Hedera evidence"
                    )
                if existing.verification_status in ("verified", "submitted", "mismatch"):
                    raise EvidenceOverwriteError(
                        "Refusing to overwrite existing valid evidence without explicit authorization"
                    )
            return self.upsert(record)

    def upsert(self, record: EvidenceRecord) -> EvidenceRecord:
        """Insert or replace the exact incident/payload-hash/version slot."""
        with self._lock:
            document = self._load_unlocked()
            records: list[dict[str, Any]] = document["records"]
            stored = record.to_dict()
            for index, item in enumerate(records):
                existing = EvidenceRecord.from_dict(item)
                if (
                    existing.incident_id == record.incident_id
                    and existing.payload_hash == record.payload_hash
                    and existing.evidence_version == record.evidence_version
                ):
                    records[index] = stored
                    break
            else:
                records.append(stored)
            records.sort(
                key=lambda item: (
                    str(item.get("incident_id", "")),
                    str(item.get("payload_hash", "")),
                    int(item.get("evidence_version", 1)),
                )
            )
            self._write_unlocked(document)
            return deepcopy(record)
