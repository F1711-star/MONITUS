"""Versioned, deterministic canonical incident evidence for MONITUS.

The canonical payload is deliberately minimal: it contains only identifiers and
coarse, non-identifying signal metadata. It is never submitted to HCS. The hash
of its deterministic UTF-8 JSON bytes is placed inside a small hash-anchor
envelope, and only that envelope is submitted to HCS.

Three distinct digests are intentionally kept separate:

- ``upstream_evidence_hash``: an optional digest produced by the AI layer. It is
  copied verbatim and is never overwritten by this module.
- ``payload_hash``: SHA-256 of the canonical incident payload bytes defined here.
- ``envelope_sha256``: SHA-256 of the exact bytes submitted to HCS. This digest
  is stored locally, not on-chain.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

INCIDENT_SCHEMA_VERSION = "monitus.incident.v1"
ENVELOPE_SCHEMA_VERSION = "monitus.hcs.evidence.v1"
HASH_ALGORITHM = "sha-256"

SUPPORTED_SCENARIOS = frozenset({"normal", "regional_outbreak", "reporting_error"})
SUPPORTED_SIGNAL_STATUS_PATTERN = re.compile(r"^[A-Z][A-Z0-9_]{1,63}$")
ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
HOSPITAL_ID_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9_.:-]{0,63}$")
UPSTREAM_HASH_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")

_ALLOWED_INPUT_KEYS = frozenset(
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

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable representation for diagnostics/tests."""
        return {
            "payload": self.payload,
            "payload_hash": self.payload_hash,
            "envelope": self.envelope,
            "envelope_sha256": self.envelope_sha256,
            "upstream_evidence_hash": self.upstream_evidence_hash,
        }


