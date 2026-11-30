#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Focused tests for portable Command Center proof discovery.

All proof artifacts in this file are synthetic temporary fixtures written to
``tempfile`` directories. No simulated proof is written under the genuine
repository proof filename, no credential is loaded, no network call is made
and no write or signing API is invoked.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

from demo.dashboard import (
    compute_scenario,
    ensure_default_evidence_provider,
    hedera_evidence_for_assessment,
    set_evidence_provider,
)
from demo.evidence_adapter import (
    EXPECTED_NETWORK,
    ReadOnlyHederaEvidenceProvider,
    evaluate_evidence_record,
)
from hedera_hcs import portable
from hedera_hcs.canonical import INCIDENT_V2_SCHEMA_VERSION, canonical_incident
from hedera_hcs.evidence import (
    EVIDENCE_RECORD_SCHEMA_VERSION,
    PROVENANCE_CAPTURED_HISTORICAL,
    PROVENANCE_UNVERIFIED_IMPORT,
    SOURCE_HEDERA_TESTNET,
    STATUS_PENDING,
)
from hedera_hcs.mirror import (
    MirrorNodeVerifier,
    MirrorVerificationResult,
    TimestampMessageResult,
    TransactionLookupResult,
)
from hedera_hcs.normalize import incident_from_assessment
from hedera_hcs.persistence import EvidenceStore
from hedera_hcs.portable import (
    DEFAULT_PROOF_PATH as ORIGINAL_DEFAULT_PROOF_PATH,
    PROOF_SCHEMA_VERSION,
)
from hedera_hcs.query import build_evidence_query, query_from_canonical_payload
from hedera_hcs.service import HCSEvidenceService
from hedera_hcs.testnet import TestnetConfig, TestnetHCSAdapter

SCENARIO = "regional_outbreak"
ASSESSMENT_DATE = "2024-03-18"
EXPECTED_INCIDENT_ID = "INC-62910CA8065DE496CA113941"
EXPECTED_PAYLOAD_HASH = (
    "5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617"
)
TX_ID = "0.0.10621505@1795960683.205219030"
MIRROR_TX_ID = "0.0.10621505-1795960683-205219030"
TOPIC_ID = "0.0.11662667"
CONSENSUS = "1795960689.289430104"


def reference_assessment() -> dict:
    return next(
        item
        for item in compute_scenario(SCENARIO)["assessments"]
        if item["date"] == ASSESSMENT_DATE
    )


def reference_query():
    return build_evidence_query(reference_assessment(), scenario=SCENARIO)


class _PublicRecord:
    def __init__(self, raw: dict) -> None:
        self._raw = dict(raw)

    def to_public_dict(self) -> dict:
        return dict(self._raw)


class _QueryService:
    """Read-only fake returning a query-derived synthetic public record."""

    def __init__(self, **overrides) -> None:
        self.overrides = overrides
        self.queries = []

    def get_matching_evidence(self, query):
        self.queries.append(query)
        record = {
            "schema_version": EVIDENCE_RECORD_SCHEMA_VERSION,
            "incident_id": query.incident_id,
            "assessment_date": query.assessment_date,
            "scenario": query.scenario,
            "payload_hash": query.payload_hash,
            "upstream_evidence_hash": None,
            "evidence_version": 1,
            "network": EXPECTED_NETWORK,
            "source": SOURCE_HEDERA_TESTNET,
            "verification_status": "submitted",
            "transaction_id": "SYNTHETIC-DISCOVERY-TX",
            "topic_id": "0.0.SYNTHETIC",
            "sequence_number": 1,
            "consensus_timestamp": "SYNTHETIC-TIME",
            "explorer_url": None,
            "mirror_node_url": None,
            "verified_at": None,
            "last_error": None,
            "canonical_schema_version": INCIDENT_V2_SCHEMA_VERSION,
            "verification_provenance": None,
        }
        record.update(self.overrides)
        return _PublicRecord(record)


