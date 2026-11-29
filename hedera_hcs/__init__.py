"""MONITUS Hedera Consensus Service evidence layer.

This package is independent of Streamlit and provides:

- canonical incident payload construction and SHA-256 hashing;
- a minimal HCS hash-anchor envelope;
- offline simulation with no real Hedera identifiers;
- an opt-in Hedera testnet adapter;
- independent Mirror Node verification;
- lightweight JSON persistence and a service facade.
"""

from .canonical import (
    ENVELOPE_SCHEMA_VERSION,
    INCIDENT_SCHEMA_VERSION,
    CanonicalEvidence,
    CanonicalEvidenceError,
    build_envelope,
    build_envelope_bytes,
    canonical_incident,
    canonical_json_bytes,
    parse_envelope,
    sha256_hex,
)
from .evidence import (
    EVIDENCE_RECORD_SCHEMA_VERSION,
    PUBLIC_EVIDENCE_FIELDS,
    REQUIRED_EVIDENCE_FIELDS,
    SOURCE_HEDERA_TESTNET,
    SOURCE_OFFLINE_SIMULATION,
    STATUS_FAILED,
    STATUS_MISMATCH,
    STATUS_PENDING,
    STATUS_SIMULATED,
    STATUS_SUBMITTED,
    STATUS_VERIFIED,
    VERIFICATION_STATUSES,
    EvidenceContractError,
    EvidenceRecord,
    PublicEvidenceRecord,
)
from .normalize import (
    NormalizationError,
    NormalizedAssessment,
    derive_incident_id,
    incident_from_assessment,
)
from .query import (
    EvidenceQuery,
    EvidenceQueryError,
    build_evidence_query,
    query_from_canonical_payload,
)
from .service import (
    DuplicateSubmissionError,
    HCSEvidenceService,
    HCSEvidenceServiceError,
)

__all__ = [
    "CanonicalEvidence",
    "CanonicalEvidenceError",
    "ENVELOPE_SCHEMA_VERSION",
    "EVIDENCE_RECORD_SCHEMA_VERSION",
    "EvidenceContractError",
    "EvidenceQuery",
    "EvidenceQueryError",
    "EvidenceRecord",
    "HCSEvidenceService",
    "HCSEvidenceServiceError",
    "DuplicateSubmissionError",
    "INCIDENT_SCHEMA_VERSION",
    "NormalizationError",
    "NormalizedAssessment",
    "PUBLIC_EVIDENCE_FIELDS",
    "REQUIRED_EVIDENCE_FIELDS",
    "SOURCE_HEDERA_TESTNET",
    "SOURCE_OFFLINE_SIMULATION",
    "STATUS_FAILED",
    "STATUS_MISMATCH",
    "STATUS_PENDING",
    "STATUS_SIMULATED",
    "STATUS_SUBMITTED",
    "STATUS_VERIFIED",
    "VERIFICATION_STATUSES",
    "PublicEvidenceRecord",
    "build_envelope",
    "build_envelope_bytes",
    "build_evidence_query",
    "canonical_incident",
    "canonical_json_bytes",
    "derive_incident_id",
    "incident_from_assessment",
    "parse_envelope",
    "query_from_canonical_payload",
    "sha256_hex",
]
