# MONITUS — Hedera Jury Demo & Portable Proof Export

This document describes the read-only Hedera integrity demonstration and the sanitized portable proof exporter added on `handoff/firas-final-delivery`. It complements `docs/DEMO_RUNBOOK.md`; it does **not** modify CHAHD's dashboard or runbook.

## Scope and safety

- Hedera testnet only. No mainnet, no wallet creation, no contract, no new topic, no HCS publication.
- Both tools use read-only Mirror Node REST queries and local hash computation. The exporter also writes the requested local JSON output.
- No credentials are required for verification or tamper comparison.
- The exported artifact is sanitized: it contains only public proof fields required by `monitus.hedera.testnet.proof.v1`. It excludes `.env`, private keys, evidence-store internals, and patient-level data.
- Hedera proves integrity, ordering, and timestamp of the anchored hash. It does **not** prove clinical accuracy, outbreak confirmation, hospital-record correctness, or hospital-level signing.

## Existing historical proof (genuine, preserved)

- Artifact: `docs/evidence/hedera-testnet-proof.json` (byte-for-byte preserved; SHA-256 `34910c1377a4290c5ff9c00f9293eac6492f084f48190a680e3bfcb72b74ad23`)
- Incident: `SYN-INC-2026-11-29-REGIONAL-001`
- Network/topic: `testnet` / `0.0.11662667`
- Sequence/consensus: `1` / `1795960689.289430104`
- Transaction: `0.0.10621505@1795960683.205219030` (Mirror: `0.0.10621505-1795960683-205219030`)
- Payload hash: `814052a9744f80e7ad848d613c476d6a505b24be55c1623dc2c2aff88c312611`
- Envelope hash: `409ce8a5f1f3f130778aa89db998d4fd900d19c96cd7ba2b88384016aee46d23`

This historical proof is a standalone synthetic incident. It must never be attached to the March 18, 2024 Command Center assessment.

## Portable proof exporter

### Python API

Module: `hedera_hcs/proof_export.py`

```python
export_portable_proof(
    *,
    store_path: str | Path,
    incident_id: str,
    payload_hash: str,
    assessment_date: str,
    scenario: str,
    output_path: str | Path,
    verifier: MirrorNodeVerifier | None = None,
    expected_topic_id: str = "0.0.11662667",
    expected_network: str = "testnet",
    allow_overwrite: bool = False,
    captured_date: str | None = None,
    topic_metadata: Mapping[str, Any] | None = None,
    account_check: Mapping[str, Any] | None = None,
) -> dict[str, Any]
```

Low-level builder (no file write): `build_portable_proof_document(record, ..., verifier=None, ...) -> dict[str, Any]`.

### CLI

```bash
PYTHONPATH="$PWD" python scripts/hedera_export_proof.py --store <store.json> export \
  --incident-id <INC-...> \
  --payload-hash <sha256> \
  --assessment-date <YYYY-MM-DD> \
  --scenario <scenario> \
  --output docs/evidence/hedera-command-center-proof.json
```

The CLI performs read-only Mirror Node verification before export. It refuses export when verification is unavailable, inconclusive, mismatched, or the record is not a genuine verified Hedera testnet record.

### Export prerequisites (genuine authentication)

The exporter refuses unless all are true:

1. Exact approved incident identity, assessment date, scenario.
2. Correct canonical payload hash and envelope hash/bytes reproduced from stored canonical payload.
3. Genuine `source=hedera_testnet`, `network=testnet`, `topic_id=0.0.11662667`.
4. `verification_status=verified` and authoritative provenance (`live_reverification` or `captured_historical_verification`).
5. Complete transaction metadata: transaction ID, sequence number, consensus timestamp.
6. Authoritative Mirror Node transaction lookup is found, `SUCCESS`, `CONSENSUSSUBMITMESSAGE`, and matches topic/consensus.
7. Authoritative timestamp-to-message correlation returns exact envelope bytes and matching sequence.
8. Independent `MirrorNodeVerifier.verify(...)` returns `verified`.
9. No secret-like fields in raw store record; no unexpected persisted fields.

Unsupported for genuine export: `simulated`, `pending`, `submitted`/unverified, `failed`, `mismatch`, incomplete metadata, wrong identity/scenario/date/hash/topic/network, authoritative mismatch, temporary unavailable verification.

### Output and overwrite behavior

