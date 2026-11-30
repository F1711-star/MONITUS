"""HCS submission tests with a fully mocked Hiero SDK (no network)."""

from __future__ import annotations

import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

from hedera_hcs import HCSEvidenceService
from hedera_hcs.persistence import EvidenceStore
from hedera_hcs.service import DuplicateSubmissionError
from hedera_hcs.testnet import (
    AuthorizationError,
    ConfigurationError,
    SubmissionError,
    TestnetConfig,
    TestnetHCSAdapter,
)

INCIDENT = {
    "incident_id": "SYN-INC-SUBMIT",
    "incident_date": "2026-11-29",
    "scenario": "regional_outbreak",
    "signal_status": "REGIONAL_SIGNAL_REQUIRES_REVIEW",
    "supporting_hospitals": ["SYN-HOSP-A", "SYN-HOSP-B"],
}
TX_ID = "0.0.100@1764400000.000000000"
TOPIC_ID = "0.0.4321"


@dataclass
class FakeReceipt:
    status: int
    transaction_id: str = TX_ID
    topic_sequence_number: int = 7


class FakeTransaction:
    def __init__(self, topic_id: str, message: bytes, receipt: FakeReceipt | None, error: Exception | None) -> None:
        self.topic_id = topic_id
        self.message = message
        self.receipt = receipt
        self.error = error
        self.transaction_id = TX_ID
        self.frozen = False
        self.signed = False
        self.executions = 0

    def freeze_with(self, client: object) -> "FakeTransaction":
        self.frozen = True
        return self

    def sign(self, key: object) -> "FakeTransaction":
        self.signed = True
        return self

    def execute(self, client: object) -> FakeReceipt:
        self.executions += 1
        if self.error is not None:
            raise self.error
        assert self.receipt is not None
        return self.receipt


class FakeClient:
    instances: list["FakeClient"] = []

    def __init__(self) -> None:
        self.operator_set = False
        self.closed = False
        FakeClient.instances.append(self)

    def set_operator(self, account_id: object, key: object) -> None:
        self.operator_set = True

    def close(self) -> None:
        self.closed = True


class FakeSDK:
    def __init__(self, receipt: FakeReceipt | None = None, error: Exception | None = None) -> None:
        self.receipt = receipt if receipt is not None else FakeReceipt(status=0)
        self.error = error
        self.transactions: list[FakeTransaction] = []
        self.Client = SimpleNamespace(for_testnet=FakeClient)
        self.AccountId = SimpleNamespace(from_string=lambda value: value)
        self.PrivateKey = SimpleNamespace(from_string=lambda value: value)
        self.TopicId = SimpleNamespace(from_string=lambda value: value)
        self.ResponseCode = SimpleNamespace(SUCCESS=0)
        sdk = self

        class TransactionFactory:
            def __init__(self, topic_id: str, message: bytes) -> None:
                transaction = FakeTransaction(topic_id, message, sdk.receipt, sdk.error)
                sdk.transactions.append(transaction)
                self.transaction = transaction
                self.transaction_id = transaction.transaction_id

            def freeze_with(self, client: object) -> FakeTransaction:
                return self.transaction.freeze_with(client)

            def sign(self, key: object) -> FakeTransaction:
                return self.transaction.sign(key)

            def execute(self, client: object) -> FakeReceipt:
                return self.transaction.execute(client)

        self.TopicMessageSubmitTransaction = TransactionFactory
        self.TopicCreateTransaction = TransactionFactory


def make_adapter(
    config: TestnetConfig,
    sdk: FakeSDK,
    *,
    client: FakeClient | None = None,
) -> TestnetHCSAdapter:
    holder = {"client": client}

    def client_factory(loaded_sdk: object, loaded_config: object) -> tuple[FakeClient, str]:
        if holder["client"] is None:
            holder["client"] = FakeClient()
        return holder["client"], "operator-key"

    return TestnetHCSAdapter(
        config=config,
        sdk_factory=lambda: sdk,
        client_factory=client_factory,
    )


def make_config(**overrides: object) -> TestnetConfig:
    values = {
        "account_id": "0.0.100",
        "private_key": "test-private-key-not-a-secret",
        "topic_id": TOPIC_ID,
    }
    values.update(overrides)
    return TestnetConfig(**values)  # type: ignore[arg-type]


class SubmissionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        FakeClient.instances.clear()

    def test_correct_exact_message_bytes_are_passed_to_adapter(self) -> None:
        sdk = FakeSDK()
        adapter = make_adapter(make_config(), sdk)
        service = HCSEvidenceService(store=EvidenceStore(Path(self.tmp.name) / "e.json"), testnet_adapter=adapter)
        material = service.build_material(INCIDENT)
        service.submit_testnet(INCIDENT, allow_writes=True)
        self.assertEqual(len(sdk.transactions), 1)
        self.assertEqual(sdk.transactions[0].message, material.envelope_bytes)
        self.assertEqual(sdk.transactions[0].topic_id, TOPIC_ID)
        self.assertTrue(sdk.transactions[0].frozen)
        self.assertTrue(sdk.transactions[0].signed)

    def test_successful_receipt_yields_submitted_not_verified(self) -> None:
        sdk = FakeSDK(FakeReceipt(status=0, topic_sequence_number=12))
        service = HCSEvidenceService(
            store=EvidenceStore(Path(self.tmp.name) / "e.json"),
            testnet_adapter=make_adapter(make_config(), sdk),
        )
        record = service.submit_testnet(INCIDENT, allow_writes=True)
        self.assertEqual(record.verification_status, "submitted")
        self.assertEqual(record.transaction_id, TX_ID)
        self.assertEqual(record.topic_id, TOPIC_ID)
        self.assertEqual(record.sequence_number, 12)
        self.assertIsNone(record.consensus_timestamp)

    def test_failed_receipt_is_persisted_as_failed(self) -> None:
        sdk = FakeSDK(FakeReceipt(status=1))
        service = HCSEvidenceService(
            store=EvidenceStore(Path(self.tmp.name) / "e.json"),
            testnet_adapter=make_adapter(make_config(), sdk),
        )
        record = service.submit_testnet(INCIDENT, allow_writes=True)
        self.assertEqual(record.verification_status, "failed")
        self.assertIn("receipt status=CODE_1", record.last_error or "")

    def test_missing_credentials_produce_clear_config_error(self) -> None:
        config = TestnetConfig(private_key=None, topic_id=TOPIC_ID)
        adapter = make_adapter(config, FakeSDK())
        service = HCSEvidenceService(store=EvidenceStore(Path(self.tmp.name) / "e.json"), testnet_adapter=adapter)
        record = service.submit_testnet(INCIDENT, allow_writes=True)
        self.assertEqual(record.verification_status, "failed")
        self.assertIn("HEDERA_PRIVATE_KEY", record.last_error or "")
        self.assertIsNone(record.transaction_id)
        self.assertEqual(len(FakeClient.instances), 0)

    def test_mainnet_configuration_is_rejected_before_sdk_load(self) -> None:
        with self.assertRaisesRegex(ConfigurationError, "(?i)mainnet"):
            TestnetConfig.from_env({"HEDERA_NETWORK": "mainnet"}, env_file=None)
        with self.assertRaisesRegex(ConfigurationError, "(?i)mainnet"):
            TestnetConfig.from_env(
                {"HEDERA_MIRROR_NODE_URL": "https://mainnet.mirrornode.hedera.com"},
                env_file=None,
            )

    def test_write_requires_explicit_opt_in(self) -> None:
        sdk = FakeSDK()
        adapter = make_adapter(make_config(), sdk)
        with self.assertRaises(AuthorizationError):
            adapter.submit(b'{"a":1}', allow_writes=False)
        store = EvidenceStore(Path(self.tmp.name) / "e.json")
        service = HCSEvidenceService(store=store, testnet_adapter=adapter)
        with self.assertRaisesRegex(AuthorizationError, "not authorized"):
            service.submit_testnet(INCIDENT, allow_writes=False)
        self.assertEqual(store.list_records(), [])
        self.assertEqual(len(sdk.transactions), 0)

    def test_duplicate_submission_is_prevented(self) -> None:
        sdk = FakeSDK()
        adapter = make_adapter(make_config(), sdk)
        service = HCSEvidenceService(store=EvidenceStore(Path(self.tmp.name) / "e.json"), testnet_adapter=adapter)
        service.submit_testnet(INCIDENT, allow_writes=True)
        with self.assertRaises(DuplicateSubmissionError):
            service.submit_testnet(INCIDENT, allow_writes=True)
        self.assertEqual(len(sdk.transactions), 1)

    def test_ambiguous_timeout_does_not_cause_blind_resubmission(self) -> None:
        sdk = FakeSDK(error=TimeoutError("network timeout"))
        adapter = make_adapter(make_config(), sdk)
        store = EvidenceStore(Path(self.tmp.name) / "e.json")
        service = HCSEvidenceService(store=store, testnet_adapter=adapter)
        record = service.submit_testnet(INCIDENT, allow_writes=True)
        self.assertEqual(record.verification_status, "submitted")
        self.assertEqual(record.transaction_id, TX_ID)
        self.assertIn("do not resubmit", record.last_error or "")
        with self.assertRaises(DuplicateSubmissionError):
            service.submit_testnet(INCIDENT, allow_writes=True)
        self.assertEqual(len(sdk.transactions), 1)
        self.assertEqual(sdk.transactions[0].executions, 1)

    def test_submission_exception_does_not_leak_private_key(self) -> None:
        sdk = FakeSDK(error=RuntimeError("failed with test-private-key-not-a-secret"))
        adapter = make_adapter(make_config(), sdk)
        service = HCSEvidenceService(store=EvidenceStore(Path(self.tmp.name) / "e.json"), testnet_adapter=adapter)
        with self.assertRaises(SubmissionError) as context:
            adapter.submit(b'{"schema_version":"x"}', allow_writes=True)
        self.assertNotIn("test-private-key-not-a-secret", str(context.exception))
        record = service.submit_testnet(INCIDENT, allow_writes=True)
        self.assertNotIn("test-private-key-not-a-secret", record.last_error or "")

    def test_client_is_closed_after_submission(self) -> None:
        client = FakeClient()
        sdk = FakeSDK()
        adapter = make_adapter(make_config(), sdk, client=client)
        adapter.submit(b"abc", allow_writes=True)
        self.assertTrue(client.closed)


if __name__ == "__main__":
    unittest.main()
