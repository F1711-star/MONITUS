"""Sprint 03 integration contract tests (no credentials, no network writes)."""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from hedera_hcs import (
    EVIDENCE_RECORD_SCHEMA_VERSION,
    PUBLIC_EVIDENCE_FIELDS,
    STATUS_FAILED,
    STATUS_MISMATCH,
    STATUS_PENDING,
    STATUS_SIMULATED,
    STATUS_SUBMITTED,
    STATUS_VERIFIED,
    CanonicalEvidenceError,
    EvidenceContractError,
    EvidenceQuery,
    EvidenceQueryError,
    EvidenceRecord,
    HCSEvidenceService,
    PublicEvidenceRecord,
    build_evidence_query,
    canonical_incident,
    canonical_json_bytes,
    derive_incident_id,
    query_from_canonical_payload,
)
from hedera_hcs.mirror import MirrorNodeVerifier
from hedera_hcs.persistence import EvidenceOverwriteError, EvidenceStore
from hedera_hcs.portable import (
    DEFAULT_PROOF_PATH,
    PublicProofError,
    load_public_proof,
    reverify_public_proof,
    resolve_proof_path,
)
from hedera_hcs.testnet import AuthorizationError, SubmissionResult, TestnetConfig

from ai_service.alert_verifier import AlertVerifier
from ai_service.anomaly_detector import AnomalyDetector
from ai_service.regional_detector import RegionalDetector

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TOPIC_ID = "0.0.4321"
TX_ID = "0.0.100@1764400000.000000000"
CONSENSUS = "1764400000.123456789"

INCIDENT_A = {
    "incident_id": "SYN-INC-SPRINT03-A",
    "incident_date": "2026-11-29",
    "scenario": "regional_outbreak",
    "signal_status": "REGIONAL_SIGNAL_REQUIRES_REVIEW",
    "supporting_hospitals": ["SYN-HOSP-A", "SYN-HOSP-B"],
}

ASSESSMENT = {
    "date": "2024-03-18",
    "status": "REGIONAL_SIGNAL_REQUIRES_REVIEW",
    "supporting_hospitals": ["HOSP_SOU", "HOSP_TUN"],
    "num_supporting_sites": 2,
    "explanation": "synthetic regional signal",
    "evidence_dates": ["2024-03-17", "2024-03-18"],
    "checks_passed": ["no_duplicates", "persistence_check"],
    "checks_failed": [],
    "data_quality_warnings": [],
}


def make_store(tmp: tempfile.TemporaryDirectory, name: str = "evidence.json") -> EvidenceStore:
    return EvidenceStore(Path(tmp.name) / name)


def real_record(
    material: object,
    *,
    version: int = 1,
    status: str = STATUS_SUBMITTED,
    consensus: str | None = None,
) -> EvidenceRecord:
    payload = material.payload  # type: ignore[attr-defined]
    return EvidenceRecord(
        transaction_id=TX_ID,
        topic_id=TOPIC_ID,
        sequence_number=version,
        consensus_timestamp=consensus,
        payload_hash=material.payload_hash,  # type: ignore[attr-defined]
        verification_status=status,
        source="hedera_testnet",
        incident_id=payload["incident_id"],
        evidence_version=version,
        envelope=dict(material.envelope),  # type: ignore[attr-defined]
        envelope_sha256=material.envelope_sha256,  # type: ignore[attr-defined]
        submitted_bytes_sha256=material.envelope_sha256,  # type: ignore[attr-defined]
        retrieved_bytes_sha256=(
            material.envelope_sha256 if status == STATUS_VERIFIED else None  # type: ignore[attr-defined]
        ),
        upstream_evidence_hash=material.upstream_evidence_hash,  # type: ignore[attr-defined]
        canonical_payload=payload,
        network="testnet",
        assessment_date=payload["incident_date"],
        scenario=payload["scenario"],
        verified_at="2026-11-29T12:00:00Z" if status == STATUS_VERIFIED else None,
    )


class FakeResponse:
    def __init__(self, payload: dict[str, object]) -> None:
        self.payload = payload
        self.status = 200

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self) -> bytes:
        return json.dumps(self.payload).encode("utf-8")