def canonical_json_bytes(value: Mapping[str, Any]) -> bytes:
    """Serialize with the exact MONITUS canonicalization rules.

    Rules: UTF-8, no whitespace, no ASCII escaping, no NaN/Infinity, and field
    order taken from the insertion order of the supplied mapping. Callers must
    pass a mapping built in the documented field order.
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
    except (TypeError, ValueError) as exc:
        raise CanonicalEvidenceError(f"Value is not canonically JSON serializable: {exc}") from exc
    return text.encode("utf-8")


def sha256_hex(data: bytes) -> str:
    """Return lowercase hex SHA-256 of exact bytes."""
    if not isinstance(data, bytes):
        raise CanonicalEvidenceError("sha256_hex requires bytes")
    return hashlib.sha256(data).hexdigest()


def _require_mapping(incident: Any) -> Mapping[str, Any]:
    if not isinstance(incident, Mapping):
        raise CanonicalEvidenceError("Incident must be a mapping")
    return incident


def _require_exact_keys(incident: Mapping[str, Any]) -> None:
    keys = set(incident)
    unknown = sorted(str(key) for key in keys - _ALLOWED_INPUT_KEYS)
    if unknown:
        raise CanonicalEvidenceError(f"Unsupported incident fields: {', '.join(unknown)}")
    required = {"incident_id", "incident_date", "scenario", "signal_status", "supporting_hospitals"}
    missing = sorted(required - keys)
    if missing:
        raise CanonicalEvidenceError(f"Missing required incident fields: {', '.join(missing)}")


def _require_string(incident: Mapping[str, Any], field: str, pattern: re.Pattern[str]) -> str:
    value = incident[field]
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise CanonicalEvidenceError(f"Invalid {field}")
    return value


def _incident_date(value: Any) -> str:
    if not isinstance(value, str):
        raise CanonicalEvidenceError("incident_date must be a YYYY-MM-DD string")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise CanonicalEvidenceError("incident_date must be a valid YYYY-MM-DD date") from exc
    if parsed.isoformat() != value:
        raise CanonicalEvidenceError("incident_date must be a canonical YYYY-MM-DD date")
    return value


def _supporting_hospitals(value: Any) -> list[str]:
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


def _upstream_hash(incident: Mapping[str, Any]) -> str | None:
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


def canonical_incident(incident: Mapping[str, Any]) -> CanonicalEvidence:
    """Validate a synthetic AI incident and build deterministic evidence material.

    Accepted input keys are ``incident_id``, ``incident_date``, ``scenario``,
    ``signal_status``, ``supporting_hospitals`` and at most one consistent value
    among ``evidence_hash`` / ``payload_hash`` / ``upstream_evidence_hash``.
    A ``schema_version`` equal to :data:`INCIDENT_SCHEMA_VERSION` is accepted so
    a stored canonical payload can be re-hashed during verification. Any other
    key is rejected instead of being silently ignored.

    The output payload field order is fixed:

    1. schema_version
    2. incident_id
    3. incident_date
    4. scenario
    5. signal_status
    6. supporting_hospitals (unique, lexicographically sorted)
    7. upstream_evidence_hash (string or null)
    """
    source = _require_mapping(incident)
    _require_exact_keys(source)
    if "schema_version" in source and source["schema_version"] != INCIDENT_SCHEMA_VERSION:
        raise CanonicalEvidenceError("Unsupported canonical incident schema version")

    incident_id = _require_string(source, "incident_id", ID_PATTERN)
    incident_date = _incident_date(source["incident_date"])
    scenario_value = source["scenario"]
    if not isinstance(scenario_value, str) or scenario_value not in SUPPORTED_SCENARIOS:
        raise CanonicalEvidenceError(f"Unsupported scenario: {scenario_value!r}")
    scenario = str(scenario_value)
    signal_status = _require_string(source, "signal_status", SUPPORTED_SIGNAL_STATUS_PATTERN)
    hospitals = _supporting_hospitals(source["supporting_hospitals"])
    upstream = _upstream_hash(source)

    payload: dict[str, Any] = {
        "schema_version": INCIDENT_SCHEMA_VERSION,
        "incident_id": incident_id,
        "incident_date": incident_date,
        "scenario": scenario,
        "signal_status": signal_status,
        "supporting_hospitals": hospitals,
        "upstream_evidence_hash": upstream,
    }
    payload_bytes = canonical_json_bytes(payload)
    payload_hash = sha256_hex(payload_bytes)

    envelope = build_envelope(incident_id, payload_hash)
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


def build_envelope(incident_id: str, payload_hash: str) -> dict[str, str]:
    """Build the minimal, public hash-anchor envelope submitted to HCS."""
    if not isinstance(incident_id, str) or not ID_PATTERN.fullmatch(incident_id):
        raise CanonicalEvidenceError("Invalid incident_id for envelope")
    if not isinstance(payload_hash, str) or not SHA256_PATTERN.fullmatch(payload_hash):
        raise CanonicalEvidenceError("payload_hash must be a lowercase hex SHA-256 digest")
    return {
        "schema_version": ENVELOPE_SCHEMA_VERSION,
        "incident_id": incident_id,
        "hash_algorithm": HASH_ALGORITHM,
        "payload_hash": payload_hash,
    }


def build_envelope_bytes(incident_id: str, payload_hash: str) -> bytes:
    """Return the exact bytes that the testnet adapter must submit."""
    return canonical_json_bytes(build_envelope(incident_id, payload_hash))


def _reject_duplicate_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise CanonicalEvidenceError(f"Duplicate JSON field: {key}")
        result[key] = value
    return result


def parse_envelope(raw: bytes) -> dict[str, str]:
    """Strictly parse and validate a retrieved HCS envelope.

    Extra fields, duplicate JSON fields, non-canonical encodings and wrong
    schema versions are rejected so an attacker cannot create an envelope that
    is interpreted differently by MONITUS and by an independent verifier.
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
    expected_keys = {"schema_version", "incident_id", "hash_algorithm", "payload_hash"}
    if set(parsed) != expected_keys:
        raise CanonicalEvidenceError("HCS envelope has missing or unexpected fields")
    if parsed["schema_version"] != ENVELOPE_SCHEMA_VERSION:
        raise CanonicalEvidenceError("Unsupported HCS envelope schema version")
    if parsed["hash_algorithm"] != HASH_ALGORITHM:
        raise CanonicalEvidenceError("Unsupported HCS envelope hash algorithm")
    if not isinstance(parsed["incident_id"], str) or not ID_PATTERN.fullmatch(parsed["incident_id"]):
        raise CanonicalEvidenceError("Invalid incident_id in HCS envelope")
    if not isinstance(parsed["payload_hash"], str) or not SHA256_PATTERN.fullmatch(parsed["payload_hash"]):
        raise CanonicalEvidenceError("Invalid payload_hash in HCS envelope")
    if canonical_json_bytes(parsed) != raw:
        raise CanonicalEvidenceError("HCS envelope bytes are not canonically encoded")
    return parsed
