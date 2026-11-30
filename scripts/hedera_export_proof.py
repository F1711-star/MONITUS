#!/usr/bin/env python3
"""Export a sanitized portable proof from an existing verified evidence store.

This command performs read-only Mirror Node verification before export. It never
submits HCS messages, creates topics, generates transaction IDs, or requires
signing credentials.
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

from hedera_hcs.proof_export import (  # noqa: E402
    APPROVED_NETWORK,
    APPROVED_TOPIC_ID,
    FUTURE_COMMAND_CENTER_PROOF_PATH,
    export_portable_proof,
)
from hedera_hcs.persistence import DEFAULT_STORE_PATH  # noqa: E402


def _dump(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def cmd_export(args: argparse.Namespace) -> dict[str, Any]:
    return export_portable_proof(
        store_path=args.store,
        incident_id=args.incident_id,
        payload_hash=args.payload_hash,
        assessment_date=args.assessment_date,
        scenario=args.scenario,
        output_path=args.output,
        expected_topic_id=args.topic_id,
        expected_network=args.network,
        allow_overwrite=args.allow_overwrite,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Export a sanitized genuine portable Hedera proof artifact"
    )
    parser.add_argument("--store", default=str(DEFAULT_STORE_PATH), help="Evidence store path")
    sub = parser.add_subparsers(dest="command", required=True)

    export = sub.add_parser("export", help="Read-only verified export from an existing store record")
    export.add_argument("--incident-id", required=True)
    export.add_argument("--payload-hash", required=True)
    export.add_argument("--assessment-date", required=True)
    export.add_argument("--scenario", required=True)
    export.add_argument(
        "--output",
        default=str(FUTURE_COMMAND_CENTER_PROOF_PATH),
        help="Output portable proof path",
    )
    export.add_argument("--topic-id", default=APPROVED_TOPIC_ID)
    export.add_argument("--network", default=APPROVED_NETWORK)
    export.add_argument(
        "--allow-overwrite",
        action="store_true",
        help="Allow overwriting a non-verified output file; verified proofs are still protected",
    )
    export.set_defaults(func=cmd_export)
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