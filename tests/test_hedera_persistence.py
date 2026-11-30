"""Evidence persistence and lifecycle tests."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from hedera_hcs import HCSEvidenceService
from hedera_hcs.canonical import canonical_incident
from hedera_hcs.evidence import EvidenceRecord
from hedera_hcs.persistence import EvidenceStore, EvidenceStoreError

INCIDENT_A = {
    "incident_id": "SYN-INC-PERSIST",
    "incident_date": "2026-11-29",
    "scenario": "regional_outbreak",
    "signal_status": "REGIONAL_SIGNAL_REQUIRES_REVIEW",
    "supporting_hospitals": ["SYN-HOSP-A", "SYN-HOSP-B"],
}


def real_record(material: object, **changes: object) -> EvidenceRecord:
    values: dict[str, object] = {
        "transaction_id": "0.0.100@1.0",
        "topic_id": "0.0.4321",
        "sequence_number": 1,
        "consensus_timestamp": None,
        "payload_hash": material.payload_hash,  # type: ignore[attr-defined]
        "submitted_bytes_sha256": material.envelope_sha256,  # type: ignore[attr-defined]
        "verification_status": "submitted",
        "source": "hedera_testnet",
        "incident_id": "SYN-INC-PERSIST",
        "canonical_payload": material.payload,  # type: ignore[attr-defined]
    }
    values.update(changes)
    return EvidenceRecord(**values)  # type: ignore[arg-type]



class PersistenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "evidence.json"

    def test_evidence_survives_restart(self) -> None:
        created = HCSEvidenceService(store=EvidenceStore(self.path)).create_offline_evidence(INCIDENT_A)
        after_restart = EvidenceStore(self.path).get_latest("SYN-INC-PERSIST")
        self.assertIsNotNone(after_restart)
        self.assertEqual(after_restart.to_dict(), created.to_dict())

    def test_state_transitions_are_preserved(self) -> None:
        material = canonical_incident(INCIDENT_A)
        store = EvidenceStore(self.path)
        submitted = store.upsert(real_record(material))
        self.assertEqual(submitted.verification_status, "submitted")
        verified = store.upsert(
            submitted.with_changes(
                verification_status="verified",
                consensus_timestamp="1764400000.000000001",
            )
        )
        loaded = EvidenceStore(self.path).get("SYN-INC-PERSIST", material.payload_hash)
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.verification_status, "verified")
        self.assertEqual(loaded.consensus_timestamp, verified.consensus_timestamp)

    def test_changed_incident_creates_distinct_evidence_version(self) -> None:
        material_a = canonical_incident(INCIDENT_A)
        changed = dict(INCIDENT_A)
        changed["signal_status"] = "NORMAL"
        material_b = canonical_incident(changed)
        store = EvidenceStore(self.path)
        store.upsert(real_record(material_a))
        record_b = real_record(
            material_b,
            transaction_id="0.0.100@2.0",
            sequence_number=2,
        )
        store.upsert(record_b)
        self.assertNotEqual(material_a.payload_hash, material_b.payload_hash)
        self.assertEqual(len(store.list_records()), 2)
        self.assertEqual(
            store.get("SYN-INC-PERSIST", material_a.payload_hash).verification_status,
            "submitted",
        )
        self.assertIsNotNone(store.get("SYN-INC-PERSIST", material_b.payload_hash))

    def test_duplicate_real_submission_is_detected_from_store(self) -> None:
        material = canonical_incident(INCIDENT_A)
        store = EvidenceStore(self.path)
        self.assertFalse(store.has_real_submission("SYN-INC-PERSIST", material.payload_hash))
        store.upsert(real_record(material))
        self.assertTrue(store.has_real_submission("SYN-INC-PERSIST", material.payload_hash))

    def test_corrupt_store_is_not_silently_overwritten(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("{not json", encoding="utf-8")
        store = EvidenceStore(self.path)
        with self.assertRaises(EvidenceStoreError):
            store.list_records()
        self.assertEqual(self.path.read_text(encoding="utf-8"), "{not json")

    def test_unsupported_store_schema_is_rejected(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text('{"schema_version":"unknown","records":[]}', encoding="utf-8")
        with self.assertRaisesRegex(EvidenceStoreError, "schema"):
            EvidenceStore(self.path).list_records()


if __name__ == "__main__":
    unittest.main()
