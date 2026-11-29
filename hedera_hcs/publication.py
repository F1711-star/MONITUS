"""Guarded preparation of Command Center assessment publication.

This module prepares a complete ``monitus.incident.v2`` evidence version from
the tracked synthetic assessment fixture. ``prepare_command_center_publication``
is strictly offline: it does not load credentials, create a store, contact a
Mirror Node or submit an HCS message. A real write is possible only through
``publish_prepared_assessment`` with an explicit boolean authorization.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from .canonical import (
    INCIDENT_V2_SCHEMA_VERSION,
    canonical_incident,
    canonical_json_text,
)
from .evidence import STATUS_SUBMITTED, STATUS_VERIFIED
from .normalize import ASSESSMENT_FIELDS, incident_from_assessment
from .query import EvidenceQuery
from .service import HCSEvidenceService
from .testnet import AuthorizationError

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ASSESSMENT_PATH = PROJECT_ROOT / "data" / "synthetic" / "hedera_command_center_assessment.json"
DEFAULT_GOLDEN_PATH = (
    PROJECT_ROOT / "docs" / "evidence" / "hedera-command-center-golden.json"
)
DEFAULT_PUBLICATION_STORE_PATH = PROJECT_ROOT / "data" / "hedera" / "evidence-sprint04.json"

GOLDEN_SCHEMA_VERSION = "monitus.command-center.golden.v1"
PREPARATION_SCHEMA_VERSION = "monitus.command-center.preparation.v1"
NOT_PUBLISHED = "not_published"
DEFAULT_SCENARIO = "regional_outbreak"


class PublicationGuardError(RuntimeError):
    """Raised when the tracked fixture or golden artifact fails an exact guard."""


def _read_json_object(path: str | Path | None, default: Path, name: str) -> dict[str, Any]:
    target = default if path is None else Path(path)
    try:
        document = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PublicationGuardError(f"Cannot read {name}: {type(exc).__name__}") from exc
    if not isinstance(document, dict):
        raise PublicationGuardError(f"{name} must be a JSON object")
    return document


def load_reference_assessment(path: str | Path | None = None) -> dict[str, Any]:
    """Load the tracked synthetic assessment without inventing identity fields."""
    assessment = _read_json_object(path, DEFAULT_ASSESSMENT_PATH, "reference assessment")
    missing = sorted(set(ASSESSMENT_FIELDS) - set(assessment))
    unknown = sorted(set(assessment) - set(ASSESSMENT_FIELDS))
    if missing:
        raise PublicationGuardError(
            "Reference assessment is missing fields: " + ", ".join(missing)
        )
    if unknown:
        raise PublicationGuardError(
            "Reference assessment contains unapproved fields: " + ", ".join(unknown)
        )
    return assessment


def load_golden_artifact(path: str | Path | None = None) -> dict[str, Any]:
    """Validate the tracked golden artifact and its internal expected hashes."""
    golden = _read_json_object(path, DEFAULT_GOLDEN_PATH, "golden artifact")
    if golden.get("schema_version") != GOLDEN_SCHEMA_VERSION:
        raise PublicationGuardError("Unsupported golden artifact schema version")
    if golden.get("status") != NOT_PUBLISHED:
        raise PublicationGuardError("Golden artifact must remain not_published")
    publication = golden.get("publication")
    if not isinstance(publication, dict) or publication.get("message_published") is not False:
        raise PublicationGuardError("Golden artifact must explicitly record no publication")

    required = (
        "scenario",
        "expected_incident_id",
        "expected_canonical_schema_version",
        "expected_canonical_json",
        "expected_payload_hash",
        "expected_envelope",
        "expected_envelope_json",
        "expected_envelope_sha256",
    )
    missing = [name for name in required if name not in golden]
    if missing:
        raise PublicationGuardError(
            "Golden artifact is missing fields: " + ", ".join(missing)
        )
    if golden["expected_canonical_schema_version"] != INCIDENT_V2_SCHEMA_VERSION:
        raise PublicationGuardError("Golden artifact must target monitus.incident.v2")

    try:
        canonical_payload = json.loads(golden["expected_canonical_json"])
    except (TypeError, ValueError) as exc:
        raise PublicationGuardError("Golden canonical JSON is invalid") from exc
    if not isinstance(canonical_payload, dict):
        raise PublicationGuardError("Golden canonical payload must be an object")
    material = canonical_incident(canonical_payload)

    checks = {
        "expected_canonical_json": canonical_json_text(material.payload),
        "expected_payload_hash": material.payload_hash,
        "expected_envelope": material.envelope,
        "expected_envelope_json": canonical_json_text(material.envelope),
        "expected_envelope_sha256": material.envelope_sha256,
        "expected_incident_id": material.payload["incident_id"],
    }
    for name, recomputed in checks.items():
        if golden[name] != recomputed:
            raise PublicationGuardError(f"Golden artifact {name} is internally inconsistent")
    return golden


def prepare_command_center_publication(
    assessment: Mapping[str, Any],
    *,
    scenario: str,
    golden: Mapping[str, Any],
) -> dict[str, Any]:
    """Recompute and compare all exact publication material; never publish."""
    if not isinstance(assessment, Mapping):
        raise PublicationGuardError("Assessment must be a mapping")
    if not isinstance(golden, Mapping):
        raise PublicationGuardError("Golden artifact must be a mapping")
    if golden.get("scenario") != scenario:
        raise PublicationGuardError("Golden artifact scenario does not match the request")

    try:
        normalized = incident_from_assessment(assessment, scenario=scenario)
    except ValueError as exc:
        raise PublicationGuardError(f"Assessment cannot be normalized: {exc}") from exc
    material = normalized.canonical
    query = EvidenceQuery(
        assessment_date=material.payload["incident_date"],
        scenario=material.payload["scenario"],
        incident_id=material.payload["incident_id"],
        payload_hash=material.payload_hash,
    )

    actual = {
        "expected_incident_id": query.incident_id,
        "expected_canonical_json": canonical_json_text(material.payload),
        "expected_payload_hash": material.payload_hash,
        "expected_envelope": material.envelope,
        "expected_envelope_json": canonical_json_text(material.envelope),
        "expected_envelope_sha256": material.envelope_sha256,
    }
    for name, value in actual.items():
        if golden.get(name) != value:
            raise PublicationGuardError(
                f"Recomputed {name} does not match the tracked golden artifact"
            )

    return {
        "schema_version": PREPARATION_SCHEMA_VERSION,
        "mode": "dry_run",
        "status": NOT_PUBLISHED,
        "published": False,
        "network": "testnet",
        "scenario": scenario,
        "incident_id": query.incident_id,
        "canonical_schema_version": INCIDENT_V2_SCHEMA_VERSION,
        "canonical_payload": dict(material.payload),
        "canonical_json": actual["expected_canonical_json"],
        "payload_hash": material.payload_hash,
        "hcs_envelope": dict(material.envelope),
        "envelope_json": actual["expected_envelope_json"],
        "envelope_sha256": material.envelope_sha256,
        "exact_query": query.to_dict(),
        "anchored_fields": list(normalized.anchored_fields),
        "unanchored_fields": list(normalized.unanchored_fields),
        "guard": "expected_hashes_match",
        "golden_artifact_status": golden.get("status"),
        "next_step": (
            "No HCS message was published. A real write requires separate explicit "
            "authorization and the publish --allow-testnet-publish command."
        ),
    }


def publish_prepared_assessment(
    plan: Mapping[str, Any],
    *,
    store_path: str | Path,
    allow_writes: bool = False,
) -> dict[str, Any]:
    """Publish only after explicit authorization; receipt is not verification."""
    if allow_writes is not True:
        raise AuthorizationError(
            "Testnet publication not authorized; pass --allow-testnet-publish explicitly"
        )
    if not isinstance(plan, Mapping) or plan.get("mode") != "dry_run":
        raise PublicationGuardError("A validated dry-run preparation plan is required")
    if plan.get("published") is not False:
        raise PublicationGuardError("Preparation plan must not already be published")

    from .persistence import EvidenceStore  # noqa: PLC0415 - avoid reads during prepare

    service = HCSEvidenceService(store=EvidenceStore(store_path))
    record = service.submit_testnet(plan["canonical_payload"], allow_writes=True)
    result = dict(plan)
    result.update(
        {
            "mode": "authorized_testnet",
            "status": record.verification_status,
            "submission_attempted": True,
            "published": record.transaction_id is not None,
            "evidence": record.to_dict(),
            "verification_notice": (
                "A receipt/submission state is not independent verification. "
                "Run the separate verification command after publication."
            ),
        }
    )
    if record.verification_status in (STATUS_SUBMITTED, STATUS_VERIFIED):
        result["published"] = True
    return result
