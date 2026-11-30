#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Credential-free, query-scoped Command Center evidence adapter.

This module is the only dashboard-side bridge to FIRAS's shared Hedera
implementation. It uses the real canonicalization, identity derivation and
exact ``EvidenceQuery`` lookup. It never imports publication operations, loads
credentials, contacts a network or writes a local store.

No historical proof is hardcoded here. The bundled public proof is reached only
through ``HCSEvidenceService.get_matching_evidence`` when its four query fields
match exactly.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Optional

from hedera_hcs.canonical import (
    ENVELOPE_V2_SCHEMA_VERSION,
    INCIDENT_V1_SCHEMA_VERSION,
    INCIDENT_V2_SCHEMA_VERSION,
)
from hedera_hcs.evidence import (
    EVIDENCE_RECORD_SCHEMA_VERSION,
    PROVENANCE_AUTHORITATIVE_MISMATCH,
    PROVENANCE_CAPTURED_HISTORICAL,
    PROVENANCE_LIVE,
    PROVENANCE_LIVE_UNVERIFIED,
    PROVENANCE_OFFLINE_PREPARED,
    PROVENANCE_UNVERIFIED_IMPORT,
    SOURCE_HEDERA_TESTNET,
    SOURCE_OFFLINE_SIMULATION,
    STATUS_FAILED,
    STATUS_MISMATCH,
    STATUS_PENDING,
    STATUS_SIMULATED,
    STATUS_SUBMITTED,
    STATUS_VERIFIED,
    VERIFICATION_STATUSES,
)
from hedera_hcs.query import EvidenceQuery, build_evidence_query
from hedera_hcs.service import HCSEvidenceService

EXPECTED_NETWORK = "testnet"

# Public response fields from ``monitus.evidence-record.v1``. Only values
# actually supplied by the provider are surfaced.
EVIDENCE_PUBLIC_FIELDS = (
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
    "canonical_schema_version",
    "verification_provenance",
)

EVIDENCE_DISPLAY_STATES = (
    "missing",
    "unavailable",
    "pending",
    "submitted",
    "verified",
    "simulated",
    "mismatch",
    "failed",
)

VALID_PROVENANCE = frozenset(
    {
        PROVENANCE_CAPTURED_HISTORICAL,
        PROVENANCE_LIVE,
        PROVENANCE_UNVERIFIED_IMPORT,
        PROVENANCE_OFFLINE_PREPARED,
        PROVENANCE_AUTHORITATIVE_MISMATCH,
        PROVENANCE_LIVE_UNVERIFIED,
    }
)

TRUSTED_VERIFIED_PROVENANCE = frozenset(
    {PROVENANCE_CAPTURED_HISTORICAL, PROVENANCE_LIVE}
)

VERIFIED_REQUIRED_METADATA = (
    "transaction_id",
    "topic_id",
    "sequence_number",
    "consensus_timestamp",
)

SUBMITTED_REQUIRED_METADATA = ("transaction_id", "topic_id", "sequence_number")

PROVENANCE_NOTES = {
    PROVENANCE_CAPTURED_HISTORICAL: (
        "Captured historical verification only. This is not a fresh Mirror Node check."
    ),
    PROVENANCE_LIVE: "Live Mirror Node re-verification was reported by the provider.",
    PROVENANCE_UNVERIFIED_IMPORT: (
        "Unverified external import. No verification claim is accepted."
    ),
    PROVENANCE_OFFLINE_PREPARED: (
        "Prepared offline. No HCS message was published or verified."
    ),
    PROVENANCE_AUTHORITATIVE_MISMATCH: (
        "Authoritative integrity mismatch. The provider reports conflicting bytes."
    ),
    PROVENANCE_LIVE_UNVERIFIED: (
        "Live check was not conclusive. No verified state is accepted."
    ),
}


def _display_text(value: Any) -> Optional[str]:
    """Return a non-empty scalar as stripped text, or None."""
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        return None
    text = str(value).strip()
    return text or None


