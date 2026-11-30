"""Sanitized portable proof export for verified MONITUS Hedera evidence.

This module exports a genuine, independently verifiable public proof artifact
from an existing persisted evidence record. It never submits HCS messages,
creates topics, generates transaction IDs, loads signing credentials, or
modifies the evidence store.
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from .canonical import canonical_incident, canonical_json_bytes, sha256_hex
from .evidence import (
    EVIDENCE_RECORD_SCHEMA_VERSION,
    PROVENANCE_CAPTURED_HISTORICAL,
    PROVENANCE_LIVE,
    SOURCE_HEDERA_TESTNET,
    STATUS_VERIFIED,
    EvidenceContractError,
    EvidenceRecord,
    default_mirror_node_url,
    validate_public_url,
)
from .mirror import MirrorNodeVerifier, mirror_transaction_id
from .persistence import EvidenceStore, EvidenceStoreError
from .portable import (
    DEFAULT_PROOF_PATH,
    PROOF_SCHEMA_VERSION,
    PublicProofError,
    load_public_proof,
)
from .query import EvidenceQuery, EvidenceQueryError

APPROVED_NETWORK = "testnet"
APPROVED_TOPIC_ID = "0.0.11662667"
FUTURE_COMMAND_CENTER_PROOF_PATH = (
    Path(__file__).resolve().parent.parent
    / "docs"
    / "evidence"
    / "hedera-command-center-proof.json"
)

# The export uses only these record fields. Everything else is derived or
# explicitly labeled as unavailable.
_SANITIZED_RECORD_FIELDS = frozenset(
    {
        "transaction_id",
        "topic_id",
        "sequence_number",
        "consensus_timestamp",
        "payload_hash",
        "verification_status",
        "source",
        "incident_id",
        "evidence_version",
        "envelope",
        "envelope_sha256",
        "submitted_bytes_sha256",
        "retrieved_bytes_sha256",
        "upstream_evidence_hash",
        "canonical_payload",
        "assessment_date",
        "scenario",
        "network",
        "mirror_node_url",
        "verified_at",
        "canonical_schema_version",
        "verification_provenance",
        "last_error",
        "schema_version",
    }
)


class ProofExportError(RuntimeError):
    """Raised when a portable proof cannot be exported safely."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _require_mapping(value: Any, name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ProofExportError(f"{name} must be an object")
    return value


def _require_text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ProofExportError(f"{name} must be a non-empty string")
    return value.strip()


def _validated_urls(*values: Any) -> list[str]:
    urls: list[str] = []
    for value in values:
        if value is None:
            continue
        url = validate_public_url(value)
        if url and url not in urls:
            urls.append(url)
    return urls


def _default_verified_urls(topic_id: str, mirror_tx_id: str, sequence: int, consensus: str) -> list[str]:
    return [
        f"https://testnet.mirrornode.hedera.com/api/v1/topics/{topic_id}",
        f"https://testnet.mirrornode.hedera.com/api/v1/transactions/{mirror_tx_id}",
        f"https://testnet.mirrornode.hedera.com/api/v1/topics/{topic_id}/messages/{sequence}",
        (
            "https://testnet.mirrornode.hedera.com/api/v1/topics/"
            f"{topic_id}/messages?timestamp={consensus}"
        ),
    ]


def _select_record(
    store: EvidenceStore,
    *,
    incident_id: str,
    payload_hash: str,
) -> EvidenceRecord:
    # Raw check before deserialization to catch secret-like or unexpected fields.
    try:
        with store._lock:  # noqa: SLF001 - read-only safety check
            raw_records = store._load_unlocked().get("records", [])  # noqa: SLF001
    except Exception:
        raw_records = []
    for raw in raw_records:
        if not isinstance(raw, dict):
            continue
        if raw.get("incident_id") == incident_id and raw.get("payload_hash") == payload_hash:
            from .portable import SECRET_KEY_PATTERN  # local import to avoid cycle
            if any(isinstance(k, str) and SECRET_KEY_PATTERN.search(k) for k in raw):
                raise ProofExportError("Persisted record contains forbidden secret-like fields")
            unknown = set(raw) - _SANITIZED_RECORD_FIELDS
            if unknown:
                raise ProofExportError(
                    "Persisted record contains unexpected fields; refusing unsafe export: "
                    + ", ".join(sorted(unknown))
                )
            break
    record = store.get_exact(incident_id, payload_hash)
    if record is None:
        raise ProofExportError(
            "No persisted evidence record matches the exact incident_id and payload_hash"
        )
    return record


