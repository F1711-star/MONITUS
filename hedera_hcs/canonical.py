"""Versioned, deterministic canonical assessment evidence for MONITUS.

This module is the single authoritative canonicalization and hashing dispatch
layer. Two canonical payload schemas are supported:

- ``monitus.incident.v1``: the unchanged Sprint 02 historical schema.
- ``monitus.incident.v2``: the complete nine-field Command Center assessment
  schema introduced in Sprint 04.

The canonical payload is never submitted to HCS. A hash-anchor envelope carrying
only the payload digest is submitted. Three digests are kept separate:

- ``upstream_evidence_hash``: an optional digest genuinely produced upstream. It
  is copied verbatim and is never synthesized.
- ``payload_hash``: SHA-256 of the exact canonical UTF-8 payload bytes.
- ``envelope_sha256``: SHA-256 of the exact envelope bytes submitted to HCS.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

INCIDENT_V1_SCHEMA_VERSION = "monitus.incident.v1"
INCIDENT_V2_SCHEMA_VERSION = "monitus.incident.v2"
INCIDENT_SCHEMA_VERSION = INCIDENT_V1_SCHEMA_VERSION  # Backwards-compatible alias.
SUPPORTED_INCIDENT_SCHEMA_VERSIONS = frozenset(
    {INCIDENT_V1_SCHEMA_VERSION, INCIDENT_V2_SCHEMA_VERSION}
)

ENVELOPE_V1_SCHEMA_VERSION = "monitus.hcs.evidence.v1"
ENVELOPE_V2_SCHEMA_VERSION = "monitus.hcs.evidence.v2"
ENVELOPE_SCHEMA_VERSION = ENVELOPE_V1_SCHEMA_VERSION  # Backwards-compatible alias.
HASH_ALGORITHM = "sha-256"

SUPPORTED_SCENARIOS = frozenset({"normal", "regional_outbreak", "reporting_error"})
SUPPORTED_SIGNAL_STATUS_PATTERN = re.compile(r"^[A-Z][A-Z0-9_]{1,63}$")
ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
HOSPITAL_ID_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9_.:-]{0,63}$")
UPSTREAM_HASH_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
CHECK_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_CONTROL_CHARACTER_PATTERN = re.compile(r"[\x00-\x1f\x7f]")
MAX_CANONICAL_TEXT_LENGTH = 2000

V2_CANONICAL_FIELDS = (
    "schema_version",
    "incident_id",
    "incident_date",
    "scenario",
    "signal_status",
    "supporting_hospitals",
    "num_supporting_sites",
    "explanation",
    "evidence_dates",
    "checks_passed",
    "checks_failed",
    "data_quality_warnings",
    "upstream_evidence_hash",
)
V2_REQUIRED_FIELDS = frozenset(V2_CANONICAL_FIELDS)

_ALLOWED_V1_INPUT_KEYS = frozenset(
    {
        "schema_version",
        "incident_id",
        "incident_date",
        "scenario",
        "signal_status",
        "supporting_hospitals",
        "evidence_hash",
        "payload_hash",
        "upstream_evidence_hash",
    }
)
_V1_REQUIRED_FIELDS = frozenset(
    {"incident_id", "incident_date", "scenario", "signal_status", "supporting_hospitals"}
)
_V1_ENVELOPE_KEYS = frozenset(
    {"schema_version", "incident_id", "hash_algorithm", "payload_hash"}
)
_V2_ENVELOPE_KEYS = frozenset(
    {
        "schema_version",
        "incident_schema_version",
        "incident_id",
        "hash_algorithm",
        "payload_hash",
    }
)


class CanonicalEvidenceError(ValueError):
    """Raised when incident input is unsupported, ambiguous or malformed."""


@dataclass(frozen=True)
class CanonicalEvidence:
    """All deterministic material for one incident evidence version."""

    payload: dict[str, Any]
    payload_bytes: bytes
    payload_hash: str
    envelope: dict[str, str]
    envelope_bytes: bytes
    envelope_sha256: str
    upstream_evidence_hash: str | None

    @property
    def payload_schema_version(self) -> str:
        """Return the canonical payload schema version actually used."""
        value = self.payload.get("schema_version")
        return value if isinstance(value, str) else INCIDENT_V1_SCHEMA_VERSION

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable representation for diagnostics/tests."""
        return {
            "payload": self.payload,
            "payload_bytes": self.payload_bytes.decode("utf-8"),
            "payload_hash": self.payload_hash,
            "envelope": self.envelope,
            "envelope_bytes": self.envelope_bytes.decode("utf-8"),
            "envelope_sha256": self.envelope_sha256,
            "upstream_evidence_hash": self.upstream_evidence_hash,
        }