class ReadOnlyHederaEvidenceProvider:
    """Read-only adapter with a cache keyed by the complete four-field query."""

    def __init__(
        self,
        service: Optional[HCSEvidenceService] = None,
        *,
        network: str = EXPECTED_NETWORK,
    ) -> None:
        if network != EXPECTED_NETWORK:
            raise ValueError("only the testnet evidence network is supported")
        # Constructed on demand, never at module import time. The default
        # service only reads; it does not load credentials until a write or
        # live verifier is requested, which this adapter never does.
        self.service = service if service is not None else HCSEvidenceService()
        self.network = network
        self._cache: dict[tuple[str, str, str, str], dict[str, Any]] = {}

    def build_query(self, assessment: Mapping[str, Any], scenario: str) -> EvidenceQuery:
        """Derive the exact query from the real assessment and scenario."""
        return build_evidence_query(assessment, scenario=scenario)

    def refresh(self) -> None:
        """Discard all cached read-only provider responses."""
        self._cache.clear()

    def lookup_query(
        self,
        query: EvidenceQuery,
        *,
        refresh: bool = False,
    ) -> Optional[dict[str, Any]]:
        """Return a provider record only for the exact query supplied by the UI."""
        key = (
            query.assessment_date,
            query.scenario,
            query.incident_id,
            query.payload_hash,
        )
        if refresh:
            self._cache.pop(key, None)
        if key in self._cache:
            return dict(self._cache[key])

        try:
            record = self.service.get_matching_evidence(query)
        except Exception as exc:
            # Never expose a secret-bearing exception message to the UI.
            return _unavailable_record(f"Provider read failed: {type(exc).__name__}")

        if record is None:
            return None
        if hasattr(record, "to_public_dict"):
            raw = record.to_public_dict()
        elif hasattr(record, "to_dict"):
            raw = record.to_dict()
        else:
            raw = dict(record)
        self._cache[key] = dict(raw)
        return dict(raw)

    def lookup(
        self,
        assessment: Mapping[str, Any],
        scenario: str,
        *,
        refresh: bool = False,
    ) -> Optional[dict[str, Any]]:
        """Derive the exact query, then use the same read-only lookup path."""
        try:
            query = self.build_query(assessment, scenario)
        except Exception as exc:
            return _unavailable_record(f"Query could not be derived: {type(exc).__name__}")
        return self.lookup_query(query, refresh=refresh)


def _unavailable_record(note: str) -> dict[str, Any]:
    return {
        "schema_version": EVIDENCE_RECORD_SCHEMA_VERSION,
        "verification_status": "unavailable",
        "source": None,
        "network": None,
        "last_error": note,
    }


