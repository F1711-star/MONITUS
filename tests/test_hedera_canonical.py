"""Canonicalization and hashing contract tests (no network, no SDK)."""

from __future__ import annotations

import json
import unittest
from copy import deepcopy

from hedera_hcs.canonical import (
    ENVELOPE_SCHEMA_VERSION,
    INCIDENT_SCHEMA_VERSION,
    CanonicalEvidenceError,
    build_envelope_bytes,
    canonical_incident,
    canonical_json_bytes,
    parse_envelope,
)


def incident() -> dict:
    return {
        "incident_id": "SYN-INC-001",
        "incident_date": "2026-11-29",
        "scenario": "regional_outbreak",
        "signal_status": "REGIONAL_SIGNAL_REQUIRES_REVIEW",
        "supporting_hospitals": ["SYN-HOSP-B", "SYN-HOSP-A"],
        "evidence_hash": "upstream-digest-v1",
    }


class CanonicalEvidenceTests(unittest.TestCase):
    def test_identical_inputs_produce_identical_hashes(self) -> None:
        first = canonical_incident(incident())
        second = canonical_incident(deepcopy(incident()))
        self.assertEqual(first.payload_hash, second.payload_hash)
        self.assertEqual(first.envelope_sha256, second.envelope_sha256)

    def test_field_order_and_hospital_order_are_normalized(self) -> None:
        reordered = {
            "evidence_hash": "upstream-digest-v1",
            "supporting_hospitals": ["SYN-HOSP-A", "SYN-HOSP-B"],
            "signal_status": "REGIONAL_SIGNAL_REQUIRES_REVIEW",
            "scenario": "regional_outbreak",
            "incident_date": "2026-11-29",
            "incident_id": "SYN-INC-001",
        }
        first = canonical_incident(incident())
        second = canonical_incident(reordered)
        self.assertEqual(first.payload_bytes, second.payload_bytes)
        self.assertEqual(first.payload_hash, second.payload_hash)
        self.assertEqual(
            list(first.payload),
            [
                "schema_version",
                "incident_id",
                "incident_date",
                "scenario",
                "signal_status",
                "supporting_hospitals",
                "upstream_evidence_hash",
            ],
        )

    def test_modified_incident_changes_hash(self) -> None:
        original = canonical_incident(incident())
        changed = deepcopy(incident())
        changed["signal_status"] = "NORMAL"
        self.assertNotEqual(original.payload_hash, canonical_incident(changed).payload_hash)

    def test_missing_required_field_is_rejected(self) -> None:
        data = incident()
        del data["incident_date"]
        with self.assertRaisesRegex(CanonicalEvidenceError, "Missing required"):
            canonical_incident(data)

    def test_unsupported_field_is_rejected(self) -> None:
        data = incident()
        data["patient_name"] = "must never appear"
        with self.assertRaisesRegex(CanonicalEvidenceError, "Unsupported incident fields"):
            canonical_incident(data)

    def test_invalid_inputs_are_rejected(self) -> None:
        cases = [
            {**incident(), "scenario": "unknown"},
            {**incident(), "incident_date": "29/11/2026"},
            {**incident(), "supporting_hospitals": ["SYN-HOSP-A", "SYN-HOSP-A"]},
            {**incident(), "signal_status": "normal"},
            {**incident(), "supporting_hospitals": "SYN-HOSP-A"},
        ]
        for data in cases:
            with self.subTest(data=data), self.assertRaises(CanonicalEvidenceError):
                canonical_incident(data)

    def test_upstream_hash_remains_distinct_from_payload_hash(self) -> None:
        material = canonical_incident(incident())
        self.assertEqual(material.upstream_evidence_hash, "upstream-digest-v1")
        self.assertNotEqual(material.upstream_evidence_hash, material.payload_hash)
        self.assertEqual(material.payload["upstream_evidence_hash"], "upstream-digest-v1")

    def test_payload_hash_alias_is_treated_as_upstream_not_recomputed_hash(self) -> None:
        data = incident()
        data.pop("evidence_hash")
        data["payload_hash"] = "upstream-alias-v1"
        material = canonical_incident(data)
        self.assertEqual(material.upstream_evidence_hash, "upstream-alias-v1")
        self.assertNotEqual(material.upstream_evidence_hash, material.payload_hash)

    def test_conflicting_upstream_hashes_are_rejected(self) -> None:
        data = incident()
        data["payload_hash"] = "different-upstream-v1"
        with self.assertRaisesRegex(CanonicalEvidenceError, "Conflicting"):
            canonical_incident(data)

    def test_envelope_is_minimal_versioned_and_deterministic(self) -> None:
        material = canonical_incident(incident())
        self.assertEqual(
            material.envelope,
            {
                "schema_version": ENVELOPE_SCHEMA_VERSION,
                "incident_id": "SYN-INC-001",
                "hash_algorithm": "sha-256",
                "payload_hash": material.payload_hash,
            },
        )
        self.assertEqual(material.envelope_bytes, build_envelope_bytes("SYN-INC-001", material.payload_hash))
        self.assertEqual(parse_envelope(material.envelope_bytes), material.envelope)

    def test_envelope_parser_rejects_ambiguous_or_noncanonical_bytes(self) -> None:
        material = canonical_incident(incident())
        envelope = dict(material.envelope)
        envelope["extra"] = "public-but-unexpected"
        with self.assertRaises(CanonicalEvidenceError):
            parse_envelope(json.dumps(envelope).encode("utf-8"))
        with self.assertRaises(CanonicalEvidenceError):
            parse_envelope(
                b'{"schema_version":"monitus.hcs.evidence.v1","schema_version":"x",'
                b'"incident_id":"SYN-INC-001","hash_algorithm":"sha-256","payload_hash":"'
                + material.payload_hash.encode()
                + b'"}'
            )
        pretty = json.dumps(material.envelope, indent=2).encode("utf-8")
        with self.assertRaisesRegex(CanonicalEvidenceError, "not canonically encoded"):
            parse_envelope(pretty)

    def test_canonical_bytes_reject_non_string_values(self) -> None:
        with self.assertRaises(CanonicalEvidenceError):
            canonical_json_bytes({"value": float("nan")})
        self.assertNotEqual(INCIDENT_SCHEMA_VERSION, ENVELOPE_SCHEMA_VERSION)


if __name__ == "__main__":
    unittest.main()