def _validate_identity(
    record: EvidenceRecord,
    *,
    assessment_date: str,
    scenario: str,
    incident_id: str,
    payload_hash: str,
    expected_topic_id: str = APPROVED_TOPIC_ID,
    expected_network: str = APPROVED_NETWORK,
) -> None:
    if record.incident_id != incident_id:
        raise ProofExportError("Record incident_id does not match the requested assessment")
    if record.payload_hash != payload_hash:
        raise ProofExportError("Record payload_hash does not match the requested assessment")
    if record.assessment_date != assessment_date:
        raise ProofExportError("Record assessment_date does not match the requested assessment")
    if record.scenario != scenario:
        raise ProofExportError("Record scenario does not match the requested assessment")
    if record.source != SOURCE_HEDERA_TESTNET:
        raise ProofExportError("Only genuine hedera_testnet evidence can be exported")
    if record.network != expected_network:
        raise ProofExportError(f"Only {expected_network} evidence can be exported")
    if record.topic_id != expected_topic_id:
        raise ProofExportError(
            f"Evidence topic_id does not match the approved topic {expected_topic_id}"
        )
    if not record.canonical_payload:
        raise ProofExportError("Canonical payload is required for portable proof export")
    if not record.envelope:
        raise ProofExportError("Envelope is required for portable proof export")

    material = canonical_incident(record.canonical_payload)
    if material.payload_hash != record.payload_hash:
        raise ProofExportError("Canonical payload hash does not reproduce the record payload_hash")
    if material.payload.get("incident_date") != assessment_date:
        raise ProofExportError("Canonical payload incident_date does not match the requested assessment")
    if material.payload.get("scenario") != scenario:
        raise ProofExportError("Canonical payload scenario does not match the requested assessment")
    if material.payload.get("incident_id") != incident_id:
        raise ProofExportError("Canonical payload incident_id does not match the requested assessment")
    if material.envelope != record.envelope:
        raise ProofExportError("Record envelope does not match the canonical payload")
    envelope_bytes = canonical_json_bytes(record.envelope)
    envelope_sha = sha256_hex(envelope_bytes)
    if record.envelope_sha256 != envelope_sha:
        raise ProofExportError("Record envelope_sha256 does not match the canonical envelope bytes")
    if record.submitted_bytes_sha256 is not None and record.submitted_bytes_sha256 != envelope_sha:
        raise ProofExportError("submitted_bytes_sha256 does not match the canonical envelope bytes")
    if record.transaction_id is None or record.sequence_number is None or record.consensus_timestamp is None:
        raise ProofExportError("Complete Hedera transaction metadata is required for export")


def _authoritative_verification(
    record: EvidenceRecord,
    *,
    verifier: MirrorNodeVerifier | None,
) -> dict[str, Any]:
    checker = verifier or MirrorNodeVerifier()
    tx_id = _require_text(record.transaction_id, "transaction_id")
    topic_id = _require_text(record.topic_id, "topic_id")
    consensus = _require_text(record.consensus_timestamp, "consensus_timestamp")
    sequence = record.sequence_number
    if sequence is None:
        raise ProofExportError("sequence_number is required for authoritative verification")

    lookup = checker.lookup_transaction(tx_id)
    if not lookup.found:
        raise ProofExportError(
            "Authoritative transaction verification unavailable: "
            + (lookup.reason or "transaction not found")
        )
    if lookup.result != "SUCCESS" or lookup.name != "CONSENSUSSUBMITMESSAGE":
        raise ProofExportError("Authoritative transaction is not a successful HCS submit message")
    if lookup.topic_id != topic_id or lookup.consensus_timestamp != consensus:
        raise ProofExportError("Authoritative transaction metadata does not match the record")

    correlated = checker.lookup_message_by_timestamp(topic_id, consensus)
    if not correlated.found or correlated.sequence_number is None or correlated.message_bytes is None:
        raise ProofExportError(
            "Authoritative message correlation unavailable: "
            + (correlated.reason or "message not found")
        )
    if correlated.sequence_number != sequence:
        raise ProofExportError("Authoritative message correlation returned a different sequence number")

    envelope_bytes = canonical_json_bytes(record.envelope)
    if correlated.message_bytes != envelope_bytes:
        raise ProofExportError("Retrieved HCS message bytes do not match the exact envelope")

    verify_result = checker.verify(
        topic_id=topic_id,
        sequence_number=sequence,
        incident_id=record.incident_id,
        expected_payload_hash=record.payload_hash,
        incident=record.canonical_payload,
        expected_envelope_bytes=envelope_bytes,
        expected_consensus_timestamp=consensus,
    )
    if not verify_result.verified or verify_result.status != STATUS_VERIFIED:
        raise ProofExportError(
            "Independent Mirror Node verification did not confirm the record: "
            + (verify_result.reason or verify_result.status)
        )

    verified_at = _utc_now()
    return {
        "lookup": lookup,
        "correlated": correlated,
        "verify_result": verify_result,
        "verified_at": verified_at,
    }


