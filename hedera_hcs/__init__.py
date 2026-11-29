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
    EvidenceRecord,
)
from .normalize import NormalizationError, NormalizedAssessment, incident_from_assessment
from .service import (
    DuplicateSubmissionError,
    HCSEvidenceService,
    HCSEvidenceServiceError,
)

__all__ = [
    "CanonicalEvidence",
    "CanonicalEvidenceError",
    "ENVELOPE_SCHEMA_VERSION",
    "EvidenceRecord",
    "HCSEvidenceService",
    "HCSEvidenceServiceError",
    "DuplicateSubmissionError",
    "INCIDENT_SCHEMA_VERSION",
    "NormalizationError",
    "NormalizedAssessment",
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
    "build_envelope",
    "build_envelope_bytes",
    "canonical_incident",
    "canonical_json_bytes",
    "incident_from_assessment",
    "parse_envelope",
    "sha256_hex",
]
