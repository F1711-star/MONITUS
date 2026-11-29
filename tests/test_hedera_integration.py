"""Shared evidence contract tests for the Command Center handoff."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from hedera_hcs import HCSEvidenceService, REQUIRED_EVIDENCE_FIELDS
from hedera_hcs.evidence import SOURCE_OFFLINE_SIMULATION, STATUS_SIMULATED, VERIFICATION_STATUSES
from hedera_hcs.persistence import EvidenceStore

INCIDENT = {
    "incident_id": "SYN-INC-CONTRACT",
    "incident_date": "2026-11-29",
    "scenario": "regional_outbreak",
    "signal_status": "REGIONAL_SIGNAL_REQUIRES_REVIEW",
    "supporting_hospitals": ["SYN-HOSP-A", "SYN-HOSP-B"],
    "evidence_hash": "upstream-contract-digest-v1",
}


class IntegrationContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.service = HCSEvidenceService(store=EvidenceStore(Path(self.tmp.name) / "e.json"))

    def test_every_required_dashboard_field_is_present(self) -> None:
        record = self.service.create_offline_evidence(INCIDENT)
        data = record.to_dict()
        for field in REQUIRED_EVIDENCE_FIELDS:
            self.assertIn(field, data)

    def test_field_types_and_nullability_are_consistent(self) -> None:
        data = self.service.create_offline_evidence(INCIDENT).to_dict()
        self.assertIsNone(data["transaction_id"])
        self.assertIsNone(data["topic_id"])
        self.assertIsNone(data["sequence_number"])
        self.assertIsNone(data["consensus_timestamp"])
        self.assertIsInstance(data["payload_hash"], str)
        self.assertEqual(len(data["payload_hash"]), 64)
        self.assertIn(data["verification_status"], VERIFICATION_STATUSES)
        self.assertEqual(data["source"], SOURCE_OFFLINE_SIMULATION)

    def test_simulated_and_real_evidence_are_clearly_distinguishable(self) -> None:
        simulated = self.service.create_offline_evidence(INCIDENT)
        self.assertEqual(simulated.verification_status, STATUS_SIMULATED)
        self.assertNotIn(simulated.verification_status, {"verified", "submitted"})
        self.assertEqual(simulated.source, "offline_simulation")

    def test_dashboard_can_retrieve_evidence_without_hedera_logic(self) -> None:
        created = self.service.create_offline_evidence(INCIDENT)
        restarted = HCSEvidenceService(store=EvidenceStore(Path(self.tmp.name) / "e.json"))
        data = restarted.get_evidence_dict("SYN-INC-CONTRACT")
        self.assertIsNotNone(data)
        self.assertEqual(data["payload_hash"], created.payload_hash)
        self.assertEqual(data["evidence_version"], created.evidence_version)

    def test_tampered_local_copy_no_longer_matches_anchor(self) -> None:
        record = self.service.create_offline_evidence(INCIDENT)
        tampered = dict(INCIDENT)
        tampered["supporting_hospitals"] = ["SYN-HOSP-A", "SYN-HOSP-B", "SYN-HOSP-C"]
        self.assertFalse(self.service.local_integrity_matches(tampered, record))
        self.assertTrue(self.service.local_integrity_matches(INCIDENT, record))

    def test_offline_evidence_cannot_be_sent_to_mirror_as_verified(self) -> None:
        self.service.create_offline_evidence(INCIDENT)
        with self.assertRaisesRegex(Exception, "Only real Hedera evidence"):
            self.service.verify_existing("SYN-INC-CONTRACT")


if __name__ == "__main__":
    unittest.main()