class CountingAdapter:
    def __init__(self) -> None:
        self.config = TestnetConfig(
            account_id="0.0.100",
            private_key="unused",
            private_key_type="ed25519",
            topic_id=TOPIC_ID,
        )
        self.calls = 0
        self._lock = threading.Lock()

    def submit(self, message: bytes, **kwargs: object) -> SubmissionResult:
        with self._lock:
            self.calls += 1
        return SubmissionResult(
            status="submitted",
            transaction_id=TX_ID,
            topic_id=TOPIC_ID,
            sequence_number=1,
        )


class StableIdentityTests(unittest.TestCase):
    def test_two_scenarios_on_same_date_are_isolated(self) -> None:
        first = build_evidence_query(ASSESSMENT, scenario="regional_outbreak")
        second = build_evidence_query(ASSESSMENT, scenario="reporting_error")
        self.assertEqual(first.assessment_date, second.assessment_date)
        self.assertNotEqual(first.incident_id, second.incident_id)
        self.assertNotEqual(first.payload_hash, second.payload_hash)

    def test_two_incidents_same_date_and_scenario_are_distinct(self) -> None:
        # The current engine emits one assessment per scenario/date. If a future
        # source emits two, it must supply stable assessment_id discriminators.
        other = dict(ASSESSMENT, explanation="second synthetic regional signal")
        first = build_evidence_query(
            ASSESSMENT, scenario="regional_outbreak", assessment_id="SYN-ASSESSMENT-A"
        )
        second = build_evidence_query(
            other, scenario="regional_outbreak", assessment_id="SYN-ASSESSMENT-B"
        )
        self.assertNotEqual(first.incident_id, second.incident_id)
        self.assertNotEqual(first.payload_hash, second.payload_hash)

    def test_stable_identity_across_process_restarts(self) -> None:
        script = (
            "import json; from hedera_hcs import build_evidence_query; "
            f"a=json.loads({json.dumps(json.dumps(ASSESSMENT))}); "
            "q=build_evidence_query(a, scenario='regional_outbreak'); "
            "print(json.dumps(q.to_dict(), sort_keys=True))"
        )
        env = dict(os.environ)
        env["PYTHONPATH"] = str(PROJECT_ROOT)
        outputs = [
            subprocess.check_output([sys.executable, "-c", script], env=env, text=True).strip()
            for _ in range(2)
        ]
        self.assertEqual(outputs[0], outputs[1])
        self.assertEqual(json.loads(outputs[0]), build_evidence_query(ASSESSMENT, scenario="regional_outbreak").to_dict())

    def test_hash_is_stable_under_equivalent_field_ordering(self) -> None:
        reordered = {
            "data_quality_warnings": [],
            "checks_failed": [],
            "checks_passed": ["no_duplicates", "persistence_check"],
            "evidence_dates": ["2024-03-17", "2024-03-18"],
            "explanation": "synthetic regional signal",
            "num_supporting_sites": 2,
            "supporting_hospitals": ["HOSP_TUN", "HOSP_SOU"],
            "status": "REGIONAL_SIGNAL_REQUIRES_REVIEW",
            "date": "2024-03-18",
        }
        self.assertEqual(
            build_evidence_query(ASSESSMENT, scenario="regional_outbreak"),
            build_evidence_query(reordered, scenario="regional_outbreak"),
        )

    def test_explicit_incident_id_overrides_derivation_but_version_differs(self) -> None:
        changed = dict(
            ASSESSMENT,
            status="ISOLATED_ANOMALY",
            supporting_hospitals=["HOSP_TUN"],
            num_supporting_sites=1,
        )
        first = build_evidence_query(
            ASSESSMENT, scenario="regional_outbreak", incident_id="SYN-INC-FIXED"
        )
        second = build_evidence_query(
            changed, scenario="regional_outbreak", incident_id="SYN-INC-FIXED"
        )
        self.assertEqual(first.incident_id, second.incident_id)
        self.assertNotEqual(first.payload_hash, second.payload_hash)

    def test_derived_identity_is_not_date_only(self) -> None:
        derived = derive_incident_id(ASSESSMENT, scenario="regional_outbreak")
        self.assertTrue(derived.startswith("INC-"))
        self.assertNotIn(ASSESSMENT["date"].replace("-", ""), derived)
        self.assertEqual(derived, derive_incident_id(dict(ASSESSMENT), scenario="regional_outbreak"))

    def test_query_rejects_incomplete_identity(self) -> None:
        query = build_evidence_query(ASSESSMENT, scenario="regional_outbreak")
        with self.assertRaises(EvidenceQueryError):
            EvidenceQuery(query.assessment_date, query.scenario, "", query.payload_hash)
        with self.assertRaises(EvidenceQueryError):
            EvidenceQuery(query.assessment_date, query.scenario, query.incident_id, "abc")

    def test_query_rejects_unhashable_scenario(self) -> None:
        query = build_evidence_query(ASSESSMENT, scenario="regional_outbreak")
        with self.assertRaises(EvidenceQueryError):
            EvidenceQuery(query.assessment_date, [], query.incident_id, query.payload_hash)


class RecordSelectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = make_store(self.tmp)
        self.service = HCSEvidenceService(store=self.store, proof_path=DEFAULT_PROOF_PATH)
        self.material = canonical_incident(INCIDENT_A)
        self.query = EvidenceQuery(
            assessment_date=INCIDENT_A["incident_date"],
            scenario=INCIDENT_A["scenario"],
            incident_id=INCIDENT_A["incident_id"],
            payload_hash=self.material.payload_hash,
        )

    def test_historical_verified_cannot_verify_new_assessment(self) -> None:
        proof = load_public_proof()
        self.assertIsNotNone(self.service.get_matching_evidence(proof.query))
        new_query = build_evidence_query(ASSESSMENT, scenario="regional_outbreak")
        self.assertIsNone(self.service.get_matching_evidence(new_query))

    def test_different_scenario_cannot_retrieve_another_scenario(self) -> None:
        self.store.upsert(real_record(self.material))
        wrong = EvidenceQuery(
            assessment_date=self.query.assessment_date,
            scenario="reporting_error",
            incident_id=self.query.incident_id,
            payload_hash=self.query.payload_hash,
        )
        self.assertIsNone(self.service.get_matching_evidence(wrong))

    def test_offline_and_genuine_evidence_coexist_with_genuine_priority(self) -> None:
        self.service.create_offline_evidence(INCIDENT_A)
        self.store.upsert(real_record(self.material, version=2))
        record = self.service.get_matching_evidence(self.query)
        self.assertIsNotNone(record)
        self.assertEqual(record.source, "hedera_testnet")

    def test_later_offline_cannot_replace_genuine_evidence(self) -> None:
        self.store.upsert(real_record(self.material, version=1))
        self.service.create_offline_evidence(INCIDENT_A)
        self.service.create_offline_evidence(INCIDENT_A)
        self.assertEqual(len(self.store.list_records()), 3)
        record = self.service.get_matching_evidence(self.query)
        self.assertIsNotNone(record)
        self.assertEqual(record.source, "hedera_testnet")

    def test_later_authoritative_mismatch_is_visible(self) -> None:
        self.store.upsert(real_record(self.material, version=1, status=STATUS_VERIFIED, consensus=CONSENSUS))
        self.store.upsert(real_record(self.material, version=2, status=STATUS_MISMATCH))
        record = self.service.get_matching_evidence(self.query)
        self.assertIsNotNone(record)
        self.assertEqual(record.verification_status, STATUS_MISMATCH)

    def test_missing_exact_match_returns_none(self) -> None:
        wrong_hash = self.query.__class__(
            self.query.assessment_date,
            self.query.scenario,
            self.query.incident_id,
            "b" * 64,
        )
        self.assertIsNone(self.service.get_matching_evidence(wrong_hash))
        wrong_id = build_evidence_query(ASSESSMENT, scenario="regional_outbreak")
        self.assertIsNone(self.service.get_matching_evidence(wrong_id))

    def test_incorrect_identity_and_hash_are_rejected(self) -> None:
        self.store.upsert(real_record(self.material))
        for query in (
            EvidenceQuery(self.query.assessment_date, self.query.scenario, "SYN-INC-OTHER", self.query.payload_hash),
            EvidenceQuery(self.query.assessment_date, self.query.scenario, self.query.incident_id, "c" * 64),
            EvidenceQuery("2024-03-18", self.query.scenario, self.query.incident_id, self.query.payload_hash),
        ):
            with self.subTest(query=query):
                self.assertIsNone(self.service.get_matching_evidence(query))

    def test_historical_verified_at_is_preserved_during_pending_recheck(self) -> None:
        verified = real_record(self.material, status=STATUS_VERIFIED, consensus=CONSENSUS)
        self.store.upsert(verified)
        pending = verified.with_changes(
            verification_status=STATUS_SUBMITTED,
            consensus_timestamp=None,
            last_error="Mirror Node indexing delay",
        )
        self.store.upsert(pending)
        record = self.service.get_matching_evidence(self.query)
        self.assertIsNotNone(record)
        self.assertEqual(record.verification_status, STATUS_SUBMITTED)
        self.assertEqual(record.verified_at, "2026-11-29T12:00:00Z")


class ReadOnlyProviderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_provider_makes_no_network_or_store_writes(self) -> None:
        service = HCSEvidenceService(store=make_store(self.tmp), proof_path=DEFAULT_PROOF_PATH)
        query = load_public_proof().query
        with mock.patch.object(EvidenceStore, "_write_unlocked", side_effect=AssertionError("write")), mock.patch(
            "urllib.request.urlopen", side_effect=AssertionError("network")
        ), mock.patch.dict(sys.modules, {"hiero_sdk_python": None}):
            record = service.get_matching_evidence(query)
        self.assertIsNotNone(record)
        self.assertEqual(record.verification_status, STATUS_VERIFIED)

    def test_corrupt_legacy_store_is_ignored_without_rewrite(self) -> None:
        store_path = Path(self.tmp.name) / "legacy.json"
        legacy = {
            "schema_version": "monitus.evidence.store.v1",
            "records": [
                {
                    "transaction_id": None,
                    "topic_id": None,
                    "sequence_number": None,
                    "consensus_timestamp": None,
                    "payload_hash": "a" * 64,
                    "verification_status": STATUS_SIMULATED,
                    "source": "offline_simulation",
                    "incident_id": "SYN-INC-LEGACY",
                    "canonical_payload": {"unexpected": "old schema"},
                }
            ],
        }
        store_path.write_text(json.dumps(legacy), encoding="utf-8")
        before = store_path.read_bytes()
        service = HCSEvidenceService(store=EvidenceStore(store_path), proof_path=DEFAULT_PROOF_PATH)
        record = service.get_matching_evidence(load_public_proof().query)
        self.assertIsNotNone(record)
        self.assertEqual(record.verification_status, STATUS_VERIFIED)
        self.assertEqual(store_path.read_bytes(), before)

    def test_unhashable_corrupt_store_values_are_ignored_without_rewrite(self) -> None:
        for field, value in (("verification_status", []), ("source", {})):
            with self.subTest(field=field):
                store_path = Path(self.tmp.name) / f"unhashable-{field}.json"
                legacy = {
                    "schema_version": "monitus.evidence.store.v1",
                    "records": [
                        {
                            "transaction_id": None,
                            "topic_id": None,
                            "sequence_number": None,
                            "consensus_timestamp": None,
                            "payload_hash": "a" * 64,
                            "verification_status": STATUS_SIMULATED,
                            "source": "offline_simulation",
                            "incident_id": "SYN-INC-LEGACY",
                            "canonical_payload": {"unexpected": "old schema"},
                            field: value,
                        }
                    ],
                }
                store_path.write_text(json.dumps(legacy), encoding="utf-8")
                before = store_path.read_bytes()
                service = HCSEvidenceService(
                    store=EvidenceStore(store_path), proof_path=DEFAULT_PROOF_PATH
                )
                record = service.get_matching_evidence(load_public_proof().query)
                self.assertIsNotNone(record)
                self.assertEqual(record.verification_status, STATUS_VERIFIED)
                self.assertEqual(store_path.read_bytes(), before)

    def test_malformed_store_payload_types_are_ignored_without_rewrite(self) -> None:
        variants = (
            (
                "bad-verified-at",
                {
                    "verification_status": STATUS_SUBMITTED,
                    "source": "hedera_testnet",
                    "network": "testnet",
                    "verified_at": 123,
                    "canonical_payload": {"unexpected": "old schema"},
                },
            ),
            (
                "bad-canonical-payload",
                {
                    "verification_status": STATUS_SIMULATED,
                    "source": "offline_simulation",
                    "canonical_payload": ["bad"],
                },
            ),
            (
                "bad-scenario",
                {
                    "verification_status": STATUS_SIMULATED,
                    "source": "offline_simulation",
                    "canonical_payload": {
                        "schema_version": "monitus.incident.v1",
                        "incident_id": "SYN-INC-LEGACY",
                        "incident_date": "2026-11-29",
                        "scenario": [],
                        "signal_status": "REGIONAL_SIGNAL_REQUIRES_REVIEW",
                        "supporting_hospitals": ["SYN-HOSP-A"],
                    },
                },
            ),
        )
        for name, changes in variants:
            with self.subTest(name=name):
                store_path = Path(self.tmp.name) / f"{name}.json"
                record = {
                    "transaction_id": None,
                    "topic_id": None,
                    "sequence_number": None,
                    "consensus_timestamp": None,
                    "payload_hash": "a" * 64,
                    "incident_id": "SYN-INC-LEGACY",
                }
                record.update(changes)
                store_path.write_text(
                    json.dumps(
                        {
                            "schema_version": "monitus.evidence.store.v1",
                            "records": [record],
                        }
                    ),
                    encoding="utf-8",
                )
                before = store_path.read_bytes()
                service = HCSEvidenceService(
                    store=EvidenceStore(store_path), proof_path=DEFAULT_PROOF_PATH
                )
                result = service.get_matching_evidence(load_public_proof().query)
                self.assertIsNotNone(result)
                self.assertEqual(result.verification_status, STATUS_VERIFIED)
                self.assertEqual(store_path.read_bytes(), before)

    def test_proof_loader_contract_error_returns_none(self) -> None:
        service = HCSEvidenceService(store=make_store(self.tmp), proof_path=DEFAULT_PROOF_PATH)
        query = load_public_proof().query
        with mock.patch(
            "hedera_hcs.portable.load_public_proof",
            side_effect=CanonicalEvidenceError("invalid canonical proof"),
        ):
            self.assertIsNone(service.get_matching_evidence(query))

    def test_invalid_status_or_network_cannot_become_verified(self) -> None:
        material = canonical_incident(INCIDENT_A)
        base = {
            "transaction_id": TX_ID,
            "topic_id": TOPIC_ID,
            "sequence_number": 1,
            "consensus_timestamp": CONSENSUS,
            "payload_hash": material.payload_hash,
            "source": "hedera_testnet",
            "incident_id": INCIDENT_A["incident_id"],
            "envelope": dict(material.envelope),
            "envelope_sha256": material.envelope_sha256,
            "submitted_bytes_sha256": material.envelope_sha256,
            "canonical_payload": material.payload,
            "network": "testnet",
        }
        for changes in (
            {"verification_status": "definitely_verified"},
            {"verification_status": STATUS_VERIFIED, "source": "offline_simulation"},
            {"verification_status": STATUS_VERIFIED, "network": "mainnet"},
        ):
            with self.subTest(changes=changes), self.assertRaises(EvidenceContractError):
                EvidenceRecord(**dict(base, **changes))

    def test_verified_requires_complete_genuine_metadata(self) -> None:
        material = canonical_incident(INCIDENT_A)
        record = real_record(material, status=STATUS_VERIFIED, consensus=CONSENSUS)
        with self.assertRaises(EvidenceContractError):
            record.with_changes(consensus_timestamp=None)

    def test_offline_public_record_has_only_simulated_metadata(self) -> None:
        service = HCSEvidenceService(store=make_store(self.tmp), proof_path=DEFAULT_PROOF_PATH)
        record = service.create_offline_evidence(INCIDENT_A)
        public = record.to_public_dict()
        for name in (
            "network",
            "transaction_id",
            "topic_id",
            "sequence_number",
            "consensus_timestamp",
            "explorer_url",
            "mirror_node_url",
            "verified_at",
        ):
            self.assertIsNone(public[name], name)
        self.assertEqual(public["source"], "offline_simulation")
        self.assertEqual(public["verification_status"], STATUS_SIMULATED)


class PersistentFailureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.material = canonical_incident(INCIDENT_A)
        self.store = make_store(self.tmp)
        self.store.upsert(real_record(self.material, status=STATUS_SUBMITTED))

    @staticmethod
    def failed_result() -> SimpleNamespace:
        return SimpleNamespace(
            status=STATUS_FAILED,
            verified=False,
            reason="definitive mirror failure",
            consensus_timestamp=None,
            retrieved_bytes=None,
        )

    def test_failed_mirror_verification_is_persisted_as_failed(self) -> None:
        verifier = SimpleNamespace(verify=lambda **kwargs: self.failed_result())
        service = HCSEvidenceService(
            store=self.store, verifier=verifier, proof_path=DEFAULT_PROOF_PATH
        )
        updated = service.verify_existing(
            INCIDENT_A["incident_id"], self.material.payload_hash
        )
        stored = self.store.get_exact(INCIDENT_A["incident_id"], self.material.payload_hash)
        self.assertEqual(updated.verification_status, STATUS_FAILED)
        self.assertIsNotNone(stored)
        self.assertEqual(stored.verification_status, STATUS_FAILED)
        self.assertIn("definitive mirror failure", stored.last_error or "")

    def test_failed_mirror_recovery_is_persisted_as_failed(self) -> None:
        adapter = SimpleNamespace(
            get_receipt=lambda transaction_id: SimpleNamespace(
                status="SUCCESS",
                transaction_id=transaction_id,
                topic_id=TOPIC_ID,
                sequence_number=1,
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
            verify=lambda **kwargs: self.failed_result(),
        )
        service = HCSEvidenceService(
            store=self.store,
            testnet_adapter=adapter,
            verifier=verifier,
            proof_path=DEFAULT_PROOF_PATH,
        )
        updated = service.recover_existing(
            INCIDENT_A["incident_id"], self.material.payload_hash
        )
        stored = self.store.get_exact(INCIDENT_A["incident_id"], self.material.payload_hash)
        self.assertEqual(updated.verification_status, STATUS_FAILED)
        self.assertIsNotNone(stored)
        self.assertEqual(stored.verification_status, STATUS_FAILED)
        self.assertIn("definitive mirror failure", stored.last_error or "")


class DuplicateProtectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = make_store(self.tmp)
        self.adapter = CountingAdapter()
        self.service = HCSEvidenceService(store=self.store, testnet_adapter=self.adapter, proof_path=DEFAULT_PROOF_PATH)

    def test_concurrent_duplicate_attempts_are_prevented(self) -> None:
        from hedera_hcs import DuplicateSubmissionError

        outcomes: list[EvidenceRecord | DuplicateSubmissionError] = []

        def attempt(_: int) -> None:
            try:
                outcomes.append(self.service.submit_testnet(INCIDENT_A, allow_writes=True))
            except DuplicateSubmissionError as exc:
                outcomes.append(exc)

        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(attempt, range(2)))
        self.assertEqual(self.adapter.calls, 1)
        self.assertEqual(len([r for r in outcomes if isinstance(r, EvidenceRecord)]), 1)
        self.assertEqual(len([r for r in outcomes if isinstance(r, DuplicateSubmissionError)]), 1)

    def test_unauthorized_execution_cannot_overwrite_verified_evidence(self) -> None:
        material = canonical_incident(INCIDENT_A)
        verified = real_record(material, status=STATUS_VERIFIED, consensus=CONSENSUS)
        self.store.upsert(verified)
        with self.assertRaises(AuthorizationError):
            self.service.submit_testnet(INCIDENT_A, allow_writes=False)
        self.assertEqual(self.store.get(material.payload["incident_id"], material.payload_hash), verified)

    def test_offline_import_cannot_overwrite_genuine_evidence(self) -> None:
        material = canonical_incident(INCIDENT_A)
        genuine = real_record(material)
        self.store.upsert(genuine)
        offline = self.service.create_offline_evidence(INCIDENT_A)
        with self.assertRaises(EvidenceOverwriteError):
            self.store.import_record(offline.with_changes(evidence_version=1))

    def test_logical_publication_key_blocks_identical_retry(self) -> None:
        material = canonical_incident(INCIDENT_A)
        self.assertTrue(
            self.store.has_logical_publication(
                "testnet", TOPIC_ID, INCIDENT_A["incident_id"], material.payload_hash
            )
            is False
        )
        self.store.upsert(real_record(material))
        self.assertTrue(
            self.store.has_logical_publication(
                "testnet", TOPIC_ID, INCIDENT_A["incident_id"], material.payload_hash
            )
        )


