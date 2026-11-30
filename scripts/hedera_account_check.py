#!/usr/bin/env python3
"""Read-only Hedera testnet account and optional topic verification."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from hedera_hcs.mirror import MirrorNodeVerifier  # noqa: E402
from hedera_hcs.testnet import TestnetConfig, TestnetHCSAdapter  # noqa: E402


def main() -> int:
    result: dict[str, Any] = {"writes_executed": False}
    try:
        config = TestnetConfig.from_env()
        adapter = TestnetHCSAdapter(config=config)
        verifier = MirrorNodeVerifier(config.mirror_node_url, max_attempts=3, timeout_seconds=10)
        try:
            account = adapter.check_account()
            result.update(
                {
                    "status": "ok",
                    "balance_source": "hiero_sdk_query",
                    "network": account.network,
                    "account_id": account.account_id,
                    "balance_hbars": account.balance_hbars,
                    "sufficient_for_demo": account.balance_hbars > 0,
                }
            )
        except Exception as sdk_error:  # noqa: BLE001 - testnet BUSY is common; fall back to Mirror
            mirrored = verifier.get_account_info(str(config.account_id))
            if not mirrored.get("found"):
                raise RuntimeError(
                    "Both SDK and Mirror Node account checks failed; "
                    f"SDK: {type(sdk_error).__name__}; Mirror: {mirrored.get('reason')}"
                ) from sdk_error
            result.update(
                {
                    "status": "ok",
                    "balance_source": "mirror_node_rest_api",
                    "network": "testnet",
                    "account_id": mirrored["account_id"],
                    "balance_hbars": mirrored["balance_hbars"],
                    "sufficient_for_demo": mirrored["balance_hbars"] > 0,
                    "sdk_query_note": type(sdk_error).__name__,
                }
            )
        if config.topic_id:
            result["topic"] = verifier.get_topic_info(config.topic_id)
        else:
            result["topic"] = None
    except Exception as exc:  # noqa: BLE001 - CLI reports a structured error
        result["status"] = "error"
        result["error"] = f"{type(exc).__name__}: {exc}"
        return_code = 1
    else:
        return_code = 0
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return return_code


if __name__ == "__main__":
    raise SystemExit(main())
