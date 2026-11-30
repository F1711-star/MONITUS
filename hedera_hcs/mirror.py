"""Independent Hedera Mirror Node verification of HCS evidence envelopes."""

from __future__ import annotations

import base64
import binascii
import json
import re
import socket
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable
from urllib.parse import quote, urlparse

from .canonical import canonical_json_bytes, parse_envelope
from .evidence import STATUS_FAILED, STATUS_MISMATCH, STATUS_PENDING, STATUS_VERIFIED
from .testnet import ConfigurationError, _validate_mirror_url

TOPIC_ID_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")
TRANSACTION_ID_PATTERN = re.compile(r"^\d+\.\d+\.\d+[-@]\d+(?:[.-]\d+)?$")
MIRROR_TRANSACTION_ID_PATTERN = re.compile(r"^\d+\.\d+\.\d+-\d{1,10}-\d{1,9}$")
TIMESTAMP_PATTERN = re.compile(r"^\d{1,10}\.\d{1,9}$")

UrlOpen = Callable[..., Any]


class _RetryableVerificationError(RuntimeError):
    """Temporary indexing, transport or malformed-response condition."""


class _PermanentVerificationError(RuntimeError):
    """Integrity mismatch or permanently invalid retrieved message."""

    def __init__(self, message: str, status: str) -> None:
        super().__init__(message)
        self.status = status


def mirror_transaction_id(transaction_id: str) -> str:
    """Convert an SDK transaction ID to the Mirror Node path representation."""
    if not isinstance(transaction_id, str) or not TRANSACTION_ID_PATTERN.fullmatch(transaction_id.strip()):
        raise ConfigurationError("transaction_id must be a Hedera ID such as 0.0.100@123.000000000")
    text = transaction_id.strip()
    if MIRROR_TRANSACTION_ID_PATTERN.fullmatch(text):
        return text
    account, timestamp = text.split("@", 1)
    seconds, _, nanos = timestamp.partition(".")
    nanos = (nanos + "000000000")[:9]
    return f"{account}-{seconds}-{nanos}"


@dataclass(frozen=True)
class TransactionLookupResult:
    """Authoritative Mirror Node transaction association data."""

    found: bool
    transaction_id: str
    consensus_timestamp: str | None = None
    topic_id: str | None = None
    result: str | None = None
    name: str | None = None
    reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "found": self.found,
            "transaction_id": self.transaction_id,
            "consensus_timestamp": self.consensus_timestamp,
            "topic_id": self.topic_id,
            "result": self.result,
            "name": self.name,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class TimestampMessageResult:
    """One unambiguous topic message correlated by consensus timestamp."""

    found: bool
    topic_id: str
    consensus_timestamp: str
    sequence_number: int | None = None
    message_bytes: bytes | None = None
    reason: str | None = None


@dataclass(frozen=True)
class MirrorVerificationResult:
    """Structured output of one verification attempt."""

    status: str
    verified: bool
    topic_id: str
    sequence_number: int
    consensus_timestamp: str | None
    reason: str | None = None
    retrieved_bytes: bytes | None = None
    envelope: dict[str, str] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "verified": self.verified,
            "topic_id": self.topic_id,
            "sequence_number": self.sequence_number,
            "consensus_timestamp": self.consensus_timestamp,
            "reason": self.reason,
        }