- Default output: `docs/evidence/hedera-command-center-proof.json`.
- Refuses accidental overwrite of an existing file unless `--allow-overwrite` is passed.
- Refuses overwrite of an existing **verified** portable proof even with `--allow-overwrite`.
- Writes atomically via temp file + fsync + rename; failed export does not leave partial malformed output at destination.
- Post-write validation loads the file through `hedera_hcs.portable.load_public_proof`.

## Portable proof schema

Schema: `monitus.hedera.testnet.proof.v1` (existing loader compatible).

Required top-level fields: `schema_version`, `network`, `status`, `data_classification`, `captured_date`, `topic`, `account_check`, `evidence`, `independent_verification`, `scope_limits`.

Required evidence fields: `incident_id`, `evidence_version`, `source`, `verification_status`, `transaction_id`, `mirror_transaction_id`, `topic_id`, `sequence_number`, `consensus_timestamp`, `payload_hash`, `envelope_sha256`, `submitted_bytes_sha256`, `retrieved_bytes_sha256`, `canonical_payload`, `hcs_envelope`.

The loader accepts v1/v2 canonical payloads as supported by `hedera_hcs.canonical`.
New exports record the actual `message_sequence_verification` and the three
queried Mirror Node endpoints. The loader also accepts the legacy historical
receipt-recovery and fresh-process fields.

## Credential-free independent verification

```bash
PYTHONPATH="$PWD" python scripts/hedera_jury_demo.py --proof docs/evidence/hedera-testnet-proof.json
```

Or directly with the portable loader:

```python
from hedera_hcs.portable import load_public_proof, reverify_public_proof
from hedera_hcs.mirror import MirrorNodeVerifier

proof = load_public_proof("docs/evidence/hedera-testnet-proof.json")
result = reverify_public_proof(proof, verifier=MirrorNodeVerifier())
print(result.status, result.verified, result.provenance)
```

For a future command-center proof:

```bash
PYTHONPATH="$PWD" python scripts/hedera_jury_demo.py --proof docs/evidence/hedera-command-center-proof.json
```

Public endpoints (historical proof):

- Topic: `https://testnet.mirrornode.hedera.com/api/v1/topics/0.0.11662667`
- Transaction: `https://testnet.mirrornode.hedera.com/api/v1/transactions/0.0.10621505-1795960683-205219030`
- Message: `https://testnet.mirrornode.hedera.com/api/v1/topics/0.0.11662667/messages/1`
- Timestamp correlation: `https://testnet.mirrornode.hedera.com/api/v1/topics/0.0.11662667/messages?timestamp=1795960689.289430104`

## Jury tamper demonstration

The jury demo command performs: load proof, recompute canonical payload hash, retrieve actual HCS message bytes, verify transaction relationship, compare message to expected envelope, display public metadata, and run a controlled one-field in-memory tamper comparison.

Tamper behavior:

- Creates a disposable deep copy in memory.
- Modifies exactly one anchored field (prefers `explanation` for v2; historical v1 uses `signal_status`).
- Recomputes modified hash and compares to anchored hash.
- Reports actual MATCH/MISMATCH values; no hardcoded verdicts.
- Does not alter proof file, evidence store, or publish anything. Additional blockchain transactions: 0.

## Verification states and provenance

Persistent/store states: `pending`, `simulated`, `submitted`, `verified`, `mismatch`, `failed`.
Dashboard-only: `missing`, `unavailable` (presentation; not persistent store states).

Provenance values: `unverified_import`, `captured_historical_verification`, `live_reverification`, `offline_prepared`, `authoritative_integrity_mismatch`, `live_check_unverified`.

Important semantics:

- `submitted` is not independently verified.
- A successful receipt establishes consensus submission; independent Mirror Node verification is still required.
- Temporary Mirror Node outage is not a proven integrity mismatch; live check becomes inconclusive (`submitted`/`failed` + `live_check_unverified` depending on verifier path).
- Authoritative mismatch remains visible and must not be hidden by stale cached verification.
- `load_public_proof` downgrades external files to `pending/unverified_import` unless trusted-captured policy applies; independent `reverify_public_proof` is required for live authentication.

## CHAHD discovery compatibility

CHAHD-06A discovery (on her candidate) targets `docs/evidence/hedera-command-center-proof.json` and `docs/evidence/hedera-testnet-proof.json` with exact four-field `EvidenceQuery` matching. This exporter emits the existing `monitus.hedera.testnet.proof.v1` schema and field names expected by `hedera_hcs.portable.load_public_proof`.

