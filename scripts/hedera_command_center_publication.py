#!/usr/bin/env python3
"""Prepare and, with explicit authorization, publish Command Center evidence.

``prepare`` is an offline dry run: it reads only tracked JSON files, recomputes
the exact v2 canonical material and checks the golden artifact. It never reads
credentials, creates a store, calls a network or submits an HCS message.

``publish`` requires the explicit ``--allow-testnet-publish`` flag. It uses an
existing configured testnet topic and never creates a topic, wallet, contract or
new environment.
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

from hedera_hcs import (  # noqa: E402
    DEFAULT_ASSESSMENT_PATH,
    DEFAULT_GOLDEN_PATH,
    DEFAULT_PUBLICATION_STORE_PATH,
    DEFAULT_SCENARIO,
    load_golden_artifact,
    load_reference_assessment,
    prepare_command_center_publication,
    publish_prepared_assessment,
)


def _dump(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _prepared(args: argparse.Namespace) -> dict[str, Any]:
    assessment = load_reference_assessment(args.assessment)
    golden = load_golden_artifact(args.golden)
    return prepare_command_center_publication(
        assessment, scenario=args.scenario, golden=golden
    )


def cmd_prepare(args: argparse.Namespace) -> dict[str, Any]:
    return _prepared(args)


def cmd_publish(args: argparse.Namespace) -> dict[str, Any]:
    plan = _prepared(args)
    return publish_prepared_assessment(
        plan,
        store_path=args.store,
        allow_writes=args.allow_testnet_publish,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Guarded MONITUS Command Center HCS evidence publication"
    )
    parser.add_argument(
        "--assessment",
        default=str(DEFAULT_ASSESSMENT_PATH),
        help="Tracked synthetic assessment fixture",
    )
    parser.add_argument(
        "--golden",
        default=str(DEFAULT_GOLDEN_PATH),
        help="Tracked golden artifact with expected hashes",
    )
    parser.add_argument(
        "--store",
        default=str(DEFAULT_PUBLICATION_STORE_PATH),
        help="Evidence store used only by the authorized publish command",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    prepare = sub.add_parser("prepare", help="Offline dry run; no credentials or network")
    prepare.add_argument("--scenario", default=DEFAULT_SCENARIO)
    prepare.set_defaults(func=cmd_prepare)

    publish = sub.add_parser(
        "publish", help="Explicitly authorized testnet publication (no topic creation)"
    )
    publish.add_argument("--scenario", default=DEFAULT_SCENARIO)
    publish.add_argument(
        "--allow-testnet-publish",
        action="store_true",
        help="Explicitly authorize one testnet HCS write",
    )
    publish.set_defaults(func=cmd_publish)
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
