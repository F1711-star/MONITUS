"""Sprint 02 regression tests: normalization, recovery and evidence priority."""

from __future__ import annotations

import base64
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from hedera_hcs import HCSEvidenceService, NormalizationError, canonical_incident
from hedera_hcs.evidence import STATUS_SUBMITTED, STATUS_VERIFIED, EvidenceRecord
from hedera_hcs.mirror import MirrorNodeVerifier, mirror_transaction_id
from hedera_hcs.persistence import EvidenceStore
from hedera_hcs.testnet import (
    ConfigurationError,
    SubmissionError,
    TestnetConfig,
    TestnetHCSAdapter,
    _default_client_factory,
)

INCIDENT = {
    "incident_id": "SYN-INC-SPRINT02",
    "incident_date": "2026-11-29",
    "scenario": "regional_outbreak",
    "signal_status": "REGIONAL_SIGNAL_REQUIRES_REVIEW",
    "supporting_hospitals": ["SYN-HOSP-A", "SYN-HOSP-B"],
}
TOPIC_ID = "0.0.4321"
CONSENSUS = "1764400000.123456789"
TX_ID = "0.0.100@1764400000.000000000"


def make_store(tmp: tempfile.TemporaryDirectory, name: str = "evidence.json") -> EvidenceStore:
    return EvidenceStore(Path(tmp.name) / name)


def real_record(material: Any, **changes: Any) -> EvidenceRecord:
    values: dict[str, Any] = {
        "transaction_id": TX_ID,
        "topic_id": TOPIC_ID,
        "sequence_number": 1,
        "consensus_timestamp": None,
        "payload_hash": material.payload_hash,
        "submitted_bytes_sha256": material.envelope_sha256,
        "verification_status": STATUS_SUBMITTED,
        "source": "hedera_testnet",
        "incident_id": "SYN-INC-SPRINT02",
        "canonical_payload": material.payload,
    }
    values.update(changes)
    return EvidenceRecord(**values)


class FakeResponse:
    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload
        self.status = 200

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self) -> bytes:
        return json.dumps(self.payload).encode("utf-8")


def make_verifier(responses: list[dict[str, Any]]) -> tuple[MirrorNodeVerifier, list[str]]:
    calls: list[str] = []
    iterator = iter(responses)

    def urlopen(request: Any, timeout: float) -> FakeResponse:
        calls.append(request.full_url)
        return FakeResponse(next(iterator))

    return (
        MirrorNodeVerifier(
            "https://testnet.mirrornode.hedera.com",
            max_attempts=1,
            timeout_seconds=1,
            retry_delays=(0,),
            sleep_func=lambda _: None,
            urlopen_func=urlopen,
        ),
        calls,
    )


class AssessmentNormalizationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.service = HCSEvidenceService(store=make_store(self.tmp))

    def test_realistic_assessment_only_anchors_available_fields(self) -> None:
        assessment = {
            "date": "2026-11-29",
            "status": "REGIONAL_SIGNAL_REQUIRES_REVIEW",
            "supporting_hospitals": ["SYN-HOSP-B", "SYN-HOSP-A"],
            "explanation": "synthetic regional signal",
            "sim_id": "SYN-SIM-1",
            "confirmed_outbreak": False,
        }
        normalized = self.service.normalize_assessment(
            assessment,
            incident_id="SYN-INC-FROM-ASSESSMENT",
            scenario="regional_outbreak",
        )
        self.assertEqual(
            set(normalized.incident),
            {
                "schema_version",
                "incident_id",
                "incident_date",
                "scenario",
                "signal_status",
                "supporting_hospitals",
                "upstream_evidence_hash",
            },
        )
        self.assertEqual(normalized.incident["incident_id"], "SYN-INC-FROM-ASSESSMENT")
        self.assertEqual(normalized.incident["incident_date"], "2026-11-29")
        self.assertIsNone(normalized.incident["upstream_evidence_hash"])
        self.assertIn("explanation", normalized.unanchored_fields)
        self.assertIn("sim_id", normalized.unanchored_fields)
        self.assertNotIn("status", normalized.unanchored_fields)
        record = self.service.create_offline_evidence(normalized.incident)
        self.assertEqual(record.payload_hash, normalized.canonical.payload_hash)

    def test_upstream_digest_is_copied_from_assessment(self) -> None:
        normalized = self.service.normalize_assessment(
            {
                "date": "2026-11-29",
                "status": "REGIONAL_SIGNAL_REQUIRES_REVIEW",
                "supporting_hospitals": ["SYN-HOSP-A", "SYN-HOSP-B"],
                "evidence_hash": "synthetic-opaque-upstream-value-v1",
            },
            incident_id="SYN-INC-UPSTREAM",
            scenario="regional_outbreak",
        )
        self.assertEqual(
            normalized.incident["upstream_evidence_hash"],
            "synthetic-opaque-upstream-value-v1",
        )
        self.assertIn("evidence_hash", normalized.anchored_fields)

    def test_confirmed_outbreak_cannot_be_anchored(self) -> None:
        with self.assertRaisesRegex(NormalizationError, "confirmed_outbreak"):
            self.service.normalize_assessment(
                {
                    "date": "2026-11-29",
                    "status": "REGIONAL_SIGNAL_REQUIRES_REVIEW",
                    "supporting_hospitals": ["SYN-HOSP-A", "SYN-HOSP-B"],
                    "confirmed_outbreak": True,
                },
                incident_id="SYN-INC-CONFIRMED",
                scenario="regional_outbreak",
            )

    def test_missing_identity_and_conflicting_upstream_are_rejected(self) -> None:
        assessment = {
            "date": "2026-11-29",
            "status": "REGIONAL_SIGNAL_REQUIRES_REVIEW",
            "supporting_hospitals": ["SYN-HOSP-A", "SYN-HOSP-B"],
        }
        with self.assertRaises(NormalizationError):
            self.service.normalize_assessment(assessment, incident_id="", scenario="regional_outbreak")
        with self.assertRaisesRegex(NormalizationError, "conflicts"):
            self.service.normalize_assessment(
                dict(assessment, evidence_hash="one"),
                incident_id="SYN-INC-CONFLICT",
                scenario="regional_outbreak",
                upstream_evidence_hash="two",
            )


class GenuineRecordPriorityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = make_store(self.tmp)

    def test_real_record_outranks_newer_simulation_but_all_versions_remain_retrievable(self) -> None:
        service = HCSEvidenceService(store=self.store)
        service.create_offline_evidence(INCIDENT)
        newer_simulation = service.create_offline_evidence(INCIDENT)
        material = canonical_incident(INCIDENT)
        real = real_record(material, evidence_version=3)
        self.store.upsert(real)

        latest = self.store.get_latest("SYN-INC-SPRINT02")
        self.assertIsNotNone(latest)
        self.assertEqual(latest.source, "hedera_testnet")
        self.assertEqual(latest.evidence_version, 3)
        self.assertEqual(len(self.store.list_records()), 3)
        self.assertEqual(self.store.get("SYN-INC-SPRINT02", material.payload_hash, 2).source, "offline_simulation")
        self.assertEqual(newer_simulation.verification_status, "simulated")


class MirrorAssociationTests(unittest.TestCase):
    def test_transaction_id_conversion(self) -> None:
        self.assertEqual(mirror_transaction_id(TX_ID), "0.0.100-1764400000-000000000")
        self.assertEqual(
            mirror_transaction_id("0.0.100-1764400000-000000000"),
            "0.0.100-1764400000-000000000",
        )
        with self.assertRaises(Exception):
            mirror_transaction_id("not-an-id")

    def test_transaction_lookup_correlates_topic_and_consensus_timestamp(self) -> None:
        verifier, calls = make_verifier(
            [
                {
                    "transactions": [
                        {
                            "transaction_id": "0.0.100-1764400000-000000000",
                            "name": "CONSENSUSSUBMITMESSAGE",
                            "result": "SUCCESS",
                            "consensus_timestamp": CONSENSUS,
                            "entity_id": TOPIC_ID,
                        }
                    ]
                }
            ]
        )
        result = verifier.lookup_transaction(TX_ID)
        self.assertTrue(result.found)
        self.assertEqual(result.consensus_timestamp, CONSENSUS)
        self.assertEqual(result.topic_id, TOPIC_ID)
        self.assertEqual(calls, [f"https://testnet.mirrornode.hedera.com/api/v1/transactions/0.0.100-1764400000-000000000"])

    def test_timestamp_lookup_resolves_one_message(self) -> None:
        material = canonical_incident(INCIDENT)
        encoded = base64.b64encode(material.envelope_bytes).decode("ascii")
        verifier, calls = make_verifier(
            [
                {
                    "messages": [
                        {
                            "topic_id": TOPIC_ID,
                            "consensus_timestamp": CONSENSUS,
                            "sequence_number": 4,
                            "message": encoded,
                        }
                    ]
                }
            ]
        )
        result = verifier.lookup_message_by_timestamp(TOPIC_ID, CONSENSUS)
        self.assertTrue(result.found)
        self.assertEqual(result.sequence_number, 4)
        self.assertEqual(result.message_bytes, material.envelope_bytes)
        self.assertIn("timestamp=", calls[0])

    def test_account_lookup_returns_sanitized_hbar_balance(self) -> None:
        verifier, calls = make_verifier(
            [
                {
                    "account": "0.0.100",
                    "balance": {"timestamp": "1764400000.000000000", "balance": 125000000, "tokens": []},
                    "created_timestamp": "1760000000.000000000",
                    "deleted": False,
                }
            ]
        )
        result = verifier.get_account_info("0.0.100")
        self.assertTrue(result["found"])
        self.assertEqual(result["balance_hbars"], 1.25)
        self.assertIn("/api/v1/accounts/0.0.100?transactions=false", calls[0])

    def test_expected_timestamp_mismatch_is_permanent(self) -> None:
        material = canonical_incident(INCIDENT)
        document = {
            "topic_id": TOPIC_ID,
            "sequence_number": 9,
            "consensus_timestamp": CONSENSUS,
            "message": base64.b64encode(material.envelope_bytes).decode("ascii"),
        }
        verifier, _ = make_verifier([document])
        result = verifier.verify(
            topic_id=TOPIC_ID,
            sequence_number=9,
            incident_id="SYN-INC-SPRINT02",
            expected_payload_hash=material.payload_hash,
            incident=material.payload,
            expected_envelope_bytes=material.envelope_bytes,
            expected_consensus_timestamp="1764400000.000000002",
        )
        self.assertEqual(result.status, "mismatch")
        self.assertFalse(result.verified)


class ReceiptRecoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = make_store(self.tmp)
        self.material = canonical_incident(INCIDENT)
        self.store.upsert(real_record(self.material))

    def test_recovery_verifies_existing_transaction_without_resubmitting(self) -> None:
        adapter = SimpleNamespace(
            get_receipt=lambda transaction_id: SimpleNamespace(
                status="SUCCESS",
                transaction_id=TX_ID,
                topic_id=TOPIC_ID,
                sequence_number=7,
                last_error=None,
            ),
            submit=lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("resubmitted")),
        )
        verifier = SimpleNamespace(
            lookup_transaction=lambda transaction_id: SimpleNamespace(
                found=True,
                transaction_id=transaction_id,
                consensus_timestamp=CONSENSUS,
                topic_id=TOPIC_ID,
                result="SUCCESS",
                name="CONSENSUSSUBMITMESSAGE",
                reason=None,
            ),
            verify=lambda **kwargs: SimpleNamespace(
                status=STATUS_VERIFIED,
                verified=True,
                topic_id=TOPIC_ID,
                sequence_number=7,
                consensus_timestamp=CONSENSUS,
                reason=None,
            ),
        )
        service = HCSEvidenceService(store=self.store, testnet_adapter=adapter, verifier=verifier)
        result = service.recover_existing("SYN-INC-SPRINT02")
        self.assertEqual(result.verification_status, STATUS_VERIFIED)
        self.assertEqual(result.sequence_number, 7)
        self.assertEqual(result.consensus_timestamp, CONSENSUS)
        self.assertIsNone(result.last_error)

    def test_uncertain_receipt_keeps_submitted_state_and_does_not_resubmit(self) -> None:
        adapter = SimpleNamespace(
            get_receipt=lambda transaction_id: (_ for _ in ()).throw(
                SubmissionError("temporary receipt failure", transaction_id=transaction_id)
            ),
            submit=lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("resubmitted")),
        )
        verifier = SimpleNamespace(
            lookup_transaction=lambda transaction_id: (_ for _ in ()).throw(AssertionError("verifier called"))
        )
        service = HCSEvidenceService(store=self.store, testnet_adapter=adapter, verifier=verifier)
        result = service.recover_existing("SYN-INC-SPRINT02")
        self.assertEqual(result.verification_status, STATUS_SUBMITTED)
        self.assertIn("do not resubmit", result.last_error or "")

    def test_pending_mirror_lookup_does_not_mark_verified(self) -> None:
        adapter = SimpleNamespace(
            get_receipt=lambda transaction_id: SimpleNamespace(
                status="SUCCESS",
                transaction_id=transaction_id,
                topic_id=TOPIC_ID,
                sequence_number=7,
                last_error=None,
            )
        )
        verifier = SimpleNamespace(
            lookup_transaction=lambda transaction_id: SimpleNamespace(
                found=False,
                transaction_id=transaction_id,
                reason="not indexed yet",
            ),
            verify=lambda **kwargs: (_ for _ in ()).throw(AssertionError("verify called")),
        )
        service = HCSEvidenceService(store=self.store, testnet_adapter=adapter, verifier=verifier)
        result = service.recover_existing("SYN-INC-SPRINT02")
        self.assertEqual(result.verification_status, STATUS_SUBMITTED)
        self.assertIn("not indexed yet", result.last_error or "")


class SDKAdapterReadOnlyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_explicit_ecdsa_parser_is_used_when_configured(self) -> None:
        calls: list[str] = []

        class FakeClient:
            def set_operator(self, account_id: Any, key: Any) -> None:
                return None

        class FakePrivateKey:
            @staticmethod
            def from_string(value: str) -> str:
                calls.append("generic")
                return "generic"

            @staticmethod
            def from_string_ecdsa(value: str) -> str:
                calls.append("ecdsa")
                return "ecdsa"

        sdk = SimpleNamespace(
            Client=SimpleNamespace(for_testnet=FakeClient),
            AccountId=SimpleNamespace(from_string=lambda value: value),
            PrivateKey=FakePrivateKey,
        )
        config = TestnetConfig(
            account_id="0.0.100",
            private_key="unused",
            private_key_type="ecdsa",
        )
        client, key = _default_client_factory(sdk, config)
        self.assertIsNotNone(client)
        self.assertEqual(key, "ecdsa")
        self.assertEqual(calls, ["ecdsa"])

    def test_unknown_key_type_is_rejected_before_sdk_load(self) -> None:
        with self.assertRaisesRegex(ConfigurationError, "HEDERA_PRIVATE_KEY_TYPE"):
            TestnetConfig.from_env(
                {"HEDERA_PRIVATE_KEY_TYPE": "rsa"},
                env_file=None,
            )

    def test_receipt_query_uses_original_transaction_id_only(self) -> None:
        class FakeClient:
            def __init__(self) -> None:
                self.closed = False

            def set_operator(self, account_id: Any, key: Any) -> None:
                return None

            def close(self) -> None:
                self.closed = True

        client = FakeClient()
        queried: list[str] = []

        class ReceiptQuery:
            def __init__(self, transaction_id: Any) -> None:
                queried.append(str(transaction_id))

            def execute(self, current_client: Any) -> Any:
                return SimpleNamespace(
                    status=0,
                    transaction_id=TX_ID,
                    topic_id=TOPIC_ID,
                    topic_sequence_number=3,
                )

        sdk = SimpleNamespace(
            Client=SimpleNamespace(for_testnet=lambda: client),
            AccountId=SimpleNamespace(from_string=lambda value: value),
            PrivateKey=SimpleNamespace(from_string=lambda value: value),
            TransactionId=SimpleNamespace(from_string=lambda value: value),
            TransactionGetReceiptQuery=ReceiptQuery,
            ResponseCode=SimpleNamespace(SUCCESS=0),
        )
        config = TestnetConfig(account_id="0.0.100", private_key="unused", topic_id=TOPIC_ID)
        adapter = TestnetHCSAdapter(
            config=config,
            sdk_factory=lambda: sdk,
            client_factory=lambda loaded_sdk, loaded_config: (client, "unused"),
        )
        result = adapter.get_receipt(TX_ID)
        self.assertEqual(result.status, "SUCCESS")
        self.assertEqual(result.sequence_number, 3)
        self.assertEqual(queried, [TX_ID])
        self.assertTrue(client.closed)

    def test_account_check_returns_sanitized_balance(self) -> None:
        class FakeClient:
            def set_operator(self, account_id: Any, key: Any) -> None:
                return None

            def close(self) -> None:
                return None

        sdk = SimpleNamespace(
            Client=SimpleNamespace(for_testnet=FakeClient),
            AccountId=SimpleNamespace(from_string=lambda value: value),
            PrivateKey=SimpleNamespace(from_string=lambda value: value),
            CryptoGetAccountBalanceQuery=lambda account_id: SimpleNamespace(
                execute=lambda client: SimpleNamespace(hbars=SimpleNamespace(to_hbars=lambda: 12.5))
            ),
        )
        config = TestnetConfig(account_id="0.0.100", private_key="unused", topic_id=TOPIC_ID)
        adapter = TestnetHCSAdapter(
            config=config,
            sdk_factory=lambda: sdk,
            client_factory=lambda loaded_sdk, loaded_config: (FakeClient(), "unused"),
        )
        result = adapter.check_account()
        self.assertEqual(result.account_id, "0.0.100")
        self.assertEqual(result.balance_hbars, 12.5)
        self.assertEqual(result.network, "testnet")


if __name__ == "__main__":
    unittest.main()
