#!/usr/bin/env python3
"""No-write runtime validation of the pinned Hiero Python SDK.

This command constructs and freezes/signs real SDK objects but never executes
a transaction or query. It uses a locally generated throwaway key, never the
operator key from the environment.
"""

from __future__ import annotations

import importlib.metadata
import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def main() -> int:
    result: dict[str, Any] = {"network": "testnet", "writes_executed": False}
    try:
        import hiero_sdk_python as sdk

        result["sdk_version"] = importlib.metadata.version("hiero-sdk-python")
        result["python_version"] = sys.version.split()[0]

        client = sdk.Client.for_testnet()
        result["client_for_testnet"] = True
        account = sdk.AccountId.from_string("0.0.2")
        result["account_id_parsed"] = str(account)

        generated = sdk.PrivateKey.generate_ed25519()
        parsed = sdk.PrivateKey.from_string(generated.to_string())
        public_key = parsed.public_key()
        result["private_key_parsed"] = True
        result["public_key_derived"] = True
        client.set_operator(account, parsed)

        topic_id = sdk.TopicId.from_string("0.0.1")
        submit = sdk.TopicMessageSubmitTransaction(
            topic_id=topic_id,
            message=b'{"schema_version":"monitus.hcs.evidence.v1"}',
        )
        submit.freeze_with(client).sign(parsed)
        result["message_transaction_frozen_signed"] = True
        result["message_transaction_id"] = str(submit.transaction_id)

        create = sdk.TopicCreateTransaction(
            memo="MONITUS runtime validation",
            admin_key=public_key,
            submit_key=public_key,
        )
        create.freeze_with(client).sign(parsed)
        result["topic_transaction_frozen_signed"] = True
        result["topic_receipt_api_available"] = hasattr(sdk, "TransactionGetReceiptQuery")
        result["balance_query_api_available"] = hasattr(sdk, "CryptoGetAccountBalanceQuery")

        receipt_query = sdk.TransactionGetReceiptQuery(
            transaction_id=sdk.TransactionId.from_string(str(submit.transaction_id))
        )
        result["receipt_query_constructed"] = receipt_query is not None
        balance_query = sdk.CryptoGetAccountBalanceQuery(account_id=account)
        result["balance_query_constructed"] = balance_query is not None
        client.close()
        result["client_closed"] = True
        result["status"] = "ok"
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
