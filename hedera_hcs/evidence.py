"""Stable public evidence contract and internal persistence record.

The public object is deliberately separate from the internal record: consumers
receive exactly the fields of ``monitus.evidence-record.v1``, while local
persistence keeps the canonical payload, envelope and diagnostic fields needed
for verification.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import Any
from urllib.parse import urlparse

from .canonical import (
    INCIDENT_V1_SCHEMA_VERSION,
    INCIDENT_V2_SCHEMA_VERSION,
    SHA256_PATTERN,
    canonical_incident,
    canonical_json_bytes,
    canonical_payload_schema,
)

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
NETWORK_VALUES = frozenset({"testnet"})

PROVENANCE_CAPTURED_HISTORICAL = "captured_historical_verification"
PROVENANCE_LIVE = "live_reverification"
PROVENANCE_UNVERIFIED_IMPORT = "unverified_import"
PROVENANCE_OFFLINE_PREPARED = "offline_prepared"
PROVENANCE_AUTHORITATIVE_MISMATCH = "authoritative_integrity_mismatch"
PROVENANCE_LIVE_UNVERIFIED = "live_check_unverified"
VERIFICATION_PROVENANCE_VALUES = frozenset(
    {
        PROVENANCE_CAPTURED_HISTORICAL,
        PROVENANCE_LIVE,
        PROVENANCE_UNVERIFIED_IMPORT,
        PROVENANCE_OFFLINE_PREPARED,
        PROVENANCE_AUTHORITATIVE_MISMATCH,
        PROVENANCE_LIVE_UNVERIFIED,
    }
)

EVIDENCE_RECORD_SCHEMA_VERSION = "monitus.evidence-record.v1"
APPROVED_MIRROR_HOST = "testnet.mirrornode.hedera.com"
DEFAULT_MIRROR_NODE_URL = "https://testnet.mirrornode.hedera.com"

REQUIRED_EVIDENCE_FIELDS = (
    "transaction_id",
    "topic_id",
    "sequence_number",
    "consensus_timestamp",
    "payload_hash",
    "verification_status",
    "source",
)

PUBLIC_EVIDENCE_FIELDS = (
    "schema_version",
    "incident_id",
    "assessment_date",
    "scenario",
    "payload_hash",
    "upstream_evidence_hash",
    "evidence_version",
    "network",
    "source",
    "verification_status",
    "transaction_id",
    "topic_id",
    "sequence_number",
    "consensus_timestamp",
    "explorer_url",
    "mirror_node_url",
    "verified_at",
    "last_error",
    # Documented compatible extensions introduced with complete v2 coverage.
    "canonical_schema_version",
    "verification_provenance",
)

_TIMESTAMP_PATTERN = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|\+00:00)$"
)
_SECRET_PATTERN = re.compile(
    r"(?i)\b(private[_-]?key|operator[_-]?key|secret|password|token|mnemonic)\s*[=:]\s*\S+"
)


class EvidenceContractError(ValueError):
    """Raised when an evidence record violates the shared contract."""


def sanitize_text(value: Any, *, limit: int = 500) -> str | None:
    """Return a single-line, limited, secret-redacted string or ``None``."""
    if value is None:
        return None
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", str(value))
    text = re.sub(r"\s+", " ", text).strip()
    text = _SECRET_PATTERN.sub(lambda match: f"{match.group(1)}=<redacted>", text)
    if not text:
        return None
    return text[:limit]


def validate_public_url(value: Any) -> str | None:
    """Allow only an HTTPS Mirror Node URL without credentials or fragments."""
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise EvidenceContractError("URL must be a non-empty string or null")
    text = value.strip()
    parsed = urlparse(text)
    if parsed.scheme != "https" or parsed.hostname != APPROVED_MIRROR_HOST:
        raise EvidenceContractError("Only the approved testnet Mirror Node host is allowed")
    if parsed.username or parsed.password or parsed.fragment:
        raise EvidenceContractError("Evidence URLs cannot contain credentials or fragments")
    return text


def default_mirror_node_url(transaction_id: str | None) -> str | None:
    """Return the verified transaction-lookup endpoint pattern for a real record."""
    if not transaction_id:
        return None
    text = transaction_id.strip()
    if "@" in text:
        account, _, timestamp = text.partition("@")
        seconds, _, nanos = timestamp.partition(".")
        text = f"{account}-{seconds}-{(nanos + '000000000')[:9]}"
    elif re.fullmatch(r"\d+\.\d+\.\d+-\d{1,10}-\d{1,9}", text) is None:
        return None
    return f"{DEFAULT_MIRROR_NODE_URL}/api/v1/transactions/{text}"


@dataclass(frozen=True)
class EvidenceRecord:
    """One internal version of incident evidence.

    Required integration fields:

    - ``transaction_id``: Hedera transaction ID string, or ``None``.
    - ``topic_id``: HCS topic ID string, or ``None``.
    - ``sequence_number``: positive integer from receipt/Mirror Node, or ``None``.
    - ``consensus_timestamp``: exact Mirror Node timestamp string, or ``None``.
    - ``payload_hash``: lowercase hex SHA-256 of the canonical incident payload.
    - ``verification_status``: one of the six documented persistent statuses.
    - ``source``: ``hedera_testnet`` or ``offline_simulation``.

    Internal fields preserve the canonical payload, exact envelope bytes
    digest, upstream AI hash, version counter, network and verification time.
    They are not required fields of the public provider response.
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
    retrieved_bytes_sha256: str | None = None
    upstream_evidence_hash: str | None = None
    canonical_payload: dict[str, Any] = field(default_factory=dict)
    last_error: str | None = None
    schema_version: str = EVIDENCE_RECORD_SCHEMA_VERSION
    assessment_date: str | None = None
    scenario: str | None = None
    network: str | None = None
    mirror_node_url: str | None = None
    verified_at: str | None = None
    canonical_schema_version: str | None = None
    verification_provenance: str | None = None

    def __post_init__(self) -> None:
        if self.schema_version != EVIDENCE_RECORD_SCHEMA_VERSION:
            raise EvidenceContractError("Unsupported evidence record schema version")
        if not isinstance(self.verification_status, str) or (
            self.verification_status not in VERIFICATION_STATUSES
        ):
            raise EvidenceContractError(f"Unsupported verification status: {self.verification_status!r}")
        if self.verification_provenance is not None and (
            not isinstance(self.verification_provenance, str)
            or self.verification_provenance not in VERIFICATION_PROVENANCE_VALUES
        ):
            raise EvidenceContractError(
                f"Unsupported verification provenance: {self.verification_provenance!r}"
            )
        if self.source == SOURCE_OFFLINE_SIMULATION and (
            self.verification_provenance is not None
            and self.verification_provenance != PROVENANCE_OFFLINE_PREPARED
        ):
            raise EvidenceContractError(
                "Offline evidence provenance must be offline_prepared when present"
            )
        if not isinstance(self.source, str) or self.source not in SOURCE_VALUES:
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
        for digest_name in (
            "payload_hash",
            "envelope_sha256",
            "submitted_bytes_sha256",
            "retrieved_bytes_sha256",
        ):
            value = getattr(self, digest_name)
            if value is not None and (
                not isinstance(value, str) or not SHA256_PATTERN.fullmatch(value)
            ):
                raise EvidenceContractError(f"{digest_name} must be a lowercase hex SHA-256 digest")

        if self.source == SOURCE_OFFLINE_SIMULATION:
            if self.verification_status != STATUS_SIMULATED:
                raise EvidenceContractError("Offline evidence must use verification_status='simulated'")
            if self.network is not None:
                raise EvidenceContractError("Offline evidence cannot have a blockchain network")
            if self.verified_at is not None:
                raise EvidenceContractError("Offline evidence cannot have a verified_at timestamp")
            if any(
                value is not None
                for value in (
                    self.transaction_id,
                    self.topic_id,
                    self.sequence_number,
                    self.consensus_timestamp,
                    self.submitted_bytes_sha256,
                    self.retrieved_bytes_sha256,
                )
            ):
                raise EvidenceContractError("Offline evidence cannot contain submission metadata")
        else:
            if self.network is None:
                object.__setattr__(self, "network", "testnet")
            if not isinstance(self.network, str) or self.network not in NETWORK_VALUES:
                raise EvidenceContractError("Real evidence may only identify the approved testnet")

        if self.source == SOURCE_HEDERA_TESTNET and self.transaction_id is not None:
            if self.submitted_bytes_sha256 is None:
                raise EvidenceContractError(
                    "Real submitted evidence requires submitted_bytes_sha256 after a write attempt"
                )

        if self.verified_at is not None and (
            not isinstance(self.verified_at, str)
            or not _TIMESTAMP_PATTERN.fullmatch(self.verified_at)
        ):
            raise EvidenceContractError("verified_at must be a UTC ISO-8601 timestamp or null")
        if self.mirror_node_url is not None:
            validate_public_url(self.mirror_node_url)

        if not isinstance(self.canonical_payload, dict):
            raise EvidenceContractError("canonical_payload must be an object")
        if self.canonical_schema_version is not None:
            if self.canonical_schema_version not in (
                INCIDENT_V1_SCHEMA_VERSION,
                INCIDENT_V2_SCHEMA_VERSION,
            ):
                raise EvidenceContractError("Unsupported canonical_schema_version")
            if self.canonical_payload and (
                canonical_payload_schema(self.canonical_payload) != self.canonical_schema_version
            ):
                raise EvidenceContractError(
                    "canonical_schema_version conflicts with canonical_payload"
                )
        if self.assessment_date is not None and self.canonical_payload:
            if self.canonical_payload.get("incident_date") != self.assessment_date:
                raise EvidenceContractError("assessment_date conflicts with canonical_payload")
        if self.scenario is not None and self.canonical_payload:
            if self.canonical_payload.get("scenario") != self.scenario:
                raise EvidenceContractError("scenario conflicts with canonical_payload")
        if self.canonical_payload:
            material = canonical_incident(self.canonical_payload)
            if self.canonical_schema_version is None:
                object.__setattr__(
                    self, "canonical_schema_version", material.payload_schema_version
                )
            if material.payload_hash != self.payload_hash:
                raise EvidenceContractError("canonical_payload does not reproduce payload_hash")
            if material.payload["incident_id"] != self.incident_id:
                raise EvidenceContractError("canonical_payload incident_id conflicts with record")
            if self.envelope and self.envelope != material.envelope:
                raise EvidenceContractError("stored envelope conflicts with canonical_payload")
            if self.envelope:
                envelope_digest = canonical_json_bytes(material.envelope)
                if self.envelope_sha256 is not None and self.envelope_sha256 != material.envelope_sha256:
                    raise EvidenceContractError("envelope_sha256 does not match the stored envelope")
                if self.submitted_bytes_sha256 is not None:
                    from .canonical import sha256_hex

                    if sha256_hex(envelope_digest) != self.submitted_bytes_sha256:
                        raise EvidenceContractError("submitted_bytes_sha256 does not match the envelope")
            if self.retrieved_bytes_sha256 is not None:
                if self.retrieved_bytes_sha256 != self.envelope_sha256 or (
                    self.submitted_bytes_sha256 is not None
                    and self.retrieved_bytes_sha256 != self.submitted_bytes_sha256
                ):
                    raise EvidenceContractError("retrieved_bytes_sha256 does not match the envelope")

        if self.verification_status == STATUS_VERIFIED:
            if self.source != SOURCE_HEDERA_TESTNET:
                raise EvidenceContractError("Only real Hedera evidence can be verified")
            if self.network != "testnet":
                raise EvidenceContractError("Only approved testnet evidence can be verified")
            if not all(
                value is not None
                for value in (
                    self.transaction_id,
                    self.topic_id,
                    self.sequence_number,
                    self.consensus_timestamp,
                )
            ):
                raise EvidenceContractError("Verified evidence requires complete Hedera metadata")

    def with_changes(self, **changes: Any) -> "EvidenceRecord":
        """Return a copy with validated field changes."""
        return replace(self, **changes)

    def to_dict(self) -> dict[str, Any]:
        """Return the internal JSON representation used by local persistence."""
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
            "retrieved_bytes_sha256": self.retrieved_bytes_sha256,
            "canonical_payload": dict(self.canonical_payload),
            "last_error": self.last_error,
            "schema_version": self.schema_version,
            "assessment_date": self.assessment_date,
            "scenario": self.scenario,
            "network": self.network,
            "mirror_node_url": self.mirror_node_url,
            "verified_at": self.verified_at,
            "canonical_schema_version": self.canonical_schema_version,
            "verification_provenance": self.verification_provenance,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "EvidenceRecord":
        """Load an internal record from local JSON persistence."""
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
            retrieved_bytes_sha256=data.get("retrieved_bytes_sha256"),
            upstream_evidence_hash=data.get("upstream_evidence_hash"),
            canonical_payload=data.get("canonical_payload") or {},
            last_error=data.get("last_error"),
            schema_version=data.get("schema_version", EVIDENCE_RECORD_SCHEMA_VERSION),
            assessment_date=data.get("assessment_date"),
            scenario=data.get("scenario"),
            network=data.get("network"),
            mirror_node_url=data.get("mirror_node_url"),
            verified_at=data.get("verified_at"),
            canonical_schema_version=data.get("canonical_schema_version"),
            verification_provenance=data.get("verification_provenance"),
        )

    def to_public_record(self) -> "PublicEvidenceRecord":
        """Project the internal record onto the exact shared public schema."""
        return PublicEvidenceRecord.from_record(self)

    def to_public_dict(self) -> dict[str, Any]:
        """Return the exact JSON object consumed by the Command Center."""
        return self.to_public_record().to_dict()


