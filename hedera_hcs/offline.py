"""Explicit offline evidence adapter.

It performs local hashing and record creation only. It never contacts Hedera,
never creates transaction/topic/sequence identifiers and never returns a
``verified`` status.
"""

from __future__ import annotations

from dataclasses import dataclass

from .canonical import sha256_hex
from .evidence import SOURCE_OFFLINE_SIMULATION, STATUS_SIMULATED


@dataclass(frozen=True)
class OfflineSubmissionResult:
    """Result of a deliberate offline simulation."""

    status: str
    source: str
    envelope_sha256: str
    last_error: str | None = None


class OfflineEvidenceAdapter:
    """No-network adapter used only when the user explicitly chooses offline mode."""

    source = SOURCE_OFFLINE_SIMULATION

    def submit(
        self,
        envelope_bytes: bytes,
        incident_id: str,
        payload_hash: str,
    ) -> OfflineSubmissionResult:
        """Create a visibly simulated result from exact local envelope bytes."""
        if not isinstance(envelope_bytes, bytes) or not envelope_bytes:
            raise ValueError("Offline adapter requires non-empty envelope bytes")
        if not isinstance(incident_id, str) or not incident_id:
            raise ValueError("incident_id is required")
        if not isinstance(payload_hash, str) or not payload_hash:
            raise ValueError("payload_hash is required")
        return OfflineSubmissionResult(
            status=STATUS_SIMULATED,
            source=SOURCE_OFFLINE_SIMULATION,
            envelope_sha256=sha256_hex(envelope_bytes),
        )

    def close(self) -> None:
        """No resources to release."""
        return None