class MirrorNodeVerifier:
    """Fetch one exact HCS message and compare it with locally derived data.

    Retries are bounded. A 404 during indexing, HTTP 429/5xx, timeouts and
    transient malformed responses produce ``pending``, never ``mismatch`` and
    never ``verified``. Integrity failures produce ``mismatch`` immediately.
    """

    def __init__(
        self,
        base_url: str,
        *,
        max_attempts: int = 5,
        timeout_seconds: float = 5.0,
        retry_delays: tuple[float, ...] = (0.5, 1.0, 2.0, 4.0),
        sleep_func: Callable[[float], None] | None = None,
        urlopen_func: UrlOpen | None = None,
    ) -> None:
        _validate_mirror_url(base_url)
        if max_attempts < 1:
            raise ConfigurationError("max_attempts must be at least 1")
        if timeout_seconds <= 0:
            raise ConfigurationError("timeout_seconds must be positive")
        parsed = urlparse(str(base_url))
        self.base_url = f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
        self.max_attempts = max_attempts
        self.timeout_seconds = timeout_seconds
        self.retry_delays = retry_delays
        self._sleep = sleep_func or time.sleep
        self._urlopen = urlopen_func or urllib.request.urlopen

    def verify(
        self,
        *,
        topic_id: str,
        sequence_number: int,
        incident_id: str,
        expected_payload_hash: str,
        incident: dict[str, Any] | None = None,
        expected_envelope_bytes: bytes | None = None,
        expected_consensus_timestamp: str | None = None,
    ) -> MirrorVerificationResult:
        """Verify exact topic/sequence identity, envelope bytes and anchored hash."""
        if not isinstance(topic_id, str) or not TOPIC_ID_PATTERN.fullmatch(topic_id):
            raise ConfigurationError("topic_id must have the form 0.0.123")
        if isinstance(sequence_number, bool) or not isinstance(sequence_number, int) or sequence_number < 1:
            raise ConfigurationError("sequence_number must be a positive integer")
        if not isinstance(expected_payload_hash, str):
            raise ConfigurationError("expected_payload_hash must be a string")

        last_reason = "No verification attempt was made"
        for attempt in range(self.max_attempts):
            try:
                document, retrieved_bytes = self._fetch_once(topic_id, sequence_number)
                envelope = self._validate_message(
                    document=document,
                    retrieved_bytes=retrieved_bytes,
                    topic_id=topic_id,
                    sequence_number=sequence_number,
                    incident_id=incident_id,
                    expected_payload_hash=expected_payload_hash,
                    incident=incident,
                    expected_envelope_bytes=expected_envelope_bytes,
                    expected_consensus_timestamp=expected_consensus_timestamp,
                )
                return MirrorVerificationResult(
                    status=STATUS_VERIFIED,
                    verified=True,
                    topic_id=topic_id,
                    sequence_number=sequence_number,
                    consensus_timestamp=self._last_consensus_timestamp,
                    reason=None,
                    retrieved_bytes=retrieved_bytes,
                    envelope=envelope,
                )
            except _PermanentVerificationError as exc:
                return MirrorVerificationResult(
                    status=exc.status,
                    verified=False,
                    topic_id=topic_id,
                    sequence_number=sequence_number,
                    consensus_timestamp=None,
                    reason=str(exc),
                )
            except _RetryableVerificationError as exc:
                last_reason = str(exc)
                if attempt + 1 < self.max_attempts:
                    delay = self.retry_delays[min(attempt, len(self.retry_delays) - 1)] if self.retry_delays else 0
                    if delay > 0:
                        self._sleep(delay)
        return MirrorVerificationResult(
            status=STATUS_PENDING,
            verified=False,
            topic_id=topic_id,
            sequence_number=sequence_number,
            consensus_timestamp=None,
            reason=f"Mirror Node verification incomplete after {self.max_attempts} attempt(s): {last_reason}",
        )

    def _get_json_with_raw(self, url: str, resource: str) -> tuple[bytes, dict[str, Any]]:
        request = urllib.request.Request(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": "MONITUS-HCS-Verifier/1.0",
            },
            method="GET",
        )
        try:
            with self._urlopen(request, timeout=self.timeout_seconds) as response:
                status = getattr(response, "status", 200)
                if status == 429:
                    raise _RetryableVerificationError("Mirror Node rate limit (HTTP 429)")
                if status >= 500:
                    raise _RetryableVerificationError(f"Mirror Node server error (HTTP {status})")
                raw = response.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise _RetryableVerificationError(f"{resource} not indexed yet (HTTP 404)") from exc
            if exc.code == 429 or 500 <= exc.code < 600:
                raise _RetryableVerificationError(f"Temporary Mirror Node HTTP error {exc.code}") from exc
            raise _PermanentVerificationError(
                f"Mirror Node rejected the request (HTTP {exc.code})", STATUS_FAILED
            ) from exc
        except (urllib.error.URLError, socket.timeout, TimeoutError, OSError) as exc:
            raise _RetryableVerificationError(f"Mirror Node transport error: {type(exc).__name__}") from exc
        try:
            document = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise _RetryableVerificationError(f"Malformed Mirror Node JSON: {type(exc).__name__}") from exc
        if not isinstance(document, dict):
            raise _RetryableVerificationError("Mirror Node response is not a JSON object")
        return raw, document

    def _get_json(self, url: str, resource: str) -> dict[str, Any]:
        return self._get_json_with_raw(url, resource)[1]

    def _fetch_once(self, topic_id: str, sequence_number: int) -> tuple[dict[str, Any], bytes]:
        url = (
            f"{self.base_url}/api/v1/topics/{quote(topic_id, safe='.')}"
            f"/messages/{sequence_number}"
        )
        document = self._get_json(url, "Topic message")
        encoded_message = document.get("message")
        if not isinstance(encoded_message, str):
            raise _PermanentVerificationError("HCS message field is missing or invalid", STATUS_FAILED)
        try:
            message_bytes = base64.b64decode(encoded_message, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise _PermanentVerificationError("HCS message is not valid base64", STATUS_FAILED) from exc
        return document, message_bytes

    def get_account_info(self, account_id: str) -> dict[str, Any]:
        """Return sanitized public account existence and HBAR balance."""
        if not isinstance(account_id, str) or not TOPIC_ID_PATTERN.fullmatch(account_id):
            raise ConfigurationError("account_id must have the form 0.0.123")
        url = f"{self.base_url}/api/v1/accounts/{quote(account_id, safe='.')}?transactions=false"
        last_reason = "No account lookup attempt was made"
        for attempt in range(self.max_attempts):
            try:
                document = self._get_json(url, "Account")
                if document.get("account") != account_id:
                    raise _PermanentVerificationError(
                        "Mirror Node returned a different account ID", STATUS_MISMATCH
                    )
                balance = document.get("balance")
                if not isinstance(balance, dict):
                    raise _PermanentVerificationError(
                        "Mirror Node account balance is missing or invalid", STATUS_FAILED
                    )
                tinybars = balance.get("balance")
                if isinstance(tinybars, bool) or not isinstance(tinybars, (int, float)):
                    raise _PermanentVerificationError(
                        "Mirror Node account balance is missing or invalid", STATUS_FAILED
                    )
                return {
                    "account_id": account_id,
                    "found": True,
                    "balance_hbars": float(tinybars) / 100_000_000,
                    "created_timestamp": document.get("created_timestamp"),
                    "deleted": document.get("deleted"),
                }
            except _PermanentVerificationError as exc:
                return {"account_id": account_id, "found": False, "reason": str(exc)}
            except _RetryableVerificationError as exc:
                last_reason = str(exc)
                if attempt + 1 < self.max_attempts:
                    delay = self.retry_delays[min(attempt, len(self.retry_delays) - 1)] if self.retry_delays else 0
                    if delay > 0:
                        self._sleep(delay)
        return {
            "account_id": account_id,
            "found": False,
            "reason": f"Account lookup incomplete after {self.max_attempts} attempt(s): {last_reason}",
        }

    def get_topic_info(self, topic_id: str) -> dict[str, Any]:
        """Return sanitized public topic metadata from the Mirror Node."""
        if not isinstance(topic_id, str) or not TOPIC_ID_PATTERN.fullmatch(topic_id):
            raise ConfigurationError("topic_id must have the form 0.0.123")
        url = f"{self.base_url}/api/v1/topics/{quote(topic_id, safe='.')}"
        last_reason = "No topic lookup attempt was made"
        for attempt in range(self.max_attempts):
            try:
                document = self._get_json(url, "Topic")
                if document.get("topic_id") != topic_id:
                    raise _PermanentVerificationError(
                        "Mirror Node returned a different topic ID", STATUS_MISMATCH
                    )
                return {
                    "topic_id": topic_id,
                    "found": True,
                    "memo": document.get("memo"),
                    "deleted": document.get("deleted"),
                    "created_timestamp": document.get("created_timestamp"),
                    "admin_key_present": document.get("admin_key") is not None,
                    "submit_key_present": document.get("submit_key") is not None,
                }
            except _PermanentVerificationError as exc:
                return {
                    "topic_id": topic_id,
                    "found": False,
                    "reason": str(exc),
                }
            except _RetryableVerificationError as exc:
                last_reason = str(exc)
                if attempt + 1 < self.max_attempts:
                    delay = self.retry_delays[min(attempt, len(self.retry_delays) - 1)] if self.retry_delays else 0
                    if delay > 0:
                        self._sleep(delay)
        return {
            "topic_id": topic_id,
            "found": False,
            "reason": f"Topic lookup incomplete after {self.max_attempts} attempt(s): {last_reason}",
        }

    def lookup_transaction(self, transaction_id: str) -> TransactionLookupResult:
        """Find one authoritative Mirror Node record for a transaction ID."""
        mirror_id = mirror_transaction_id(transaction_id)
        url = f"{self.base_url}/api/v1/transactions/{quote(mirror_id, safe='.-')}"
        last_reason = "No transaction lookup attempt was made"
        for attempt in range(self.max_attempts):
            try:
                document = self._get_json(url, "Transaction")
                transactions = document.get("transactions")
                if not isinstance(transactions, list):
                    raise _PermanentVerificationError(
                        "Mirror Node transaction response is invalid", STATUS_FAILED
                    )
                matches = [
                    item
                    for item in transactions
                    if isinstance(item, dict) and item.get("transaction_id") == mirror_id
                ]
                if len(matches) != 1:
                    raise _PermanentVerificationError(
                        "Transaction ID does not resolve to exactly one Mirror Node record",
                        STATUS_MISMATCH,
                    )
                item = matches[0]
                result = item.get("result")
                name = item.get("name")
                consensus_timestamp = item.get("consensus_timestamp")
                topic_id = item.get("entity_id")
                if result != "SUCCESS" or name != "CONSENSUSSUBMITMESSAGE":
                    raise _PermanentVerificationError(
                        "Transaction is not a successful HCS submit message", STATUS_FAILED
                    )
                if not isinstance(consensus_timestamp, str) or not TIMESTAMP_PATTERN.fullmatch(
                    consensus_timestamp
                ):
                    raise _PermanentVerificationError(
                        "Mirror Node transaction consensus timestamp is missing or invalid",
                        STATUS_FAILED,
                    )
                if not isinstance(topic_id, str) or not TOPIC_ID_PATTERN.fullmatch(topic_id):
                    raise _PermanentVerificationError(
                        "Mirror Node transaction topic ID is missing or invalid", STATUS_FAILED
                    )
                return TransactionLookupResult(
                    found=True,
                    transaction_id=transaction_id,
                    consensus_timestamp=consensus_timestamp,
                    topic_id=topic_id,
                    result=str(result),
                    name=str(name),
                )
            except _PermanentVerificationError as exc:
                return TransactionLookupResult(
                    found=False,
                    transaction_id=transaction_id,
                    reason=str(exc),
                )
            except _RetryableVerificationError as exc:
                last_reason = str(exc)
                if attempt + 1 < self.max_attempts:
                    delay = self.retry_delays[min(attempt, len(self.retry_delays) - 1)] if self.retry_delays else 0
                    if delay > 0:
                        self._sleep(delay)
        return TransactionLookupResult(
            found=False,
            transaction_id=transaction_id,
            reason=f"Transaction lookup incomplete after {self.max_attempts} attempt(s): {last_reason}",
        )

    def lookup_message_by_timestamp(
        self, topic_id: str, consensus_timestamp: str
    ) -> TimestampMessageResult:
        """Correlate one topic message with an authoritative consensus timestamp."""
        if not isinstance(topic_id, str) or not TOPIC_ID_PATTERN.fullmatch(topic_id):
            raise ConfigurationError("topic_id must have the form 0.0.123")
        if not isinstance(consensus_timestamp, str) or not TIMESTAMP_PATTERN.fullmatch(
            consensus_timestamp
        ):
            raise ConfigurationError("consensus_timestamp must use seconds.nanoseconds")
        url = (
            f"{self.base_url}/api/v1/topics/{quote(topic_id, safe='.')}"
            f"/messages?timestamp={quote(consensus_timestamp, safe='.')}"
        )
        last_reason = "No timestamp lookup attempt was made"
        for attempt in range(self.max_attempts):
            try:
                document = self._get_json(url, "Topic messages")
                messages = document.get("messages")
                if not isinstance(messages, list):
                    raise _PermanentVerificationError(
                        "Mirror Node timestamp response is invalid", STATUS_FAILED
                    )
                matches = [
                    item
                    for item in messages
                    if isinstance(item, dict)
                    and item.get("topic_id") == topic_id
                    and item.get("consensus_timestamp") == consensus_timestamp
                ]
                if len(matches) != 1:
                    raise _PermanentVerificationError(
                        "Consensus timestamp does not resolve to exactly one topic message",
                        STATUS_MISMATCH,
                    )
                item = matches[0]
                sequence = item.get("sequence_number")
                encoded = item.get("message")
                if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 1:
                    raise _PermanentVerificationError(
                        "Retrieved sequence number is missing or invalid", STATUS_MISMATCH
                    )
                if not isinstance(encoded, str):
                    raise _PermanentVerificationError(
                        "Retrieved HCS message is missing or invalid", STATUS_FAILED
                    )
                try:
                    message_bytes = base64.b64decode(encoded, validate=True)
                except (binascii.Error, ValueError) as exc:
                    raise _PermanentVerificationError(
                        "Retrieved HCS message is not valid base64", STATUS_FAILED
                    ) from exc
                return TimestampMessageResult(
                    found=True,
                    topic_id=topic_id,
                    consensus_timestamp=consensus_timestamp,
                    sequence_number=sequence,
                    message_bytes=message_bytes,
                )
            except _PermanentVerificationError as exc:
                return TimestampMessageResult(
                    found=False,
                    topic_id=topic_id,
                    consensus_timestamp=consensus_timestamp,
                    reason=str(exc),
                )
            except _RetryableVerificationError as exc:
                last_reason = str(exc)
                if attempt + 1 < self.max_attempts:
                    delay = self.retry_delays[min(attempt, len(self.retry_delays) - 1)] if self.retry_delays else 0
                    if delay > 0:
                        self._sleep(delay)
        return TimestampMessageResult(
            found=False,
            topic_id=topic_id,
            consensus_timestamp=consensus_timestamp,
            reason=f"Timestamp lookup incomplete after {self.max_attempts} attempt(s): {last_reason}",
        )

    def _validate_message(
        self,
        *,
        document: dict[str, Any],
        retrieved_bytes: bytes,
        topic_id: str,
        sequence_number: int,
        incident_id: str,
        expected_payload_hash: str,
        incident: dict[str, Any] | None,
        expected_envelope_bytes: bytes | None,
        expected_consensus_timestamp: str | None,
    ) -> dict[str, str]:
        returned_topic = document.get("topic_id")
        if not isinstance(returned_topic, str) or returned_topic.strip() != topic_id:
            raise _PermanentVerificationError(
                "Retrieved topic ID does not match the recorded topic", STATUS_MISMATCH
            )
        returned_sequence = document.get("sequence_number")
        if isinstance(returned_sequence, bool) or not isinstance(returned_sequence, int):
            raise _PermanentVerificationError("Retrieved sequence number is missing or invalid", STATUS_MISMATCH)
        if returned_sequence != sequence_number:
            raise _PermanentVerificationError(
                "Retrieved sequence number does not match the recorded sequence", STATUS_MISMATCH
            )

        consensus_timestamp = document.get("consensus_timestamp")
        if not isinstance(consensus_timestamp, str) or not TIMESTAMP_PATTERN.fullmatch(consensus_timestamp):
            raise _PermanentVerificationError("Authoritative consensus timestamp is missing or invalid", STATUS_FAILED)
        if expected_consensus_timestamp is not None and consensus_timestamp != expected_consensus_timestamp:
            raise _PermanentVerificationError(
                "Retrieved message consensus timestamp does not match the transaction",
                STATUS_MISMATCH,
            )
        if not isinstance(document.get("message"), str):
            raise _PermanentVerificationError("HCS message field is missing or invalid", STATUS_FAILED)

        if expected_envelope_bytes is not None and retrieved_bytes != expected_envelope_bytes:
            raise _PermanentVerificationError(
                "Retrieved HCS bytes differ from the locally recorded submitted bytes", STATUS_MISMATCH
            )
        try:
            envelope = parse_envelope(retrieved_bytes)
        except ValueError as exc:
            raise _PermanentVerificationError(f"Retrieved envelope failed schema validation: {exc}", STATUS_MISMATCH) from exc
        if canonical_json_bytes(envelope) != retrieved_bytes:
            raise _PermanentVerificationError("Retrieved envelope is not canonically encoded", STATUS_MISMATCH)
        if envelope["incident_id"] != incident_id:
            raise _PermanentVerificationError("Envelope incident_id does not match local evidence", STATUS_MISMATCH)

        local_hash = expected_payload_hash
        if incident is not None:
            from .canonical import (  # noqa: PLC0415 - avoid import cycle at module load
                canonical_incident,
                canonical_payload_schema,
            )

            try:
                payload_schema = canonical_payload_schema(incident)
                envelope_schema = envelope.get("incident_schema_version")
                if envelope_schema is not None and envelope_schema != payload_schema:
                    raise _PermanentVerificationError(
                        "Envelope canonical schema does not match the local payload schema",
                        STATUS_MISMATCH,
                    )
                recomputed = canonical_incident(incident).payload_hash
            except ValueError as exc:
                raise _PermanentVerificationError(
                    f"Local incident could not be recomputed: {exc}", STATUS_FAILED
                ) from exc
            if recomputed != expected_payload_hash:
                raise _PermanentVerificationError(
                    "Locally recomputed payload hash does not match recorded evidence", STATUS_MISMATCH
                )
            local_hash = recomputed
        if envelope["payload_hash"] != local_hash:
            raise _PermanentVerificationError(
                "Anchored payload hash does not match the locally recomputed incident hash",
                STATUS_MISMATCH,
            )

        self._last_consensus_timestamp = consensus_timestamp
        return envelope

    _last_consensus_timestamp: str | None = None
