"""Sprint 04 tests: complete v2 coverage, provenance and guarded publication.

These tests use only tracked synthetic data and mocked verifiers/adapters. They
never load credentials, create a Hedera topic, submit an HCS message or contact
a network.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from dataclasses import fields
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from hedera_hcs import (
    ASSESSMENT_FIELDS,
    DEFAULT_GOLDEN_PATH,
    INCIDENT_V1_SCHEMA_VERSION,
    INCIDENT_V2_SCHEMA_VERSION,
    PROVENANCE_AUTHORITATIVE_MISMATCH,
    PROVENANCE_CAPTURED_HISTORICAL,
    PROVENANCE_LIVE,
    PROVENANCE_LIVE_UNVERIFIED,
    PROVENANCE_OFFLINE_PREPARED,
    PROVENANCE_UNVERIFIED_IMPORT,
    PUBLIC_EVIDENCE_FIELDS,
    STATUS_FAILED,
    STATUS_MISMATCH,
    STATUS_PENDING,
    STATUS_SUBMITTED,
    STATUS_SIMULATED,
    STATUS_VERIFIED,
    CanonicalEvidenceError,
    EvidenceQuery,
    EvidenceQueryError,
    EvidenceRecord,
    HCSEvidenceService,
    PublicationGuardError,
    build_envelope,
    build_evidence_query,
    canonical_incident,
    canonical_json_bytes,
    canonical_json_text,
    derive_incident_id,
    incident_from_assessment,
    load_golden_artifact,
    parse_envelope,
    load_reference_assessment,
    prepare_command_center_publication,
    publish_prepared_assessment,
)
from hedera_hcs.mirror import MirrorNodeVerifier
from hedera_hcs.persistence import EvidenceStore
from hedera_hcs.portable import DEFAULT_PROOF_PATH, load_public_proof, reverify_public_proof
from hedera_hcs.testnet import AuthorizationError, SubmissionError, TestnetConfig, TestnetHCSAdapter

TX_ID = "0.0.100@1764400000.000000000"
TOPIC_ID = "0.0.4321"
CONSENSUS = "1764400000.123456789"
ORIGINAL_PUBLIC_FIELDS = (
    "schema_version",
    "incident_id",
    "assessment_date",
    "scenario",
    "payload_hash",
    "upstream_evidence_hash",
    "evidence_version",
    "network",
    "source",
    "verification_status",
    "transaction_id",
    "topic_id",
    "sequence_number",
    "consensus_timestamp",
    "explorer_url",
    "mirror_node_url",
    "verified_at",
    "last_error",
)


class Sprint04Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.assessment = load_reference_assessment()
        cls.golden = load_golden_artifact(DEFAULT_GOLDEN_PATH)
        cls.plan = prepare_command_center_publication(
            cls.assessment, scenario="regional_outbreak", golden=cls.golden
        )
        cls.material = canonical_incident(cls.plan["canonical_payload"])

    def _changed(self, **changes: object) -> dict[str, object]:
        return dict(self.assessment, **changes)

    def _verified_record(
        self,
        *,
        status: str = STATUS_VERIFIED,
        provenance: str | None = PROVENANCE_CAPTURED_HISTORICAL,
    ) -> EvidenceRecord:
        return EvidenceRecord(
            transaction_id=TX_ID,
            topic_id=TOPIC_ID,
            sequence_number=1,
            consensus_timestamp=CONSENSUS if status == STATUS_VERIFIED else None,
            payload_hash=self.material.payload_hash,
            verification_status=status,
            source="hedera_testnet",
            incident_id=self.material.payload["incident_id"],
            envelope=dict(self.material.envelope),
            envelope_sha256=self.material.envelope_sha256,
            submitted_bytes_sha256=self.material.envelope_sha256,
            retrieved_bytes_sha256=(
                self.material.envelope_sha256 if status == STATUS_VERIFIED else None
            ),
            canonical_payload=dict(self.material.payload),
            network="testnet",
            assessment_date=self.material.payload["incident_date"],
            scenario=self.material.payload["scenario"],
            verified_at="2026-11-29T12:00:00Z" if status == STATUS_VERIFIED else None,
            verification_provenance=provenance,
        )

    def test_v2_canonical_covers_all_nine_assessment_fields(self) -> None:
        payload = self.material.payload
        self.assertEqual(payload["schema_version"], INCIDENT_V2_SCHEMA_VERSION)
        self.assertEqual(payload["incident_date"], self.assessment["date"])
        self.assertEqual(payload["signal_status"], self.assessment["status"])
        self.assertEqual(payload["supporting_hospitals"], self.assessment["supporting_hospitals"])
        self.assertEqual(payload["num_supporting_sites"], self.assessment["num_supporting_sites"])
        self.assertEqual(payload["explanation"], self.assessment["explanation"])
        self.assertEqual(payload["evidence_dates"], self.assessment["evidence_dates"])
        self.assertEqual(payload["checks_passed"], self.assessment["checks_passed"])
        self.assertEqual(payload["checks_failed"], self.assessment["checks_failed"])
        self.assertEqual(payload["data_quality_warnings"], self.assessment["data_quality_warnings"])
        self.assertEqual(len(ASSESSMENT_FIELDS), 9)

    def test_v2_exact_canonical_json_and_field_order(self) -> None:
        self.assertEqual(canonical_json_text(self.material.payload), self.golden["expected_canonical_json"])
        self.assertEqual(
            tuple(self.material.payload),
            (
                "schema_version",
                "incident_id",
                "incident_date",
                "scenario",
                "signal_status",
                "supporting_hospitals",
                "num_supporting_sites",
                "explanation",
                "evidence_dates",
                "checks_passed",
                "checks_failed",
                "data_quality_warnings",
                "upstream_evidence_hash",
            ),
        )

    def test_v2_payload_hash_matches_golden(self) -> None:
        self.assertEqual(self.material.payload_hash, self.golden["expected_payload_hash"])
        self.assertEqual(
            self.material.payload_hash,
            "5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617",
        )

    def test_v2_envelope_and_hash_match_golden(self) -> None:
        self.assertEqual(self.material.envelope, self.golden["expected_envelope"])
        self.assertEqual(
            canonical_json_text(self.material.envelope), self.golden["expected_envelope_json"]
        )
        self.assertEqual(
            self.material.envelope_sha256, self.golden["expected_envelope_sha256"]
        )
        self.assertEqual(
            self.material.envelope_sha256,
            "69901a966aceb8746703c51bff47b67671206ef3371db03742fe1b80f757e2bf",
        )

    def test_v2_envelope_parser_accepts_exact_bytes(self) -> None:
        raw = self.golden["expected_envelope_json"].encode("utf-8")
        self.assertEqual(parse_envelope(raw), self.material.envelope)

    def test_v2_envelope_parser_rejects_mismatched_incident_schema(self) -> None:
        wrong = dict(self.material.envelope)
        wrong["incident_schema_version"] = INCIDENT_V1_SCHEMA_VERSION
        with self.assertRaisesRegex(CanonicalEvidenceError, "incident_schema_version"):
            parse_envelope(canonical_json_bytes(wrong))

    def test_v1_historical_canonical_bytes_are_unchanged(self) -> None:
        historical = load_public_proof().record.canonical_payload
        material = canonical_incident(historical)
        self.assertEqual(material.payload_schema_version, INCIDENT_V1_SCHEMA_VERSION)
        self.assertEqual(
            material.payload_hash,
            "814052a9744f80e7ad848d613c476d6a505b24be55c1623dc2c2aff88c312611",
        )

    def test_v1_envelope_remains_v1_and_v2_dispatch_is_explicit(self) -> None:
        digest = "a" * 64
        v1 = build_envelope("SYN-INC-TEST", digest)
        v2 = build_envelope(
            "SYN-INC-TEST", digest, canonical_schema_version=INCIDENT_V2_SCHEMA_VERSION
        )
        self.assertEqual(v1["schema_version"], "monitus.hcs.evidence.v1")
        self.assertNotIn("incident_schema_version", v1)
        self.assertEqual(v2["schema_version"], "monitus.hcs.evidence.v2")
        self.assertEqual(v2["incident_schema_version"], INCIDENT_V2_SCHEMA_VERSION)

    def test_unsupported_canonical_schema_version_is_rejected(self) -> None:
        with self.assertRaisesRegex(CanonicalEvidenceError, "Unsupported canonical incident schema"):
            canonical_incident({"schema_version": "monitus.incident.v3"})

    def test_stable_identity_ignores_mutable_evidence_content(self) -> None:
        changed = self._changed(
            status="NORMAL",
            explanation="different synthetic explanation",
            supporting_hospitals=["HOSP_TUN"],
            num_supporting_sites=1,
            evidence_dates=["2024-03-18"],
            checks_passed=[],
        )
        self.assertEqual(
            derive_incident_id(self.assessment, scenario="regional_outbreak"),
            derive_incident_id(changed, scenario="regional_outbreak"),
        )
        self.assertNotEqual(
            build_evidence_query(self.assessment, scenario="regional_outbreak").payload_hash,
            build_evidence_query(changed, scenario="regional_outbreak").payload_hash,
        )

    def test_stable_identity_includes_explicit_scenario(self) -> None:
        first = derive_incident_id(self.assessment, scenario="regional_outbreak")
        second = derive_incident_id(self.assessment, scenario="reporting_error")
        self.assertNotEqual(first, second)
        self.assertTrue(first.startswith("INC-"))

    def test_stable_assessment_id_discriminates_same_date_and_scenario(self) -> None:
        first = derive_incident_id(
            self.assessment, scenario="regional_outbreak", assessment_id="SYN-A"
        )
        second = derive_incident_id(
            self.assessment, scenario="regional_outbreak", assessment_id="SYN-B"
        )
        self.assertNotEqual(first, second)
        self.assertEqual(
            first,
            derive_incident_id(self.assessment, scenario="regional_outbreak", assessment_id="SYN-A"),
        )

    def test_upstream_hash_is_excluded_from_identity_but_anchored(self) -> None:
        changed = self._changed(upstream_evidence_hash="b" * 64)
        first = build_evidence_query(self.assessment, scenario="regional_outbreak")
        second = build_evidence_query(changed, scenario="regional_outbreak")
        self.assertEqual(first.incident_id, second.incident_id)
        self.assertNotEqual(first.payload_hash, second.payload_hash)
        changed_canonical = incident_from_assessment(
            changed, scenario="regional_outbreak"
        ).canonical
        self.assertEqual(changed_canonical.upstream_evidence_hash, "b" * 64)

    def test_complete_assessment_never_downgrades_to_v1(self) -> None:
        normalized = incident_from_assessment(self.assessment, scenario="regional_outbreak")
        self.assertEqual(normalized.canonical.payload_schema_version, INCIDENT_V2_SCHEMA_VERSION)
        self.assertEqual(normalized.unanchored_fields, ())
        self.assertTrue(set(ASSESSMENT_FIELDS).issubset(set(normalized.anchored_fields)))

    def test_incomplete_legacy_assessment_uses_v1_adapter(self) -> None:
        legacy = {
            "date": "2024-03-18",
            "status": "REGIONAL_SIGNAL_REQUIRES_REVIEW",
            "supporting_hospitals": ["HOSP_SOU", "HOSP_TUN"],
        }
        normalized = incident_from_assessment(legacy, scenario="regional_outbreak")
        self.assertEqual(normalized.canonical.payload_schema_version, INCIDENT_V1_SCHEMA_VERSION)
        self.assertEqual(normalized.identity_algorithm, "monitus.incident.identity.v1")

    def test_canonical_rejects_inconsistent_site_count_and_duplicate_hospitals(self) -> None:
        with self.assertRaisesRegex(ValueError, "num_supporting_sites"):
            incident_from_assessment(
                self._changed(num_supporting_sites=3), scenario="regional_outbreak"
            )
        with self.assertRaisesRegex(ValueError, "Duplicate supporting hospital"):
            incident_from_assessment(
                self._changed(supporting_hospitals=["HOSP_TUN", "HOSP_TUN"], num_supporting_sites=1),
                scenario="regional_outbreak",
            )

    def test_canonical_rejects_noncanonical_dates_and_control_characters(self) -> None:
        with self.assertRaisesRegex(ValueError, "YYYY-MM-DD"):
            incident_from_assessment(self._changed(date="2024-3-18"), scenario="regional_outbreak")
        with self.assertRaisesRegex(ValueError, "control characters"):
            incident_from_assessment(
                self._changed(explanation="line one\nline two"), scenario="regional_outbreak"
            )

    def test_exact_query_has_only_four_fields(self) -> None:
        self.assertEqual(
            tuple(field.name for field in fields(EvidenceQuery)),
            ("assessment_date", "scenario", "incident_id", "payload_hash"),
        )

    def test_query_rejects_missing_or_malformed_fields(self) -> None:
        query = build_evidence_query(self.assessment, scenario="regional_outbreak")
        invalid = (
            ("", query.scenario, query.incident_id, query.payload_hash),
            (query.assessment_date, [], query.incident_id, query.payload_hash),
            (query.assessment_date, query.scenario, "", query.payload_hash),
            (query.assessment_date, query.scenario, query.incident_id, "abc"),
        )
        for values in invalid:
            with self.subTest(values=values), self.assertRaises(EvidenceQueryError):
                EvidenceQuery(*values)

    def test_provider_exact_match_requires_all_four_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            service = HCSEvidenceService(
                store=EvidenceStore(Path(tmp) / "evidence.json"), proof_path=DEFAULT_PROOF_PATH
            )
            service.create_offline_evidence(self.plan["canonical_payload"])
            query = build_evidence_query(self.assessment, scenario="regional_outbreak")
            self.assertIsNotNone(service.get_matching_evidence(query))
            wrong_hash = EvidenceQuery(
                query.assessment_date, query.scenario, query.incident_id, "b" * 64
            )
            self.assertIsNone(service.get_matching_evidence(wrong_hash))
            wrong_date = EvidenceQuery(
                "2024-03-19", query.scenario, query.incident_id, query.payload_hash
            )
            self.assertIsNone(service.get_matching_evidence(wrong_date))

    def test_provider_read_has_no_credentials_network_or_store_writes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            service = HCSEvidenceService(
                store=EvidenceStore(Path(tmp) / "evidence.json"), proof_path=DEFAULT_PROOF_PATH
            )
            with mock.patch.object(
                EvidenceStore, "_write_unlocked", side_effect=AssertionError("store write")
            ), mock.patch(
                "urllib.request.urlopen", side_effect=AssertionError("network")
            ), mock.patch.object(
                TestnetConfig, "from_env", side_effect=AssertionError("credentials")
            ):
                record = service.get_matching_evidence(load_public_proof().query)
            self.assertIsNotNone(record)
            self.assertEqual(record.verification_status, STATUS_VERIFIED)

    def test_public_schema_keeps_original_fields_plus_compatible_extensions(self) -> None:
        self.assertEqual(PUBLIC_EVIDENCE_FIELDS[:18], ORIGINAL_PUBLIC_FIELDS)
        self.assertEqual(
            PUBLIC_EVIDENCE_FIELDS[18:], ("canonical_schema_version", "verification_provenance")
        )
        self.assertNotIn("state", PUBLIC_EVIDENCE_FIELDS)

    def test_offline_v2_evidence_carries_schema_and_offline_provenance(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            service = HCSEvidenceService(store=EvidenceStore(Path(tmp) / "evidence.json"))
            record = service.create_offline_evidence(self.plan["canonical_payload"])
            public = record.to_public_dict()
            self.assertEqual(record.verification_status, STATUS_SIMULATED)
            self.assertEqual(public["canonical_schema_version"], INCIDENT_V2_SCHEMA_VERSION)
            self.assertEqual(public["verification_provenance"], PROVENANCE_OFFLINE_PREPARED)
            self.assertIsNone(public["network"])
            self.assertIsNone(public["transaction_id"])

    def test_bundled_proof_keeps_captured_historical_verification(self) -> None:
        proof = load_public_proof()
        self.assertEqual(proof.record.verification_status, STATUS_VERIFIED)
        self.assertEqual(proof.record.verification_provenance, PROVENANCE_CAPTURED_HISTORICAL)
        public = proof.to_public_dict()
        self.assertEqual(public["verification_provenance"], PROVENANCE_CAPTURED_HISTORICAL)
        self.assertIsNone(public["verified_at"])

    def test_external_proof_import_is_pending_and_unverified(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            copied = Path(tmp) / "external-proof.json"
            copied.write_bytes(DEFAULT_PROOF_PATH.read_bytes())
            proof = load_public_proof(copied)
            self.assertEqual(proof.record.verification_status, STATUS_PENDING)
            self.assertEqual(proof.record.verification_provenance, PROVENANCE_UNVERIFIED_IMPORT)
            self.assertIsNone(proof.record.retrieved_bytes_sha256)
            self.assertIsNotNone(proof.record.last_error)

    def test_live_reverification_success_carries_live_provenance(self) -> None:
        proof = load_public_proof()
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
            status=STATUS_VERIFIED,
            verified=True,
            reason=None,
            consensus_timestamp=proof.record.consensus_timestamp,
            retrieved_bytes=canonical_json_bytes(proof.record.envelope),
        )
        result = reverify_public_proof(proof, verifier=verifier)
        self.assertTrue(result.verified)
        self.assertEqual(result.status, STATUS_VERIFIED)
        self.assertEqual(result.provenance, PROVENANCE_LIVE)
        self.assertIsNotNone(result.verified_at)

    def test_pending_recheck_preserves_historical_verified_state(self) -> None:
        record = self._verified_record()
        result = SimpleNamespace(status=STATUS_PENDING, reason="Mirror indexing delay")
        updated = HCSEvidenceService._apply_mirror_result(record, result)
        self.assertEqual(updated.verification_status, STATUS_VERIFIED)
        self.assertEqual(updated.verification_provenance, PROVENANCE_CAPTURED_HISTORICAL)
        self.assertIn("inconclusive", updated.last_error or "")

    def test_definitive_submission_failure_is_failed_not_simulated(self) -> None:
        class FailingAdapter:
            config = TestnetConfig(
                account_id="0.0.100",
                private_key="unused",
                private_key_type="ed25519",
                topic_id=TOPIC_ID,
            )

            def submit(self, *args: object, **kwargs: object) -> None:
                raise SubmissionError("definitive testnet submission failure")

        with tempfile.TemporaryDirectory() as tmp:
            service = HCSEvidenceService(
                store=EvidenceStore(Path(tmp) / "evidence.json"), testnet_adapter=FailingAdapter()
            )
            record = service.submit_testnet(self.plan["canonical_payload"], allow_writes=True)
            self.assertEqual(record.verification_status, STATUS_FAILED)
            self.assertEqual(record.source, "hedera_testnet")
            self.assertIsNone(record.transaction_id)
            self.assertIn("definitive", record.last_error or "")

    def test_authoritative_mismatch_is_mismatch_with_explicit_provenance(self) -> None:
        record = self._verified_record()
        result = SimpleNamespace(status=STATUS_MISMATCH, reason="retrieved bytes differ")
        updated = HCSEvidenceService._apply_mirror_result(record, result)
        self.assertEqual(updated.verification_status, STATUS_MISMATCH)
        self.assertEqual(updated.verification_provenance, PROVENANCE_AUTHORITATIVE_MISMATCH)
        self.assertIsNone(updated.verified_at)

    def test_unknown_verifier_status_is_safely_inconclusive(self) -> None:
        record = self._verified_record(status=STATUS_SUBMITTED, provenance=None)
        result = SimpleNamespace(status="UNEXPECTED", reason="unknown verifier outcome")
        updated = HCSEvidenceService._apply_mirror_result(record, result)
        self.assertEqual(updated.verification_status, STATUS_SUBMITTED)
        self.assertEqual(updated.verification_provenance, PROVENANCE_LIVE_UNVERIFIED)
        self.assertIn("Unsupported verifier status", updated.last_error or "")

    def test_golden_artifact_loads_and_is_internally_consistent(self) -> None:
        golden = load_golden_artifact(DEFAULT_GOLDEN_PATH)
        self.assertEqual(golden["status"], "not_published")
        self.assertIs(golden["publication"]["message_published"], False)
        self.assertEqual(golden["expected_payload_hash"], self.material.payload_hash)
        with tempfile.TemporaryDirectory() as tmp:
            tampered = Path(tmp) / "golden.json"
            data = json.loads(json.dumps(golden))
            data["expected_payload_hash"] = "c" * 64
            tampered.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(PublicationGuardError):
                load_golden_artifact(tampered)

    def test_dry_run_is_exact_offline_and_detects_fixture_tampering(self) -> None:
        with mock.patch.object(
            EvidenceStore, "__init__", side_effect=AssertionError("store created")
        ), mock.patch(
            "urllib.request.urlopen", side_effect=AssertionError("network")
        ), mock.patch.object(
            TestnetConfig, "from_env", side_effect=AssertionError("credentials")
        ):
            plan = prepare_command_center_publication(
                self.assessment, scenario="regional_outbreak", golden=self.golden
            )
        self.assertEqual(plan["mode"], "dry_run")
        self.assertIs(plan["published"], False)
        self.assertEqual(plan["status"], "not_published")
        self.assertEqual(plan["canonical_json"], self.golden["expected_canonical_json"])
        self.assertEqual(plan["payload_hash"], self.golden["expected_payload_hash"])
        self.assertEqual(plan["envelope_sha256"], self.golden["expected_envelope_sha256"])
        self.assertEqual(plan["exact_query"]["incident_id"], self.material.payload["incident_id"])
        self.assertEqual(plan["guard"], "expected_hashes_match")

        with tempfile.TemporaryDirectory() as tmp:
            changed = Path(tmp) / "assessment.json"
            data = self._changed(explanation="tampered explanation")
            changed.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(PublicationGuardError):
                prepare_command_center_publication(
                    load_reference_assessment(changed),
                    scenario="regional_outbreak",
                    golden=self.golden,
                )

    def test_publish_requires_explicit_authorization_and_never_creates_topic(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store_path = Path(tmp) / "evidence.json"
            with self.assertRaises(AuthorizationError):
                publish_prepared_assessment(
                    self.plan, store_path=store_path, allow_writes=False
                )
            self.assertFalse(store_path.exists())

            fake_record = SimpleNamespace(
                verification_status=STATUS_SUBMITTED,
                transaction_id=TX_ID,
                to_dict=lambda: {"verification_status": STATUS_SUBMITTED},
            )
            with mock.patch("hedera_hcs.publication.HCSEvidenceService") as service_cls, mock.patch.object(
                TestnetHCSAdapter, "create_topic", side_effect=AssertionError("topic created")
            ):
                service_cls.return_value.submit_testnet.return_value = fake_record
                result = publish_prepared_assessment(
                    self.plan, store_path=store_path, allow_writes=True
                )
            service_cls.return_value.submit_testnet.assert_called_once_with(
                self.plan["canonical_payload"], allow_writes=True
            )
            self.assertTrue(result["published"])
            self.assertEqual(result["status"], STATUS_SUBMITTED)
            self.assertIn("not independent verification", result["verification_notice"])
            self.assertFalse(store_path.exists())


if __name__ == "__main__":
    unittest.main()