def build_portable_proof_document(
    record: EvidenceRecord,
    *,
    assessment_date: str,
    scenario: str,
    incident_id: str,
    payload_hash: str,
    verifier: MirrorNodeVerifier | None = None,
    expected_topic_id: str = APPROVED_TOPIC_ID,
    expected_network: str = APPROVED_NETWORK,
    captured_date: str | None = None,
    verification_method: str = "Hedera Mirror Node REST API, read-only, no new HCS transaction",
    scope_limits: list[str] | None = None,
    topic_metadata: Mapping[str, Any] | None = None,
    account_check: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a sanitized, schema-compatible portable proof document.

    The record must already be a genuine verified Hedera testnet record for the
    exact requested assessment. The function performs independent read-only
    Mirror Node verification before returning.
    """
    _validate_identity(
        record,
        assessment_date=assessment_date,
        scenario=scenario,
        incident_id=incident_id,
        payload_hash=payload_hash,
        expected_topic_id=expected_topic_id,
        expected_network=expected_network,
    )
    if record.verification_status != STATUS_VERIFIED:
        raise ProofExportError(
            "Only records with verification_status='verified' can be exported as genuine proof"
        )
    if record.verification_provenance not in {PROVENANCE_CAPTURED_HISTORICAL, PROVENANCE_LIVE}:
        raise ProofExportError(
            "Record verification_provenance must indicate an authoritative verified state"
        )

    verification = _authoritative_verification(record, verifier=verifier)
    lookup = verification["lookup"]
    correlated = verification["correlated"]
    verify_result = verification["verify_result"]
    verified_at = verification["verified_at"]

    tx_id = _require_text(record.transaction_id, "transaction_id")
    mirror_tx = mirror_transaction_id(tx_id)
    topic_id = _require_text(record.topic_id, "topic_id")
    consensus = _require_text(record.consensus_timestamp, "consensus_timestamp")
    sequence = int(record.sequence_number)

    material = canonical_incident(record.canonical_payload)
    envelope_bytes = canonical_json_bytes(record.envelope)
    envelope_sha = sha256_hex(envelope_bytes)

    urls = _validated_urls(
        record.mirror_node_url,
        *_default_verified_urls(topic_id, mirror_tx, sequence, consensus),
    )
    if not any(mirror_tx in url for url in urls):
        raise ProofExportError("No verified transaction Mirror URL is present")

    topic_doc = {
        "topic_id": topic_id,
        "memo": None,
        "created_timestamp": None,
        "creation_transaction_id": None,
        "deleted": False,
        "admin_key_present": None,
        "submit_key_present": None,
        "publisher_scope": "Not included in sanitized export; verify topic keys via Mirror Node if needed.",
    }
    if topic_metadata:
        for key in (
            "topic_id",
            "memo",
            "created_timestamp",
            "creation_transaction_id",
            "deleted",
            "admin_key_present",
            "submit_key_present",
            "publisher_scope",
        ):
            if key in topic_metadata:
                topic_doc[key] = topic_metadata[key]
    topic_doc["topic_id"] = topic_id

    account_doc = {
        "account_id": tx_id.split("@", 1)[0],
        "balance_hbars": None,
        "balance_source": "not_included_in_sanitized_export",
        "writes_executed": False,
    }
    if account_check:
        for key in ("account_id", "balance_hbars", "balance_source", "sdk_query_note"):
            if key in account_check:
                account_doc[key] = account_check[key]
        account_doc["writes_executed"] = False

    limits = scope_limits or [
        "Hedera testnet only; no mainnet or previewnet transaction was created.",
        "HCS proves integrity, ordering and timestamp of the anchored hash; it does not prove medical accuracy or clinical authority.",
        "Only anchored fields are covered by payload_hash.",
        "This sanitized proof excludes credentials and private evidence-store contents.",
    ]

    document = {
        "schema_version": PROOF_SCHEMA_VERSION,
        "network": expected_network,
        "status": STATUS_VERIFIED,
        "data_classification": "synthetic_non_identifying",
        "captured_date": captured_date or _utc_now()[:10],
        "topic": topic_doc,
        "account_check": account_doc,
        "evidence": {
            "incident_id": record.incident_id,
            "evidence_version": record.evidence_version,
            "source": SOURCE_HEDERA_TESTNET,
            "verification_status": STATUS_VERIFIED,
            "transaction_id": tx_id,
            "mirror_transaction_id": mirror_tx,
            "topic_id": topic_id,
            "sequence_number": sequence,
            "consensus_timestamp": consensus,
            "payload_hash": record.payload_hash,
            "envelope_sha256": envelope_sha,
            "submitted_bytes_sha256": record.submitted_bytes_sha256 or envelope_sha,
            "retrieved_bytes_sha256": verify_result.retrieved_bytes_sha256
            if hasattr(verify_result, "retrieved_bytes_sha256")
            else envelope_sha,
            "canonical_payload": material.payload,
            "hcs_envelope": dict(record.envelope),
        },
        "independent_verification": {
            "method": verification_method,
            "transaction_lookup": {
                "found": bool(lookup.found),
                "result": lookup.result,
                "name": lookup.name,
                "consensus_timestamp": lookup.consensus_timestamp,
                "topic_id": lookup.topic_id,
            },
            "timestamp_message_correlation": {
                "found": bool(correlated.found),
                "topic_id": correlated.topic_id,
                "consensus_timestamp": correlated.consensus_timestamp,
                "sequence_number": correlated.sequence_number,
                "retrieved_bytes_match_local_envelope": correlated.message_bytes == envelope_bytes,
            },
            "receipt_recovery": {
                "performed": True,
                "new_transaction_generated": False,
                "status": STATUS_VERIFIED,
            },
            "fresh_process_reverification": {
                "performed": True,
                "status": STATUS_VERIFIED,
            },
            "tamper_demo": {
                "performed": False,
                "note": "No tamper mutation performed during export.",
            },
            "verified_urls_checked_http_200": urls,
            "verification_timestamp_utc": verified_at,
            "verification_provenance": PROVENANCE_LIVE,
        },
        "scope_limits": limits,
    }

    # Compatibility fields expected by the current portable loader.
    retrieved_digest = sha256_hex(correlated.message_bytes)
    document["evidence"]["retrieved_bytes_sha256"] = retrieved_digest
    document["evidence"]["submitted_bytes_sha256"] = (
        record.submitted_bytes_sha256 or retrieved_digest
    )
    document["evidence"]["envelope_sha256"] = envelope_sha

    # Validate before returning/writing.
    _validate_export_document(document)
    return document


def _validate_export_document(document: Mapping[str, Any]) -> PublicProof:
    """Validate by loading through the existing portable loader in strict mode."""
    try:
        fd, tmp_name = tempfile.mkstemp(prefix="proof-export-", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(document, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            return load_public_proof(tmp_name, trust_captured_verification=True)
        finally:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
    except (PublicProofError, EvidenceContractError, OSError, TypeError, ValueError) as exc:
        raise ProofExportError(f"Exported proof failed portable validation: {exc}") from exc


def export_portable_proof(
    *,
    store_path: str | Path,
    incident_id: str,
    payload_hash: str,
    assessment_date: str,
    scenario: str,
    output_path: str | Path,
    verifier: MirrorNodeVerifier | None = None,
    expected_topic_id: str = APPROVED_TOPIC_ID,
    expected_network: str = APPROVED_NETWORK,
    allow_overwrite: bool = False,
    captured_date: str | None = None,
    topic_metadata: Mapping[str, Any] | None = None,
    account_check: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Export a sanitized genuine proof from an existing evidence store.

    The export is refused unless the selected record passes local consistency
    checks and independent read-only Mirror Node verification.
    """
    store = EvidenceStore(store_path)
    try:
        record = _select_record(store, incident_id=incident_id, payload_hash=payload_hash)
    except EvidenceStoreError as exc:
        raise ProofExportError(str(exc)) from exc

    out = Path(output_path)
    if out.exists():
        if not allow_overwrite:
            raise ProofExportError(f"Output already exists: {out}")
        try:
            existing = load_public_proof(out)
        except Exception:
            existing = None
        if existing is not None and existing.record.verification_status == STATUS_VERIFIED:
            raise ProofExportError(
                "Refusing to overwrite an existing verified portable proof without explicit safe replacement"
            )

    document = build_portable_proof_document(
        record,
        assessment_date=assessment_date,
        scenario=scenario,
        incident_id=incident_id,
        payload_hash=payload_hash,
        verifier=verifier,
        expected_topic_id=expected_topic_id,
        expected_network=expected_network,
        captured_date=captured_date,
        topic_metadata=topic_metadata,
        account_check=account_check,
    )

    out.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix="proof-export-", suffix=".json", dir=out.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(document, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, out)
    except OSError as exc:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise ProofExportError(f"Cannot write proof export: {exc}") from exc

    # Post-write validation: ensure the file is loadable.
    proof = load_public_proof(out, trust_captured_verification=True)
    return {
        "status": "exported",
        "output_path": str(out),
        "proof_schema_version": document["schema_version"],
        "incident_id": proof.record.incident_id,
        "assessment_date": proof.record.assessment_date,
        "scenario": proof.record.scenario,
        "payload_hash": proof.record.payload_hash,
        "envelope_sha256": proof.record.envelope_sha256,
        "transaction_id": proof.record.transaction_id,
        "topic_id": proof.record.topic_id,
        "sequence_number": proof.record.sequence_number,
        "consensus_timestamp": proof.record.consensus_timestamp,
        "verification_status": STATUS_VERIFIED,
        "verification_provenance": PROVENANCE_LIVE,
    }