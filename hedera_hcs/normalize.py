"""Pure adapter from MONITUS Command Center assessments to canonical evidence.

A Command Center assessment has nine fields but no incident ID, scenario or
upstream digest. Sprint 04 adds complete canonical coverage for all nine fields
through ``monitus.incident.v2``. The logical identity is intentionally based on
immutable context (assessment type + explicit scenario + assessment date), not
on mutable evidence content. When the upstream context supplies a stable
``assessment_id``, it is included as a discriminator.

The historical v1 derivation is retained as :func:`derive_legacy_incident_id`
for documentation and regression tests only; it is never used for new v2
assessments.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .canonical import (
    CanonicalEvidence,
    INCIDENT_V1_SCHEMA_VERSION,
    INCIDENT_V2_SCHEMA_VERSION,
    canonical_date,
    canonical_incident,
    sha256_hex,
    canonical_json_bytes,
)

UPSTREAM_INPUT_FIELDS = ("evidence_hash", "payload_hash", "upstream_evidence_hash")
ASSESSMENT_FIELDS = (
    "date",
    "status",
    "supporting_hospitals",
    "num_supporting_sites",
    "explanation",
    "evidence_dates",
    "checks_passed",
    "checks_failed",
    "data_quality_warnings",
)
ANCHORED_ASSESSMENT_FIELDS = ASSESSMENT_FIELDS
IDENTITY_SCHEMA_VERSION = "monitus.incident.identity.v2"
LEGACY_IDENTITY_SCHEMA_VERSION = "monitus.incident.identity.v1"
DEFAULT_ASSESSMENT_TYPE = "command_center_assessment"


class NormalizationError(ValueError):
    """Raised when an assessment cannot be mapped without inventing data."""


@dataclass(frozen=True)
class NormalizedAssessment:
    """Canonical v2 material plus an explicit anchoring audit."""

    incident: dict[str, Any]
    canonical: CanonicalEvidence
    anchored_fields: tuple[str, ...]
    unanchored_fields: tuple[str, ...]
    identity_algorithm: str = IDENTITY_SCHEMA_VERSION
    identity_inputs: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable diagnostic representation."""
        return {
            "incident": dict(self.incident),
            "canonical_payload_bytes": self.canonical.payload_bytes.decode("utf-8"),
            "payload_hash": self.canonical.payload_hash,
            "envelope": dict(self.canonical.envelope),
            "envelope_sha256": self.canonical.envelope_sha256,
            "anchored_fields": list(self.anchored_fields),
            "unanchored_fields": list(self.unanchored_fields),
            "identity_algorithm": self.identity_algorithm,
            "identity_inputs": dict(self.identity_inputs or {}),
        }


def _require_text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise NormalizationError(f"{name} must be a non-empty string supplied by the caller")
    return value.strip()


def _upstream_from_assessment(assessment: Mapping[str, Any]) -> str | None:
    supplied = {
        name: assessment[name]
        for name in UPSTREAM_INPUT_FIELDS
        if name in assessment and assessment[name] is not None
    }
    if not supplied:
        return None
    if any(not isinstance(value, str) for value in supplied.values()):
        raise NormalizationError("Upstream evidence digest fields must be strings when present")
    values = set(supplied.values())
    if len(values) != 1:
        raise NormalizationError("Conflicting upstream evidence digest fields are ambiguous")
    return next(iter(values))


