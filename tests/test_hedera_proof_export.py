"""Focused tests for sanitized portable proof export and jury demo."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from hedera_hcs.canonical import canonical_incident, canonical_json_bytes, sha256_hex
from hedera_hcs.normalize import incident_from_assessment
from hedera_hcs.evidence import (
    DEFAULT_MIRROR_NODE_URL,
    PROVENANCE_CAPTURED_HISTORICAL,
    PROVENANCE_LIVE,
    PROVENANCE_OFFLINE_PREPARED,
    PROVENANCE_UNVERIFIED_IMPORT,
    SOURCE_HEDERA_TESTNET,
    SOURCE_OFFLINE_SIMULATION,
    STATUS_FAILED,
    STATUS_MISMATCH,
    STATUS_PENDING,
    STATUS_SIMULATED,
    STATUS_SUBMITTED,
    STATUS_VERIFIED,
    EvidenceRecord,
)
from hedera_hcs.mirror import MirrorNodeVerifier
from hedera_hcs.persistence import EvidenceStore
from hedera_hcs.portable import load_public_proof
from hedera_hcs.proof_export import ProofExportError, export_portable_proof

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TOPIC_ID = "0.0.11662667"
TX_ID = "0.0.10621505@1795960683.205219030"
MIRROR_TX = "0.0.10621505-1795960683-205219030"
CONSENSUS = "1795960689.289430104"
SEQ = 2

ASSESSMENT = {
    "date": "2024-03-18",
    "status": "REGIONAL_SIGNAL_REQUIRES_REVIEW",
    "supporting_hospitals": ["HOSP_SOU", "HOSP_TUN"],
    "num_supporting_sites": 2,
    "explanation": "Regional signal involving 2 hospitals on 2024-03-18, with persistence: 2 regional-signal days in trailing 3-day window. Requires review. NOT a confirmed outbreak.",
    "evidence_dates": ["2024-03-17", "2024-03-18"],
    "checks_passed": ["no_duplicates", "no_duplicates", "persistence_check"],
    "checks_failed": [],
    "data_quality_warnings": [],
}


class FakeLookup:
    def __init__(self, **kw):
        self.found = kw.get("found", True)
        self.transaction_id = kw.get("transaction_id", TX_ID)
        self.consensus_timestamp = kw.get("consensus_timestamp", CONSENSUS)
        self.topic_id = kw.get("topic_id", TOPIC_ID)
        self.result = kw.get("result", "SUCCESS")
        self.name = kw.get("name", "CONSENSUSSUBMITMESSAGE")
        self.reason = kw.get("reason")

    def to_dict(self):
        return self.__dict__.copy()


class FakeCorrelated:
    def __init__(self, **kw):
        self.found = kw.get("found", True)
        self.topic_id = kw.get("topic_id", TOPIC_ID)
        self.consensus_timestamp = kw.get("consensus_timestamp", CONSENSUS)
        self.sequence_number = kw.get("sequence_number", SEQ)
        self.message_bytes = kw.get("message_bytes")
        self.reason = kw.get("reason")


class FakeVerifyResult:
    def __init__(self, **kw):
        self.verified = kw.get("verified", True)
        self.status = kw.get("status", STATUS_VERIFIED)
        self.reason = kw.get("reason")
        self.retrieved_bytes_sha256 = kw.get("retrieved_bytes_sha256")


def material_for(assessment=None, scenario="regional_outbreak", upstream=None):
    normalized = incident_from_assessment(assessment or ASSESSMENT, scenario=scenario, upstream_evidence_hash=upstream)
    return normalized.canonical


def verified_record(material=None, overrides=None, **kwargs):
    if overrides is None and kwargs:
        overrides = kwargs
    overrides = overrides or {}
    m = material or material_for()
    payload = m.payload
    envelope_bytes = canonical_json_bytes(m.envelope)
    env_hash = sha256_hex(envelope_bytes)
    rec = EvidenceRecord(
        transaction_id=TX_ID,
        topic_id=TOPIC_ID,
        sequence_number=SEQ,
        consensus_timestamp=CONSENSUS,
        payload_hash=m.payload_hash,
        verification_status=STATUS_VERIFIED,
        source=SOURCE_HEDERA_TESTNET,
        incident_id=payload["incident_id"],
        evidence_version=1,
        envelope=dict(m.envelope),
        envelope_sha256=env_hash,
        submitted_bytes_sha256=env_hash,
        retrieved_bytes_sha256=env_hash,
        upstream_evidence_hash=m.upstream_evidence_hash,
        canonical_payload=payload,
        network="testnet",
        mirror_node_url="https://testnet.mirrornode.hedera.com",
        assessment_date=payload["incident_date"],
        scenario=payload["scenario"],
        verified_at="2026-11-30T00:00:00Z",
        canonical_schema_version=payload["schema_version"],
        verification_provenance=PROVENANCE_LIVE,
    )
    if overrides:
        data = rec.to_dict()
        data.update(overrides)
        rec = EvidenceRecord.from_dict(data)
    return rec


def mock_verifier(record, *, tx=None, correlated=None, verify=None):
    env_bytes = canonical_json_bytes(record.envelope)
    verifier = mock.Mock(spec=MirrorNodeVerifier)
    verifier.lookup_transaction.return_value = tx or FakeLookup()
    verifier.lookup_message_by_timestamp.return_value = correlated or FakeCorrelated(message_bytes=env_bytes)
    verifier.verify.return_value = verify or FakeVerifyResult(retrieved_bytes_sha256=sha256_hex(env_bytes))
    return verifier


class ProofExportTests(unittest.TestCase):
    def _store_with(self, record):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        store = EvidenceStore(Path(tmp.name) / "evidence.json")
        store.upsert(record)
        return store, Path(tmp.name) / "out.json"

    def _export(self, record, verifier=None, **kwargs):
        store, out = self._store_with(record)
        params = dict(
            store_path=store.path,
            incident_id=record.incident_id,
            payload_hash=record.payload_hash,
            assessment_date=record.assessment_date,
            scenario=record.scenario,
            output_path=out,
            verifier=verifier or mock_verifier(record),
        )
        params.update(kwargs)
        return export_portable_proof(**params), out

    def test_successful_export_and_portable_loader_compat(self):
        rec = verified_record()
        result, out = self._export(rec)
        self.assertEqual(result["status"], "exported")
        self.assertEqual(result["verification_status"], STATUS_VERIFIED)
        proof = load_public_proof(out)
        self.assertEqual(proof.record.incident_id, rec.incident_id)
        self.assertEqual(proof.record.payload_hash, rec.payload_hash)
        self.assertEqual(proof.record.envelope_sha256, rec.envelope_sha256)
        self.assertEqual(proof.record.verification_provenance, PROVENANCE_UNVERIFIED_IMPORT)

    def test_export_performs_read_only_verification_no_writes(self):
        rec = verified_record()
        verifier = mock_verifier(rec)
        self._export(rec, verifier=verifier)
        verifier.lookup_transaction.assert_called_once()
        verifier.lookup_message_by_timestamp.assert_called_once()
        verifier.verify.assert_called_once()
        # No submit/create-topic methods exist on verifier; mock spec enforces surface.

    def test_default_verifier_and_truthful_export_capture(self):
        record = verified_record()
        checker = mock_verifier(record)
        store, out = self._store_with(record)
        with mock.patch("hedera_hcs.proof_export.MirrorNodeVerifier", return_value=checker) as factory:
            export_portable_proof(
                store_path=store.path,
                incident_id=record.incident_id,
                payload_hash=record.payload_hash,
                assessment_date=record.assessment_date,
                scenario=record.scenario,
                output_path=out,
            )
            factory.assert_called_once_with(DEFAULT_MIRROR_NODE_URL)
        captured = load_public_proof(out).document["independent_verification"]
        self.assertNotIn("receipt_recovery", captured)
        self.assertNotIn("fresh_process_reverification", captured)
        self.assertEqual(captured["message_sequence_verification"]["sequence_number"], SEQ)

    def test_reject_simulated_pending_submitted_failed_mismatch(self):
        base = verified_record()
        for status, source, prov in [
            (STATUS_SIMULATED, SOURCE_OFFLINE_SIMULATION, PROVENANCE_OFFLINE_PREPARED),
            (STATUS_PENDING, SOURCE_HEDERA_TESTNET, PROVENANCE_OFFLINE_PREPARED),
            (STATUS_SUBMITTED, SOURCE_HEDERA_TESTNET, "live_check_unverified"),
            (STATUS_FAILED, SOURCE_HEDERA_TESTNET, "live_check_unverified"),
            (STATUS_MISMATCH, SOURCE_HEDERA_TESTNET, "authoritative_integrity_mismatch"),
        ]:
            overrides = {
                "verification_status": status,
                "source": source,
                "verification_provenance": prov,
                "transaction_id": TX_ID if source == SOURCE_HEDERA_TESTNET else None,
                "sequence_number": SEQ if source == SOURCE_HEDERA_TESTNET else None,
                "consensus_timestamp": CONSENSUS if source == SOURCE_HEDERA_TESTNET else None,
                "topic_id": TOPIC_ID if source == SOURCE_HEDERA_TESTNET else None,
                "verified_at": None if status != STATUS_VERIFIED else "2026-11-30T00:00:00Z",
            }
            if source == SOURCE_OFFLINE_SIMULATION:
                overrides["network"] = None
                overrides["mirror_node_url"] = None
                overrides["submitted_bytes_sha256"] = None
                overrides["retrieved_bytes_sha256"] = None
            rec = verified_record(overrides=overrides)
            with self.assertRaises(ProofExportError, msg=status):
                self._export(rec)

    def test_reject_incomplete_metadata(self):
        from hedera_hcs.evidence import EvidenceContractError
        try:
            rec = verified_record(overrides={"transaction_id": None})
        except EvidenceContractError:
            return
        with self.assertRaises(ProofExportError):
            self._export(rec)

    def test_reject_wrong_identity_date_scenario(self):
        rec = verified_record()
        store, out = self._store_with(rec)
        verifier = mock_verifier(rec)
        with self.assertRaises(ProofExportError):
            export_portable_proof(
                store_path=store.path, incident_id="WRONG", payload_hash=rec.payload_hash,
                assessment_date=rec.assessment_date, scenario=rec.scenario,
                output_path=out, verifier=verifier,
            )
        with self.assertRaises(ProofExportError):
            export_portable_proof(
                store_path=store.path, incident_id=rec.incident_id, payload_hash=rec.payload_hash,
                assessment_date="2024-03-19", scenario=rec.scenario,
                output_path=out, verifier=verifier,
            )
        with self.assertRaises(ProofExportError):
            export_portable_proof(
                store_path=store.path, incident_id=rec.incident_id, payload_hash=rec.payload_hash,
                assessment_date=rec.assessment_date, scenario="general_increase",
                output_path=out, verifier=verifier,
            )

    def test_reject_wrong_hashes_network_topic(self):
        rec = verified_record()
        # wrong payload hash in request
        store, out = self._store_with(rec)
        with self.assertRaises(ProofExportError):
            export_portable_proof(
                store_path=store.path, incident_id=rec.incident_id, payload_hash="0" * 64,
                assessment_date=rec.assessment_date, scenario=rec.scenario,
                output_path=out, verifier=mock_verifier(rec),
            )
        # wrong network/topic - model or exporter must reject
        from hedera_hcs.evidence import EvidenceContractError
        try:
            rec_bad_net = verified_record(overrides={"network": "mainnet"})
        except EvidenceContractError:
            rec_bad_net = None
        if rec_bad_net is not None:
            with self.assertRaises(ProofExportError):
                self._export(rec_bad_net)
        rec_bad_topic = verified_record(overrides={"topic_id": "0.0.999"})
        with self.assertRaises(ProofExportError):
            self._export(rec_bad_topic)

    def test_reject_authoritative_mismatch_and_unavailable(self):
        rec = verified_record()
        verifier = mock_verifier(rec, verify=FakeVerifyResult(verified=False, status=STATUS_MISMATCH, reason="mismatch"))
        with self.assertRaises(ProofExportError):
            self._export(rec, verifier=verifier)
        verifier2 = mock_verifier(rec, tx=FakeLookup(found=False, reason="timeout"))
        with self.assertRaises(ProofExportError):
            self._export(rec, verifier=verifier2)

    def test_reject_secret_like_fields_in_record(self):
        rec = verified_record()
        data = rec.to_dict()
        data["operator_private_key"] = "SECRET"
        # EvidenceRecord.from_dict/to_dict won't keep unknown field; export should refuse unknown fields
        store, out = self._store_with(rec)
        # tamper store file directly
        raw = json.loads(store.path.read_text())
        raw["records"][0]["operator_private_key"] = "SECRET"
        store.path.write_text(json.dumps(raw))
        with self.assertRaises(ProofExportError):
            export_portable_proof(
                store_path=store.path, incident_id=rec.incident_id, payload_hash=rec.payload_hash,
                assessment_date=rec.assessment_date, scenario=rec.scenario,
                output_path=out, verifier=mock_verifier(rec),
            )

    def test_safe_overwrite_protection(self):
        rec = verified_record()
        result, out = self._export(rec)
        self.assertTrue(out.exists())
        # overwrite verified proof refused
        with self.assertRaises(ProofExportError):
            self._export_to_existing(rec, out)
        store, _ = self._store_with(rec)
        with self.assertRaises(ProofExportError):
            self._export(rec, store_path=store.path, output_path=out, allow_overwrite=True)
        # corrupt/non-verified file can be overwritten only with allow_overwrite
        out.write_text("{not json", encoding="utf-8")
        store, _ = self._store_with(rec)
        res = export_portable_proof(
            store_path=store.path, incident_id=rec.incident_id, payload_hash=rec.payload_hash,
            assessment_date=rec.assessment_date, scenario=rec.scenario,
            output_path=out, verifier=mock_verifier(rec), allow_overwrite=True,
        )
        self.assertEqual(res["status"], "exported")

    def _export_to_existing(self, record, out):
        store, _ = self._store_with(record)
        return export_portable_proof(
            store_path=store.path, incident_id=record.incident_id, payload_hash=record.payload_hash,
            assessment_date=record.assessment_date, scenario=record.scenario,
            output_path=out, verifier=mock_verifier(record),
        )

    def test_exact_assessment_matching_and_no_cross_scenario(self):
        rec = verified_record()
        _, out = self._export(rec)
        proof = load_public_proof(out)
        # same query matches
        self.assertEqual(proof.record.scenario, "regional_outbreak")
        self.assertEqual(proof.record.assessment_date, "2024-03-18")
        # different scenario should not be exported by identity checks
        store, out2 = self._store_with(rec)
        with self.assertRaises(ProofExportError):
            export_portable_proof(
                store_path=store.path, incident_id=rec.incident_id, payload_hash=rec.payload_hash,
                assessment_date=rec.assessment_date, scenario="general_increase",
                output_path=out2, verifier=mock_verifier(rec),
            )


class JuryDemoTests(unittest.TestCase):
    def test_historical_proof_loads_and_tamper_is_disposable(self):
        proof_path = PROJECT_ROOT / "docs/evidence/hedera-testnet-proof.json"
        proof = load_public_proof(proof_path)
        before = proof_path.read_bytes()
        import importlib.util, sys
        spec = importlib.util.spec_from_file_location("hedera_jury_demo", PROJECT_ROOT / "scripts/hedera_jury_demo.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)

        env_bytes = canonical_json_bytes(proof.record.envelope)
        fake_live = mock.Mock()
        fake_live.status = STATUS_VERIFIED
        fake_live.verified = True
        fake_live.provenance = PROVENANCE_LIVE
        fake_live.to_dict.return_value = {"status": STATUS_VERIFIED, "verified": True, "provenance": PROVENANCE_LIVE}
        tx_lookup = mock.Mock()
        tx_lookup.to_dict.return_value = {"found": True, "result": "SUCCESS"}
        with mock.patch.object(mod, "reverify_public_proof", return_value=fake_live), \
             mock.patch.object(mod, "MirrorNodeVerifier") as mv:
            mv.return_value.lookup_message_by_timestamp.return_value = mock.Mock(
                found=True, message_bytes=env_bytes, sequence_number=proof.record.sequence_number,
                consensus_timestamp=proof.record.consensus_timestamp, reason=None
            )
            mv.return_value.lookup_transaction.return_value = tx_lookup
            result = mod.run_jury_demo(proof_path=proof_path)
        after = proof_path.read_bytes()
        self.assertEqual(before, after)
        self.assertFalse(result["writes_executed"])
        self.assertEqual(result["tamper"]["actual_original_comparison"], "MATCH")
        self.assertEqual(result["tamper"]["actual_modified_comparison"], "MISMATCH")
        self.assertEqual(result["tamper"]["additional_blockchain_transactions"], 0)
        self.assertTrue(result["tamper"]["original_proof_file_unchanged"])


if __name__ == "__main__":
    unittest.main()
