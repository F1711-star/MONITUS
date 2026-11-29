"""Stable dashboard evidence contract for MONITUS.

The seven required integration fields are always present, with ``None`` for
unavailable Hedera metadata. Additional fields are local implementation detail
and may be ignored by consumers.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

from .canonical import SHA256_PATTERN

SOURCE_HEDERA_TESTNET = "hedera_testnet"
SOURCE_OFFLINE_SIMULATION = "offline_simulation"

STATUS_PENDING = "pending"
STATUS_SUBMITTED = "submitted"
STATUS_VERIFIED = "verified"
STATUS_FAILED = "failed"
STATUS_MISMATCH = "mismatch"
STATUS_SIMULATED = "simulated"

VERIFICATION_STATUSES = frozenset(
    {
        STATUS_PENDING,
        STATUS_SUBMITTED,
        STATUS_VERIFIED,
        STATUS_FAILED,
        STATUS_MISMATCH,
        STATUS_SIMULATED,
    }
)
SOURCE_VALUES = frozenset({SOURCE_HEDERA_TESTNET, SOURCE_OFFLINE_SIMULATION})

REQUIRED_EVIDENCE_FIELDS = (
    "transaction_id",
    "topic_id",
    "sequence_number",
    "consensus_timestamp",
    "payload_hash",
    "verification_status",
    "source",
)


class EvidenceContractError(ValueError):
    """Raised when an evidence record violates the shared contract."""


@dataclass(frozen=True)
class EvidenceRecord:
    """One version of incident evidence.

    Required integration fields:

    - ``transaction_id``: Hedera transaction ID string, or ``None``.
    - ``topic_id``: HCS topic ID string, or ``None``.
    - ``sequence_number``: positive integer from receipt/Mirror Node, or ``None``.
    - ``consensus_timestamp``: exact Mirror Node timestamp string, or ``None``.
    - ``payload_hash``: lowercase hex SHA-256 of the canonical incident payload.
    - ``verification_status``: one of the six documented statuses.
    - ``source``: ``hedera_testnet`` or ``offline_simulation``.

    Optional internal fields preserve the canonical payload, the exact envelope
    bytes digest, the upstream AI hash, a version counter and the last error.
    """

    transaction_id: str | None
    topic_id: str | None
    sequence_number: int | None
    consensus_timestamp: str | None
    payload_hash: str
    verification_status: str
    source: str
    incident_id: str
    evidence_version: int = 1
    envelope: dict[str, str] = field(default_factory=dict)
    envelope_sha256: str | None = None
    submitted_bytes_sha256: str | None = None
    upstream_evidence_hash: str | None = None
    canonical_payload: dict[str, Any] = field(default_factory=dict)
    last_error: str | None = None

    def __post_init__(self) -> None:
        if self.verification_status not in VERIFICATION_STATUSES:
            raise EvidenceContractError(f"Unsupported verification status: {self.verification_status!r}")
        if self.source not in SOURCE_VALUES:
            raise EvidenceContractError(f"Unsupported source: {self.source!r}")
        if not isinstance(self.payload_hash, str) or not SHA256_PATTERN.fullmatch(self.payload_hash):
            raise EvidenceContractError("payload_hash must be a lowercase hex SHA-256 digest")
        if not isinstance(self.incident_id, str) or not self.incident_id:
            raise EvidenceContractError("incident_id must be a non-empty string")
        if not isinstance(self.evidence_version, int) or self.evidence_version < 1:
            raise EvidenceContractError("evidence_version must be a positive integer")
        if self.sequence_number is not None:
            if isinstance(self.sequence_number, bool) or not isinstance(self.sequence_number, int):
                raise EvidenceContractError("sequence_number must be an integer or null")
            if self.sequence_number < 1:
                raise EvidenceContractError("sequence_number must be positive when present")
        for name in ("transaction_id", "topic_id", "consensus_timestamp", "last_error"):
            value = getattr(self, name)
            if value is not None and not isinstance(value, str):
                raise EvidenceContractError(f"{name} must be a string or null")
        for digest_name in ("payload_hash", "envelope_sha256", "submitted_bytes_sha256"):
            value = getattr(self, digest_name)
            if value is not None and (
                not isinstance(value, str) or not SHA256_PATTERN.fullmatch(value)
            ):
                raise EvidenceContractError(f"{digest_name} must be a lowercase hex SHA-256 digest")
        if self.source == SOURCE_OFFLINE_SIMULATION:
            if self.verification_status != STATUS_SIMULATED:
                raise EvidenceContractError("Offline evidence must use verification_status='simulated'")
            if any(
                value is not None
                for value in (
                    self.transaction_id,
                    self.topic_id,
                    self.sequence_number,
                    self.consensus_timestamp,
                    self.submitted_bytes_sha256,
                )
            ):
                raise EvidenceContractError("Offline evidence cannot contain submission metadata")
        if self.source == SOURCE_HEDERA_TESTNET and self.transaction_id is not None:
            if self.submitted_bytes_sha256 is None:
                raise EvidenceContractError(
                    "Real submitted evidence requires submitted_bytes_sha256 after a write attempt"
                )
        if self.verification_status == STATUS_VERIFIED:
            if self.source != SOURCE_HEDERA_TESTNET:
                raise EvidenceContractError("Only real Hedera evidence can be verified")
            if not all(
                value is not None
                for value in (self.transaction_id, self.topic_id, self.sequence_number, self.consensus_timestamp)
            ):
                raise EvidenceContractError("Verified evidence requires complete Hedera metadata")

    def with_changes(self, **changes: Any) -> "EvidenceRecord":
        """Return a copy with validated field changes."""
        return replace(self, **changes)

    def to_dict(self) -> dict[str, Any]:
        """Return the stable JSON object consumed by the Command Center."""
        return {
            "transaction_id": self.transaction_id,
            "topic_id": self.topic_id,
            "sequence_number": self.sequence_number,
            "consensus_timestamp": self.consensus_timestamp,
            "payload_hash": self.payload_hash,
            "verification_status": self.verification_status,
            "source": self.source,
            "incident_id": self.incident_id,
            "evidence_version": self.evidence_version,
            "upstream_evidence_hash": self.upstream_evidence_hash,
            "envelope": dict(self.envelope),
            "envelope_sha256": self.envelope_sha256,
            "submitted_bytes_sha256": self.submitted_bytes_sha256,
            "canonical_payload": dict(self.canonical_payload),
            "last_error": self.last_error,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "EvidenceRecord":
        """Load a record from local JSON persistence."""
        if not isinstance(data, dict):
            raise EvidenceContractError("Stored evidence record must be an object")
        missing = [name for name in REQUIRED_EVIDENCE_FIELDS if name not in data]
        if missing:
            raise EvidenceContractError(f"Stored evidence is missing fields: {', '.join(missing)}")
        return cls(
            transaction_id=data["transaction_id"],
            topic_id=data["topic_id"],
            sequence_number=data["sequence_number"],
            consensus_timestamp=data["consensus_timestamp"],
            payload_hash=data["payload_hash"],
            verification_status=data["verification_status"],
            source=data["source"],
            incident_id=data.get("incident_id", ""),
            evidence_version=data.get("evidence_version", 1),
            envelope=data.get("envelope") or {},
            envelope_sha256=data.get("envelope_sha256"),
            submitted_bytes_sha256=data.get("submitted_bytes_sha256"),
            upstream_evidence_hash=data.get("upstream_evidence_hash"),
            canonical_payload=data.get("canonical_payload") or {},
            last_error=data.get("last_error"),
        )