def derive_incident_id(
    assessment: Mapping[str, Any],
    *,
    scenario: str,
    assessment_id: str | None = None,
    assessment_type: str = DEFAULT_ASSESSMENT_TYPE,
    upstream_evidence_hash: str | None = None,
) -> str:
    """Derive the stable logical identity of one Command Center assessment.

    The seed contains only immutable context: the identity schema version, the
    assessment type, the explicitly selected scenario, the canonical assessment
    date and an optional stable upstream ``assessment_id`` discriminator. It is
    serialized with the shared canonical JSON rules and hashed with SHA-256. The
    result is ``INC-<first 24 uppercase hex characters>``.

    ``upstream_evidence_hash`` is accepted for signature compatibility but is
    deliberately ignored: mutable evidence must never change logical identity.
    The current detection engine emits at most one assessment per scenario and
    date, so no discriminator is normally required. If an upstream system can
    produce multiple independent assessments for the same scenario/date, it
    must supply a stable ``assessment_id``; this module never invents one and
    never uses random UUIDs.
    """
    del upstream_evidence_hash  # Explicitly excluded from logical identity.
    if not isinstance(assessment, Mapping):
        raise NormalizationError("Assessment must be a mapping")
    if "date" not in assessment:
        raise NormalizationError("Assessment is missing required field: date")

    explicit_scenario = _require_text(scenario, "scenario")
    normalized_type = _require_text(assessment_type, "assessment_type")
    assessment_date = canonical_date(assessment["date"], field="assessment date")
    try:
        seed: dict[str, Any] = {
            "schema_version": IDENTITY_SCHEMA_VERSION,
            "assessment_type": normalized_type,
            "scenario": explicit_scenario,
            "assessment_date": assessment_date,
        }
        if assessment_id is not None:
            seed["assessment_id"] = _require_text(assessment_id, "assessment_id")
    except ValueError as exc:
        raise NormalizationError(str(exc)) from exc
    digest = sha256_hex(canonical_json_bytes(seed))
    return f"INC-{digest[:24].upper()}"


def derive_legacy_incident_id(
    assessment: Mapping[str, Any],
    *,
    scenario: str,
    upstream_evidence_hash: str | None = None,
) -> str:
    """Reproduce the Sprint 03 v1 identity for historical comparison only.

    That algorithm included status, supporting hospitals and the upstream
    digest, so mutable evidence changed the logical ID. It is not used for v2.
    """
    if not isinstance(assessment, Mapping):
        raise NormalizationError("Assessment must be a mapping")
    for required in ("date", "status", "supporting_hospitals"):
        if required not in assessment:
            raise NormalizationError(f"Assessment is missing required field: {required}")
    explicit_scenario = _require_text(scenario, "scenario")
    supplied_upstream = _upstream_from_assessment(assessment)
    if upstream_evidence_hash is not None:
        explicit_upstream = _require_text(upstream_evidence_hash, "upstream_evidence_hash")
        if supplied_upstream is not None and supplied_upstream != explicit_upstream:
            raise NormalizationError(
                "Explicit upstream_evidence_hash conflicts with the assessment digest"
            )
        supplied_upstream = explicit_upstream
    hospitals = assessment["supporting_hospitals"]
    if isinstance(hospitals, (str, bytes)) or not isinstance(hospitals, list):
        raise NormalizationError("supporting_hospitals must be a list")
    seed: dict[str, Any] = {
        "schema_version": LEGACY_IDENTITY_SCHEMA_VERSION,
        "assessment_date": assessment["date"],
        "scenario": explicit_scenario,
        "signal_status": assessment["status"],
        "supporting_hospitals": sorted(str(item) for item in hospitals),
        "upstream_evidence_hash": supplied_upstream,
    }
    digest = sha256_hex(canonical_json_bytes(seed))
    return f"INC-{digest[:24].upper()}"


