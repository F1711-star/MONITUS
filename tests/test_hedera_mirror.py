"""Independent Mirror Node verification tests using mocked HTTP responses."""

from __future__ import annotations

import base64
import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from typing import Any
from unittest import mock

from hedera_hcs import HCSEvidenceService
from hedera_hcs.canonical import canonical_incident
from hedera_hcs.evidence import STATUS_MISMATCH, STATUS_SUBMITTED, STATUS_VERIFIED
from hedera_hcs.mirror import MirrorNodeVerifier
from hedera_hcs.persistence import EvidenceStore
from hedera_hcs.testnet import TestnetConfig, TestnetHCSAdapter

INCIDENT = {
    "incident_id": "SYN-INC-MIRROR",
    "incident_date": "2026-11-29",
    "scenario": "regional_outbreak",
    "signal_status": "REGIONAL_SIGNAL_REQUIRES_REVIEW",
    "supporting_hospitals": ["SYN-HOSP-A", "SYN-HOSP-B"],
}
TOPIC_ID = "0.0.4321"
SEQUENCE = 9
CONSENSUS = "1764400000.123456789"
BASE_URL = "https://testnet.mirrornode.hedera.com"


class FakeResponse:
    def __init__(self, payload: dict[str, Any], status: int = 200) -> None:
        self.payload = payload
        self.status = status

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self) -> bytes:
        return json.dumps(self.payload).encode("utf-8")


def message_document(material: Any, message_bytes: bytes | None = None) -> dict[str, Any]:
    return {
        "consensus_timestamp": CONSENSUS,
        "message": base64.b64encode(message_bytes if message_bytes is not None else material.envelope_bytes).decode("ascii"),
        "payer_account_id": "0.0.100",
        "running_hash": base64.b64encode(b"hash").decode("ascii"),
        "running_hash_version": 2,
        "sequence_number": SEQUENCE,
        "topic_id": TOPIC_ID,
    }


def make_verifier(
    responses: list[Any],
    *,
    max_attempts: int = 3,
    sleeps: list[float] | None = None,
) -> tuple[MirrorNodeVerifier, list[str]]:
    calls: list[str] = []
    sleeps = sleeps if sleeps is not None else []
    iterator = iter(responses)

    def urlopen(request: Any, timeout: float) -> FakeResponse:
        calls.append(request.full_url)
        response = next(iterator)
        if isinstance(response, Exception):
            raise response
        return response

    verifier = MirrorNodeVerifier(
        BASE_URL,
        max_attempts=max_attempts,
        timeout_seconds=1,
        retry_delays=(0, 0, 0, 0),
        sleep_func=lambda seconds: sleeps.append(seconds),
        urlopen_func=urlopen,
    )
    return verifier, calls


def verify_args(material: Any) -> dict[str, Any]:
    return {
        "topic_id": TOPIC_ID,
        "sequence_number": SEQUENCE,
        "incident_id": "SYN-INC-MIRROR",
        "expected_payload_hash": material.payload_hash,
        "incident": material.payload,
        "expected_envelope_bytes": material.envelope_bytes,
    }


class MirrorVerificationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.material = canonical_incident(INCIDENT)

    def test_valid_matching_message_verifies_and_preserves_timestamp(self) -> None:
        verifier, calls = make_verifier([FakeResponse(message_document(self.material))])
        result = verifier.verify(**verify_args(self.material))
        self.assertTrue(result.verified)
        self.assertEqual(result.status, STATUS_VERIFIED)
        self.assertEqual(result.consensus_timestamp, CONSENSUS)
        self.assertEqual(
            calls,
            [f"{BASE_URL}/api/v1/topics/{TOPIC_ID}/messages/{SEQUENCE}"],
        )

    def test_mismatched_anchored_hash_is_rejected(self) -> None:
        document = message_document(self.material)
        envelope = dict(self.material.envelope)
        envelope["payload_hash"] = "b" * 64
        document["message"] = base64.b64encode(json.dumps(envelope, separators=(",", ":")).encode()).decode()
        verifier, _ = make_verifier([FakeResponse(document)])
        result = verifier.verify(**verify_args(self.material))
        self.assertEqual(result.status, STATUS_MISMATCH)
        self.assertFalse(result.verified)
        self.assertIsNone(result.consensus_timestamp)

    def test_invalid_base64_is_rejected(self) -> None:
        document = message_document(self.material)
        document["message"] = "!!!not-base64!!!"
        verifier, _ = make_verifier([FakeResponse(document)])
        result = verifier.verify(**verify_args(self.material))
        self.assertEqual(result.status, "failed")
        self.assertFalse(result.verified)

    def test_wrong_topic_or_sequence_is_rejected(self) -> None:
        for field, value in (("topic_id", "0.0.9999"), ("sequence_number", 10)):
            with self.subTest(field=field):
                document = message_document(self.material)
                document[field] = value
                verifier, _ = make_verifier([FakeResponse(document)])
                result = verifier.verify(**verify_args(self.material))
                self.assertEqual(result.status, STATUS_MISMATCH)

    def test_temporary_404_then_success_recovers(self) -> None:
        error = urllib.error.HTTPError("url", 404, "Not Found", {}, io.BytesIO())
        verifier, calls = make_verifier([error, FakeResponse(message_document(self.material))])
        result = verifier.verify(**verify_args(self.material))
        self.assertEqual(result.status, STATUS_VERIFIED)
        self.assertEqual(len(calls), 2)

    def test_timeout_exhaustion_is_pending_not_mismatch(self) -> None:
        responses = [TimeoutError("timed out")] * 3
        verifier, _ = make_verifier(responses, max_attempts=3)
        result = verifier.verify(**verify_args(self.material))
        self.assertEqual(result.status, "pending")
        self.assertFalse(result.verified)
        self.assertEqual(len(result.to_dict()), 6)

    def test_retry_limit_is_respected(self) -> None:
        error = urllib.error.HTTPError("url", 429, "Too Many Requests", {}, io.BytesIO())
        verifier, calls = make_verifier([error] * 5, max_attempts=2)
        result = verifier.verify(**verify_args(self.material))
        self.assertEqual(result.status, "pending")
        self.assertEqual(len(calls), 2)

    def test_verification_only_never_publishes(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        store_path = Path(tmp.name) / "e.json"
        adapter = TestnetHCSAdapter(
            config=TestnetConfig(
                account_id="0.0.100",
                private_key="unused",
                topic_id=TOPIC_ID,
                mirror_node_url=BASE_URL,
            ),
            sdk_factory=lambda: (_ for _ in ()).throw(AssertionError("SDK loaded")),
        )
        with mock.patch.object(
            adapter,
            "submit",
            side_effect=AssertionError("verification published a transaction"),
        ):
            service = HCSEvidenceService(store=EvidenceStore(store_path), testnet_adapter=adapter)
            simulated = service.create_offline_evidence(INCIDENT)
            self.assertEqual(simulated.verification_status, "simulated")

        real_record = simulated.with_changes(
            transaction_id="0.0.100@1.0",
            topic_id=TOPIC_ID,
            sequence_number=SEQUENCE,
            submitted_bytes_sha256=self.material.envelope_sha256,
            verification_status=STATUS_SUBMITTED,
            source="hedera_testnet",
        )
        service.store.upsert(real_record)
        verifier, _ = make_verifier([FakeResponse(message_document(self.material))])
        service.verifier = verifier
        result = service.verify_existing("SYN-INC-MIRROR")
        self.assertEqual(result.verification_status, STATUS_VERIFIED)
        self.assertEqual(result.consensus_timestamp, CONSENSUS)


if __name__ == "__main__":
    unittest.main()
