"""Credential-free, read-only access to the public testnet proof artifact.

The Git-ignored local evidence store is not available in a fresh clone. This
module validates ``docs/evidence/hedera-testnet-proof.json``, recomputes the
local payload and envelope hashes and exposes the unchanged captured evidence
as a canonical record. It never submits, creates topics, loads credentials or
writes the evidence store.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from .canonical import (
    canonical_incident,
    canonical_json_bytes,
    parse_envelope,
    sha256_hex,
)
from .evidence import (
    APPROVED_MIRROR_HOST,
    DEFAULT_MIRROR_NODE_URL,
    PROVENANCE_AUTHORITATIVE_MISMATCH,
    PROVENANCE_CAPTURED_HISTORICAL,
    PROVENANCE_LIVE,
    PROVENANCE_LIVE_UNVERIFIED,
    PROVENANCE_UNVERIFIED_IMPORT,
    STATUS_FAILED,
    STATUS_MISMATCH,
    STATUS_PENDING,
    STATUS_SUBMITTED,
    STATUS_VERIFIED,
    EvidenceRecord,
    sanitize_text,
    validate_public_url,
)
from .mirror import MirrorNodeVerifier
from .query import EvidenceQuery

PROOF_SCHEMA_VERSION = "monitus.hedera.testnet.proof.v1"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
# The Command Center v2 proof is checked first. The older standalone Sprint 02
# proof remains available only as a separate historical fixture.
COMMAND_CENTER_PROOF_PATH = (
    PROJECT_ROOT / "docs" / "evidence" / "hedera-command-center-proof.json"
)
DEFAULT_PROOF_PATH = PROJECT_ROOT / "docs" / "evidence" / "hedera-testnet-proof.json"
TX_PATTERN = re.compile(r"^\d+\.\d+\.\d+@\d{1,10}\.\d{1,9}$")
MIRROR_TX_PATTERN = re.compile(r"^\d+\.\d+\.\d+-\d{1,10}-\d{1,9}$")
TOPIC_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")
TIMESTAMP_PATTERN = re.compile(r"^\d{1,10}\.\d{1,9}$")
DIGEST_PATTERN = re.compile(r"^[0-9a-f]{64}$")
SECRET_KEY_PATTERN = re.compile(
    r"(?i)(private_key|secret|password|token|mnemonic|operator_key|api_key)"
)


class PublicProofError(ValueError):
    """Raised when a public proof artifact is invalid or modified."""


@dataclass(frozen=True)
class PublicProof:
    """A locally validated public proof artifact and its canonical record."""

    path: Path
    document: dict[str, Any]
    record: EvidenceRecord
    verified_urls: tuple[str, ...]
    captured_date: str
    trusted_captured: bool = True

    @property
    def provenance(self) -> str:
        """Return the provenance claim justified by this artifact's origin."""
        return (
            PROVENANCE_CAPTURED_HISTORICAL
            if self.trusted_captured
            else PROVENANCE_UNVERIFIED_IMPORT
        )

    @property
    def query(self) -> EvidenceQuery:
        """Return the exact query of this standalone historical fixture."""
        payload = self.record.canonical_payload
        return EvidenceQuery(
            assessment_date=payload["incident_date"],
            scenario=payload["scenario"],
            incident_id=payload["incident_id"],
            payload_hash=self.record.payload_hash,
        )

    def to_public_dict(self) -> dict[str, Any]:
        """Return the exact public evidence record derived from the proof."""
        return self.record.to_public_dict()


@dataclass(frozen=True)
class LiveVerificationResult:
    """Outcome of an explicit read-only Mirror Node re verification."""

    status: str
    verified: bool
    reason: str | None
    verified_at: str | None
    topic_id: str
    sequence_number: int
    consensus_timestamp: str | None
    provenance: str = PROVENANCE_LIVE_UNVERIFIED

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "verified": self.verified,
            "reason": self.reason,
            "verified_at": self.verified_at,
            "topic_id": self.topic_id,
            "sequence_number": self.sequence_number,
            "consensus_timestamp": self.consensus_timestamp,
            "provenance": self.provenance,
        }