def canonical_json_bytes(value: Mapping[str, Any]) -> bytes:
    """Serialize with the exact MONITUS canonicalization rules.

    Rules: UTF-8, no whitespace, no ASCII escaping, no NaN/Infinity, and field
    order taken from the insertion order of the supplied mapping. Callers must
    pass a mapping built in the documented field order. Unicode strings are
    preserved verbatim: no NFC/NFD normalization and no trimming is applied.
    """
    if not isinstance(value, Mapping):
        raise CanonicalEvidenceError("Canonical payload must be a mapping")
    try:
        text = json.dumps(
            value,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )
        return text.encode("utf-8")
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        raise CanonicalEvidenceError(f"Value is not canonically JSON serializable: {exc}") from exc


def canonical_json_text(value: Mapping[str, Any]) -> str:
    """Return the exact canonical UTF-8 text represented by the bytes."""
    return canonical_json_bytes(value).decode("utf-8")


def sha256_hex(data: bytes) -> str:
    """Return lowercase hex SHA-256 of exact bytes."""
    if not isinstance(data, bytes):
        raise CanonicalEvidenceError("sha256_hex requires bytes")
    return hashlib.sha256(data).hexdigest()


def canonical_date(value: Any, *, field: str = "incident_date") -> str:
    """Validate a canonical ``YYYY-MM-DD`` date string without timezone data."""
    if not isinstance(value, str):
        raise CanonicalEvidenceError(f"{field} must be a YYYY-MM-DD string")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise CanonicalEvidenceError(f"{field} must be a valid YYYY-MM-DD date") from exc
    if parsed.isoformat() != value:
        raise CanonicalEvidenceError(f"{field} must be a canonical YYYY-MM-DD date")
    return value