class PublicProofPortabilityTests(unittest.TestCase):
    def test_existing_v1_proof_recomputes_exact_hash(self) -> None:
        proof = load_public_proof()
        material = canonical_incident(proof.record.canonical_payload)
        self.assertEqual(
            material.payload_hash,
            "814052a9744f80e7ad848d613c476d6a505b24be55c1623dc2c2aff88c312611",
        )
        self.assertEqual(
            material.envelope_sha256,
            "409ce8a5f1f3f130778aa89db998d4fd900d19c96cd7ba2b88384016aee46d23",
        )
        self.assertEqual(proof.record.verification_status, STATUS_VERIFIED)

    def test_query_from_canonical_payload_recomputes_the_hash(self) -> None:
        proof = load_public_proof()
        self.assertEqual(query_from_canonical_payload(proof.record.canonical_payload), proof.query)

    def test_public_record_uses_exact_shared_schema(self) -> None:
        data = load_public_proof().record.to_public_dict()
        self.assertEqual(tuple(data), PUBLIC_EVIDENCE_FIELDS)
        self.assertEqual(data["schema_version"], EVIDENCE_RECORD_SCHEMA_VERSION)
        self.assertEqual(data["network"], "testnet")
        self.assertIsNone(data["explorer_url"])

    def test_modified_proof_is_rejected(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        payload = json.loads(DEFAULT_PROOF_PATH.read_text(encoding="utf-8"))
        payload["evidence"]["payload_hash"] = "b" * 64
        path = Path(tmp.name) / "modified.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        with self.assertRaises(PublicProofError):
            load_public_proof(path)

    def test_proof_is_readable_without_env_or_ignored_store(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with mock.patch.dict(os.environ, {}, clear=True):
            service = HCSEvidenceService(store=make_store(tmp), proof_path=DEFAULT_PROOF_PATH)
            record = service.get_matching_evidence(load_public_proof().query)
        self.assertIsNotNone(record)
        self.assertEqual(record.transaction_id, "0.0.10621505@1795960683.205219030")

    def test_cross_platform_path_arguments(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        target = Path(tmp.name) / "nested" / "proof.json"
        target.parent.mkdir(parents=True)
        target.write_text(DEFAULT_PROOF_PATH.read_text(encoding="utf-8"), encoding="utf-8")
        self.assertEqual(load_public_proof(target).record.payload_hash, load_public_proof(str(target)).record.payload_hash)
        self.assertEqual(resolve_proof_path().parts[-3:], ("docs", "evidence", "hedera-testnet-proof.json"))

    def test_explicit_mirror_reverification_is_read_only_and_succeeds(self) -> None:
        proof = load_public_proof()
        envelope_bytes = canonical_json_bytes(proof.record.envelope)
        encoded = base64.b64encode(envelope_bytes).decode("ascii")
        responses = [
            {
                "transactions": [
                    {
                        "transaction_id": "0.0.10621505-1795960683-205219030",
                        "name": "CONSENSUSSUBMITMESSAGE",
                        "result": "SUCCESS",
                        "consensus_timestamp": "1795960689.289430104",
                        "entity_id": "0.0.11662667",
                    }
                ]
            },
            {
                "messages": [
                    {
                        "topic_id": "0.0.11662667",
                        "consensus_timestamp": "1795960689.289430104",
                        "sequence_number": 1,
                        "message": encoded,
                    }
                ]
            },
            {
                "consensus_timestamp": "1795960689.289430104",
                "message": encoded,
                "sequence_number": 1,
                "topic_id": "0.0.11662667",
            },
        ]
        iterator = iter(responses)

        def urlopen(request: object, timeout: float) -> FakeResponse:
            return FakeResponse(next(iterator))

        verifier = MirrorNodeVerifier(
            "https://testnet.mirrornode.hedera.com",
            max_attempts=1,
            timeout_seconds=1,
            retry_delays=(0,),
            sleep_func=lambda _: None,
            urlopen_func=urlopen,
        )
        with mock.patch.object(EvidenceStore, "_write_unlocked", side_effect=AssertionError("write")):
            result = reverify_public_proof(proof, verifier=verifier)
        self.assertTrue(result.verified)
        self.assertEqual(result.status, STATUS_VERIFIED)
        self.assertIsNotNone(result.verified_at)

    def test_mirror_indexing_delay_remains_submitted(self) -> None:
        proof = load_public_proof()
        verifier = mock.Mock(spec=MirrorNodeVerifier)
        verifier.lookup_transaction.return_value = SimpleNamespace(
            found=False,
            consensus_timestamp=None,
            topic_id=None,
            result=None,
            name=None,
            reason="not indexed",
        )
        result = reverify_public_proof(proof, verifier=verifier)
        self.assertEqual(result.status, STATUS_SUBMITTED)
        self.assertFalse(result.verified)

    def test_live_verifier_statuses_map_to_persistent_states(self) -> None:
        proof = load_public_proof()
        expected = {
            STATUS_PENDING: STATUS_SUBMITTED,
            STATUS_FAILED: STATUS_FAILED,
            STATUS_MISMATCH: STATUS_MISMATCH,
        }
        for verifier_status, expected_status in expected.items():
            with self.subTest(verifier_status=verifier_status):
                verifier = mock.Mock(spec=MirrorNodeVerifier)
                verifier.lookup_transaction.return_value = SimpleNamespace(
                    found=True,
                    consensus_timestamp=proof.record.consensus_timestamp,
                    topic_id=proof.record.topic_id,
                    result="SUCCESS",
                    name="CONSENSUSSUBMITMESSAGE",
                    reason=None,
                )
                verifier.lookup_message_by_timestamp.return_value = SimpleNamespace(
                    found=True,
                    topic_id=proof.record.topic_id,
                    consensus_timestamp=proof.record.consensus_timestamp,
                    sequence_number=proof.record.sequence_number,
                    message_bytes=canonical_json_bytes(proof.record.envelope),
                    reason=None,
                )
                verifier.verify.return_value = SimpleNamespace(
                    status=verifier_status,
                    verified=False,
                    reason="synthetic verifier result",
                    consensus_timestamp=None,
                    retrieved_bytes=None,
                )
                result = reverify_public_proof(proof, verifier=verifier)
                self.assertEqual(result.status, expected_status)
                self.assertFalse(result.verified)


class CommandCenterCompatibilityTests(unittest.TestCase):
    def setUp(self) -> None:
        path = Path("data/synthetic/regional_outbreak.csv")
        individual = AnomalyDetector(window_size=21, threshold=3.5).analyze_file(path)
        reports = RegionalDetector(min_supporting_hospitals=2).corroborate(individual)
        self.assessments = AlertVerifier(
            persistence_days=2, persistence_window=3
        ).verify(reports, individual)

    def test_real_selectable_assessment_normalizes_without_invented_identity(self) -> None:
        assessment = self.assessments[1]
        normalized = HCSEvidenceService.normalize_assessment(
            assessment, scenario="regional_outbreak"
        )
        self.assertEqual(normalized.incident["incident_date"], "2024-03-18")
        self.assertIsNone(normalized.incident["upstream_evidence_hash"])
        self.assertEqual(normalized.incident["schema_version"], "monitus.incident.v2")
        for field in (
            "date",
            "status",
            "supporting_hospitals",
            "num_supporting_sites",
            "explanation",
            "evidence_dates",
            "checks_passed",
            "checks_failed",
            "data_quality_warnings",
        ):
            self.assertIn(field, normalized.anchored_fields)
        self.assertEqual(normalized.unanchored_fields, ())
        query = build_evidence_query(assessment, scenario="regional_outbreak")
        self.assertEqual(query.assessment_date, "2024-03-18")
        self.assertEqual(query.payload_hash, normalized.canonical.payload_hash)

    def test_real_assessment_does_not_match_historical_fixture(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        service = HCSEvidenceService(store=make_store(tmp), proof_path=DEFAULT_PROOF_PATH)
        assessment = self.assessments[1]
        query = build_evidence_query(assessment, scenario="regional_outbreak")
        self.assertIsNone(service.get_matching_evidence(query))


if __name__ == "__main__":
    unittest.main()
