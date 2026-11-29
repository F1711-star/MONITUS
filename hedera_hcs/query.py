"""Typed exact-match query for one canonical assessment evidence version."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

from .canonical import (
    ID_PATTERN,
    SHA256_PATTERN,
    SUPPORTED_SCENARIOS,
    canonical_incident,
)
from .normalize import NormalizedAssessment, incident_from_assessment


class EvidenceQueryError(ValueError):
    """Raised when an evidence query is incomplete or malformed."""


@dataclass(frozen=True)
class EvidenceQuery:
    """Logical identity plus exact evidence version of one assessment.

    All four fields must match. A date alone, an incident ID alone or a hash
    alone is never enough to select public evidence.
    """

    assessment_date: str
    scenario: str
    incident_id: str
    payload_hash: str

    def __post_init__(self) -> None:
        if not isinstance(self.assessment_date, str):
            raise EvidenceQueryError("assessment_date must be a YYYY-MM-DD string")
        try:
            parsed = date.fromisoformat(self.assessment_date)
        except ValueError as exc:
            raise EvidenceQueryError("assessment_date must be a valid YYYY-MM-DD date") from exc
        if parsed.isoformat() != self.assessment_date:
            raise EvidenceQueryError("assessment_date must be a canonical YYYY-MM-DD date")
        if not isinstance(self.scenario, str) or self.scenario not in SUPPORTED_SCENARIOS:
            raise EvidenceQueryError(f"Unsupported scenario: {self.scenario!r}")
        if not isinstance(self.incident_id, str) or not ID_PATTERN.fullmatch(self.incident_id):
            raise EvidenceQueryError("incident_id has an unsupported format")
        if not isinstance(self.payload_hash, str) or not SHA256_PATTERN.fullmatch(self.payload_hash):
            raise EvidenceQueryError("payload_hash must be a lowercase hex SHA-256 digest")

    def to_dict(self) -> dict[str, str]:
        """Return a sanitized JSON representation."""
        return {
            "assessment_date": self.assessment_date,
            "scenario": self.scenario,
            "incident_id": self.incident_id,
            "payload_hash": self.payload_hash,
        }


def query_from_normalized(normalized: NormalizedAssessment) -> EvidenceQuery:
    """Build a query from one authoritative normalization result."""
    payload = normalized.canonical.payload
    return EvidenceQuery(
        assessment_date=payload["incident_date"],
        scenario=payload["scenario"],
        incident_id=payload["incident_id"],
        payload_hash=normalized.canonical.payload_hash,
    )


def query_from_canonical_payload(payload: Mapping[str, Any]) -> EvidenceQuery:
    """Build a query from an already validated canonical v1 or v2 payload.

    The canonical payload deliberately does not contain its own digest, so the
    shared canonical dispatcher recomputes it here. Consumers must not invent
    or copy a hash from another field.
    """
    material = canonical_incident(payload)
    return EvidenceQuery(
        assessment_date=material.payload["incident_date"],
        scenario=material.payload["scenario"],
        incident_id=material.payload["incident_id"],
        payload_hash=material.payload_hash,
    )


def build_evidence_query(
    assessment: Mapping[str, Any],
    *,
    scenario: str,
    incident_id: str | None = None,
    assessment_id: str | None = None,
    assessment_type: str = "command_center_assessment",
    upstream_evidence_hash: str | None = None,
) -> EvidenceQuery:
    """Normalize a Command Center assessment and return an exact-match query.

    ``scenario`` is mandatory because Command Center assessments do not carry
    it. If ``incident_id`` is omitted it is derived from immutable identity
    context (assessment type, scenario, date and optional stable
    ``assessment_id``), never from mutable evidence or a random UUID. The
    returned ``payload_hash`` is the authoritative SHA-256 of the complete
    canonical ``monitus.incident.v2`` payload. There is no v2-to-v1 fallback.
    """
    normalized = incident_from_assessment(
        assessment,
        incident_id=incident_id,
        scenario=scenario,
        assessment_id=assessment_id,
        assessment_type=assessment_type,
        upstream_evidence_hash=upstream_evidence_hash,
    )
    return query_from_normalized(normalized)
