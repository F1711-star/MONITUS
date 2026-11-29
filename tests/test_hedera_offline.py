"""Offline-mode tests: no credentials, no network, no genuine identifiers."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from hedera_hcs import HCSEvidenceService
from hedera_hcs.evidence import SOURCE_OFFLINE_SIMULATION, STATUS_SIMULATED, EvidenceRecord
from hedera_hcs.persistence import EvidenceStore

INCIDENT = {
    "incident_id": "SYN-INC-OFFLINE",
    "incident_date": "2026-11-29",
    "scenario": "regional_outbreak",
    "signal_status": "REGIONAL_SIGNAL_REQUIRES_REVIEW",
    "supporting_hospitals": ["SYN-HOSP-A", "SYN-HOSP-B"],
}


class OfflineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store_path = Path(self.tmp.name) / "evidence.json"

    def test_offline_requires_no_credentials(self) -> None:
        with mock.patch.dict(
            os.environ,
            {
                "HEDERA_ACCOUNT_ID": "",
                "HEDERA_PRIVATE_KEY": "",
                "HEDERA_TOPIC_ID": "",
            },
            clear=False,
        ):
            service = HCSEvidenceService(store=EvidenceStore(self.store_path))
            record = service.create_offline_evidence(INCIDENT)
        self.assertEqual(record.source, SOURCE_OFFLINE_SIMULATION)
        self.assertEqual(record.verification_status, STATUS_SIMULATED)

    def test_offline_makes_no_external_network_calls(self) -> None:
        service = HCSEvidenceService(store=EvidenceStore(self.store_path))
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("network call")) as urlopen:
            with mock.patch("socket.socket", side_effect=AssertionError("socket call")) as socket:
                service.create_offline_evidence(INCIDENT)
        urlopen.assert_not_called()
        socket.assert_not_called()

    def test_offline_metadata_is_null_and_status_is_not_verified(self) -> None:
        service = HCSEvidenceService(store=EvidenceStore(self.store_path))
        record = service.create_offline_evidence(INCIDENT)
        self.assertIsNone(record.transaction_id)
        self.assertIsNone(record.topic_id)
        self.assertIsNone(record.sequence_number)
        self.assertIsNone(record.consensus_timestamp)
        self.assertNotEqual(record.verification_status, "verified")
        data = record.to_dict()
        for field in ("transaction_id", "topic_id", "sequence_number", "consensus_timestamp"):
            self.assertIsNone(data[field])

    def test_offline_evidence_is_persisted_and_retrievable(self) -> None:
        service = HCSEvidenceService(store=EvidenceStore(self.store_path))
        created = service.create_offline_evidence(INCIDENT)
        restarted = HCSEvidenceService(store=EvidenceStore(self.store_path))
        loaded = restarted.get_latest_evidence("SYN-INC-OFFLINE")
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.to_dict(), created.to_dict())

    def test_offline_record_contract_forbids_real_metadata(self) -> None:
        with self.assertRaises(ValueError):
            EvidenceRecord(
                transaction_id="0.0.1@1.0",
                topic_id=None,
                sequence_number=None,
                consensus_timestamp=None,
                payload_hash="a" * 64,
                verification_status=STATUS_SIMULATED,
                source=SOURCE_OFFLINE_SIMULATION,
                incident_id="SYN-INC-001",
            )


if __name__ == "__main__":
    unittest.main()