def _require_mapping(value: Any, name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise CanonicalEvidenceError(f"{name} must be a mapping")
    return value


def _require_exact_v1_keys(incident: Mapping[str, Any]) -> None:
    keys = set(incident)
    unknown = sorted(str(key) for key in keys - _ALLOWED_V1_INPUT_KEYS)
    if unknown:
        raise CanonicalEvidenceError(f"Unsupported incident fields: {', '.join(unknown)}")
    missing = sorted(_V1_REQUIRED_FIELDS - keys)
    if missing:
        raise CanonicalEvidenceError(f"Missing required incident fields: {', '.join(missing)}")


def _require_string(incident: Mapping[str, Any], field: str, pattern: re.Pattern[str]) -> str:
    value = incident[field]
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise CanonicalEvidenceError(f"Invalid {field}")
    return value


def _upstream_hash_v1(incident: Mapping[str, Any]) -> str | None:
    supplied = {}
    for field in ("evidence_hash", "payload_hash", "upstream_evidence_hash"):
        if field in incident and incident[field] is not None:
            supplied[field] = incident[field]
    if not supplied:
        return None
    if any(not isinstance(value, str) for value in supplied.values()):
        raise CanonicalEvidenceError("Upstream evidence hash must be a string")
    normalized = set(supplied.values())
    if len(normalized) != 1:
        raise CanonicalEvidenceError(
            "Conflicting upstream evidence_hash/payload_hash values are ambiguous"
        )
    value = next(iter(normalized))
    if not UPSTREAM_HASH_PATTERN.fullmatch(value):
        raise CanonicalEvidenceError("Upstream evidence hash has an unsupported format")
    return value


def _supporting_hospitals_v1(value: Any) -> list[str]:
    if isinstance(value, (str, bytes)) or not isinstance(value, list):
        raise CanonicalEvidenceError("supporting_hospitals must be a list of opaque hospital IDs")
    if not value:
        raise CanonicalEvidenceError("supporting_hospitals must not be empty")
    hospitals: list[str] = []
    for item in value:
        if not isinstance(item, str) or not HOSPITAL_ID_PATTERN.fullmatch(item):
            raise CanonicalEvidenceError("Each supporting hospital must be an opaque uppercase ID")
        if item in hospitals:
            raise CanonicalEvidenceError("Duplicate supporting hospital IDs are ambiguous")
        hospitals.append(item)
    return sorted(hospitals)


def _canonical_incident_v1(incident: Mapping[str, Any]) -> CanonicalEvidence:
    """Unchanged v1 canonicalization used by the historical Sprint 02 proof."""
    source = _require_mapping(incident, "Incident")
    _require_exact_v1_keys(source)
    if "schema_version" in source and source["schema_version"] != INCIDENT_V1_SCHEMA_VERSION:
        raise CanonicalEvidenceError("Unsupported canonical incident schema version")

    incident_id = _require_string(source, "incident_id", ID_PATTERN)
    incident_date = canonical_date(source["incident_date"])
    scenario_value = source["scenario"]
    if not isinstance(scenario_value, str) or scenario_value not in SUPPORTED_SCENARIOS:
        raise CanonicalEvidenceError(f"Unsupported scenario: {scenario_value!r}")
    scenario = str(scenario_value)
    signal_status = _require_string(source, "signal_status", SUPPORTED_SIGNAL_STATUS_PATTERN)
    hospitals = _supporting_hospitals_v1(source["supporting_hospitals"])
    upstream = _upstream_hash_v1(source)

    payload: dict[str, Any] = {
        "schema_version": INCIDENT_V1_SCHEMA_VERSION,
        "incident_id": incident_id,
        "incident_date": incident_date,
        "scenario": scenario,
        "signal_status": signal_status,
        "supporting_hospitals": hospitals,
        "upstream_evidence_hash": upstream,
    }
    return _finish_canonical(payload, upstream, INCIDENT_V1_SCHEMA_VERSION)


def _canonical_text(value: Any, *, field: str, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise CanonicalEvidenceError(f"{field} must be a string")
    if not value and not allow_empty:
        raise CanonicalEvidenceError(f"{field} must not be empty")
    if _CONTROL_CHARACTER_PATTERN.search(value):
        raise CanonicalEvidenceError(f"{field} must not contain control characters")
    if len(value) > MAX_CANONICAL_TEXT_LENGTH:
        raise CanonicalEvidenceError(
            f"{field} must not exceed {MAX_CANONICAL_TEXT_LENGTH} characters"
        )
    return value


def _upstream_hash_value(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not UPSTREAM_HASH_PATTERN.fullmatch(value):
        raise CanonicalEvidenceError("upstream_evidence_hash must be null or a supported digest")
    return value


def _hospital_list_v2(value: Any) -> list[str]:
    if isinstance(value, (str, bytes)) or not isinstance(value, list):
        raise CanonicalEvidenceError("supporting_hospitals must be a list of opaque hospital IDs")
    if not value:
        raise CanonicalEvidenceError("supporting_hospitals must not be empty")
    hospitals: list[str] = []
    for item in value:
        if not isinstance(item, str) or not HOSPITAL_ID_PATTERN.fullmatch(item):
            raise CanonicalEvidenceError("Each supporting hospital must be an opaque uppercase ID")
        if item in hospitals:
            raise CanonicalEvidenceError("Duplicate supporting hospital IDs are ambiguous")
        hospitals.append(item)
    # The source list represents a set of sites; canonical ordering removes
    # meaningless input order without changing the original identifiers.
    return sorted(hospitals)


def _date_list_v2(value: Any, field: str) -> list[str]:
    if isinstance(value, (str, bytes)) or not isinstance(value, list):
        raise CanonicalEvidenceError(f"{field} must be a list of YYYY-MM-DD strings")
    if not value:
        raise CanonicalEvidenceError(f"{field} must not be empty")
    dates = [canonical_date(item, field=f"{field}[]") for item in value]
    if len(set(dates)) != len(dates):
        raise CanonicalEvidenceError(f"{field} must not contain duplicate dates")
    # Evidence dates are chronologically meaningful. Preserve source order and
    # never sort or deduplicate semantically ordered lists.
    return dates


def _check_list_v2(value: Any, field: str) -> list[str]:
    if isinstance(value, (str, bytes)) or not isinstance(value, list):
        raise CanonicalEvidenceError(f"{field} must be a list of check identifiers")
    checks: list[str] = []
    for item in value:
        if not isinstance(item, str) or not CHECK_NAME_PATTERN.fullmatch(item):
            raise CanonicalEvidenceError(f"Each {field} entry must be a lowercase check identifier")
        checks.append(item)
    # Order and multiplicity are meaningful; repeated no_duplicates entries are
    # preserved exactly as produced by the detection pipeline.
    return checks


def _warning_list_v2(value: Any) -> list[str]:
    if isinstance(value, (str, bytes)) or not isinstance(value, list):
        raise CanonicalEvidenceError("data_quality_warnings must be a list of strings")
    return [
        _canonical_text(item, field="data_quality_warnings[]", allow_empty=False)
        for item in value
    ]


def _canonical_incident_v2(incident: Mapping[str, Any]) -> CanonicalEvidence:
    """Validate and canonicalize a complete Command Center assessment."""
    source = _require_mapping(incident, "Incident")
    keys = set(source)
    unknown = sorted(str(key) for key in keys - V2_REQUIRED_FIELDS)
    if unknown:
        raise CanonicalEvidenceError(f"Unsupported incident fields: {', '.join(unknown)}")
    missing = sorted(V2_REQUIRED_FIELDS - keys)
    if missing:
        raise CanonicalEvidenceError(f"Missing required incident fields: {', '.join(missing)}")
    if source["schema_version"] != INCIDENT_V2_SCHEMA_VERSION:
        raise CanonicalEvidenceError("Unsupported canonical incident schema version")

    incident_id = _require_string(source, "incident_id", ID_PATTERN)
    incident_date = canonical_date(source["incident_date"])
    scenario_value = source["scenario"]
    if not isinstance(scenario_value, str) or scenario_value not in SUPPORTED_SCENARIOS:
        raise CanonicalEvidenceError(f"Unsupported scenario: {scenario_value!r}")
    scenario = scenario_value
    signal_status = _require_string(source, "signal_status", SUPPORTED_SIGNAL_STATUS_PATTERN)
    hospitals = _hospital_list_v2(source["supporting_hospitals"])

    site_count = source["num_supporting_sites"]
    if isinstance(site_count, bool) or not isinstance(site_count, int):
        raise CanonicalEvidenceError("num_supporting_sites must be an integer")
    if site_count < 1:
        raise CanonicalEvidenceError("num_supporting_sites must be positive")
    if site_count != len(hospitals):
        raise CanonicalEvidenceError(
            "num_supporting_sites must equal the number of unique supporting hospitals"
        )

    explanation = _canonical_text(source["explanation"], field="explanation")
    evidence_dates = _date_list_v2(source["evidence_dates"], "evidence_dates")
    checks_passed = _check_list_v2(source["checks_passed"], "checks_passed")
    checks_failed = _check_list_v2(source["checks_failed"], "checks_failed")
    warnings = _warning_list_v2(source["data_quality_warnings"])
    upstream = _upstream_hash_value(source["upstream_evidence_hash"])

    payload: dict[str, Any] = {
        "schema_version": INCIDENT_V2_SCHEMA_VERSION,
        "incident_id": incident_id,
        "incident_date": incident_date,
        "scenario": scenario,
        "signal_status": signal_status,
        "supporting_hospitals": hospitals,
        "num_supporting_sites": site_count,
        "explanation": explanation,
        "evidence_dates": evidence_dates,
        "checks_passed": checks_passed,
        "checks_failed": checks_failed,
        "data_quality_warnings": warnings,
        "upstream_evidence_hash": upstream,
    }
    return _finish_canonical(payload, upstream, INCIDENT_V2_SCHEMA_VERSION)


def _finish_canonical(
    payload: dict[str, Any], upstream: str | None, schema_version: str
) -> CanonicalEvidence:
    payload_bytes = canonical_json_bytes(payload)
    payload_hash = sha256_hex(payload_bytes)
    envelope = build_envelope(
        payload["incident_id"], payload_hash, canonical_schema_version=schema_version
    )
    envelope_bytes = canonical_json_bytes(envelope)
    return CanonicalEvidence(
        payload=payload,
        payload_bytes=payload_bytes,
        payload_hash=payload_hash,
        envelope=envelope,
        envelope_bytes=envelope_bytes,
        envelope_sha256=sha256_hex(envelope_bytes),
        upstream_evidence_hash=upstream,
    )


def canonical_incident(incident: Mapping[str, Any]) -> CanonicalEvidence:
    """Validate and hash one incident payload using its explicit schema version.

    A missing ``schema_version`` is treated as ``monitus.incident.v1`` so the
    historical API remains byte-for-byte compatible. Any unsupported version is
    rejected; v1 payloads are never reinterpreted using v2 rules.
    """
    source = _require_mapping(incident, "Incident")
    version = source.get("schema_version", INCIDENT_V1_SCHEMA_VERSION)
    if version == INCIDENT_V1_SCHEMA_VERSION:
        return _canonical_incident_v1(source)
    if version == INCIDENT_V2_SCHEMA_VERSION:
        return _canonical_incident_v2(source)
    raise CanonicalEvidenceError(f"Unsupported canonical incident schema version: {version!r}")


def canonical_payload_schema(payload: Mapping[str, Any]) -> str:
    """Return the schema version of a canonical payload, defaulting to v1."""
    source = _require_mapping(payload, "Canonical payload")
    value = source.get("schema_version", INCIDENT_V1_SCHEMA_VERSION)
    if value not in SUPPORTED_INCIDENT_SCHEMA_VERSIONS:
        raise CanonicalEvidenceError(f"Unsupported canonical incident schema version: {value!r}")
    return value


def build_envelope(
    incident_id: str,
    payload_hash: str,
    *,
    canonical_schema_version: str = INCIDENT_V1_SCHEMA_VERSION,
) -> dict[str, str]:
    """Build the minimal hash-anchor envelope for one canonical schema."""
    if not isinstance(incident_id, str) or not ID_PATTERN.fullmatch(incident_id):
        raise CanonicalEvidenceError("Invalid incident_id for envelope")
    if not isinstance(payload_hash, str) or not SHA256_PATTERN.fullmatch(payload_hash):
        raise CanonicalEvidenceError("payload_hash must be a lowercase hex SHA-256 digest")
    if canonical_schema_version == INCIDENT_V1_SCHEMA_VERSION:
        return {
            "schema_version": ENVELOPE_V1_SCHEMA_VERSION,
            "incident_id": incident_id,
            "hash_algorithm": HASH_ALGORITHM,
            "payload_hash": payload_hash,
        }
    if canonical_schema_version == INCIDENT_V2_SCHEMA_VERSION:
        return {
            "schema_version": ENVELOPE_V2_SCHEMA_VERSION,
            "incident_schema_version": INCIDENT_V2_SCHEMA_VERSION,
            "incident_id": incident_id,
            "hash_algorithm": HASH_ALGORITHM,
            "payload_hash": payload_hash,
        }
    raise CanonicalEvidenceError(
        f"Unsupported canonical schema for envelope: {canonical_schema_version!r}"
    )


def build_envelope_bytes(
    incident_id: str,
    payload_hash: str,
    *,
    canonical_schema_version: str = INCIDENT_V1_SCHEMA_VERSION,
) -> bytes:
    """Return the exact bytes that the testnet adapter must submit."""
    return canonical_json_bytes(
        build_envelope(
            incident_id,
            payload_hash,
            canonical_schema_version=canonical_schema_version,
        )
    )


def _reject_duplicate_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise CanonicalEvidenceError(f"Duplicate JSON field: {key}")
        result[key] = value
    return result


def parse_envelope(raw: bytes) -> dict[str, str]:
    """Strictly parse and validate a retrieved HCS envelope.

    Extra fields, duplicate JSON fields, non-canonical encodings, unknown
    schema versions and schema/A payload mismatches are rejected so an attacker
    cannot create an envelope interpreted differently by two verifiers.
    """
    if not isinstance(raw, bytes):
        raise CanonicalEvidenceError("HCS envelope must be bytes")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CanonicalEvidenceError("HCS envelope is not valid UTF-8") from exc
    try:
        parsed = json.loads(text, object_pairs_hook=_reject_duplicate_pairs)
    except (json.JSONDecodeError, CanonicalEvidenceError) as exc:
        raise CanonicalEvidenceError(f"HCS envelope is not valid JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise CanonicalEvidenceError("HCS envelope must be a JSON object")

    schema_version = parsed.get("schema_version")
    if schema_version == ENVELOPE_V1_SCHEMA_VERSION:
        expected_keys = _V1_ENVELOPE_KEYS
    elif schema_version == ENVELOPE_V2_SCHEMA_VERSION:
        expected_keys = _V2_ENVELOPE_KEYS
        if parsed.get("incident_schema_version") != INCIDENT_V2_SCHEMA_VERSION:
            raise CanonicalEvidenceError("Envelope incident_schema_version is unsupported")
    else:
        raise CanonicalEvidenceError("Unsupported HCS envelope schema version")

    if set(parsed) != expected_keys:
        raise CanonicalEvidenceError("HCS envelope has missing or unexpected fields")
    if parsed["schema_version"] != schema_version:
        raise CanonicalEvidenceError("HCS envelope schema version is inconsistent")
    if parsed["hash_algorithm"] != HASH_ALGORITHM:
        raise CanonicalEvidenceError("Unsupported HCS envelope hash algorithm")
    if not isinstance(parsed["incident_id"], str) or not ID_PATTERN.fullmatch(parsed["incident_id"]):
        raise CanonicalEvidenceError("Invalid incident_id in HCS envelope")
    if not isinstance(parsed["payload_hash"], str) or not SHA256_PATTERN.fullmatch(parsed["payload_hash"]):
        raise CanonicalEvidenceError("Invalid payload_hash in HCS envelope")
    if canonical_json_bytes(parsed) != raw:
        raise CanonicalEvidenceError("HCS envelope bytes are not canonically encoded")
    return parsed
