"""High-level MONITUS evidence service used by demos and future consumers."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Mapping

from .canonical import CanonicalEvidence, canonical_incident, canonical_json_bytes
from .evidence import (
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
from .mirror import MirrorNodeVerifier, MirrorVerificationResult
from .normalize import NormalizedAssessment, NormalizationError, incident_from_assessment
from .offline import OfflineEvidenceAdapter
from .persistence import EvidenceStore
from .testnet import (
    AuthorizationError,
    ConfigurationError,
    HederaAdapterError,
    SubmissionError,
    TestnetConfig,
    TestnetHCSAdapter,
)


class HCSEvidenceServiceError(RuntimeError):
    """Base service error."""


class DuplicateSubmissionError(HCSEvidenceServiceError):
    """Raised when an identical incident hash was already sent to Hedera."""


class EvidenceNotFoundError(HCSEvidenceServiceError):
    """Raised when no stored evidence matches the requested identifiers."""


class HCSEvidenceService:
    """Facade for canonicalization, submission, verification and retrieval.

    CH AHD only needs :meth:`get_latest_evidence` and :meth:`get_evidence_dict`
    to consume evidence; no Hedera-specific logic is required in the dashboard.
    """

    def __init__(
        self,
        store: EvidenceStore | None = None,
        offline_adapter: OfflineEvidenceAdapter | None = None,
        testnet_adapter: TestnetHCSAdapter | None = None,
        verifier: MirrorNodeVerifier | None = None,
    ) -> None:
        self.store = store if store is not None else EvidenceStore()
        self.offline_adapter = offline_adapter if offline_adapter is not None else OfflineEvidenceAdapter()
        self.testnet_adapter = testnet_adapter
        self.verifier = verifier

    def _testnet(self) -> TestnetHCSAdapter:
        if self.testnet_adapter is None:
            self.testnet_adapter = TestnetHCSAdapter(config=TestnetConfig.from_env())
        return self.testnet_adapter

    def _verifier(self) -> MirrorNodeVerifier:
        if self.verifier is None:
            adapter = self._testnet()
            self.verifier = MirrorNodeVerifier(getattr(adapter.config, "mirror_node_url", "https://testnet.mirrornode.hedera.com"))
        return self.verifier

    @staticmethod
    def build_material(incident: Mapping[str, Any]) -> CanonicalEvidence:
        """Return canonical payload, hashes and the exact envelope bytes."""
        return canonical_incident(incident)

    @staticmethod
    def normalize_assessment(
        assessment: Mapping[str, Any],
        *,
        incident_id: str,
        scenario: str,
        upstream_evidence_hash: str | None = None,
    ) -> NormalizedAssessment:
        """Map a real MONITUS assessment without inventing identity fields."""
        try:
            return incident_from_assessment(
                assessment,
                incident_id=incident_id,
                scenario=scenario,
                upstream_evidence_hash=upstream_evidence_hash,
            )
        except ValueError as exc:
            raise NormalizationError(str(exc)) from exc

    def create_offline_evidence(self, incident: Mapping[str, Any]) -> EvidenceRecord:
        """Deliberately create simulated, locally distinguishable evidence."""
        material = self.build_material(incident)
        result = self.offline_adapter.submit(
            material.envelope_bytes,
            material.payload["incident_id"],
            material.payload_hash,
        )
        record = EvidenceRecord(
            transaction_id=None,
            topic_id=None,
            sequence_number=None,
            consensus_timestamp=None,
            payload_hash=material.payload_hash,
            verification_status=STATUS_SIMULATED,
            source=SOURCE_OFFLINE_SIMULATION,
            incident_id=material.payload["incident_id"],
            evidence_version=self.store.next_version(material.payload["incident_id"], material.payload_hash),
            envelope=material.envelope,
            envelope_sha256=material.envelope_sha256,
            submitted_bytes_sha256=None,
            upstream_evidence_hash=material.upstream_evidence_hash,
            canonical_payload=material.payload,
            last_error=result.last_error,
        )
        return self.store.upsert(record)

    def _new_real_record(self, material: CanonicalEvidence) -> EvidenceRecord:
        return EvidenceRecord(
            transaction_id=None,
            topic_id=None,
            sequence_number=None,
            consensus_timestamp=None,
            payload_hash=material.payload_hash,
            verification_status=STATUS_PENDING,
            source=SOURCE_HEDERA_TESTNET,
            incident_id=material.payload["incident_id"],
            evidence_version=self.store.next_version(material.payload["incident_id"], material.payload_hash),
            envelope=material.envelope,
            envelope_sha256=material.envelope_sha256,
            submitted_bytes_sha256=None,
            upstream_evidence_hash=material.upstream_evidence_hash,
            canonical_payload=material.payload,
        )

    def submit_testnet(
        self,
        incident: Mapping[str, Any],
        *,
        allow_writes: bool = False,
    ) -> EvidenceRecord:
        """Submit one minimal envelope only with explicit ``allow_writes=True``.

        A real failure is never replaced by simulation. If a transaction ID was
        captured before execution, the record is kept as ``submitted`` with an
        unresolved note so no automatic resubmission can occur. Authorization is
        checked before any persistent state is changed.
        """
        if not allow_writes:
            raise AuthorizationError(
                "HCS write not authorized; pass --allow-submit and use testnet only"
            )
        material = self.build_material(incident)
        incident_id = material.payload["incident_id"]
        if self.store.has_real_submission(incident_id, material.payload_hash):
            raise DuplicateSubmissionError(
                "An identical incident payload hash already has a real Hedera attempt; "
                "verify the existing evidence instead of resubmitting"
            )
        record = self.store.upsert(self._new_real_record(material))
        adapter = self._testnet()

        def on_transaction_id(transaction_id: str, topic_id: str) -> None:
            nonlocal record
            record = self.store.upsert(
                record.with_changes(
                    transaction_id=transaction_id,
                    topic_id=topic_id,
                    submitted_bytes_sha256=material.envelope_sha256,
                    verification_status=STATUS_SUBMITTED,
                    last_error="Submission attempt recorded; outcome unknown until receipt/Mirror Node",
                )
            )

        try:
            result = adapter.submit(
                material.envelope_bytes,
                allow_writes=allow_writes,
                on_transaction_id=on_transaction_id,
            )
        except AuthorizationError:
            raise
        except ConfigurationError as exc:
            return self.store.upsert(
                record.with_changes(verification_status=STATUS_FAILED, last_error=str(exc))
            )
        except SubmissionError as exc:
            unresolved = exc.transaction_id is not None
            return self.store.upsert(
                record.with_changes(
                    transaction_id=exc.transaction_id or record.transaction_id,
                    topic_id=record.topic_id or str(getattr(adapter.config, "topic_id", "") or "") or None,
                    sequence_number=record.sequence_number,
                    submitted_bytes_sha256=(
                        material.envelope_sha256 if unresolved or exc.transaction_id else None
                    ),
                    verification_status=STATUS_SUBMITTED if unresolved else STATUS_FAILED,
                    last_error=(
                        "Submission outcome unresolved; do not resubmit automatically: " + str(exc)
                        if unresolved
                        else str(exc)
                    ),
                )
            )
        except HederaAdapterError as exc:
            return self.store.upsert(
                record.with_changes(verification_status=STATUS_FAILED, last_error=str(exc))
            )

        return self.store.upsert(
            record.with_changes(
                transaction_id=result.transaction_id,
                topic_id=result.topic_id,
                sequence_number=result.sequence_number,
                submitted_bytes_sha256=material.envelope_sha256,
                verification_status=STATUS_SUBMITTED if result.status == "submitted" else STATUS_FAILED,
                last_error=result.last_error,
            )
        )

    def verify_existing(
        self,
        incident_id: str,
        payload_hash: str | None = None,
    ) -> EvidenceRecord:
        """Re-verify stored real evidence without publishing another message."""
        record = self.store.get_latest(incident_id, payload_hash)
        if record is None:
            raise EvidenceNotFoundError("No stored evidence matches those identifiers")
        if record.source != SOURCE_HEDERA_TESTNET:
            raise HCSEvidenceServiceError("Only real Hedera evidence can be independently verified")
        if not record.topic_id or record.sequence_number is None or not record.transaction_id:
            return self.store.upsert(
                record.with_changes(
                    last_error="Verification unavailable: transaction, topic or sequence number is missing"
                )
            )

        material = self.build_material(record.canonical_payload)
        expected_bytes = canonical_json_bytes(record.envelope) if record.envelope else None
        result: MirrorVerificationResult = self._verifier().verify(
            topic_id=record.topic_id,
            sequence_number=record.sequence_number,
            incident_id=incident_id,
            expected_payload_hash=material.payload_hash,
            incident=record.canonical_payload,
            expected_envelope_bytes=expected_bytes,
        )
        if result.status == STATUS_VERIFIED:
            updated = record.with_changes(
                verification_status=STATUS_VERIFIED,
                consensus_timestamp=result.consensus_timestamp,
                last_error=None,
            )
        elif result.status == STATUS_MISMATCH:
            updated = record.with_changes(
                verification_status=STATUS_MISMATCH,
                consensus_timestamp=None,
                last_error=result.reason,
            )
        else:
            updated = record.with_changes(
                verification_status=STATUS_SUBMITTED,
                last_error=result.reason or "Mirror Node verification is still pending",
            )
        return self.store.upsert(updated)

    def recover_existing(
        self,
        incident_id: str,
        payload_hash: str | None = None,
    ) -> EvidenceRecord:
        """Reconcile an uncertain transaction using the original transaction ID.

        This method never creates a new transaction. It queries the SDK receipt,
        then requires an unambiguous Mirror Node transaction/message correlation
        before upgrading the local record to ``verified``.
        """
        record = self.store.get_latest(incident_id, payload_hash)
        if record is None:
            raise EvidenceNotFoundError("No stored evidence matches those identifiers")
        if record.source != SOURCE_HEDERA_TESTNET:
            raise HCSEvidenceServiceError("Only real Hedera evidence can be reconciled")
        if not record.transaction_id:
            raise HCSEvidenceServiceError(
                "No transaction ID was persisted; automatic reconciliation is not possible"
            )

        adapter = self._testnet()
        try:
            receipt = adapter.get_receipt(record.transaction_id)
        except AuthorizationError:
            raise
        except ConfigurationError as exc:
            return self.store.upsert(
                record.with_changes(
                    last_error=f"Recovery unavailable: {exc}",
                )
            )
        except SubmissionError as exc:
            return self.store.upsert(
                record.with_changes(
                    verification_status=STATUS_SUBMITTED,
                    last_error="Recovery unresolved; do not resubmit automatically: " + str(exc),
                )
            )

        if receipt.status != "SUCCESS":
            return self.store.upsert(
                record.with_changes(
                    verification_status=STATUS_SUBMITTED,
                    topic_id=receipt.topic_id or record.topic_id,
                    sequence_number=receipt.sequence_number or record.sequence_number,
                    last_error=(
                        "Receipt recovery unresolved; do not resubmit automatically: "
                        + (receipt.last_error or f"receipt status={receipt.status}")
                    ),
                )
            )

        updated = record.with_changes(
            topic_id=receipt.topic_id or record.topic_id,
            sequence_number=receipt.sequence_number or record.sequence_number,
        )
        if receipt.topic_id is not None and record.topic_id not in (None, receipt.topic_id):
            return self.store.upsert(
                updated.with_changes(
                    verification_status=STATUS_MISMATCH,
                    last_error="Recovered receipt topic ID conflicts with the stored topic",
                )
            )

        verifier = self._verifier()
        lookup = verifier.lookup_transaction(record.transaction_id)
        if not lookup.found or lookup.consensus_timestamp is None or lookup.topic_id is None:
            return self.store.upsert(
                updated.with_changes(
                    verification_status=STATUS_SUBMITTED,
                    last_error=f"Recovery pending: {lookup.reason or 'transaction not indexed'}",
                )
            )
        if lookup.topic_id != updated.topic_id:
            return self.store.upsert(
                updated.with_changes(
                    verification_status=STATUS_MISMATCH,
                    last_error="Mirror Node transaction topic ID conflicts with the stored topic",
                )
            )
        if updated.sequence_number is None:
            correlated = verifier.lookup_message_by_timestamp(
                lookup.topic_id, lookup.consensus_timestamp
            )
            if not correlated.found or correlated.sequence_number is None:
                return self.store.upsert(
                    updated.with_changes(
                        verification_status=STATUS_SUBMITTED,
                        last_error=(
                            "Recovery pending: "
                            + (correlated.reason or "timestamp-to-message correlation unavailable")
                        ),
                    )
                )
            updated = updated.with_changes(sequence_number=correlated.sequence_number)

        material = self.build_material(updated.canonical_payload)
        expected_bytes = canonical_json_bytes(updated.envelope) if updated.envelope else None
        result: MirrorVerificationResult = verifier.verify(
            topic_id=str(updated.topic_id),
            sequence_number=int(updated.sequence_number),
            incident_id=incident_id,
            expected_payload_hash=material.payload_hash,
            incident=updated.canonical_payload,
            expected_envelope_bytes=expected_bytes,
            expected_consensus_timestamp=lookup.consensus_timestamp,
        )
        if result.status == STATUS_VERIFIED:
            final = updated.with_changes(
                verification_status=STATUS_VERIFIED,
                consensus_timestamp=result.consensus_timestamp,
                last_error=None,
            )
        elif result.status == STATUS_MISMATCH:
            final = updated.with_changes(
                verification_status=STATUS_MISMATCH,
                consensus_timestamp=None,
                last_error=result.reason,
            )
        else:
            final = updated.with_changes(
                verification_status=STATUS_SUBMITTED,
                last_error=result.reason or "Recovery verification is still pending",
            )
        return self.store.upsert(final)

    def get_latest_evidence(self, incident_id: str) -> EvidenceRecord | None:
        """Return the latest stored evidence record for an incident."""
        return self.store.get_latest(incident_id)

    def get_evidence_dict(self, incident_id: str) -> dict[str, Any] | None:
        """Return the stable JSON object for a dashboard or API consumer."""
        record = self.get_latest_evidence(incident_id)
        return record.to_dict() if record is not None else None

    def local_integrity_matches(self, incident: Mapping[str, Any], record: EvidenceRecord) -> bool:
        """Compare a locally modified incident with an anchored payload hash."""
        return self.build_material(incident).payload_hash == record.payload_hash
