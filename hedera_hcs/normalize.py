"""Pure adapter from MONITUS assessment records to canonical HCS evidence.

The existing assessment structures contain an assessment date, a signal status
and supporting hospital identifiers. They do **not** contain a stable incident
identifier, a scenario name or an upstream evidence digest. This module never
invents those values: the caller must supply them explicitly. Fields that are
not anchored are reported to the caller instead of being silently discarded.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .canonical import (
    CanonicalEvidence,
    canonical_incident,
    canonical_json_bytes,
    sha256_hex,
)

UPSTREAM_INPUT_FIELDS = ("evidence_hash", "payload_hash", "upstream_evidence_hash")
ANCHORED_ASSESSMENT_FIELDS = ("date", "status", "supporting_hospitals")
IDENTITY_SCHEMA_VERSION = "monitus.incident.identity.v1"


class NormalizationError(ValueError):
    """Raised when an assessment cannot be mapped without inventing data."""


@dataclass(frozen=True)
class NormalizedAssessment:
    """Canonical incident material plus an explicit anchoring audit."""

    incident: dict[str, Any]
    canonical: CanonicalEvidence
    anchored_fields: tuple[str, ...]
    unanchored_fields: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable diagnostic representation."""
        return {
            "incident": dict(self.incident),
            "payload_hash": self.canonical.payload_hash,
            "anchored_fields": list(self.anchored_fields),
            "unanchored_fields": list(self.unanchored_fields),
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
    upstream_evidence_hash: str | None = None,
) -> str:
    """Derive a stable synthetic incident ID from genuine anchored data.

    The seed contains the explicit scenario, assessment date, signal status,
    lexicographically sorted supporting hospital IDs and the genuine upstream
    digest when one exists. It is serialized with the shared canonical JSON
    rules and hashed with SHA-256. The result is deterministic across reruns,
    restarts and operating systems. It deliberately does not use the date
    alone, random UUIDs or any unanchored display field.

    Two assessments that differ only in unanchored fields therefore share an
    incident identity; callers that need to distinguish them must supply an
    explicit ``incident_id``.
    """
    if not isinstance(assessment, Mapping):
        raise NormalizationError("Assessment must be a mapping")
    for required in ANCHORED_ASSESSMENT_FIELDS:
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
        "schema_version": IDENTITY_SCHEMA_VERSION,
        "assessment_date": assessment["date"],
        "scenario": explicit_scenario,
        "signal_status": assessment["status"],
        "supporting_hospitals": sorted(str(item) for item in hospitals),
        "upstream_evidence_hash": supplied_upstream,
    }
    digest = sha256_hex(canonical_json_bytes(seed))
    return f"INC-{digest[:24].upper()}"


def incident_from_assessment(
    assessment: Mapping[str, Any],
    *,
    incident_id: str | None = None,
    scenario: str,
    upstream_evidence_hash: str | None = None,
) -> NormalizedAssessment:
    """Map one MONITUS assessment into the strict canonical incident schema.

    ``date``, ``status`` and ``supporting_hospitals`` are copied verbatim from
    the assessment. ``scenario`` is always an explicit caller input. When
    ``incident_id`` is omitted, a stable ID is derived from anchored data by
    :func:`derive_incident_id`; an assessment-provided ``incident_id`` is used
    only when the caller does not override it. An upstream digest is copied
    from the assessment when present, or supplied explicitly by the caller; it
    is never synthesized.

    An assessment with ``confirmed_outbreak=True`` is rejected because the
    canonical evidence schema has no representation for clinical confirmation.
    Other non-anchored fields are returned in ``unanchored_fields`` so callers
    can disclose what the HCS anchor does not cover.
    """
    if not isinstance(assessment, Mapping):
        raise NormalizationError("Assessment must be a mapping")

    for required in ANCHORED_ASSESSMENT_FIELDS:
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
            resolved_incident_id = derive_incident_id(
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
    supplied_upstream = upstream_from_assessment

    incident: dict[str, Any] = {
        "incident_id": resolved_incident_id,
        "incident_date": assessment["date"],
        "scenario": explicit_scenario,
        "signal_status": assessment["status"],
        "supporting_hospitals": assessment["supporting_hospitals"],
    }
    if supplied_upstream is not None:
        incident["upstream_evidence_hash"] = supplied_upstream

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
    # Incident identity and scenario are part of the canonical payload even
    # when the assessment itself does not carry them.
    anchored = set(ANCHORED_ASSESSMENT_FIELDS) | upstream_fields | {"incident_id", "scenario"}
    unanchored = tuple(sorted(str(key) for key in assessment if key not in anchored))
    anchored_tuple = tuple(sorted(anchored))
    return NormalizedAssessment(
        incident=canonical.payload,
        canonical=canonical,
        anchored_fields=anchored_tuple,
        unanchored_fields=unanchored,
    )