def resolve_proof_path(path: str | Path | None = None) -> Path:
    """Resolve a portable proof path without relying on the current directory.

    Relative paths are anchored to the repository root so a caller's current
    working directory cannot silently select a different proof artifact.
    """
    if path is None:
        return DEFAULT_PROOF_PATH.resolve()
    if not isinstance(path, (str, Path)):
        raise PublicProofError("Proof path must be a string or pathlib.Path")
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = PROJECT_ROOT / candidate
    return candidate.resolve()


def candidate_proof_paths(path: str | Path | None = None) -> tuple[Path, ...]:
    """Return deterministic proof sources in a fixed, auditable order.

    An explicit ``path`` is authoritative and disables discovery. With no
    explicit path, the Command Center v2 proof is checked before the historical
    Sprint 02 proof. Each source is validated independently and must still
    match the complete four-field query before any record is returned.
    """
    if path is not None:
        return (resolve_proof_path(path),)
    ordered = (COMMAND_CENTER_PROOF_PATH, DEFAULT_PROOF_PATH)
    result: list[Path] = []
    seen: set[Path] = set()
    for candidate in ordered:
        resolved = Path(candidate).resolve()
        if resolved not in seen:
            seen.add(resolved)
            result.append(resolved)
    return tuple(result)


def _require_mapping(value: Any, name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise PublicProofError(f"{name} must be an object")
    return value


def _require_string(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise PublicProofError(f"{name} must be a non-empty string")
    return value


def _require_bool(value: Any, name: str) -> bool:
    if not isinstance(value, bool):
        raise PublicProofError(f"{name} must be a boolean")
    return value


def _require_digest(value: Any, name: str) -> str:
    text = _require_string(value, name)
    if not DIGEST_PATTERN.fullmatch(text):
        raise PublicProofError(f"{name} must be a lowercase SHA-256 digest")
    return text


def _reject_secrets(value: Any) -> None:
    if isinstance(value, Mapping):
        for key, item in value.items():
            if isinstance(key, str) and SECRET_KEY_PATTERN.search(key):
                raise PublicProofError("Public proof contains a forbidden secret-like field")
            _reject_secrets(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _reject_secrets(item)


def _mirror_transaction_id(transaction_id: str) -> str:
    if MIRROR_TX_PATTERN.fullmatch(transaction_id):
        return transaction_id
    if not TX_PATTERN.fullmatch(transaction_id):
        raise PublicProofError("Evidence transaction_id has an unsupported format")
    account, _, timestamp = transaction_id.partition("@")
    seconds, _, nanos = timestamp.partition(".")
    return f"{account}-{seconds}-{(nanos + '000000000')[:9]}"


def load_public_proof(
    path: str | Path | None = None,
    *,
    trust_captured_verification: bool | None = None,
) -> PublicProof:
    """Validate a sanitized public proof and recompute all local digests.

    Only the bundled historical artifact is trusted for its captured
    verification claim by default. An arbitrary external JSON file may be
    locally consistent, but it is downgraded to ``pending`` with
    ``verification_provenance="unverified_import"``. A caller can override the
    trust decision explicitly and remains responsible for that claim.
    """
    proof_path = resolve_proof_path(path)
    trusted = (
        proof_path.resolve() == DEFAULT_PROOF_PATH.resolve()
        if trust_captured_verification is None
        else trust_captured_verification
    )
    if not isinstance(trusted, bool):
        raise PublicProofError("trust_captured_verification must be a boolean or null")
    try:
        document = json.loads(proof_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PublicProofError(f"Cannot read public proof: {type(exc).__name__}") from exc
    _reject_secrets(document)
    root = _require_mapping(document, "Proof root")

    if root.get("schema_version") != PROOF_SCHEMA_VERSION:
        raise PublicProofError("Unsupported public proof schema version")
    if root.get("network") != "testnet" or root.get("status") != "verified":
        raise PublicProofError("Public proof must identify approved testnet verified evidence")
    if root.get("data_classification") != "synthetic_non_identifying":
        raise PublicProofError("Public proof data classification is not synthetic and non-identifying")
    captured_date = _require_string(root.get("captured_date"), "captured_date")

    evidence = _require_mapping(root.get("evidence"), "evidence")
    topic = _require_mapping(root.get("topic"), "topic")
    account_check = _require_mapping(root.get("account_check"), "account_check")
    verification = _require_mapping(root.get("independent_verification"), "independent_verification")
    if not isinstance(root.get("scope_limits"), list):
        raise PublicProofError("scope_limits must be a list")
    if _require_bool(account_check.get("writes_executed"), "account_check.writes_executed"):
        raise PublicProofError("Public proof account check must not execute writes")

    incident_id = _require_string(evidence.get("incident_id"), "evidence.incident_id")
    if evidence.get("verification_status") != STATUS_VERIFIED:
        raise PublicProofError("Public proof evidence must explicitly declare verified status")
    if evidence.get("source") != "hedera_testnet":
        raise PublicProofError("Public proof source must be hedera_testnet")
    tx_id = _require_string(evidence.get("transaction_id"), "evidence.transaction_id")
    mirror_tx_id = _require_string(evidence.get("mirror_transaction_id"), "mirror_transaction_id")
    topic_id = _require_string(evidence.get("topic_id"), "evidence.topic_id")
    consensus = _require_string(evidence.get("consensus_timestamp"), "consensus_timestamp")
    if not TOPIC_PATTERN.fullmatch(topic_id) or topic.get("topic_id") != topic_id:
        raise PublicProofError("Topic ID is missing or inconsistent")
    if mirror_tx_id != _mirror_transaction_id(tx_id):
        raise PublicProofError("Mirror transaction ID does not match the transaction ID")
    if not TIMESTAMP_PATTERN.fullmatch(consensus):
        raise PublicProofError("consensus_timestamp has an unsupported format")
    sequence = evidence.get("sequence_number")
    if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 1:
        raise PublicProofError("sequence_number must be a positive integer")
    version = evidence.get("evidence_version")
    if isinstance(version, bool) or not isinstance(version, int) or version < 1:
        raise PublicProofError("evidence_version must be a positive integer")

    payload = _require_mapping(evidence.get("canonical_payload"), "canonical_payload")
    material = canonical_incident(payload)
    payload_hash = _require_digest(evidence.get("payload_hash"), "evidence.payload_hash")
    if material.payload_hash != payload_hash:
        raise PublicProofError("Canonical payload hash does not reproduce the anchored hash")
    if material.payload["incident_id"] != incident_id:
        raise PublicProofError("Canonical payload incident_id does not match the record")

    envelope = _require_mapping(evidence.get("hcs_envelope"), "hcs_envelope")
    if envelope != material.envelope:
        raise PublicProofError("HCS envelope does not match the canonical payload")
    envelope_bytes = canonical_json_bytes(envelope)
    if parse_envelope(envelope_bytes) != envelope:
        raise PublicProofError("HCS envelope is not canonically encoded")
    envelope_hash = sha256_hex(envelope_bytes)
    for field in ("envelope_sha256", "submitted_bytes_sha256", "retrieved_bytes_sha256"):
        if _require_digest(evidence.get(field), f"evidence.{field}") != envelope_hash:
            raise PublicProofError(f"{field} does not match the exact envelope bytes")

    transaction_lookup = _require_mapping(
        verification.get("transaction_lookup"), "transaction_lookup"
    )
    correlation = _require_mapping(
        verification.get("timestamp_message_correlation"), "timestamp_message_correlation"
    )
    if not _require_bool(transaction_lookup.get("found"), "transaction_lookup.found"):
        raise PublicProofError("Captured transaction lookup was not found")
    if transaction_lookup.get("result") != "SUCCESS":
        raise PublicProofError("Captured transaction result is not SUCCESS")
    if transaction_lookup.get("name") != "CONSENSUSSUBMITMESSAGE":
        raise PublicProofError("Captured transaction is not a consensus submit message")
    if transaction_lookup.get("consensus_timestamp") != consensus:
        raise PublicProofError("Captured transaction consensus timestamp is inconsistent")
    if transaction_lookup.get("topic_id") != topic_id:
        raise PublicProofError("Captured transaction topic is inconsistent")
    if not _require_bool(correlation.get("found"), "timestamp_message_correlation.found"):
        raise PublicProofError("Captured timestamp-to-message correlation was not found")
    if correlation.get("topic_id") != topic_id or correlation.get("consensus_timestamp") != consensus:
        raise PublicProofError("Captured message correlation identity is inconsistent")
    if correlation.get("sequence_number") != sequence:
        raise PublicProofError("Captured sequence number is inconsistent")
    if not _require_bool(
        correlation.get("retrieved_bytes_match_local_envelope"),
        "retrieved_bytes_match_local_envelope",
    ):
        raise PublicProofError("Captured message bytes do not match the local envelope")
    if "message_sequence_verification" in verification:
        sequence_check = _require_mapping(
            verification["message_sequence_verification"], "message_sequence_verification"
        )
        if (
            sequence_check.get("status") != STATUS_VERIFIED
            or type(sequence_check.get("sequence_number")) is not int
            or sequence_check["sequence_number"] != sequence
        ):
            raise PublicProofError("Captured message sequence verification is inconsistent")
    else:
        for field in ("receipt_recovery", "fresh_process_reverification"):
            section = _require_mapping(verification.get(field), field)
            if section.get("status") != STATUS_VERIFIED:
                raise PublicProofError(f"{field} status is not verified")

    urls_value = verification.get("verified_urls_checked_http_200")
    if not isinstance(urls_value, list) or not urls_value:
        raise PublicProofError("verified_urls_checked_http_200 must be a non-empty list")
    urls: list[str] = []
    for value in urls_value:
        url = validate_public_url(value)
        if url is None:
            raise PublicProofError("A verified URL is invalid")
        urls.append(url)
    if not any(mirror_tx_id in url for url in urls):
        raise PublicProofError("No verified transaction Mirror URL is present in the proof")

    instance = EvidenceRecord(
        transaction_id=tx_id,
        topic_id=topic_id,
        sequence_number=sequence,
        consensus_timestamp=consensus,
        payload_hash=payload_hash,
        verification_status=STATUS_VERIFIED if trusted else STATUS_PENDING,
        source="hedera_testnet",
        incident_id=incident_id,
        evidence_version=version,
        envelope=dict(envelope),
        envelope_sha256=envelope_hash,
        submitted_bytes_sha256=envelope_hash,
        retrieved_bytes_sha256=envelope_hash if trusted else None,
        upstream_evidence_hash=material.upstream_evidence_hash,
        canonical_payload=material.payload,
        network="testnet",
        assessment_date=material.payload["incident_date"],
        scenario=material.payload["scenario"],
        mirror_node_url=next(url for url in urls if mirror_tx_id in url),
        # The artifact records a capture date, not a precise UTC verification
        # instant. Do not invent one.
        verified_at=None,
        verification_provenance=(
            PROVENANCE_CAPTURED_HISTORICAL if trusted else PROVENANCE_UNVERIFIED_IMPORT
        ),
        last_error=(
            None
            if trusted
            else "Imported proof metadata is locally consistent but not independently verified"
        ),
    )
    instance.to_public_record()
    return PublicProof(
        path=proof_path,
        document=document,
        record=instance,
        verified_urls=tuple(urls),
        captured_date=captured_date,
        trusted_captured=trusted,
    )


def reverify_public_proof(
    proof: PublicProof,
    *,
    verifier: MirrorNodeVerifier | None = None,
    mirror_node_url: str = DEFAULT_MIRROR_NODE_URL,
) -> LiveVerificationResult:
    """Explicitly re verify a validated proof through read-only Mirror Node calls.

    This operation never uses credentials, writes local state or creates a
    transaction. A temporary indexing delay remains ``submitted``; an
    authoritative conflict becomes ``mismatch``.
    """
    if not isinstance(proof, PublicProof):
        raise PublicProofError("A validated PublicProof is required")
    record = proof.record
    tx_id = record.transaction_id
    topic_id = record.topic_id
    sequence = record.sequence_number
    consensus = record.consensus_timestamp
    if not tx_id or not topic_id or sequence is None or not consensus:
        raise PublicProofError("Public proof has incomplete Hedera metadata")

    checker = verifier or MirrorNodeVerifier(
        mirror_node_url,
        max_attempts=3,
        timeout_seconds=5.0,
        retry_delays=(0.5, 1.0),
    )
    lookup = checker.lookup_transaction(tx_id)
    if not lookup.found or lookup.consensus_timestamp is None:
        return LiveVerificationResult(
            status=STATUS_SUBMITTED,
            verified=False,
            reason=lookup.reason or "Transaction is not indexed yet",
            verified_at=None,
            topic_id=topic_id,
            sequence_number=sequence,
            consensus_timestamp=None,
            provenance=PROVENANCE_LIVE_UNVERIFIED,
        )
    if (
        lookup.result != "SUCCESS"
        or lookup.topic_id != topic_id
        or lookup.consensus_timestamp != consensus
        or lookup.name != "CONSENSUSSUBMITMESSAGE"
    ):
        return LiveVerificationResult(
            status=STATUS_MISMATCH,
            verified=False,
            reason="Mirror transaction association conflicts with the public proof",
            verified_at=None,
            topic_id=topic_id,
            sequence_number=sequence,
            consensus_timestamp=None,
            provenance=PROVENANCE_AUTHORITATIVE_MISMATCH,
        )

    correlated = checker.lookup_message_by_timestamp(topic_id, consensus)
    if not correlated.found or correlated.sequence_number is None:
        return LiveVerificationResult(
            status=STATUS_SUBMITTED,
            verified=False,
            reason=correlated.reason or "Message is not indexed yet",
            verified_at=None,
            topic_id=topic_id,
            sequence_number=sequence,
            consensus_timestamp=None,
            provenance=PROVENANCE_LIVE_UNVERIFIED,
        )
    expected_bytes = canonical_json_bytes(record.envelope)
    if (
        correlated.topic_id != topic_id
        or correlated.consensus_timestamp != consensus
        or correlated.sequence_number != sequence
        or correlated.message_bytes != expected_bytes
    ):
        return LiveVerificationResult(
            status=STATUS_MISMATCH,
            verified=False,
            reason="Mirror timestamp correlation conflicts with the proof metadata or bytes",
            verified_at=None,
            topic_id=topic_id,
            sequence_number=sequence,
            consensus_timestamp=None,
            provenance=PROVENANCE_AUTHORITATIVE_MISMATCH,
        )

    result = checker.verify(
        topic_id=topic_id,
        sequence_number=sequence,
        incident_id=record.incident_id,
        expected_payload_hash=record.payload_hash,
        incident=record.canonical_payload,
        expected_envelope_bytes=expected_bytes,
        expected_consensus_timestamp=consensus,
    )
    if result.status == STATUS_VERIFIED:
        verified_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return LiveVerificationResult(
            status=STATUS_VERIFIED,
            verified=True,
            reason=None,
            verified_at=verified_at,
            topic_id=topic_id,
            sequence_number=sequence,
            consensus_timestamp=result.consensus_timestamp,
            provenance=PROVENANCE_LIVE,
        )
    if result.status == STATUS_PENDING:
        # Bounded Mirror retrieval did not complete. This is operational, not
        # an authoritative integrity conflict.
        live_status = STATUS_SUBMITTED
        provenance = PROVENANCE_LIVE_UNVERIFIED
        reason = result.reason
    elif result.status == STATUS_FAILED:
        live_status = STATUS_FAILED
        provenance = PROVENANCE_LIVE_UNVERIFIED
        reason = result.reason
    elif result.status == STATUS_MISMATCH:
        live_status = STATUS_MISMATCH
        provenance = PROVENANCE_AUTHORITATIVE_MISMATCH
        reason = result.reason
    else:
        # Reject an unsupported verifier outcome safely. Without a completed
        # integrity comparison it must not be presented as a proven mismatch.
        live_status = STATUS_FAILED
        provenance = PROVENANCE_LIVE_UNVERIFIED
        reason = f"Unsupported verifier status rejected: {result.status!r}"
    return LiveVerificationResult(
        status=live_status,
        verified=False,
        reason=sanitize_text(reason),
        verified_at=None,
        topic_id=topic_id,
        sequence_number=sequence,
        consensus_timestamp=None,
        provenance=provenance,
    )
