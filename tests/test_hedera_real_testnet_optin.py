"""Separate, explicitly opt-in real Hedera testnet integration test.

Normal test execution skips this file and never creates a client, topic or
transaction. To run it, all of the following must be set explicitly:

    MONITUS_RUN_REAL_HEDERA_TEST=1
    MONITUS_ALLOW_HCS_WRITE=1
    HEDERA_ACCOUNT_ID=...
    HEDERA_PRIVATE_KEY=...
    HEDERA_TOPIC_ID=...

This test spends a small amount of testnet HBAR and publishes synthetic data.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from hedera_hcs import HCSEvidenceService
from hedera_hcs.persistence import EvidenceStore

INCIDENT = {
    "incident_id": "SYN-INC-REAL-OPTIN",
    "incident_date": "2026-11-29",
    "scenario": "regional_outbreak",
    "signal_status": "REGIONAL_SIGNAL_REQUIRES_REVIEW",
    "supporting_hospitals": ["SYN-HOSP-A", "SYN-HOSP-B"],
}

RUN_ENV = "MONITUS_RUN_REAL_HEDERA_TEST"
WRITE_ENV = "MONITUS_ALLOW_HCS_WRITE"


@unittest.skipUnless(os.getenv(RUN_ENV) == "1", "Real Hedera test is not enabled")
class RealTestnetOptInTests(unittest.TestCase):
    def test_authorized_submit_and_independent_verification(self) -> None:
        if os.getenv(WRITE_ENV) != "1":
            self.skipTest(f"{WRITE_ENV} is not set")
        missing = [
            name
            for name in ("HEDERA_ACCOUNT_ID", "HEDERA_PRIVATE_KEY", "HEDERA_TOPIC_ID")
            if not os.getenv(name)
        ]
        if missing:
            self.skipTest("Missing credentials/topic: " + ", ".join(missing))

        with tempfile.TemporaryDirectory() as directory:
            service = HCSEvidenceService(store=EvidenceStore(Path(directory) / "evidence.json"))
            submitted = service.submit_testnet(INCIDENT, allow_writes=True)
            self.assertEqual(submitted.verification_status, "submitted")
            self.assertIsNotNone(submitted.transaction_id)
            self.assertIsNotNone(submitted.topic_id)
            self.assertIsNotNone(submitted.sequence_number)
            self.assertIsNone(submitted.consensus_timestamp)
            verified = service.verify_existing(INCIDENT["incident_id"])
            self.assertEqual(verified.verification_status, "verified")
            self.assertIsNotNone(verified.consensus_timestamp)


if __name__ == "__main__":
    unittest.main()