@dataclass(frozen=True)
class PublicEvidenceRecord:
    """Exact ``monitus.evidence-record.v1`` provider response."""

    schema_version: str
    incident_id: str
    assessment_date: str
    scenario: str
    payload_hash: str
    upstream_evidence_hash: str | None
    evidence_version: int
    network: str | None
    source: str
    verification_status: str
    transaction_id: str | None
    topic_id: str | None
    sequence_number: int | None
    consensus_timestamp: str | None
    explorer_url: str | None
    mirror_node_url: str | None
    verified_at: str | None
    last_error: str | None
    canonical_schema_version: str | None = None
    verification_provenance: str | None = None

    def __post_init__(self) -> None:
        if self.schema_version != EVIDENCE_RECORD_SCHEMA_VERSION:
            raise EvidenceContractError("Unsupported public evidence schema version")
        if not isinstance(self.verification_status, str) or (
            self.verification_status not in VERIFICATION_STATUSES
        ):
            raise EvidenceContractError("Public verification_status is not a persistent state")
        if not isinstance(self.source, str) or self.source not in SOURCE_VALUES:
            raise EvidenceContractError("Public source must be an explicit enum value")
        if self.canonical_schema_version is not None and self.canonical_schema_version not in (
            INCIDENT_V1_SCHEMA_VERSION,
            INCIDENT_V2_SCHEMA_VERSION,
        ):
            raise EvidenceContractError("Unsupported public canonical_schema_version")
        if self.verification_provenance is not None and (
            not isinstance(self.verification_provenance, str)
            or self.verification_provenance not in VERIFICATION_PROVENANCE_VALUES
        ):
            raise EvidenceContractError("Unsupported public verification_provenance")
        if self.source == SOURCE_OFFLINE_SIMULATION and (
            self.verification_provenance is not None
            and self.verification_provenance != PROVENANCE_OFFLINE_PREPARED
        ):
            raise EvidenceContractError(
                "Public offline provenance must be offline_prepared when present"
            )
        if not isinstance(self.payload_hash, str) or not SHA256_PATTERN.fullmatch(self.payload_hash):
            raise EvidenceContractError("Public payload_hash is invalid")
        if self.network is not None and (
            not isinstance(self.network, str) or self.network not in NETWORK_VALUES
        ):
            raise EvidenceContractError("Public network must be testnet or null")
        if self.source == SOURCE_OFFLINE_SIMULATION:
            if self.network is not None or any(
                value is not None
                for value in (
                    self.transaction_id,
                    self.topic_id,
                    self.sequence_number,
                    self.consensus_timestamp,
                    self.explorer_url,
                    self.mirror_node_url,
                    self.verified_at,
                )
            ):
                raise EvidenceContractError("Public offline evidence cannot carry network metadata")
        if self.verification_status == STATUS_VERIFIED:
            if self.source != SOURCE_HEDERA_TESTNET or self.network != "testnet":
                raise EvidenceContractError("Verified public evidence requires testnet source")
            if not all(
                value is not None
                for value in (
                    self.transaction_id,
                    self.topic_id,
                    self.sequence_number,
                    self.consensus_timestamp,
                )
            ):
                raise EvidenceContractError("Verified public evidence requires complete metadata")
        if self.mirror_node_url is not None:
            validate_public_url(self.mirror_node_url)
        if self.explorer_url is not None:
            raise EvidenceContractError("explorer_url must remain null until an approved URL is available")

    def to_dict(self) -> dict[str, Any]:
        """Return the exact ordered public field mapping."""
        return {
            "schema_version": self.schema_version,
            "incident_id": self.incident_id,
            "assessment_date": self.assessment_date,
            "scenario": self.scenario,
            "payload_hash": self.payload_hash,
            "upstream_evidence_hash": self.upstream_evidence_hash,
            "evidence_version": self.evidence_version,
            "network": self.network,
            "source": self.source,
            "verification_status": self.verification_status,
            "transaction_id": self.transaction_id,
            "topic_id": self.topic_id,
            "sequence_number": self.sequence_number,
            "consensus_timestamp": self.consensus_timestamp,
            "explorer_url": self.explorer_url,
            "mirror_node_url": self.mirror_node_url,
            "verified_at": self.verified_at,
            "last_error": sanitize_text(self.last_error),
            "canonical_schema_version": self.canonical_schema_version,
            "verification_provenance": self.verification_provenance,
        }

    @classmethod
    def from_record(cls, record: EvidenceRecord) -> "PublicEvidenceRecord":
        """Validate and project an internal record, without upgrading states."""
        assessment_date = record.assessment_date or record.canonical_payload.get("incident_date")
        scenario = record.scenario or record.canonical_payload.get("scenario")
        if not isinstance(assessment_date, str) or not assessment_date:
            raise EvidenceContractError("Public evidence requires assessment_date")
        if not isinstance(scenario, str) or not scenario:
            raise EvidenceContractError("Public evidence requires scenario")

        if record.verification_status == STATUS_VERIFIED:
            if not record.envelope_sha256 or not record.submitted_bytes_sha256:
                raise EvidenceContractError("Verified public evidence requires exact submitted bytes")
            if record.envelope_sha256 != record.submitted_bytes_sha256:
                raise EvidenceContractError("Submitted bytes digest conflicts with the envelope")
            if record.retrieved_bytes_sha256 is not None and (
                record.retrieved_bytes_sha256 != record.envelope_sha256
            ):
                raise EvidenceContractError("Retrieved bytes digest conflicts with the envelope")

        mirror_url = record.mirror_node_url
        if mirror_url is None and record.source == SOURCE_HEDERA_TESTNET:
            mirror_url = default_mirror_node_url(record.transaction_id)
        if mirror_url is not None:
            mirror_url = validate_public_url(mirror_url)

        canonical_version = record.canonical_schema_version
        if canonical_version is None and record.canonical_payload:
            canonical_version = canonical_payload_schema(record.canonical_payload)
        provenance = record.verification_provenance
        if provenance is None and record.source == SOURCE_OFFLINE_SIMULATION:
            provenance = PROVENANCE_OFFLINE_PREPARED

        return cls(
            schema_version=EVIDENCE_RECORD_SCHEMA_VERSION,
            incident_id=record.incident_id,
            assessment_date=assessment_date,
            scenario=scenario,
            payload_hash=record.payload_hash,
            upstream_evidence_hash=record.upstream_evidence_hash
            if record.upstream_evidence_hash is not None
            else record.canonical_payload.get("upstream_evidence_hash"),
            evidence_version=record.evidence_version,
            network=record.network if record.source == SOURCE_HEDERA_TESTNET else None,
            source=record.source,
            verification_status=record.verification_status,
            transaction_id=record.transaction_id,
            topic_id=record.topic_id,
            sequence_number=record.sequence_number,
            consensus_timestamp=record.consensus_timestamp,
            explorer_url=None,
            mirror_node_url=mirror_url,
            verified_at=record.verified_at,
            last_error=sanitize_text(record.last_error),
            canonical_schema_version=canonical_version,
            verification_provenance=provenance,
        )
