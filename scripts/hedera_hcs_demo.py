#!/usr/bin/env python3
"""Reproducible MONITUS HCS demonstrations.

All commands are local by default. Only ``submit`` with ``--allow-submit`` and
``create-topic`` with ``--allow-topic-create`` can write to Hedera testnet.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from hedera_hcs import HCSEvidenceService  # noqa: E402
from hedera_hcs.canonical import canonical_incident  # noqa: E402
from hedera_hcs.persistence import DEFAULT_STORE_PATH, EvidenceStore  # noqa: E402
from hedera_hcs.testnet import TestnetConfig, TestnetHCSAdapter  # noqa: E402

DEFAULT_INCIDENT = PROJECT_ROOT / "data" / "synthetic" / "hedera_incident.json"


def _load_incident(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SystemExit(f"Cannot read synthetic incident {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise SystemExit("Synthetic incident must be a JSON object")
    return data


def _dump(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def cmd_offline(args: argparse.Namespace) -> dict[str, Any]:
    service = HCSEvidenceService(store=EvidenceStore(args.store))
    incident = _load_incident(Path(args.incident))
    record = service.create_offline_evidence(incident)
    material = service.build_material(incident)
    return {
        "mode": "offline_simulation",
        "operation": "A_offline",
        "canonical_payload": material.payload,
        "payload_hash": material.payload_hash,
        "hcs_envelope": material.envelope,
        "envelope_sha256": material.envelope_sha256,
        "evidence": record.to_dict(),
        "note": "No Hedera transaction was created; metadata is null and status is simulated.",
    }


def cmd_submit(args: argparse.Namespace) -> dict[str, Any]:
    service = HCSEvidenceService(store=EvidenceStore(args.store))
    incident = _load_incident(Path(args.incident))
    material = service.build_material(incident)
    record = service.submit_testnet(incident, allow_writes=args.allow_submit)
    return {
        "mode": "hedera_testnet",
        "operation": "B_authorized_testnet",
        "payload_hash": material.payload_hash,
        "hcs_envelope": material.envelope,
        "envelope_sha256": material.envelope_sha256,
        "evidence": record.to_dict(),
        "note": "Receipt submission is not independent verification. Run the verify command.",
    }


def cmd_verify(args: argparse.Namespace) -> dict[str, Any]:
    service = HCSEvidenceService(store=EvidenceStore(args.store))
    record = service.verify_existing(args.incident_id, args.payload_hash)
    return {
        "mode": "mirror_node_verification_only",
        "operation": "C_verification_only",
        "evidence": record.to_dict(),
        "verification_notice": "No HCS message was published by this command.",
    }


def cmd_tamper(args: argparse.Namespace) -> dict[str, Any]:
    service = HCSEvidenceService(store=EvidenceStore(args.store))
    incident = _load_incident(Path(args.incident))
    record = service.store.get_latest(args.incident_id)
    if record is None:
        raise SystemExit("No stored evidence found; run the offline or submit demonstration first")
    original_material = canonical_incident(incident)
    tampered = dict(incident)
    tampered["signal_status"] = "NORMAL" if incident.get("signal_status") != "NORMAL" else "REGIONAL_SIGNAL_REQUIRES_REVIEW"
    try:
        tampered_material = canonical_incident(tampered)
        tampered_hash: str | None = tampered_material.payload_hash
        error: str | None = None
    except ValueError as exc:
        tampered_hash = None
        error = str(exc)
    return {
        "mode": "local_tamper_check",
        "operation": "D_tamper",
        "incident_id": args.incident_id,
        "original_payload_hash": record.payload_hash,
        "tampered_input": tampered,
        "tampered_payload_hash": tampered_hash,
        "matches_anchored_hash": tampered_hash == record.payload_hash,
        "published": False,
        "canonicalization_error": error,
        "note": "The tampered copy was not submitted to HCS.",
    }


def cmd_create_topic(args: argparse.Namespace) -> dict[str, Any]:
    adapter = TestnetHCSAdapter(config=TestnetConfig.from_env())
    result = adapter.create_topic(allow_topic_create=args.allow_topic_create)
    return {
        "mode": "hedera_testnet",
        "operation": "create_topic_explicit_authorization",
        "topic_id": result.topic_id,
        "transaction_id": result.transaction_id,
        "next_step": "Set HEDERA_TOPIC_ID to this topic ID before running submit.",
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="MONITUS Hedera HCS evidence demonstrations")
    parser.add_argument(
        "--store",
        default=str(DEFAULT_STORE_PATH),
        help="Local JSON evidence store path (default: data/hedera/evidence.json)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    offline = sub.add_parser("offline", help="A: local canonicalization and simulated evidence")
    offline.add_argument("--incident", default=str(DEFAULT_INCIDENT))
    offline.set_defaults(func=cmd_offline)

    submit = sub.add_parser("submit", help="B: authorized testnet submission")
    submit.add_argument("--incident", default=str(DEFAULT_INCIDENT))
    submit.add_argument(
        "--allow-submit",
        action="store_true",
        help="Explicitly authorize a testnet HCS write",
    )
    submit.set_defaults(func=cmd_submit)

    verify = sub.add_parser("verify", help="C: verification-only using recorded identifiers")
    verify.add_argument("--incident-id", required=True)
    verify.add_argument("--payload-hash")
    verify.set_defaults(func=cmd_verify)

    tamper = sub.add_parser("tamper", help="D: local-only tamper detection")
    tamper.add_argument("--incident", default=str(DEFAULT_INCIDENT))
    tamper.add_argument("--incident-id", required=True)
    tamper.set_defaults(func=cmd_tamper)

    create = sub.add_parser("create-topic", help="Separate explicit topic creation command")
    create.add_argument(
        "--allow-topic-create",
        action="store_true",
        help="Explicitly authorize testnet topic creation",
    )
    create.set_defaults(func=cmd_create_topic)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result = args.func(args)
    except Exception as exc:  # noqa: BLE001 - CLI must return a structured error
        _dump({"error": f"{type(exc).__name__}: {exc}"})
        return 1
    _dump(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
