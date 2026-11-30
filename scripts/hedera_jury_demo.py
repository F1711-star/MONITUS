#!/usr/bin/env python3
"""Read-only jury demonstration for MONITUS Hedera evidence integrity.

Loads a genuine portable proof, recomputes local hashes, performs read-only
Mirror Node verification, compares retrieved HCS bytes, and runs a controlled
one-field tamper comparison on a disposable in-memory copy. No credentials, no
blockchain writes, no proof modification.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from hedera_hcs.canonical import canonical_incident, canonical_json_bytes, sha256_hex  # noqa: E402
from hedera_hcs.evidence import (  # noqa: E402
    PROVENANCE_LIVE_UNVERIFIED,
    STATUS_SUBMITTED,
)
from hedera_hcs.mirror import MirrorNodeVerifier, mirror_transaction_id  # noqa: E402
from hedera_hcs.portable import (  # noqa: E402
    DEFAULT_PROOF_PATH,
    PublicProofError,
    load_public_proof,
    reverify_public_proof,
)

DEFAULT_COMMAND_CENTER_PROOF = PROJECT_ROOT / "docs" / "evidence" / "hedera-command-center-proof.json"


def _dump(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _tamper_payload(payload: dict[str, Any]) -> tuple[dict[str, Any], str, Any, Any]:
    tampered = copy.deepcopy(payload)
    if "explanation" in tampered and isinstance(tampered["explanation"], str):
        field = "explanation"
        original = tampered["explanation"]
        tampered[field] = original + " [SYNTHETIC JURY TAMPER DEMO - NOT PUBLISHED]"
        return tampered, field, original, tampered[field]
    if "signal_status" in tampered:
        field = "signal_status"
        original = tampered["signal_status"]
        tampered[field] = "NORMAL" if original != "NORMAL" else "REGIONAL_SIGNAL_REQUIRES_REVIEW"
        return tampered, field, original, tampered[field]
    raise ValueError("No supported anchored field available for tamper demonstration")


def _verify_urls(record) -> list[str]:
    tx = record.transaction_id
    topic = record.topic_id
    seq = record.sequence_number
    consensus = record.consensus_timestamp
    urls = []
    if topic:
        urls.append(f"https://testnet.mirrornode.hedera.com/api/v1/topics/{topic}")
        if seq is not None:
            urls.append(f"https://testnet.mirrornode.hedera.com/api/v1/topics/{topic}/messages/{seq}")
        if consensus:
            urls.append(
                f"https://testnet.mirrornode.hedera.com/api/v1/topics/{topic}/messages?timestamp={consensus}"
            )
    if tx:
        urls.append(
            "https://testnet.mirrornode.hedera.com/api/v1/transactions/" + mirror_transaction_id(tx)
        )
    return urls


def run_jury_demo(
    *,
    proof_path: str | Path,
    mirror_node_url: str = "https://testnet.mirrornode.hedera.com",
    max_attempts: int = 3,
    timeout_seconds: float = 10.0,
) -> dict[str, Any]:
    proof = load_public_proof(proof_path)
    record = proof.record
    material = canonical_incident(record.canonical_payload)
    envelope_bytes = canonical_json_bytes(record.envelope)
    recomputed_payload_hash = material.payload_hash
    recomputed_envelope_hash = sha256_hex(envelope_bytes)

    verifier = MirrorNodeVerifier(
        mirror_node_url,
        max_attempts=max_attempts,
        timeout_seconds=timeout_seconds,
    )

    live = reverify_public_proof(proof, verifier=verifier)

    # Retrieve exact message bytes for explicit comparison display.
    message_bytes = None
    message_fetch = {"status": "not_attempted", "reason": None}
    try:
        if record.topic_id and record.consensus_timestamp:
            correlated = verifier.lookup_message_by_timestamp(
                record.topic_id, record.consensus_timestamp
            )
            if correlated.found and correlated.message_bytes is not None:
                message_bytes = correlated.message_bytes
                message_fetch = {
                    "status": "ok",
                    "matches_expected_envelope": message_bytes == envelope_bytes,
                    "retrieved_sha256": sha256_hex(message_bytes),
                    "sequence_number": correlated.sequence_number,
                    "consensus_timestamp": correlated.consensus_timestamp,
                }
            else:
                message_fetch = {
                    "status": "unavailable",
                    "reason": correlated.reason or "message not found",
                }
    except Exception as exc:  # noqa: BLE001 - read-only demo must report, not crash
        message_fetch = {"status": "unavailable", "reason": f"{type(exc).__name__}: {exc}"}

    tx_lookup = {"status": "not_attempted"}
    try:
        if record.transaction_id:
            lookup = verifier.lookup_transaction(record.transaction_id)
            tx_lookup = lookup.to_dict() if hasattr(lookup, "to_dict") else dict(lookup.__dict__)
    except Exception as exc:  # noqa: BLE001
        tx_lookup = {"status": "error", "reason": f"{type(exc).__name__}: {exc}"}

    tampered_payload, field, original_value, modified_value = _tamper_payload(
        record.canonical_payload
    )
    tampered_hash = canonical_incident(tampered_payload).payload_hash

    result = {
        "mode": "read_only_jury_demo",
        "writes_executed": False,
        "proof_path": str(Path(proof_path)),
        "proof_trusted_captured": proof.trusted_captured,
        "proof_provenance": proof.provenance,
        "incident_id": record.incident_id,
        "assessment_date": record.assessment_date,
        "scenario": record.scenario,
        "canonical_schema_version": record.canonical_schema_version,
        "envelope_schema_version": record.envelope.get("schema_version"),
        "canonical_payload_hash": recomputed_payload_hash,
        "envelope_hash": recomputed_envelope_hash,
        "network": record.network,
        "topic_id": record.topic_id,
        "transaction_id": record.transaction_id,
        "sequence_number": record.sequence_number,
        "consensus_timestamp": record.consensus_timestamp,
        "mirror_node_urls": _verify_urls(record),
        "local_integrity": {
            "payload_hash_matches_record": recomputed_payload_hash == record.payload_hash,
            "envelope_hash_matches_record": recomputed_envelope_hash == record.envelope_sha256,
            "envelope_bytes_match_record": envelope_bytes == canonical_json_bytes(material.envelope),
        },
        "live_verification": live.to_dict() if hasattr(live, "to_dict") else live,
        "transaction_lookup": tx_lookup,
        "message_fetch": message_fetch,
        "tamper": {
            "performed": True,
            "published": False,
            "modified_field": field,
            "original_value": original_value,
            "modified_value": modified_value,
            "original_canonical_hash": recomputed_payload_hash,
            "anchored_hedera_hash": record.payload_hash,
            "actual_original_comparison": "MATCH"
            if recomputed_payload_hash == record.payload_hash
            else "MISMATCH",
            "modified_canonical_hash": tampered_hash,
            "actual_modified_comparison": "MATCH"
            if tampered_hash == record.payload_hash
            else "MISMATCH",
            "original_evidence_unchanged": True,
            "original_proof_file_unchanged": True,
            "additional_blockchain_transactions": 0,
        },
        "limitations": [
            "Hedera proves integrity, ordering and timestamp of the anchored hash; it does not prove clinical accuracy.",
            "If live verification is unavailable, local hash comparison remains valid but live network verification is inconclusive.",
            "The tampered copy is in-memory only and is never submitted.",
        ],
    }

    if live.status in {STATUS_SUBMITTED} or live.provenance == PROVENANCE_LIVE_UNVERIFIED:
        result["limitations"].insert(
            0,
            "Live network verification was not fully conclusive; local cryptographic comparison is still reported separately.",
        )
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Read-only MONITUS Hedera jury demo")
    parser.add_argument(
        "--proof",
        default=str(DEFAULT_PROOF_PATH),
        help="Portable proof path (default: historical Sprint 02 proof)",
    )
    parser.add_argument("--mirror-node-url", default="https://testnet.mirrornode.hedera.com")
    parser.add_argument("--max-attempts", type=int, default=3)
    parser.add_argument("--timeout-seconds", type=float, default=10.0)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result = run_jury_demo(
            proof_path=args.proof,
            mirror_node_url=args.mirror_node_url,
            max_attempts=args.max_attempts,
            timeout_seconds=args.timeout_seconds,
        )
    except Exception as exc:  # noqa: BLE001
        _dump({"error": f"{type(exc).__name__}: {exc}"})
        return 1
    _dump(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