def _legacy_incident_from_assessment(
    assessment: Mapping[str, Any],
    *,
    scenario: str,
    incident_id: str | None,
    upstream_evidence_hash: str | None,
) -> NormalizedAssessment:
    """Preserve the Sprint 03 v1 adapter for incomplete legacy assessments.

    Only assessments lacking one or more of the nine complete fields use this
    path. A full Command Center assessment is never downgraded to v1.
    """
    for required in ("date", "status", "supporting_hospitals"):
        if required not in assessment:
            raise NormalizationError(f"Assessment is missing required field: {required}")
    if assessment.get("confirmed_outbreak") is True:
        raise NormalizationError(
            "Assessment claims confirmed_outbreak=True; this is outside the HCS evidence schema"
        )

    upstream_from_assessment = _upstream_from_assessment(assessment)
    if upstream_evidence_hash is not None:
        explicit_upstream = _require_text(upstream_evidence_hash, "upstream_evidence_hash")
        if upstream_from_assessment is not None and upstream_from_assessment != explicit_upstream:
            raise NormalizationError(
                "Explicit upstream_evidence_hash conflicts with the assessment digest"
            )
        upstream_from_assessment = explicit_upstream

    if incident_id is None:
        assessment_incident_id = assessment.get("incident_id")
        if assessment_incident_id is not None:
            resolved_incident_id = _require_text(assessment_incident_id, "incident_id")
        else:
            resolved_incident_id = derive_legacy_incident_id(
                assessment,
                scenario=scenario,
                upstream_evidence_hash=upstream_from_assessment,
            )
    else:
        resolved_incident_id = _require_text(incident_id, "incident_id")
        assessment_incident_id = assessment.get("incident_id")
        if assessment_incident_id is not None:
            assessment_incident_id = _require_text(assessment_incident_id, "incident_id")
            if assessment_incident_id != resolved_incident_id:
                raise NormalizationError(
                    "Explicit incident_id conflicts with the assessment incident_id"
                )

    explicit_scenario = _require_text(scenario, "scenario")
    legacy_incident: dict[str, Any] = {
        "incident_id": resolved_incident_id,
        "incident_date": assessment["date"],
        "scenario": explicit_scenario,
        "signal_status": assessment["status"],
        "supporting_hospitals": assessment["supporting_hospitals"],
    }
    if upstream_from_assessment is not None:
        legacy_incident["upstream_evidence_hash"] = upstream_from_assessment
    try:
        canonical = canonical_incident(legacy_incident)
    except ValueError as exc:
        raise NormalizationError(f"Assessment cannot be normalized: {exc}") from exc

    upstream_fields = {
        name
        for name in UPSTREAM_INPUT_FIELDS
        if name in assessment and assessment[name] is not None
    }
    if upstream_evidence_hash is not None:
        upstream_fields.add("upstream_evidence_hash")
    anchored = set(("date", "status", "supporting_hospitals")) | upstream_fields | {
        "incident_id",
        "scenario",
    }
    return NormalizedAssessment(
        incident=canonical.payload,
        canonical=canonical,
        anchored_fields=tuple(sorted(anchored)),
        unanchored_fields=tuple(
            sorted(str(key) for key in assessment if key not in anchored)
        ),
        identity_algorithm=LEGACY_IDENTITY_SCHEMA_VERSION,
        identity_inputs={
            "schema_version": LEGACY_IDENTITY_SCHEMA_VERSION,
            "assessment_date": assessment["date"],
            "scenario": explicit_scenario,
            "signal_status": assessment["status"],
            "supporting_hospitals": sorted(
                str(item) for item in assessment["supporting_hospitals"]
            ),
            "upstream_evidence_hash": upstream_from_assessment,
        },
    )


