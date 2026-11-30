"""Opt-in Hedera testnet HCS adapter.

The SDK is imported lazily so normal MONITUS tests need no credentials,
internet access or HBAR. Network-writing operations additionally require an
explicit boolean opt-in from the caller.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping
from urllib.parse import urlparse

DEFAULT_MIRROR_NODE_URL = "https://testnet.mirrornode.hedera.com"
DEFAULT_ENV_FILE = Path(".env")

TransactionIdCallback = Callable[[str, str], None]


class HederaAdapterError(RuntimeError):
    """Base error for the testnet adapter."""


class ConfigurationError(HederaAdapterError):
    """Missing, invalid or forbidden configuration."""


class AuthorizationError(HederaAdapterError):
    """Raised when a network-writing operation was not explicitly authorized."""


class SubmissionError(HederaAdapterError):
    """Raised when an HCS submission attempt failed.

    ``transaction_id`` may be present even when the outcome is unknown. This
    allows the service to persist an unresolved real attempt instead of blindly
    resubmitting.
    """

    def __init__(self, message: str, transaction_id: str | None = None) -> None:
        super().__init__(message)
        self.transaction_id = transaction_id


@dataclass(frozen=True)
class TestnetConfig:
    """Operator and topic configuration loaded only from env or ignored .env."""

    network: str = "testnet"
    account_id: str | None = None
    private_key: str | None = None
    private_key_type: str | None = None
    topic_id: str | None = None
    mirror_node_url: str = DEFAULT_MIRROR_NODE_URL

    def __repr__(self) -> str:  # pragma: no cover - defensive secret redaction
        return (
            "TestnetConfig(network={!r}, account_id={!r}, private_key=<redacted>, "
            "private_key_type={!r}, topic_id={!r}, mirror_node_url={!r})".format(
                self.network,
                self.account_id,
                self.private_key_type,
                self.topic_id,
                self.mirror_node_url,
            )
        )

    @classmethod
    def from_env(
        cls,
        environ: Mapping[str, str] | None = None,
        env_file: str | Path | None = DEFAULT_ENV_FILE,
    ) -> "TestnetConfig":
        """Load HEDERA_* variables, with process environment taking precedence.

        ``.env`` is expected to be ignored by Git. No value is logged or printed.
        """
        env_map: dict[str, str] = {}
        if env_file is not None:
            env_map.update(_read_env_file(Path(env_file)))
        if environ is None:
            environ = os.environ
        for key in (
            "HEDERA_NETWORK",
            "NETWORK",
            "HEDERA_ACCOUNT_ID",
            "OPERATOR_ID",
            "HEDERA_PRIVATE_KEY",
            "OPERATOR_KEY",
            "HEDERA_PRIVATE_KEY_TYPE",
            "HEDERA_TOPIC_ID",
            "HEDERA_MIRROR_NODE_URL",
        ):
            value = environ.get(key)
            if value is not None:
                env_map[key] = value

        network = env_map.get("HEDERA_NETWORK") or env_map.get("NETWORK") or "testnet"
        _reject_non_testnet(network)
        mirror = env_map.get("HEDERA_MIRROR_NODE_URL") or DEFAULT_MIRROR_NODE_URL
        _validate_mirror_url(mirror)
        key_type = env_map.get("HEDERA_PRIVATE_KEY_TYPE")
        _validate_key_type(key_type)
        return cls(
            network="testnet",
            account_id=env_map.get("HEDERA_ACCOUNT_ID") or env_map.get("OPERATOR_ID") or None,
            private_key=env_map.get("HEDERA_PRIVATE_KEY") or env_map.get("OPERATOR_KEY") or None,
            private_key_type=(key_type or None),
            topic_id=env_map.get("HEDERA_TOPIC_ID") or None,
            mirror_node_url=mirror.rstrip("/"),
        )

    def require_operator_credentials(self) -> None:
        """Validate operator fields needed for queries and topic creation."""
        _reject_non_testnet(self.network)
        _validate_mirror_url(self.mirror_node_url)
        _validate_key_type(self.private_key_type)
        missing = []
        if not self.account_id:
            missing.append("HEDERA_ACCOUNT_ID")
        if not self.private_key:
            missing.append("HEDERA_PRIVATE_KEY")
        if missing:
            raise ConfigurationError(
                "Missing required Hedera configuration: " + ", ".join(missing)
            )

    def require_submission_credentials(self) -> None:
        """Validate fields needed for an HCS write; never called for offline mode."""
        self.require_operator_credentials()
        if not self.topic_id:
            raise ConfigurationError("Missing required Hedera configuration: HEDERA_TOPIC_ID")


@dataclass(frozen=True)
class SubmissionResult:
    """Receipt-derived state; never constitutes independent verification."""

    status: str
    transaction_id: str | None
    topic_id: str | None
    sequence_number: int | None
    last_error: str | None = None


@dataclass(frozen=True)
class TopicCreationResult:
    """Result of the separate, explicitly authorized topic creation command."""

    topic_id: str
    transaction_id: str | None


@dataclass(frozen=True)
class ReceiptRecoveryResult:
    """Authoritative receipt data for a previously generated transaction ID."""

    status: str
    transaction_id: str
    topic_id: str | None = None
    sequence_number: int | None = None
    last_error: str | None = None


@dataclass(frozen=True)
class AccountCheckResult:
    """Sanitized read-only account verification result."""

    account_id: str
    balance_hbars: float
    network: str = "testnet"


def _read_env_file(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        raise ConfigurationError(f"Cannot read local env file: {exc}") from exc
    values: dict[str, str] = {}
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        values[key] = value
    return values


def _reject_non_testnet(network: str) -> None:
    normalized = str(network).strip().lower()
    if normalized in ("mainnet", "previewnet"):
        raise ConfigurationError(f"{normalized} configuration is explicitly not permitted")
    if normalized != "testnet":
        raise ConfigurationError(f"Unsupported Hedera network: {network!r}; only testnet is allowed")


def _validate_key_type(key_type: str | None) -> None:
    if key_type is None:
        return
    normalized = key_type.strip().lower()
    if normalized not in ("ed25519", "ecdsa", "der"):
        raise ConfigurationError(
            "HEDERA_PRIVATE_KEY_TYPE must be ed25519, ecdsa or der when specified"
        )


def _validate_mirror_url(url: str) -> None:
    parsed = urlparse(str(url))
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ConfigurationError("HEDERA_MIRROR_NODE_URL must be an http(s) URL")
    host = (parsed.hostname or "").lower()
    if "mainnet" in host:
        raise ConfigurationError("Mainnet Mirror Node configuration is explicitly not permitted")


def _load_sdk() -> Any:
    try:
        import hiero_sdk_python as sdk  # noqa: PLC0415 - optional runtime dependency
    except ImportError as exc:
        raise ConfigurationError(
            "hiero-sdk-python is required for real HCS writes; install requirements-hedera.txt"
        ) from exc
    return sdk


def _default_client_factory(sdk: Any, config: TestnetConfig) -> tuple[Any, Any]:
    """Build a testnet-only client; never uses Client.for_mainnet()."""
    client = sdk.Client.for_testnet()
    account_id = sdk.AccountId.from_string(config.account_id)
    parsers = {
        "ed25519": "from_string_ed25519",
        "ecdsa": "from_string_ecdsa",
        "der": "from_string_der",
    }
    parser_name = parsers.get((config.private_key_type or "").strip().lower())
    parser = getattr(sdk.PrivateKey, parser_name, None) if parser_name else None
    if not callable(parser):
        parser = sdk.PrivateKey.from_string
    private_key = parser(config.private_key)
    client.set_operator(account_id, private_key)
    return client, private_key


def _stringify(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _sequence_from_receipt(receipt: Any) -> int | None:
    for name in ("topic_sequence_number", "sequence_number"):
        value = getattr(receipt, name, None)
        if value is None:
            continue
        try:
            number = int(value)
        except (TypeError, ValueError):
            continue
        if number > 0:
            return number
    return None


def _status_name(receipt: Any, sdk: Any | None = None) -> str:
    status = getattr(receipt, "status", None)
    name = getattr(status, "name", None)
    if isinstance(name, str) and name:
        return name.upper()
    if isinstance(status, int):
        success = getattr(getattr(sdk, "ResponseCode", None), "SUCCESS", 0)
        return "SUCCESS" if status == success else f"CODE_{status}"
    return str(status).upper()


def _redact(message: str, config: TestnetConfig) -> str:
    if config.private_key:
        message = message.replace(config.private_key, "<redacted>")
    return message


def _close_client(client: Any) -> None:
    close = getattr(client, "close", None)
    if callable(close):
        try:
            close()
        except Exception:  # pragma: no cover - cleanup must not mask primary error
            pass


def _public_key(operator_key: Any) -> Any | None:
    """Return a public key object from a parsed SDK private key, when available."""
    method = getattr(operator_key, "public_key", None)
    if not callable(method):
        return None
    try:
        return method()
    except Exception:  # pragma: no cover - defensive; creation then fails explicitly
        return None


class TestnetHCSAdapter:
    """Submit minimal evidence envelopes to an existing HCS testnet topic."""

    source = "hedera_testnet"

    def __init__(
        self,
        config: TestnetConfig | None = None,
        *,
        sdk_factory: Callable[[], Any] | None = None,
        client_factory: Callable[[Any, TestnetConfig], tuple[Any, Any]] | None = None,
    ) -> None:
        self.config = config if config is not None else TestnetConfig.from_env()
        self._sdk_factory = sdk_factory or _load_sdk
        self._client_factory = client_factory or _default_client_factory

    def submit(
        self,
        envelope_bytes: bytes,
        *,
        allow_writes: bool = False,
        on_transaction_id: TransactionIdCallback | None = None,
    ) -> SubmissionResult:
        """Submit exact bytes and return receipt-derived data only.

        ``allow_writes`` must be explicitly ``True``. ``on_transaction_id`` is
        invoked after the transaction is built but before execution so the
        service can persist a recoverable unresolved attempt.
        """
        if not allow_writes:
            raise AuthorizationError(
                "HCS write not authorized; pass --allow-submit and use testnet only"
            )
        self.config.require_submission_credentials()
        if not isinstance(envelope_bytes, bytes) or not envelope_bytes:
            raise ConfigurationError("HCS envelope bytes must be non-empty bytes")

        sdk = self._sdk_factory()
        client: Any = None
        captured_tx_id: str | None = None
        topic_text = str(self.config.topic_id)
        try:
            client, operator_key = self._client_factory(sdk, self.config)
            topic_id = sdk.TopicId.from_string(topic_text)
            transaction = sdk.TopicMessageSubmitTransaction(
                topic_id=topic_id,
                message=envelope_bytes,
            )
            transaction.freeze_with(client).sign(operator_key)
            captured_tx_id = _stringify(getattr(transaction, "transaction_id", None))
            if on_transaction_id is not None and captured_tx_id is not None:
                on_transaction_id(captured_tx_id, topic_text)

            receipt = transaction.execute(client)
            status = _status_name(receipt, sdk)
            if status != "SUCCESS":
                return SubmissionResult(
                    status="failed",
                    transaction_id=_stringify(getattr(receipt, "transaction_id", None)) or captured_tx_id,
                    topic_id=topic_text,
                    sequence_number=None,
                    last_error=f"HCS receipt status={status}",
                )
            return SubmissionResult(
                status="submitted",
                transaction_id=_stringify(getattr(receipt, "transaction_id", None)) or captured_tx_id,
                topic_id=topic_text,
                sequence_number=_sequence_from_receipt(receipt),
            )
        except (AuthorizationError, ConfigurationError):
            raise
        except Exception as exc:
            message = _redact(f"HCS submission failed: {type(exc).__name__}: {exc}", self.config)
            raise SubmissionError(message, transaction_id=captured_tx_id) from exc
        finally:
            if client is not None:
                _close_client(client)

    def create_topic(self, *, allow_topic_create: bool = False) -> TopicCreationResult:
        """Create a topic only with a separate explicit authorization flag."""
        if not allow_topic_create:
            raise AuthorizationError(
                "Topic creation not authorized; pass --allow-topic-create and use testnet only"
            )
        self.config.require_operator_credentials()
        sdk = self._sdk_factory()
        client: Any = None
        try:
            client, operator_key = self._client_factory(sdk, self.config)
            publisher_key = _public_key(operator_key)
            if publisher_key is None:
                raise ConfigurationError(
                    "The operator key does not expose a public key; cannot set a topic submit key"
                )
            transaction = sdk.TopicCreateTransaction(
                memo="MONITUS HCS incident evidence anchors (testnet)",
                admin_key=publisher_key,
                submit_key=publisher_key,
            )
            transaction.freeze_with(client).sign(operator_key)
            transaction_id = _stringify(getattr(transaction, "transaction_id", None))
            receipt = transaction.execute(client)
            if _status_name(receipt, sdk) != "SUCCESS":
                raise SubmissionError(
                    f"Topic creation receipt status={_status_name(receipt, sdk)}",
                    transaction_id=transaction_id,
                )
            topic_id = _stringify(getattr(receipt, "topic_id", None))
            if topic_id is None:
                raise SubmissionError("Topic creation receipt did not contain a topic ID", transaction_id)
            return TopicCreationResult(topic_id=topic_id, transaction_id=transaction_id)
        except (AuthorizationError, ConfigurationError, SubmissionError):
            raise
        except Exception as exc:
            raise SubmissionError(
                _redact(f"Topic creation failed: {type(exc).__name__}: {exc}", self.config)
            ) from exc
        finally:
            if client is not None:
                _close_client(client)

    def get_receipt(self, transaction_id: str) -> ReceiptRecoveryResult:
        """Retrieve an existing receipt without generating any new transaction."""
        self.config.require_operator_credentials()
        if not isinstance(transaction_id, str) or not transaction_id.strip():
            raise ConfigurationError("transaction_id must be a non-empty string")
        sdk = self._sdk_factory()
        client: Any = None
        try:
            client, _ = self._client_factory(sdk, self.config)
            parsed = sdk.TransactionId.from_string(transaction_id)
            query = sdk.TransactionGetReceiptQuery(transaction_id=parsed)
            receipt = query.execute(client)
            status = _status_name(receipt, sdk)
            return ReceiptRecoveryResult(
                status=status,
                transaction_id=_stringify(getattr(receipt, "transaction_id", None)) or transaction_id,
                topic_id=_stringify(getattr(receipt, "topic_id", None)),
                sequence_number=_sequence_from_receipt(receipt),
                last_error=None if status == "SUCCESS" else f"Receipt status={status}",
            )
        except (AuthorizationError, ConfigurationError):
            raise
        except Exception as exc:
            raise SubmissionError(
                _redact(
                    f"Receipt recovery failed: {type(exc).__name__}: {exc}",
                    self.config,
                ),
                transaction_id=transaction_id,
            ) from exc
        finally:
            if client is not None:
                _close_client(client)

    def check_account(self) -> AccountCheckResult:
        """Read-only account existence and HBAR balance check on testnet."""
        self.config.require_operator_credentials()
        sdk = self._sdk_factory()
        client: Any = None
        try:
            client, _ = self._client_factory(sdk, self.config)
            account_id = sdk.AccountId.from_string(str(self.config.account_id))
            query = sdk.CryptoGetAccountBalanceQuery(account_id=account_id)
            balance = query.execute(client)
            hbars = balance.hbars.to_hbars()
            return AccountCheckResult(
                account_id=str(self.config.account_id),
                balance_hbars=float(hbars),
            )
        except (AuthorizationError, ConfigurationError):
            raise
        except Exception as exc:
            raise SubmissionError(
                _redact(
                    f"Account verification failed: {type(exc).__name__}: {exc}",
                    self.config,
                )
            ) from exc
        finally:
            if client is not None:
                _close_client(client)

    def close(self) -> None:
        """No persistent client is held between calls."""
        return None