class TestPortableProofDiscovery(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        set_evidence_provider(None)
        self.addCleanup(lambda: set_evidence_provider(None))

    def path(self, name: str) -> Path:
        return Path(self.tmp.name) / name

    @contextmanager
    def proof_paths(self, command=None, historical=None):
        command = command or self.path("missing-command-proof.json")
        historical = historical or self.path("missing-historical-proof.json")
        with mock.patch.object(
            portable, "COMMAND_CENTER_PROOF_PATH", command
        ), mock.patch.object(portable, "DEFAULT_PROOF_PATH", historical):
            yield command, historical

    def write_json(self, path: Path, document) -> None:
        path.write_text(json.dumps(document), encoding="utf-8")

    def canonical_v2(self, *, date=ASSESSMENT_DATE, scenario=SCENARIO, incident_id=None):
        normalized = incident_from_assessment(
            reference_assessment(), scenario=scenario
        )
        payload = dict(normalized.canonical.payload)
        if date != ASSESSMENT_DATE:
            payload["incident_date"] = date
        if scenario != SCENARIO:
            payload["scenario"] = scenario
        if incident_id is not None:
            payload["incident_id"] = incident_id
        return canonical_incident(payload)

    def synthetic_proof(self, material=None) -> dict:
        material = material or self.canonical_v2()
        evidence_hash = material.envelope_sha256
        return {
            "schema_version": PROOF_SCHEMA_VERSION,
            "network": "testnet",
            "status": "verified",
            "data_classification": "synthetic_non_identifying",
            "captured_date": "2026-11-30",
            "topic": {
                "topic_id": TOPIC_ID,
                "memo": "synthetic discovery fixture",
                "created_timestamp": CONSENSUS,
                "creation_transaction_id": TX_ID,
                "deleted": False,
                "admin_key_present": False,
                "submit_key_present": False,
                "publisher_scope": "synthetic fixture",
            },
            "account_check": {
                "account_id": "0.0.10621505",
                "balance_source": "synthetic_fixture",
                "writes_executed": False,
            },
            "evidence": {
                "incident_id": material.payload["incident_id"],
                "evidence_version": 1,
                "source": SOURCE_HEDERA_TESTNET,
                "verification_status": "verified",
                "transaction_id": TX_ID,
                "mirror_transaction_id": MIRROR_TX_ID,
                "topic_id": TOPIC_ID,
                "sequence_number": 1,
                "consensus_timestamp": CONSENSUS,
                "payload_hash": material.payload_hash,
                "envelope_sha256": evidence_hash,
                "submitted_bytes_sha256": evidence_hash,
                "retrieved_bytes_sha256": evidence_hash,
                "canonical_payload": material.payload,
                "hcs_envelope": material.envelope,
            },
            "independent_verification": {
                "method": "synthetic fixture; no network call",
                "transaction_lookup": {
                    "found": True,
                    "result": "SUCCESS",
                    "name": "CONSENSUSSUBMITMESSAGE",
                    "consensus_timestamp": CONSENSUS,
                    "topic_id": TOPIC_ID,
                },
                "timestamp_message_correlation": {
                    "found": True,
                    "topic_id": TOPIC_ID,
                    "consensus_timestamp": CONSENSUS,
                    "sequence_number": 1,
                    "retrieved_bytes_match_local_envelope": True,
                },
                "receipt_recovery": {
                    "performed": True,
                    "new_transaction_generated": False,
                    "status": "verified",
                },
                "fresh_process_reverification": {
                    "performed": True,
                    "status": "verified",
                },
                "verified_urls_checked_http_200": [
                    f"https://testnet.mirrornode.hedera.com/api/v1/topics/{TOPIC_ID}",
                    f"https://testnet.mirrornode.hedera.com/api/v1/transactions/{MIRROR_TX_ID}",
                ],
            },
            "scope_limits": ["Synthetic discovery fixture; not a publication."],
        }

    def service(self):
        return HCSEvidenceService(
            store=EvidenceStore(self.path("empty-evidence-store.json"))
        )

    def test_explicit_authentication_and_sticky_authoritative_mismatch(self):
        path = self.path("authentication-fixture.json")
        material = self.canonical_v2()
        self.write_json(path, self.synthetic_proof(material))
        query = reference_query()
        checker = mock.Mock(spec=MirrorNodeVerifier)
        checker.lookup_transaction.return_value = TransactionLookupResult(
            True, TX_ID, CONSENSUS, TOPIC_ID, "SUCCESS", "CONSENSUSSUBMITMESSAGE"
        )
        checker.lookup_message_by_timestamp.return_value = TimestampMessageResult(
            True, TOPIC_ID, CONSENSUS, 1, material.envelope_bytes
        )
        checker.verify.return_value = MirrorVerificationResult(
            "verified", True, TOPIC_ID, 1, CONSENSUS, retrieved_bytes=material.envelope_bytes
        )
        provider = ReadOnlyHederaEvidenceProvider(self.service())

        with self.proof_paths(command=path), mock.patch.object(
            portable, "MirrorNodeVerifier", return_value=checker
        ) as mirror:
            raw = provider.lookup_query(query)
            self.assertTrue(provider.can_reverify(query, raw))
            self.assertEqual(evaluate_evidence_record(raw, query)["state"], "pending")
            other_query = build_evidence_query(reference_assessment(), scenario="normal")
            self.assertIsNone(provider.reverify(other_query))
            mirror.assert_not_called()

            verified = provider.reverify(query)
            result = evaluate_evidence_record(verified, query)
            self.assertTrue(result["is_verified"])
            self.assertEqual(result["provenance"], "live_reverification")
            self.assertIsNotNone(result["verified_at"])
            self.assertEqual(provider.lookup_query(query, refresh=True), verified)
            mirror.assert_called_once()

            checker.lookup_transaction.return_value = TransactionLookupResult(
                False, TX_ID, reason="Mirror Node unavailable"
            )
            unavailable = provider.reverify(query)
            self.assertEqual(evaluate_evidence_record(unavailable, query)["state"], "submitted")
            self.assertIsNone(unavailable["verified_at"])

            checker.lookup_transaction.return_value = TransactionLookupResult(
                True, TX_ID, CONSENSUS, TOPIC_ID, "SUCCESS", "CONSENSUSSUBMITMESSAGE"
            )
            checker.lookup_message_by_timestamp.return_value = TimestampMessageResult(
                True, TOPIC_ID, CONSENSUS, 1, b"conflicting authoritative bytes"
            )
            mismatch = provider.reverify(query)
            self.assertEqual(evaluate_evidence_record(mismatch, query)["state"], "mismatch")
            self.assertIsNone(mismatch["verified_at"])
            checker.lookup_transaction.return_value = TransactionLookupResult(
                False, TX_ID, reason="Mirror Node unavailable"
            )
            self.assertEqual(provider.reverify(query), mismatch)
            self.assertEqual(provider.lookup_query(query, refresh=True), mismatch)
            checker.verify.assert_called_once()

    def test_01_expected_portable_proof_path_is_discovered(self):
        proof_path = self.path("command-center-fixture.json")
        self.write_json(proof_path, self.synthetic_proof())
        with self.proof_paths(command=proof_path):
            record = self.service().get_matching_evidence(reference_query())
        self.assertIsNotNone(record)
        self.assertEqual(record.incident_id, EXPECTED_INCIDENT_ID)
        self.assertEqual(record.payload_hash, EXPECTED_PAYLOAD_HASH)
        self.assertEqual(record.assessment_date, ASSESSMENT_DATE)
        self.assertEqual(record.scenario, SCENARIO)

    def test_02_missing_proof_file_returns_no_evidence(self):
        with self.proof_paths():
            self.assertIsNone(self.service().get_matching_evidence(reference_query()))

    def test_03_malformed_json_is_ignored_safely(self):
        proof_path = self.path("malformed-fixture.json")
        proof_path.write_text("{", encoding="utf-8")
        with self.proof_paths(command=proof_path):
            self.assertIsNone(self.service().get_matching_evidence(reference_query()))

    def test_04_unsupported_schema_is_ignored_safely(self):
        proof_path = self.path("schema-fixture.json")
        document = self.synthetic_proof()
        document["schema_version"] = "unsupported.proof.v9"
        self.write_json(proof_path, document)
        with self.proof_paths(command=proof_path):
            self.assertIsNone(self.service().get_matching_evidence(reference_query()))

    def test_05_wrong_assessment_date_is_not_matched(self):
        material = self.canonical_v2(date="2024-03-17")
        proof_path = self.path("wrong-date-fixture.json")
        self.write_json(proof_path, self.synthetic_proof(material))
        with self.proof_paths(command=proof_path):
            service = self.service()
            self.assertIsNone(service.get_matching_evidence(reference_query()))
            self.assertIsNotNone(
                service.get_matching_evidence(query_from_canonical_payload(material.payload))
            )

    def test_06_wrong_scenario_is_not_matched(self):
        material = self.canonical_v2(scenario="reporting_error")
        proof_path = self.path("wrong-scenario-fixture.json")
        self.write_json(proof_path, self.synthetic_proof(material))
        with self.proof_paths(command=proof_path):
            service = self.service()
            self.assertIsNone(service.get_matching_evidence(reference_query()))
            self.assertIsNotNone(
                service.get_matching_evidence(query_from_canonical_payload(material.payload))
            )

    def test_07_wrong_incident_id_is_not_matched(self):
        material = self.canonical_v2(incident_id="INC-WRONG-DISCOVERY")
        proof_path = self.path("wrong-incident-fixture.json")
        self.write_json(proof_path, self.synthetic_proof(material))
        with self.proof_paths(command=proof_path):
            service = self.service()
            self.assertIsNone(service.get_matching_evidence(reference_query()))
            self.assertIsNotNone(
                service.get_matching_evidence(query_from_canonical_payload(material.payload))
            )

    def test_08_wrong_payload_hash_is_ignored(self):
        proof_path = self.path("wrong-hash-fixture.json")
        document = self.synthetic_proof()
        document["evidence"]["payload_hash"] = "c" * 64
        self.write_json(proof_path, document)
        with self.proof_paths(command=proof_path):
            self.assertIsNone(self.service().get_matching_evidence(reference_query()))

    def test_09_wrong_network_is_ignored(self):
        proof_path = self.path("wrong-network-fixture.json")
        document = self.synthetic_proof()
        document["network"] = "mainnet"
        self.write_json(proof_path, document)
        with self.proof_paths(command=proof_path):
            self.assertIsNone(self.service().get_matching_evidence(reference_query()))

    def test_10_missing_verification_metadata_is_ignored(self):
        proof_path = self.path("missing-metadata-fixture.json")
        document = self.synthetic_proof()
        document["independent_verification"].pop("timestamp_message_correlation")
        self.write_json(proof_path, document)
        with self.proof_paths(command=proof_path):
            self.assertIsNone(self.service().get_matching_evidence(reference_query()))

    def test_11_internally_consistent_unauthenticated_proof_is_not_verified(self):
        proof_path = self.path("unauthenticated-fixture.json")
        self.write_json(proof_path, self.synthetic_proof())
        with self.proof_paths(command=proof_path):
            record = self.service().get_matching_evidence(reference_query())
        self.assertIsNotNone(record)
        self.assertEqual(record.verification_status, STATUS_PENDING)
        normalized = evaluate_evidence_record(record.to_dict(), reference_query())
        self.assertFalse(normalized["is_verified"])
        self.assertEqual(normalized["state"], "pending")

    def test_12_historical_v1_proof_remains_isolated(self):
        proof = portable.load_public_proof(ORIGINAL_DEFAULT_PROOF_PATH)
        with self.proof_paths(historical=ORIGINAL_DEFAULT_PROOF_PATH):
            service = self.service()
            self.assertIsNone(service.get_matching_evidence(reference_query()))
            historical = service.get_matching_evidence(proof.query)
        self.assertIsNotNone(historical)
        self.assertEqual(historical.incident_id, "SYN-INC-2026-11-29-REGIONAL-001")
        self.assertNotEqual(proof.query, reference_query())

    def test_13_provenance_is_not_promoted_by_path_or_hashes(self):
        proof_path = self.path("provenance-fixture.json")
        self.write_json(proof_path, self.synthetic_proof())
        with self.proof_paths(command=proof_path):
            record = self.service().get_matching_evidence(reference_query())
        self.assertEqual(record.verification_provenance, PROVENANCE_UNVERIFIED_IMPORT)
        normalized = evaluate_evidence_record(record.to_dict(), reference_query())
        self.assertEqual(normalized["provenance"], PROVENANCE_UNVERIFIED_IMPORT)
        self.assertFalse(normalized["is_verified"])

        historical = portable.load_public_proof(ORIGINAL_DEFAULT_PROOF_PATH)
        self.assertEqual(
            historical.record.verification_provenance,
            PROVENANCE_CAPTURED_HISTORICAL,
        )

    def test_14_credential_free_provider_initialization(self):
        with self.proof_paths(), mock.patch(
            "urllib.request.urlopen", side_effect=AssertionError("network call")
        ), mock.patch.object(
            TestnetConfig, "from_env", side_effect=AssertionError("credentials loaded")
        ), mock.patch.object(
            MirrorNodeVerifier,
            "lookup_transaction",
            side_effect=AssertionError("mirror lookup"),
        ), mock.patch.object(
            EvidenceStore, "get_exact", return_value=None
        ), mock.patch.object(
            EvidenceStore,
            "_write_unlocked",
            side_effect=AssertionError("store write"),
        ):
            provider = ReadOnlyHederaEvidenceProvider()
            self.assertIsNone(provider.lookup(reference_assessment(), SCENARIO))

    def test_15_startup_without_any_proof_file(self):
        with self.proof_paths(), mock.patch(
            "urllib.request.urlopen", side_effect=AssertionError("network call")
        ), mock.patch.object(
            TestnetConfig, "from_env", side_effect=AssertionError("credentials loaded")
        ), mock.patch.object(
            EvidenceStore, "get_exact", return_value=None
        ), mock.patch.object(
            EvidenceStore,
            "_write_unlocked",
            side_effect=AssertionError("store write"),
        ):
            set_evidence_provider(None)
            ensure_default_evidence_provider()
            self.assertIsNone(
                hedera_evidence_for_assessment(reference_assessment(), SCENARIO)
            )

    def test_16_cache_is_keyed_by_complete_query_and_network_is_fixed(self):
        service = _QueryService(network="mainnet")
        provider = ReadOnlyHederaEvidenceProvider(service=service)
        first = provider.lookup(reference_assessment(), SCENARIO)
        changed = dict(reference_assessment(), explanation="synthetic cache change")
        second = provider.lookup(changed, SCENARIO)
        self.assertEqual(len(service.queries), 2)
        self.assertNotEqual(first["payload_hash"], second["payload_hash"])
        for key in provider._cache:
            self.assertEqual(len(key), 4)
            self.assertTrue(all(isinstance(value, str) for value in key))
        normalized = evaluate_evidence_record(first, reference_query())
        self.assertEqual(normalized["state"], "mismatch")
        with self.assertRaises(ValueError):
            ReadOnlyHederaEvidenceProvider(service=service, network="mainnet")

    def test_17_refresh_sees_proof_after_it_becomes_available(self):
        proof_path = self.path("late-proof-fixture.json")
        with self.proof_paths(command=proof_path):
            provider = ReadOnlyHederaEvidenceProvider(service=self.service())
            self.assertIsNone(
                provider.lookup(reference_assessment(), SCENARIO, refresh=True)
            )
            self.write_json(proof_path, self.synthetic_proof())
            record = provider.lookup(reference_assessment(), SCENARIO, refresh=True)
            self.assertIsNotNone(record)
            self.assertEqual(record["incident_id"], EXPECTED_INCIDENT_ID)
            provider.refresh()
            self.assertEqual(provider._cache, {})

    def test_18_no_signing_or_write_operations_during_discovery(self):
        proof_path = self.path("no-write-fixture.json")
        self.write_json(proof_path, self.synthetic_proof())
        with self.proof_paths(command=proof_path), mock.patch(
            "urllib.request.urlopen", side_effect=AssertionError("network call")
        ), mock.patch.object(
            TestnetConfig, "from_env", side_effect=AssertionError("credentials loaded")
        ), mock.patch.object(
            TestnetHCSAdapter,
            "submit",
            side_effect=AssertionError("submit called"),
        ), mock.patch.object(
            TestnetHCSAdapter,
            "create_topic",
            side_effect=AssertionError("create_topic called"),
        ), mock.patch.object(
            MirrorNodeVerifier,
            "lookup_transaction",
            side_effect=AssertionError("mirror lookup called"),
        ), mock.patch.object(
            HCSEvidenceService,
            "submit_testnet",
            side_effect=AssertionError("submit_testnet called"),
        ), mock.patch.object(
            HCSEvidenceService,
            "create_offline_evidence",
            side_effect=AssertionError("create_offline_evidence called"),
        ), mock.patch.object(
            HCSEvidenceService,
            "verify_existing",
            side_effect=AssertionError("verify_existing called"),
        ), mock.patch.object(
            HCSEvidenceService,
            "recover_existing",
            side_effect=AssertionError("recover_existing called"),
        ), mock.patch.object(
            HCSEvidenceService,
            "reverify_public_proof",
            side_effect=AssertionError("reverify_public_proof called"),
        ), mock.patch.object(
            EvidenceStore,
            "_write_unlocked",
            side_effect=AssertionError("store write called"),
        ):
            set_evidence_provider(None)
            ensure_default_evidence_provider()
            raw = hedera_evidence_for_assessment(reference_assessment(), SCENARIO)
            refreshed = hedera_evidence_for_assessment(
                reference_assessment(), SCENARIO, refresh=True
            )
        self.assertIsNotNone(raw)
        self.assertIsNotNone(refreshed)
        self.assertEqual(raw["verification_status"], STATUS_PENDING)
        self.assertFalse(evaluate_evidence_record(raw, reference_query())["is_verified"])


if __name__ == "__main__":
    unittest.main()