def evaluate_evidence_record(
    raw: Optional[object],
    query: Optional[EvidenceQuery] = None,
    *,
    network: str = EXPECTED_NETWORK,
) -> Optional[dict[str, Any]]:
    """Gate a raw provider response before the dashboard may display it.

    A ``verified`` state is accepted only when all four query fields match, the
    record schema and canonical schema are the agreed versions, the network and
    provenance are valid, and complete verification metadata is present.
    """
    if raw is None:
        return None

    result: dict[str, Any] = {
        "state": "unavailable",
        "fields": {},
        "note": "",
        "schema_version": None,
        "source": None,
        "network": None,
        "provenance": None,
        "verified_at": None,
        "canonical_schema_version": None,
        "raw_status": None,
        "is_verified": False,
        "query": query.to_dict() if query is not None else None,
    }

    if not isinstance(raw, Mapping):
        result["note"] = "Provider returned an unsupported payload type."
        return result

    status_text = _display_text(raw.get("verification_status", raw.get("state")))
    status = status_text.lower() if status_text else ""
    result["raw_status"] = status or None
    result["schema_version"] = _display_text(raw.get("schema_version"))
    result["source"] = _display_text(raw.get("source"))
    result["network"] = _display_text(raw.get("network"))
    result["provenance"] = _display_text(raw.get("verification_provenance"))
    result["verified_at"] = _display_text(raw.get("verified_at"))
    result["canonical_schema_version"] = _display_text(raw.get("canonical_schema_version"))

    for key in EVIDENCE_PUBLIC_FIELDS:
        value = _display_text(raw.get(key))
        if value is not None:
            result["fields"][key] = value

    if status not in VERIFICATION_STATUSES:
        result["note"] = (
            "No evidence state was supplied by the provider."
            if not status
            else f"Unknown evidence state '{status}' supplied by the provider."
        )
        return result

    if "verification_status" not in raw and status == STATUS_VERIFIED:
        result["note"] = "A legacy state alias cannot declare verified evidence."
        return result

    if status == STATUS_VERIFIED and query is None:
        result["note"] = "Verified evidence requires an exact assessment query."
        return result

    if result["schema_version"] != EVIDENCE_RECORD_SCHEMA_VERSION:
        result["note"] = "Provider record schema is not the agreed evidence-record.v1."
        return result

    if query is not None:
        expected = {
            "incident_id": query.incident_id,
            "assessment_date": query.assessment_date,
            "scenario": query.scenario,
            "payload_hash": query.payload_hash,
        }
        mismatches = [
            key for key, value in expected.items() if _display_text(raw.get(key)) != value
        ]
        if mismatches:
            result["state"] = STATUS_MISMATCH
            result["note"] = "Exact query mismatch: " + ", ".join(mismatches) + "."
            return result

    expected_canonical = (
        INCIDENT_V2_SCHEMA_VERSION if query is not None else INCIDENT_V1_SCHEMA_VERSION
    )
    if result["canonical_schema_version"] != expected_canonical:
        result["state"] = STATUS_MISMATCH
        result["note"] = "Canonical schema version does not match the assessment."
        return result

    provenance = result["provenance"]
    if provenance is not None and provenance not in VALID_PROVENANCE:
        result["note"] = "Provider supplied an unrecognised verification provenance."
        return result

    if status == STATUS_SIMULATED:
        if (
            result["source"] != SOURCE_OFFLINE_SIMULATION
            or result["network"] is not None
        ):
            result["note"] = "Simulated record has invalid offline source metadata."
            return result
        result["state"] = STATUS_SIMULATED
        result["note"] = "Offline simulation only. This is not genuine blockchain proof."
        return result

    if result["source"] != SOURCE_HEDERA_TESTNET:
        result["note"] = "Real evidence must declare the hedera_testnet source."
        return result
    if result["network"] != network:
        result["state"] = STATUS_MISMATCH
        result["note"] = "Provider record declares the wrong network."
        return result

    if status == STATUS_VERIFIED:
        if provenance not in TRUSTED_VERIFIED_PROVENANCE:
            result["note"] = PROVENANCE_NOTES.get(
                provenance or "", "Verified evidence lacks trusted provenance."
            )
            return result
        missing = [
            key for key in VERIFIED_REQUIRED_METADATA if key not in result["fields"]
        ]
        if missing:
            result["note"] = "Verified evidence is missing metadata: " + ", ".join(missing)
            return result
        result["state"] = STATUS_VERIFIED
        result["is_verified"] = True
        result["note"] = PROVENANCE_NOTES[provenance]
        return result

    if status == STATUS_SUBMITTED:
        missing = [
            key for key in SUBMITTED_REQUIRED_METADATA if key not in result["fields"]
        ]
        if missing:
            result["note"] = "Submitted evidence is missing metadata: " + ", ".join(missing)
            return result
        result["state"] = STATUS_SUBMITTED
        result["note"] = "Submission only. A transaction ID is not proof of verification."
        return result

    if status == STATUS_PENDING:
        result["state"] = STATUS_PENDING
        result["note"] = "Provider reports that verification is still pending."
        return result

    if status == STATUS_MISMATCH:
        result["state"] = STATUS_MISMATCH
        result["note"] = PROVENANCE_NOTES.get(
            provenance or "", "Provider reports an authoritative integrity mismatch."
        )
        return result

    result["state"] = STATUS_FAILED
    result["note"] = "Provider reports a failed verification. No success is implied."
    return result
