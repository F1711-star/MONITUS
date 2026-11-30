"""High-level MONITUS evidence service used by demos and future consumers."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import TYPE_CHECKING, Any, Mapping

if TYPE_CHECKING:
    from .portable import PublicProof

from .canonical import (
    CanonicalEvidence,
    CanonicalEvidenceError,
    canonical_incident,
    canonical_json_bytes,
    sha256_hex,
)
from .evidence import (
    PROVENANCE_AUTHORITATIVE_MISMATCH,
    PROVENANCE_LIVE,
    PROVENANCE_OFFLINE_PREPARED,
    PROVENANCE_LIVE_UNVERIFIED,
    SOURCE_HEDERA_TESTNET,
    SOURCE_OFFLINE_SIMULATION,
    STATUS_FAILED,
    STATUS_MISMATCH,
    STATUS_PENDING,
    STATUS_SIMULATED,
    STATUS_SUBMITTED,
    STATUS_VERIFIED,
    EvidenceContractError,
    EvidenceRecord,
    PublicEvidenceRecord,
    sanitize_text,
)
from .mirror import MirrorNodeVerifier, MirrorVerificationResult
from .normalize import NormalizedAssessment, NormalizationError, incident_from_assessment
from .offline import OfflineEvidenceAdapter
from .persistence import EvidenceOverwriteError, EvidenceStore, EvidenceStoreError
from .query import (
    EvidenceQuery,
    EvidenceQueryError,
    build_evidence_query,
    query_from_canonical_payload,
)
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
        proof_path: str | Path | None = None,
    ) -> None:
        self.store = store if store is not None else EvidenceStore()
        self.offline_adapter = offline_adapter if offline_adapter is not None else OfflineEvidenceAdapter()
        self.testnet_adapter = testnet_adapter
        self.verifier = verifier
        self.proof_path = proof_path
        self._publication_lock = RLock()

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
    def _utc_now() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    @staticmethod
    def build_material(incident: Mapping[str, Any]) -> CanonicalEvidence:
        """Return canonical payload, hashes and the exact envelope bytes."""
        return canonical_incident(incident)

    @staticmethod
    def normalize_assessment(
        assessment: Mapping[str, Any],
        *,
        incident_id: str | None = None,
        scenario: str,
        assessment_id: str | None = None,
        assessment_type: str = "command_center_assessment",
        upstream_evidence_hash: str | None = None,
    ) -> NormalizedAssessment:
        """Map a real MONITUS assessment into complete canonical v2 evidence.

        ``scenario`` is mandatory. If ``incident_id`` is absent, a deterministic
        ID is derived from immutable identity context. Incomplete legacy
        assessments retain the Sprint 03 v1 adapter path.
        """
        try:
            return incident_from_assessment(
                assessment,
                incident_id=incident_id,
                scenario=scenario,
                assessment_id=assessment_id,
                assessment_type=assessment_type,
                upstream_evidence_hash=upstream_evidence_hash,
            )
        except ValueError as exc:
            raise NormalizationError(str(exc)) from exc

    @staticmethod
    def build_evidence_query(
        assessment: Mapping[str, Any],
        *,
        scenario: str,
        incident_id: str | None = None,
        assessment_id: str | None = None,
        assessment_type: str = "command_center_assessment",
        upstream_evidence_hash: str | None = None,
    ) -> EvidenceQuery:
        """Return the exact four-field query for one displayed assessment."""
        return build_evidence_query(
            assessment,
            scenario=scenario,
            incident_id=incident_id,
            assessment_id=assessment_id,
            assessment_type=assessment_type,
            upstream_evidence_hash=upstream_evidence_hash,
        )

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
            assessment_date=material.payload["incident_date"],
            scenario=material.payload["scenario"],
            evidence_version=self.store.next_version(material.payload["incident_id"], material.payload_hash),
            envelope=material.envelope,
            envelope_sha256=material.envelope_sha256,
            submitted_bytes_sha256=None,
            upstream_evidence_hash=material.upstream_evidence_hash,
            canonical_payload=material.payload,
            verification_provenance=PROVENANCE_OFFLINE_PREPARED,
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
            network="testnet",
            assessment_date=material.payload["incident_date"],
            scenario=material.payload["scenario"],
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
        # Single-host serialization covers the check-then-write window. No
        # external lock or database is introduced; retries are never automatic.
        with self._publication_lock:
            material = self.build_material(incident)
            incident_id = material.payload["incident_id"]
            if self.store.has_real_submission(incident_id, material.payload_hash):
                raise DuplicateSubmissionError(
                    "An identical incident payload hash already has a real Hedera attempt; "
                    "verify the existing evidence instead of resubmitting"
                )
            adapter = self._testnet()
            configured_topic = str(getattr(adapter.config, "topic_id", "") or "") or None
            if configured_topic and self.store.has_logical_publication(
                "testnet", configured_topic, incident_id, material.payload_hash
            ):
                raise DuplicateSubmissionError(
                    "An identical network/topic/incident/payload publication already exists"
                )
            record = self.store.upsert(self._new_real_record(material))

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
                    record.with_changes(
                        verification_status=STATUS_FAILED,
                        last_error=sanitize_text(str(exc)),
                    )
                )
            except SubmissionError as exc:
                unresolved = exc.transaction_id is not None
                return self.store.upsert(
                    record.with_changes(
                        transaction_id=exc.transaction_id or record.transaction_id,
                        topic_id=record.topic_id or configured_topic,
                        sequence_number=record.sequence_number,
                        submitted_bytes_sha256=(
                            material.envelope_sha256 if unresolved or exc.transaction_id else None
                        ),
                        verification_status=STATUS_SUBMITTED if unresolved else STATUS_FAILED,
                        last_error=(
                            "Submission outcome unresolved; do not resubmit automatically: "
                            + sanitize_text(str(exc))
                            if unresolved
                            else sanitize_text(str(exc))
                        ),
                    )
                )
            except HederaAdapterError as exc:
                return self.store.upsert(
                    record.with_changes(
                        verification_status=STATUS_FAILED,
                        last_error=sanitize_text(str(exc)),
                    )
                )

            return self.store.upsert(
                record.with_changes(
                    transaction_id=result.transaction_id,
                    topic_id=result.topic_id,
                    sequence_number=result.sequence_number,
                    submitted_bytes_sha256=material.envelope_sha256,
                    verification_status=STATUS_SUBMITTED if result.status == "submitted" else STATUS_FAILED,
                    last_error=sanitize_text(result.last_error),
                )
            )

    @staticmethod
    def _apply_mirror_result(
        record: EvidenceRecord,
        result: Any,
        *,
        context: str = "Mirror Node",
    ) -> EvidenceRecord:
        """Apply one verification outcome without inventing a stronger state.

        ``verified`` and ``mismatch`` require a completed exact comparison.
        ``failed`` is a definitive operational failure. ``pending`` and any
        unsupported status are unresolved: a previously verified record keeps
        its historical result and exposes the latest inconclusive recheck in
        ``last_error``; all other records remain recoverable ``submitted``.
        """
        status = getattr(result, "status", None)
        reason = getattr(result, "reason", None)
        retrieved_bytes = getattr(result, "retrieved_bytes", None)
        retrieved_digest = (
            sha256_hex(retrieved_bytes) if isinstance(retrieved_bytes, bytes) else None
        )

        if status == STATUS_VERIFIED:
            if retrieved_digest is not None and retrieved_digest != record.envelope_sha256:
                return record.with_changes(
                    verification_status=STATUS_MISMATCH,
                    consensus_timestamp=None,
                    verified_at=None,
                    verification_provenance=PROVENANCE_AUTHORITATIVE_MISMATCH,
                    last_error="Retrieved HCS bytes differ from the locally recorded envelope",
                )
            return record.with_changes(
                verification_status=STATUS_VERIFIED,
                consensus_timestamp=getattr(result, "consensus_timestamp", None)
                or record.consensus_timestamp,
                retrieved_bytes_sha256=retrieved_digest or record.retrieved_bytes_sha256,
                verified_at=HCSEvidenceService._utc_now(),
                verification_provenance=PROVENANCE_LIVE,
                last_error=None,
            )

        if status == STATUS_MISMATCH:
            return record.with_changes(
                verification_status=STATUS_MISMATCH,
                consensus_timestamp=None,
                verified_at=None,
                verification_provenance=PROVENANCE_AUTHORITATIVE_MISMATCH,
                last_error=sanitize_text(reason) or "Authoritative integrity comparison failed",
            )

        if status == STATUS_FAILED:
            return record.with_changes(
                verification_status=STATUS_FAILED,
                consensus_timestamp=None,
                verified_at=None,
                verification_provenance=PROVENANCE_LIVE_UNVERIFIED,
                last_error=sanitize_text(reason) or f"{context} verification failed definitively",
            )

        if status == STATUS_PENDING:
            detail = sanitize_text(reason) or f"{context} verification is still pending"
        else:
            detail = sanitize_text(
                f"Unsupported verifier status {status!r} rejected; {reason or 'no reason supplied'}"
            )
        note = f"Latest {context} recheck was inconclusive: {detail}"
        if record.verification_status == STATUS_VERIFIED:
            # A temporary outage must not erase a successful historical check.
            return record.with_changes(last_error=sanitize_text(note))
        return record.with_changes(
            verification_status=STATUS_SUBMITTED,
            verification_provenance=PROVENANCE_LIVE_UNVERIFIED,
            last_error=sanitize_text(note),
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
        updated = self._apply_mirror_result(record, result)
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
        final = self._apply_mirror_result(updated, result, context="Recovery verification")
        return self.store.upsert(final)

    def get_latest_evidence(self, incident_id: str) -> EvidenceRecord | None:
        """Return the latest stored evidence record for an incident."""
        return self.store.get_latest(incident_id)

    def get_evidence_dict(self, incident_id: str) -> dict[str, Any] | None:
        """Return the stable JSON object for a dashboard or API consumer."""
        record = self.get_latest_evidence(incident_id)
        return record.to_dict() if record is not None else None

    def get_public_evidence_dict(self, incident_id: str) -> dict[str, Any] | None:
        """Return the exact public schema for the preferred internal record."""
        record = self.get_latest_evidence(incident_id)
        return self._public_record(record).to_dict() if record is not None else None

    @staticmethod
    def _public_record(record: EvidenceRecord) -> PublicEvidenceRecord:
        """Project a record, reducing an unverifiable claim to an error state."""
        try:
            return record.to_public_record()
        except EvidenceContractError as exc:
            changed = record.with_changes(
                verification_status=STATUS_MISMATCH,
                verified_at=None,
                verification_provenance=PROVENANCE_AUTHORITATIVE_MISMATCH,
                last_error=sanitize_text(str(exc)),
            )
            return changed.to_public_record()

    def get_matching_evidence(self, query: EvidenceQuery) -> PublicEvidenceRecord | None:
        """Return exact evidence for a query, or ``None`` when nothing matches.

        This read-only provider never writes persistence, loads credentials,
        submits a transaction or falls back to date-only/incident-only/latest
        matching. A validated public proof is used only when its four query
        fields match exactly.
        """
        if not isinstance(query, EvidenceQuery):
            raise EvidenceQueryError("get_matching_evidence requires an EvidenceQuery")

        try:
            stored = self.store.get_exact(query.incident_id, query.payload_hash)
        except (EvidenceStoreError, EvidenceContractError, CanonicalEvidenceError):
            # A corrupt or legacy local store is never trusted and never
            # silently rewritten by a read-only dashboard rerun.
            stored = None
        if stored is not None:
            payload = stored.canonical_payload
            if (
                payload.get("incident_date") == query.assessment_date
                and payload.get("scenario") == query.scenario
            ):
                return self._public_record(stored)

        proof = self.get_matching_public_proof(query)
        return proof.record.to_public_record() if proof is not None else None

    def get_matching_public_proof(self, query: EvidenceQuery) -> PublicProof | None:
        """Load the exact portable proof without consulting the store or network."""
        if not isinstance(query, EvidenceQuery):
            raise EvidenceQueryError("get_matching_public_proof requires an EvidenceQuery")

        from . import portable

        for path in portable.candidate_proof_paths(self.proof_path):
            try:
                proof = portable.load_public_proof(path)
            except (
                portable.PublicProofError,
                EvidenceContractError,
                CanonicalEvidenceError,
            ):
                continue
            if proof.query == query:
                return proof
        return None

    def import_public_proof(
        self,
        path: str | Path | None = None,
        *,
        allow_overwrite: bool = False,
    ) -> EvidenceRecord:
        """Validate the public artifact and optionally import it into a store.

        Import is an explicit operation. It never runs during evidence
        retrieval and refuses to overwrite valid genuine evidence by default.
        """
        from .portable import load_public_proof

        proof = load_public_proof(path)
        return self.store.import_record(proof.record, allow_overwrite=allow_overwrite)

    def reverify_public_proof(self, path: str | Path | None = None, *, verifier: MirrorNodeVerifier | None = None):
        """Explicit read-only Mirror Node re verification of the public proof."""
        from .portable import reverify_public_proof, load_public_proof

        proof = load_public_proof(path if path is not None else self.proof_path)
        return reverify_public_proof(proof, verifier=verifier)

    def local_integrity_matches(self, incident: Mapping[str, Any], record: EvidenceRecord) -> bool:
        """Compare a locally modified incident with an anchored payload hash."""
        return self.build_material(incident).payload_hash == record.payload_hash
