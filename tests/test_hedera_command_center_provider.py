#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Targeted Command Center consumer tests for the FIRAS Sprint 04 provider.

All records are synthetic. No golden fixture is used as an input, no credential
is loaded, no network call is made and no write or signing API is invoked.
"""

from __future__ import annotations

import unittest
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from demo.dashboard import (
    ensure_default_evidence_provider,
    hedera_evidence_for_assessment,
    normalize_evidence,
    set_evidence_provider,
)
from demo.evidence_adapter import (
    EXPECTED_NETWORK,
    ReadOnlyHederaEvidenceProvider,
    evaluate_evidence_record,
)
from demo.dashboard import compute_scenario
from hedera_hcs import persistence, portable
from hedera_hcs.canonical import INCIDENT_V2_SCHEMA_VERSION
from hedera_hcs.evidence import (
    EVIDENCE_RECORD_SCHEMA_VERSION,
    PROVENANCE_AUTHORITATIVE_MISMATCH,
    PROVENANCE_CAPTURED_HISTORICAL,
    PROVENANCE_LIVE,
    PROVENANCE_LIVE_UNVERIFIED,
    PROVENANCE_OFFLINE_PREPARED,
    PROVENANCE_UNVERIFIED_IMPORT,
    SOURCE_HEDERA_TESTNET,
    SOURCE_OFFLINE_SIMULATION,
)
from hedera_hcs.normalize import incident_from_assessment
from hedera_hcs.persistence import EvidenceStore
from hedera_hcs.portable import DEFAULT_PROOF_PATH, load_public_proof
from hedera_hcs.query import build_evidence_query
from hedera_hcs.service import HCSEvidenceService
from hedera_hcs.testnet import TestnetConfig, TestnetHCSAdapter

SCENARIO = "regional_outbreak"
ASSESSMENT_DATE = "2024-03-18"


def reference_assessment() -> dict:
    """Return the real assessment produced by the unchanged CHAHD pipeline."""
    return next(
        item
        for item in compute_scenario(SCENARIO)["assessments"]
        if item["date"] == ASSESSMENT_DATE
    )


def assessment_query(assessment=None, scenario: str = SCENARIO):
    return build_evidence_query(assessment or reference_assessment(), scenario=scenario)


def valid_record(status: str = "verified", **overrides) -> dict:
    """Build a complete synthetic public record for the exact reference query."""
    assessment = reference_assessment()
    query = assessment_query(assessment)
    provenance = {
        "verified": PROVENANCE_CAPTURED_HISTORICAL,
        "mismatch": PROVENANCE_AUTHORITATIVE_MISMATCH,
        "failed": PROVENANCE_LIVE_UNVERIFIED,
        "simulated": PROVENANCE_OFFLINE_PREPARED,
    }.get(status)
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
        "verification_status": status,
        "transaction_id": "SYNTHETIC-04C-TX",
        "topic_id": "0.0.SYNTHETIC",
        "sequence_number": 7,
        "consensus_timestamp": "1795960689.289430104",
        "explorer_url": None,
        "mirror_node_url": None,
        "verified_at": "2026-11-30T09:00:00Z" if status == "verified" else None,
        "last_error": None,
        "canonical_schema_version": INCIDENT_V2_SCHEMA_VERSION,
        "verification_provenance": provenance,
    }
    if status == "simulated":
        record["network"] = None
        record["source"] = SOURCE_OFFLINE_SIMULATION
    record.update(overrides)
    return record


class _PublicRecord:
    def __init__(self, raw: dict) -> None:
        self._raw = dict(raw)

    def to_public_dict(self) -> dict:
        return dict(self._raw)


class _FakeService:
    """Read-only fake that records every exact query it receives."""

    def __init__(self, record=None) -> None:
        self.record = record
        self.queries = []

    def get_matching_evidence(self, query):
        self.queries.append(query)
        if self.record is None:
            return None
        if callable(self.record):
            return _PublicRecord(self.record(query))
        return _PublicRecord(self.record)


class _QueryAwareService:
    """Fake that derives the returned public record from the supplied query."""

    def __init__(self) -> None:
        self.queries = []

    def get_matching_evidence(self, query):
        self.queries.append(query)
        return _PublicRecord(
            {
                "schema_version": EVIDENCE_RECORD_SCHEMA_VERSION,
                "incident_id": query.incident_id,
                "assessment_date": query.assessment_date,
                "scenario": query.scenario,
                "payload_hash": query.payload_hash,
                "network": EXPECTED_NETWORK,
                "source": SOURCE_HEDERA_TESTNET,
                "verification_status": "submitted",
                "transaction_id": "SYNTHETIC-QUERY-TX",
                "topic_id": "0.0.SYNTHETIC",
                "sequence_number": 1,
                "consensus_timestamp": "SYNTHETIC-TIME",
                "canonical_schema_version": INCIDENT_V2_SCHEMA_VERSION,
                "verification_provenance": None,
            }
        )


class TestExactQueryConstruction(unittest.TestCase):
    def tearDown(self):
        set_evidence_provider(None)

    def test_01_exact_query_from_real_assessment(self):
        assessment = reference_assessment()
        provider = ReadOnlyHederaEvidenceProvider(service=_FakeService(valid_record()))
        provider.lookup(assessment, SCENARIO)
        query = provider.service.queries[-1]
        self.assertEqual(query.assessment_date, ASSESSMENT_DATE)
        self.assertEqual(query.scenario, SCENARIO)
        self.assertEqual(query.incident_id, "INC-62910CA8065DE496CA113941")
        self.assertEqual(
            query.payload_hash,
            "5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617",
        )

    def test_02_scenario_isolation(self):
        assessment = reference_assessment()
        regional = assessment_query(assessment, SCENARIO)
        reporting = assessment_query(assessment, "reporting_error")
        self.assertNotEqual(regional.incident_id, reporting.incident_id)
        self.assertNotEqual(regional.payload_hash, reporting.payload_hash)

    def test_03_same_date_different_scenario_is_rejected(self):
        raw = valid_record()
        reporting_query = assessment_query(reference_assessment(), "reporting_error")
        normalized = evaluate_evidence_record(raw, reporting_query)
        self.assertEqual(normalized["state"], "mismatch")
        self.assertFalse(normalized["is_verified"])

    def test_04_incorrect_incident_id_is_rejected(self):
        raw = valid_record(incident_id="INC-WRONG")
        normalized = evaluate_evidence_record(raw, assessment_query())
        self.assertEqual(normalized["state"], "mismatch")

    def test_05_incorrect_payload_hash_is_rejected(self):
        raw = valid_record(payload_hash="b" * 64)
        normalized = evaluate_evidence_record(raw, assessment_query())
        self.assertEqual(normalized["state"], "mismatch")

    def test_06_mutable_content_changes_hash_but_not_identity(self):
        original = reference_assessment()
        changed = dict(original, status="NORMAL", explanation="synthetic change")
        original_query = assessment_query(original)
        changed_query = assessment_query(changed)
        self.assertEqual(original_query.incident_id, changed_query.incident_id)
        self.assertNotEqual(original_query.payload_hash, changed_query.payload_hash)
        normalized = evaluate_evidence_record(valid_record(), changed_query)
        self.assertEqual(normalized["state"], "mismatch")

    def test_07_historical_proof_isolation(self):
        with mock.patch(
            "urllib.request.urlopen", side_effect=AssertionError("network call")
        ), mock.patch.object(
            TestnetConfig, "from_env", side_effect=AssertionError("credentials loaded")
        ), mock.patch.object(
            EvidenceStore, "_write_unlocked", side_effect=AssertionError("store write")
        ):
            service = HCSEvidenceService(proof_path=DEFAULT_PROOF_PATH)
            current = service.get_matching_evidence(assessment_query())
            proof = load_public_proof()
            historical = service.get_matching_evidence(proof.query)
        self.assertIsNone(current)
        self.assertIsNotNone(historical)
        self.assertEqual(historical.incident_id, "SYN-INC-2026-11-29-REGIONAL-001")
        self.assertNotEqual(proof.query, assessment_query())


class TestVerificationGate(unittest.TestCase):
    def tearDown(self):
        set_evidence_provider(None)

    def test_08_valid_verified_response(self):
        normalized = evaluate_evidence_record(valid_record(), assessment_query())
        self.assertEqual(normalized["state"], "verified")
        self.assertTrue(normalized["is_verified"])
        self.assertEqual(normalized["provenance"], PROVENANCE_CAPTURED_HISTORICAL)

    def test_09_missing_verification_metadata(self):
        raw = valid_record()
        raw.pop("consensus_timestamp")
        normalized = evaluate_evidence_record(raw, assessment_query())
        self.assertEqual(normalized["state"], "unavailable")
        self.assertFalse(normalized["is_verified"])
        self.assertIn("consensus_timestamp", normalized["note"])

    def test_10_wrong_network_is_not_verified(self):
        raw = valid_record(network="mainnet")
        normalized = evaluate_evidence_record(raw, assessment_query())
        self.assertEqual(normalized["state"], "mismatch")
        self.assertFalse(normalized["is_verified"])

    def test_11_submitted_response_is_not_verified(self):
        normalized = evaluate_evidence_record(
            valid_record("submitted"), assessment_query()
        )
        self.assertEqual(normalized["state"], "submitted")
        self.assertFalse(normalized["is_verified"])
        self.assertIn("Submission only", normalized["note"])

    def test_12_simulated_response_is_not_blockchain_proof(self):
        normalized = evaluate_evidence_record(
            valid_record("simulated"), assessment_query()
        )
        self.assertEqual(normalized["state"], "simulated")
        self.assertFalse(normalized["is_verified"])
        self.assertIn("not genuine blockchain proof", normalized["note"])

    def test_13_pending_response(self):
        normalized = evaluate_evidence_record(
            valid_record("pending"), assessment_query()
        )
        self.assertEqual(normalized["state"], "pending")
        self.assertFalse(normalized["is_verified"])

    def test_14_mismatch_response(self):
        normalized = evaluate_evidence_record(
            valid_record("mismatch"), assessment_query()
        )
        self.assertEqual(normalized["state"], "mismatch")
        self.assertFalse(normalized["is_verified"])

    def test_15_failed_response(self):
        normalized = evaluate_evidence_record(
            valid_record("failed"), assessment_query()
        )
        self.assertEqual(normalized["state"], "failed")
        self.assertFalse(normalized["is_verified"])

    def test_16_unavailable_response(self):
        raw = valid_record()
        raw["verification_status"] = "unavailable"
        normalized = evaluate_evidence_record(raw, assessment_query())
        self.assertEqual(normalized["state"], "unavailable")
        self.assertFalse(normalized["is_verified"])


class TestProviderSafety(unittest.TestCase):
    def tearDown(self):
        set_evidence_provider(None)

    def test_17_provider_absence(self):
        set_evidence_provider(None)
        self.assertIsNone(
            hedera_evidence_for_assessment(reference_assessment(), SCENARIO)
        )
        self.assertIsNone(normalize_evidence(None, assessment_query()))

    def test_18_provider_exceptions_are_downgraded(self):
        def broken(query):
            raise RuntimeError("synthetic provider failure")

        set_evidence_provider(broken)
        raw = hedera_evidence_for_assessment(reference_assessment(), SCENARIO)
        normalized = normalize_evidence(raw, assessment_query())
        self.assertEqual(normalized["state"], "unavailable")
        self.assertFalse(normalized["is_verified"])
        self.assertIn("RuntimeError", normalized["fields"]["last_error"])

    def test_19_malformed_response_is_safe(self):
        set_evidence_provider(lambda query: ["not", "a", "mapping"])
        raw = hedera_evidence_for_assessment(reference_assessment(), SCENARIO)
        normalized = normalize_evidence(raw, assessment_query())
        self.assertEqual(normalized["state"], "unavailable")
        self.assertEqual(normalized["fields"], {})

    def test_20_read_only_timeout_and_operational_failures(self):
        class TimeoutService:
            def get_matching_evidence(self, query):
                raise TimeoutError("synthetic timeout")

        with mock.patch.object(
            EvidenceStore, "_write_unlocked", side_effect=AssertionError("store write")
        ):
            provider = ReadOnlyHederaEvidenceProvider(service=TimeoutService())
            raw = provider.lookup(reference_assessment(), SCENARIO)
        self.assertEqual(raw["verification_status"], "unavailable")
        self.assertIn("TimeoutError", raw["last_error"])

    def test_21_provenance_and_freshness_are_reported(self):
        captured = evaluate_evidence_record(
            valid_record(), assessment_query()
        )
        self.assertIn("not a fresh Mirror Node check", captured["note"])
        self.assertEqual(captured["verified_at"], "2026-11-30T09:00:00Z")
        live = evaluate_evidence_record(
            valid_record(verification_provenance=PROVENANCE_LIVE),
            assessment_query(),
        )
        self.assertEqual(live["state"], "verified")
        self.assertTrue(live["is_verified"])

    def test_22_cache_is_keyed_by_full_query(self):
        service = _QueryAwareService()
        provider = ReadOnlyHederaEvidenceProvider(service=service)
        first = provider.lookup(reference_assessment(), SCENARIO)
        changed = dict(reference_assessment(), explanation="synthetic cached change")
        second = provider.lookup(changed, SCENARIO)
        provider.lookup(reference_assessment(), SCENARIO)
        self.assertEqual(len(service.queries), 2)
        self.assertNotEqual(first["payload_hash"], second["payload_hash"])
        provider.lookup(reference_assessment(), SCENARIO, refresh=True)
        self.assertEqual(len(service.queries), 3)
        provider.refresh()
        self.assertEqual(provider._cache, {})

    def test_23_credential_free_provider_initialization(self):
        with TemporaryDirectory() as tmp, ExitStack() as stack:
            root = Path(tmp)
            stack.enter_context(mock.patch.object(
                portable, "COMMAND_CENTER_PROOF_PATH", root / "absent-proof.json",
            ))
            stack.enter_context(mock.patch.object(
                persistence, "DEFAULT_STORE_PATH", root / "absent-store.json",
            ))
            guards = [
                stack.enter_context(mock.patch("urllib.request.urlopen", side_effect=AssertionError)),
                stack.enter_context(mock.patch.object(TestnetConfig, "from_env", side_effect=AssertionError)),
                stack.enter_context(mock.patch.object(EvidenceStore, "_write_unlocked", side_effect=AssertionError)),
            ]
            provider = ReadOnlyHederaEvidenceProvider()
            self.assertIsNone(provider.lookup(reference_assessment(), SCENARIO))
            set_evidence_provider(None)
            ensure_default_evidence_provider()
            self.assertIsNone(
                hedera_evidence_for_assessment(reference_assessment(), SCENARIO)
            )
            for guard in guards:
                guard.assert_not_called()

    def test_24_no_write_or_signing_apis_during_startup_rerun_refresh(self):
        set_evidence_provider(None)
        with TemporaryDirectory() as tmp, ExitStack() as stack:
            root = Path(tmp)
            artifact = root / "public-proof-fixture-copy.json"
            artifact.write_bytes(portable.COMMAND_CENTER_PROOF_PATH.read_bytes())
            stack.enter_context(mock.patch.object(portable, "COMMAND_CENTER_PROOF_PATH", artifact))
            stack.enter_context(mock.patch.object(persistence, "DEFAULT_STORE_PATH", root / "empty-store.json"))
            guards = [
                stack.enter_context(mock.patch.object(owner, name, side_effect=AssertionError(name)))
                for owner, name in (
                    (TestnetConfig, "from_env"),
                    (TestnetHCSAdapter, "__init__"),
                    (TestnetHCSAdapter, "submit"),
                    (TestnetHCSAdapter, "create_topic"),
                    (HCSEvidenceService, "submit_testnet"),
                    (HCSEvidenceService, "create_offline_evidence"),
                    (HCSEvidenceService, "verify_existing"),
                    (HCSEvidenceService, "recover_existing"),
                    (EvidenceStore, "_write_unlocked"),
                    (portable.MirrorNodeVerifier, "__init__"),
                )
            ]
            guards.append(stack.enter_context(mock.patch("urllib.request.urlopen", side_effect=AssertionError)))
            ensure_default_evidence_provider()
            assessment = reference_assessment()
            for refresh in (False, False, True):
                raw = hedera_evidence_for_assessment(assessment, SCENARIO, refresh=refresh)
                gated = evaluate_evidence_record(raw, assessment_query(assessment))
                self.assertEqual(gated["state"], "pending")
                self.assertEqual(gated["provenance"], PROVENANCE_UNVERIFIED_IMPORT)
                self.assertFalse(gated["is_verified"])
                self.assertIsNone(raw["verified_at"])
            self.assertIsNone(hedera_evidence_for_assessment(assessment, "normal"))
            self.assertIsNone(hedera_evidence_for_assessment(
                dict(assessment, explanation="Synthetic changed payload fixture"), SCENARIO,
            ))
            for guard in guards:
                guard.assert_not_called()
        set_evidence_provider(None)


if __name__ == "__main__":
    unittest.main()