Compatibility notes:

- Exported file is loadable by `load_public_proof`; external import defaults to `pending/unverified_import`.
- Successful live authentication requires explicit read-only reverification (`reverify_public_proof` / service verification path). Exporting a file does **not** automatically make the dashboard show it as verified unless the consuming provider performs live verification.
- On the final candidate, **Verify with Hedera Mirror Node (read-only)** runs the explicit check for the exact portable proof. **Refresh evidence lookup** stays local. A mismatch remains visible if the next check is inconclusive.

## Future publication and recovery commands (NOT EXECUTED)

Do not run publication without separate explicit FIRAS-05B/authorized publication instruction and a final approved combined source pin.

```bash
# 1) Offline preparation (read-only)
PYTHONPATH="$PWD" python scripts/hedera_command_center_publication.py prepare

# 2) Public duplicate inspection (read-only)
curl -s "https://testnet.mirrornode.hedera.com/api/v1/topics/0.0.11662667/messages?limit=100&order=asc"

# 3) Local unresolved-attempt inspection (read-only)
PYTHONPATH="$PWD" python scripts/hedera_hcs_demo.py --store <durable-store> inspect --incident-id INC-62910CA8065DE496CA113941 --payload-hash 5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617

# 4) Publication — NOT EXECUTED
PYTHONPATH="$PWD" python scripts/hedera_command_center_publication.py --store <durable-store> publish --allow-testnet-publish

# 5) Independent verification (read-only)
PYTHONPATH="$PWD" python scripts/hedera_hcs_demo.py --store <durable-store> verify --incident-id INC-62910CA8065DE496CA113941 --payload-hash 5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617

# 6) Recovery after ambiguous result (read-only recovery path)
PYTHONPATH="$PWD" python scripts/hedera_hcs_demo.py --store <durable-store> recover --incident-id INC-62910CA8065DE496CA113941 --payload-hash 5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617

# 7) Sanitized portable proof export (read-only, after genuine verified record exists)
PYTHONPATH="$PWD" python scripts/hedera_export_proof.py --store <durable-store> export \
  --incident-id INC-62910CA8065DE496CA113941 \
  --payload-hash 5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617 \
  --assessment-date 2024-03-18 --scenario regional_outbreak \
  --output docs/evidence/hedera-command-center-proof.json

# 8) Fresh-process credential-free verification
PYTHONPATH="$PWD" python scripts/hedera_jury_demo.py --proof docs/evidence/hedera-command-center-proof.json

# 9) Actual tamper demonstration (read-only, no write)
PYTHONPATH="$PWD" python scripts/hedera_jury_demo.py --proof docs/evidence/hedera-command-center-proof.json

# 10) GitHub proof delivery: commit/push only the sanitized proof after explicit review; never commit .env or private stores.
```

Durable store: `/home/firas/2 FIRAS/ISIMM/Projects/MONITUS/.worktrees/hedera-hcs/data/hedera/evidence-command-center.json`. Use one designated publisher process. Preserve original transaction ID on ambiguity; do not blindly resubmit.

## 60–90 second jury explanation

"MONITUS detects synthetic regional healthcare anomalies and anchors a cryptographic commitment of the assessment on Hedera Consensus Service. We hash the canonical assessment locally, publish only that hash commitment in an HCS message, and anyone can retrieve the public message from Mirror Node without credentials. Our demo recomputes the local hash, fetches the real HCS message bytes, checks the transaction and consensus metadata, and confirms they match. Then we modify one anchored field in a disposable copy: the hash changes and no longer matches the anchored commitment, while the original proof remains unchanged and no new transaction is created. Hedera gives integrity, ordering, and timestamping of that commitment; it does not prove clinical accuracy, it does not prove the source hospital records were correct, and it does not replace clinical review."

## Known limitations

- The assessment-specific Command Center proof is **not published** in this sprint; no authorization was given.
- Export requires an already verified genuine record; it cannot create one.
- Live verification depends on Mirror Node availability; temporary outage is reported as inconclusive, not a mismatch.
- EvidenceRecord RLock coordinates threads in one Python process; it is **not** a cross-process/distributed lock.
- Without a genuine exact Command Center proof, the reference assessment remains `not_published`.
- No hospital-level signing is claimed unless explicitly implemented.