def incident_from_assessment(
    assessment: Mapping[str, Any],
    *,
    scenario: str,
    incident_id: str | None = None,
    assessment_id: str | None = None,
    assessment_type: str = DEFAULT_ASSESSMENT_TYPE,
    upstream_evidence_hash: str | None = None,
) -> NormalizedAssessment:
    """Map one complete Command Center assessment to ``monitus.incident.v2``.

    ``scenario`` is always an explicit caller input. When no stable ID is
    supplied by the caller or assessment, :func:`derive_incident_id` derives one
    from immutable context only. All nine assessment fields are anchored. Any
    additional assessment key is reported in ``unanchored_fields``. A
    ``confirmed_outbreak=True`` claim is rejected because HCS integrity is not
    clinical confirmation. An incomplete legacy assessment (fewer than nine
    fields) deliberately keeps the exact Sprint 03 v1 adapter path; a complete
    Command Center assessment is never downgraded to v1.
    """
    if not isinstance(assessment, Mapping):
        raise NormalizationError("Assessment must be a mapping")

    missing = [name for name in ASSESSMENT_FIELDS if name not in assessment]
    if missing:
        # Incomplete historical assessments keep the exact Sprint 03 v1 path.
        # This is not used for full Command Center assessments and is never a
        # fallback from a complete v2 assessment.
        return _legacy_incident_from_assessment(
            assessment,
            scenario=scenario,
            incident_id=incident_id,
            upstream_evidence_hash=upstream_evidence_hash,
        )
    if assessment.get("confirmed_outbreak") is True:
        raise NormalizationError(
            "Assessment claims confirmed_outbreak=True; this is outside the HCS evidence schema"
        )

    explicit_scenario = _require_text(scenario, "scenario")
    upstream_from_assessment = _upstream_from_assessment(assessment)
    if upstream_evidence_hash is not None:
        explicit_upstream = _require_text(upstream_evidence_hash, "upstream_evidence_hash")
        if upstream_from_assessment is not None and upstream_from_assessment != explicit_upstream:
            raise NormalizationError(
                "Explicit upstream_evidence_hash conflicts with the assessment digest"
            )
        upstream_from_assessment = explicit_upstream

    if incident_id is not None:
        resolved_incident_id = _require_text(incident_id, "incident_id")
        assessment_incident_id = assessment.get("incident_id")
        if assessment_incident_id is not None:
            assessment_incident_id = _require_text(assessment_incident_id, "incident_id")
            if assessment_incident_id != resolved_incident_id:
                raise NormalizationError(
                    "Explicit incident_id conflicts with the assessment incident_id"
                )
    elif assessment.get("incident_id") is not None:
        resolved_incident_id = _require_text(assessment["incident_id"], "incident_id")
    else:
        resolved_incident_id = derive_incident_id(
            assessment,
            scenario=explicit_scenario,
            assessment_id=assessment_id,
            assessment_type=assessment_type,
        )

    identity_inputs: dict[str, Any] = {
        "schema_version": IDENTITY_SCHEMA_VERSION,
        "assessment_type": assessment_type,
        "scenario": explicit_scenario,
        "assessment_date": assessment["date"],
    }
    if assessment_id is not None:
        identity_inputs["assessment_id"] = _require_text(assessment_id, "assessment_id")

    incident: dict[str, Any] = {
        "schema_version": INCIDENT_V2_SCHEMA_VERSION,
        "incident_id": resolved_incident_id,
        "incident_date": assessment["date"],
        "scenario": explicit_scenario,
        "signal_status": assessment["status"],
        "supporting_hospitals": assessment["supporting_hospitals"],
        "num_supporting_sites": assessment["num_supporting_sites"],
        "explanation": assessment["explanation"],
        "evidence_dates": assessment["evidence_dates"],
        "checks_passed": assessment["checks_passed"],
        "checks_failed": assessment["checks_failed"],
        "data_quality_warnings": assessment["data_quality_warnings"],
        "upstream_evidence_hash": upstream_from_assessment,
    }

    try:
        canonical = canonical_incident(incident)
    except ValueError as exc:
        raise NormalizationError(f"Assessment cannot be normalized: {exc}") from exc

    upstream_fields = {
        name
        for name in UPSTREAM_INPUT_FIELDS
        if name in assessment and assessment[name] is not None
    }
    if upstream_evidence_hash is not None:
        upstream_fields.add("upstream_evidence_hash")
    anchored = (
        set(ANCHORED_ASSESSMENT_FIELDS)
        | upstream_fields
        | {"incident_id", "scenario", "upstream_evidence_hash"}
    )
    if assessment_id is not None:
        anchored.add("assessment_id")
    unanchored = tuple(sorted(str(key) for key in assessment if key not in anchored))
    return NormalizedAssessment(
        incident=canonical.payload,
        canonical=canonical,
        anchored_fields=tuple(sorted(anchored)),
        unanchored_fields=unanchored,
        identity_inputs=identity_inputs,
    )
