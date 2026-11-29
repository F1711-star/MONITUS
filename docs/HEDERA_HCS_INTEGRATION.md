# MONITUS Hedera Consensus Service (HCS) integration

This document describes the implemented HCS evidence layer, how to reproduce
the demonstrations from a fresh clone, and how a future Command Center should
consume evidence without implementing Hedera-specific logic.

**Status of Sprint 02:** genuine Hedera **testnet** execution was performed with
narrow authorization. One dedicated topic was created, exactly one synthetic
evidence envelope was submitted, and the result was independently verified with
the Mirror Node REST API in fresh processes. A sanitized public artifact is at
`docs/evidence/hedera-testnet-proof.json`.

No mainnet or previewnet transaction was created. No smart contract, wallet or
deployment was involved. No real patient data, private key, PR creation, merge
or dashboard modification was part of this sprint.

**Status of Sprint 03:** a small, credential-free, exact-match compatibility
layer was added so a future consumer can request one assessment/version without
Hedera logic. The public proof artifact was not rewritten, no new HCS message
was submitted and no topic/contract was created. The shared contract is
`docs/HEDERA_EVIDENCE_CONTRACT_V1.md`; it remains **PROPOSED** until the
consuming team confirms it.

**Status of Sprint 04:** complete Command Center coverage was added through
`monitus.incident.v2` and `monitus.hcs.evidence.v2`. Identity is now stable and
based on immutable context (assessment type, explicit scenario, date and an
optional stable upstream `assessment_id`). The public record keeps the original
18 fields and adds two compatible extensions. A tracked synthetic fixture, a
golden artifact with expected hashes and a guarded dry-run CLI were added. The
dry run was executed; publication was **not**. `demo/dashboard.py` and the
Sprint 02 proof remain unchanged.

## 1. Architecture and module responsibilities

The blockchain layer is a Python package independent of Streamlit. MONITUS is
already Python-first (`ai_service/`, `scripts/`, `tests/`), so a separate Node.js
service would add infrastructure without improving the interface. The instructor
repository uses Node `@hiero-ledger/sdk`; this implementation uses the
authoritative Python SDK `hiero-sdk-python` and keeps a clean programmatic
facade.

```text
Publication path:
AI assessment (synthetic or anonymized, nine fields)
  -> hedera_hcs.normalize.incident_from_assessment (explicit scenario, stable ID)
  -> hedera_hcs.canonical.canonical_incident (v1 historical or v2 complete)
  -> deterministic canonical payload + SHA-256 payload_hash
  -> minimal HCS envelope:
     v1 {"schema_version","incident_id","hash_algorithm","payload_hash"}
     v2 adds {"incident_schema_version": "monitus.incident.v2"}
  -> hedera_hcs.testnet.TestnetHCSAdapter.submit (explicit opt-in)
  -> Hedera transaction receipt (transaction_id, sequence number when available)
  -> hedera_hcs.mirror.MirrorNodeVerifier.verify (read-only)
  -> hedera_hcs.evidence.EvidenceRecord (status + provenance)
  -> hedera_hcs.persistence.EvidenceStore

Preparation path (Sprint 04, no network):
tracked synthetic fixture + tracked golden artifact
  -> hedera_hcs.publication.prepare_command_center_publication
  -> exact recomputation and hash guards
  -> dry-run JSON (published=false, status=not_published)

Read path:
selected assessment + explicit scenario
  -> hedera_hcs.query.build_evidence_query
  -> four-field EvidenceQuery (date, scenario, incident_id, payload_hash)
  -> HCSEvidenceService.get_matching_evidence (read-only, exact match)
  -> local store OR unchanged docs/evidence/hedera-testnet-proof.json
  -> PublicEvidenceRecord / monitus.evidence-record.v1
```

| Module | Responsibility |
|---|---|
| `hedera_hcs/canonical.py` | Single authoritative dispatch layer: strict v1/v2 validation, canonical JSON bytes, payload hash, versioned HCS envelope, strict envelope parser. |
| `hedera_hcs/normalize.py` | Maps all nine assessment fields to v2 with explicit scenario and stable identity; retains the v1 adapter only for incomplete legacy assessments; reports anchored/unanchored fields. |
| `hedera_hcs/query.py` | Typed four-field `EvidenceQuery`; exact identity/version construction with no weaker fallback. |
| `hedera_hcs/evidence.py` | Internal record plus exact `monitus.evidence-record.v1` public projection, provenance validation and strict status/source/URL validation. |
| `hedera_hcs/offline.py` | Explicit no-network simulation; never creates real Hedera metadata. |
| `hedera_hcs/testnet.py` | Lazy SDK loading, testnet-only client, explicit private-key parser selection, opt-in submission, receipts, account checks and topic creation. |
| `hedera_hcs/mirror.py` | Exact topic/sequence retrieval, base64 decode, schema/byte/hash comparison, bounded retries, consensus timestamp, transaction/timestamp correlation and topic/account metadata. |
| `hedera_hcs/persistence.py` | Atomic local JSON storage, canonical key order preservation, deterministic exact selection, duplicate protection and guarded import. |
| `hedera_hcs/portable.py` | Credential-free validation and portable loading of the unchanged public proof; explicit read-only Mirror re-verification. |
| `hedera_hcs/service.py` | Facade for normalization, exact query construction, read-only retrieval, submission, verification, recovery, proof import and provenance-aware state transitions. |
| `hedera_hcs/publication.py` | Golden artifact guard, offline preparation and explicitly authorized future publication. |
| `scripts/hedera_hcs_demo.py` | CLI for offline, authorized testnet, verification-only, recovery, tamper and topic-creation demonstrations. |
| `scripts/hedera_command_center_publication.py` | `prepare` dry run and separately authorized `publish --allow-testnet-publish` command. |
| `scripts/hedera_sdk_runtime_check.py` | No-write validation of the pinned SDK API surface. |
| `scripts/hedera_account_check.py` | Read-only account check with Mirror Node fallback plus optional topic check. |

## 2. Why HCS, and what it proves

HCS gives each submitted envelope a consensus order, a consensus timestamp and
a copy retrievable from a Mirror Node. An independent verifier can compare the
retrieved bytes with a locally recomputed canonical hash.

HCS proves:

- the exact envelope bytes were accepted in a specific topic and sequence;
- the consensus ordering and authoritative timestamp of that message;
- that the anchored payload hash in the envelope matches a local canonical
  incident hash;
- through Mirror transaction correlation, that a specific transaction ID led to
  that exact topic message.

HCS does **not** prove:

- that an AI prediction is medically correct;
- that an outbreak was confirmed;
- that upstream hospital data was accurate;
- that an incident contains no false positives;
- that a non-anchored assessment field was covered by the hash.

Only the minimal hash-anchor envelope is public. The canonical incident payload,
hospital IDs, upstream digest and clinical context remain local. No patient
names, patient IDs, medical records, diagnoses, raw clinical observations,
credentials or real outbreak information were submitted.

## 3. Installation and versions

From a fresh clone, on Kali Linux:

```bash
cd "/home/firas/2 FIRAS/ISIMM/Projects/MONITUS/.worktrees/hedera-hcs"
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install --upgrade pip
```

On Windows PowerShell:

```powershell
cd "C:\Users\doudaa\Documents\MONITUS\.worktrees\hedera-hcs"
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
```

Offline mode and all normal automated tests require no Hedera package. For the
real testnet adapter only:

```bash
python3 -m pip install -r requirements-hedera.txt
```

PowerShell equivalent:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-hedera.txt
```

Pinned dependency:

- `hiero-sdk-python==0.3.0` (PyPI package `hiero-sdk-python`; authoritative
  repository <https://github.com/hiero-ledger/hiero-sdk-python>).
- The runtime check in this worktree reported SDK `0.3.0` on Python `3.13.7`,
  with `writes_executed=false` and `status=ok`.
- The instructor reference (<https://github.com/ChahtourAla/Hedera_Dev>) uses
  Node `@hiero-ledger/sdk` `^2.90.0` and `dotenv` `^16.4.5`. Its pattern was
  reviewed for conventions; credentials and implementation were not copied.

The SDK is imported lazily inside `hedera_hcs/testnet.py`. Missing SDK, missing
credentials and disabled writes are explicit errors; there is no silent
simulation fallback.

## 4. Environment configuration and credential safety

Copy the safe template and edit the local copy only:

```bash
cp .env.example .env
```

PowerShell equivalent:

```powershell
Copy-Item .env.example .env
```

`.env`, `*.env`, `*.key`, `*.pem` and `secrets/` are ignored by Git;
`.env.example` contains placeholders only. In this worktree, `.env` was checked
as ignored, untracked and mode `600 firas:firas`. Its private key was never
printed, logged or committed, and `TestnetConfig.__repr__` redacts it.

| Variable | Meaning |
|---|---|
| `HEDERA_NETWORK` | Must be `testnet`. `mainnet` and `previewnet` are rejected. |
| `HEDERA_ACCOUNT_ID` | Operator account ID, e.g. `0.0.xxxxx`. |
| `HEDERA_PRIVATE_KEY` | Operator private key. Never print, commit or paste into a report. |
| `HEDERA_PRIVATE_KEY_TYPE` | Optional but recommended: `ed25519`, `ecdsa` or `der`. Use `ecdsa` for a 32-byte hex key that belongs to an ECDSA account. |
| `HEDERA_TOPIC_ID` | Existing HCS topic, e.g. `0.0.xxxxx`. |
| `HEDERA_MIRROR_NODE_URL` | Default `https://testnet.mirrornode.hedera.com`; mainnet URLs are rejected. |

`OPERATOR_ID` and `OPERATOR_KEY` are accepted as compatibility aliases. Process
environment takes precedence over `.env`. Invalid key types are rejected before
the SDK is loaded. Submission exception text redacts a configured private key.

Credentials alone never cause a write. Every network-writing command requires
its explicit flag (`--allow-submit` or `--allow-topic-create`).

## 5. Topic creation (separate explicit authorization)

Use an existing authorized topic if one was provided. To create a new testnet
topic, fill `.env` with operator credentials, leave `HEDERA_TOPIC_ID` empty,
then run:

```bash
cd "/home/firas/2 FIRAS/ISIMM/Projects/MONITUS/.worktrees/hedera-hcs"
export PYTHONPATH="$PWD"
.venv/bin/python scripts/hedera_hcs_demo.py create-topic --allow-topic-create
```

PowerShell equivalent:

```powershell
$env:PYTHONPATH = (Get-Location).Path
.\.venv\Scripts\python.exe scripts\hedera_hcs_demo.py create-topic --allow-topic-create
```

The command prints only the resulting public topic ID and transaction ID. Set
`HEDERA_TOPIC_ID` in `.env` to the printed topic before submitting.

During this sprint, the first topic-creation attempt failed with
`INVALID_SIGNATURE (7)`: the account key is ECDSA, but the generic SDK parser
treated the ambiguous 32-byte key as Ed25519. After adding explicit
`HEDERA_PRIVATE_KEY_TYPE=ecdsa` and using the SDK's explicit ECDSA parser, one
dedicated topic was created successfully:

- topic ID: `0.0.11662667`;
- creation transaction: `0.0.10621505@1795960582.228306293`;
- created timestamp: `1795960590.589363104`;
- Mirror Node confirmed `deleted=false`, `admin_key_present=true` and
  `submit_key_present=true`.

The operator public key is both admin key and submit key. This is suitable for
the controlled demo but does **not** restrict publishing to a separate
publisher key. Do not create another topic for this sprint.

## 6. Demonstration commands

All commands are run from the worktree root. Use the dedicated ignored store
`data/hedera/evidence-sprint02.json` for the genuine Sprint 02 record; the older
`data/hedera/evidence.json` was left untouched.

### A. Offline demonstration

No credentials, internet access, SDK install or HBAR required.

```bash
export PYTHONPATH="$PWD"
.venv/bin/python scripts/hedera_hcs_demo.py \
  --store /tmp/opencode/monitus-sprint02/evidence.json \
  offline --incident data/synthetic/hedera_incident.json
```

PowerShell equivalent:

```powershell
$env:PYTHONPATH = (Get-Location).Path
.\.venv\Scripts\python.exe scripts\hedera_hcs_demo.py offline `
  --incident data\synthetic\hedera_incident.json
```

Observed result: payload hash
`814052a9744f80e7ad848d613c476d6a505b24be55c1623dc2c2aff88c312611`, envelope
hash `409ce8a5f1f3f130778aa89db998d4fd900d19c96cd7ba2b88384016aee46d23`,
status `simulated`, source `offline_simulation`, and all real Hedera metadata
`null`.

### A2. SDK and read-only account checks

These commands perform no writes:

```bash
.venv/bin/python scripts/hedera_sdk_runtime_check.py
.venv/bin/python scripts/hedera_account_check.py
```

The SDK balance query returned `BUSY (12)` repeatedly, so the account script
used the documented read-only Mirror Node account endpoint as fallback. It
confirmed account `0.0.10621505` with balance `1000.0 HBAR` before topic
creation and `999.41584995 HBAR` afterwards. Both results reported
`writes_executed=false`.

### B. Authorized testnet demonstration (historical)

Do **not** re-run this against the Sprint 02 store: duplicate protection blocks
the same payload because a real transaction already exists. This is the command
that was executed once for the authorized test:

```bash
export PYTHONPATH="$PWD"
.venv/bin/python scripts/hedera_hcs_demo.py \
  --store data/hedera/evidence-sprint02.json \
  submit --allow-submit
```

It submitted only the minimal envelope and stored the receipt state as
`submitted`, not `verified`. The observed transaction was
`0.0.10621505@1795960683.205219030`; the topic was `0.0.11662667` and the
sequence number was `1`. Removing `--allow-submit` produces an
`AuthorizationError` before persistence or network activity.

### C. Verification-only demonstration

This performs a read-only Mirror Node request and never publishes another
message. No private key is needed for verification.

```bash
export PYTHONPATH="$PWD"
.venv/bin/python scripts/hedera_hcs_demo.py \
  --store data/hedera/evidence-sprint02.json \
  verify --incident-id SYN-INC-2026-11-29-REGIONAL-001
```

Observed result: status `verified`, consensus timestamp
`1795960689.289430104`, sequence `1`. It was repeated in a fresh process with
the same result. Temporary 404/429/timeouts are retried with a fixed bound and
remain recoverable `submitted` state; an anchored hash mismatch becomes
`mismatch`.

### C2. Receipt recovery without resubmission

```bash
.venv/bin/python scripts/hedera_hcs_demo.py \
  --store data/hedera/evidence-sprint02.json \
  recover --incident-id SYN-INC-2026-11-29-REGIONAL-001
```

This queried the original transaction ID, correlated the Mirror transaction and
timestamp-to-message record, and verified the exact bytes without generating a
new transaction. If the receipt is uncertain, the record stays `submitted` with
an explicit "do not resubmit" note.

### D. Tamper demonstration

```bash
.venv/bin/python scripts/hedera_hcs_demo.py \
  --store data/hedera/evidence-sprint02.json \
  tamper --incident-id SYN-INC-2026-11-29-REGIONAL-001
```

A local copy is modified, re-hashed and compared with the anchored hash. The
tampered copy is never submitted. Observed tampered payload hash:
`d589d48af951f3e95a7f6871b7cf36a496eee5b5d2fd0b55abdca7fe01bbfd27`, with
`matches_anchored_hash=false` and `published=false`.

## 7. Evidence contract

The seven original required fields keep their exact names and semantics. They
are a compatibility subset of the complete shared public schema
`monitus.evidence-record.v1` specified in
`docs/HEDERA_EVIDENCE_CONTRACT_V1.md` and emitted by
`PublicEvidenceRecord.to_dict()`.

| Field | Type | Nullable | Semantics |
|---|---|---|---|
| `transaction_id` | `string` | yes | Hedera transaction ID from receipt; `null` when absent/offline. |
| `topic_id` | `string` | yes | HCS topic ID; `null` when absent/offline. |
| `sequence_number` | `integer` | yes | Positive topic sequence from receipt/Mirror Node; `null` when absent. |
| `consensus_timestamp` | `string` | yes | Exact Mirror Node timestamp `seconds.nanos`, preserved as a string; `null` until authoritative verification. |
| `payload_hash` | `string` | no | Lowercase hex SHA-256 of canonical incident payload bytes. |
| `verification_status` | `string` | no | `pending`, `submitted`, `verified`, `failed`, `mismatch`, `simulated`. |
| `source` | `string` | no | `hedera_testnet` or `offline_simulation`. |

Additional public fields are `schema_version`, `incident_id`,
`assessment_date`, `scenario`, `upstream_evidence_hash`, `evidence_version`,
`network`, `explorer_url`, `mirror_node_url`, `verified_at`, `last_error`,
`canonical_schema_version` and `verification_provenance`. The last two are the
Sprint 04 compatible extensions. There is no duplicate `state` field:
`verification_status` is the only status, while `verification_provenance`
records how that status was obtained. `source` accepts only `hedera_testnet` or
`offline_simulation`.

Additional internal persistence fields: `envelope`, `envelope_sha256`,
`retrieved_bytes_sha256` and `canonical_payload`. These remain local and are not
required consumer fields.

`submitted_bytes_sha256` is `null` for offline simulations and unset before a
real write attempt. It is set when a transaction ID is captured, before
execution, so an uncertain attempt can be reconciled later without resubmitting.
A real record with a transaction ID is invalid without this digest.

### Illustrative JSON examples

The following values are **illustrative only**. They were not observed on
Hedera and must not be copied into a verification claim.

**1. Pending evidence (real path, before submission):**

```json
{
  "transaction_id": null,
  "topic_id": null,
  "sequence_number": null,
  "consensus_timestamp": null,
  "payload_hash": "1111111111111111111111111111111111111111111111111111111111111111",
  "verification_status": "pending",
  "source": "hedera_testnet",
  "incident_id": "SYN-INC-EXAMPLE",
  "evidence_version": 1
}
```

**2. Offline simulated evidence (real output shape; status is not verified):**

```json
{
  "transaction_id": null,
  "topic_id": null,
  "sequence_number": null,
  "consensus_timestamp": null,
  "payload_hash": "2222222222222222222222222222222222222222222222222222222222222222",
  "verification_status": "simulated",
  "source": "offline_simulation",
  "incident_id": "SYN-INC-EXAMPLE",
  "evidence_version": 1
}
```

**3. Submitted testnet evidence awaiting verification:**

```json
{
  "transaction_id": "0.0.100@1234567890.000000000",
  "topic_id": "0.0.4321",
  "sequence_number": 7,
  "consensus_timestamp": null,
  "payload_hash": "3333333333333333333333333333333333333333333333333333333333333333",
  "verification_status": "submitted",
  "source": "hedera_testnet",
  "incident_id": "SYN-INC-EXAMPLE",
  "evidence_version": 1
}
```

**4. Successfully verified testnet evidence:**

```json
{
  "transaction_id": "0.0.100@1234567890.000000000",
  "topic_id": "0.0.4321",
  "sequence_number": 7,
  "consensus_timestamp": "1234567890.000000001",
  "payload_hash": "4444444444444444444444444444444444444444444444444444444444444444",
  "verification_status": "verified",
  "source": "hedera_testnet",
  "incident_id": "SYN-INC-EXAMPLE",
  "evidence_version": 1
}
```

**5. Integrity mismatch:**

```json
{
  "transaction_id": "0.0.100@1234567890.000000000",
  "topic_id": "0.0.4321",
  "sequence_number": 7,
  "consensus_timestamp": null,
  "payload_hash": "5555555555555555555555555555555555555555555555555555555555555555",
  "verification_status": "mismatch",
  "source": "hedera_testnet",
  "incident_id": "SYN-INC-EXAMPLE",
  "evidence_version": 1,
  "last_error": "Anchored payload hash does not match the locally recomputed incident hash"
}
```

**6. Failed submission:**

```json
{
  "transaction_id": null,
  "topic_id": null,
  "sequence_number": null,
  "consensus_timestamp": null,
  "payload_hash": "6666666666666666666666666666666666666666666666666666666666666666",
  "verification_status": "failed",
  "source": "hedera_testnet",
  "incident_id": "SYN-INC-EXAMPLE",
  "evidence_version": 2,
  "last_error": "HCS write not authorized"
}
```

The real verified record is in `docs/evidence/hedera-testnet-proof.json`, not in
these illustrative examples.

## 8. Canonicalization and assessment normalization

`hedera_hcs/canonical.py` is the only authoritative canonicalization and hashing
dispatch layer. It accepts two schemas and never reinterprets one as the other:

- `monitus.incident.v1`: the unchanged Sprint 02 historical schema. Accepted
  keys are `incident_id`, `incident_date`, `scenario`, `signal_status`,
  `supporting_hospitals`, at most one consistent value among `evidence_hash`,
  `payload_hash` and `upstream_evidence_hash`, and `schema_version` only when
  exactly `monitus.incident.v1`. Its seven-field byte layout and hash are
  preserved.
- `monitus.incident.v2`: the complete Command Center schema introduced in
  Sprint 04. It covers all nine assessment fields plus explicit schema version,
  stable incident ID, explicit scenario and `upstream_evidence_hash` set to
  `null` when no genuine digest exists.

Canonical v2 field order:

1. `schema_version` = `monitus.incident.v2`
2. `incident_id` — stable `INC-<24 uppercase hex>` identity
3. `incident_date` — canonical `YYYY-MM-DD`
4. `scenario` — explicit: `normal`, `regional_outbreak` or `reporting_error`
5. `signal_status` — uppercase snake case
6. `supporting_hospitals` — unique uppercase IDs, lexicographically sorted
7. `num_supporting_sites` — must equal the unique hospital count
8. `explanation` — non-empty text without control characters
9. `evidence_dates` — canonical dates in source order, duplicates rejected
10. `checks_passed` — lowercase check IDs, order and multiplicity preserved
11. `checks_failed`
12. `data_quality_warnings`
13. `upstream_evidence_hash` — copied verbatim or explicitly `null`

Serialization is `json.dumps(payload, ensure_ascii=False,
separators=(",", ":"), allow_nan=False).encode("utf-8")`: no pretty printing,
trailing newline, float values or locale-dependent timestamps.

The versioned HCS envelope is minimal:

- v1: `schema_version`, `incident_id`, `hash_algorithm`, `payload_hash`.
- v2: `schema_version` = `monitus.hcs.evidence.v2`,
  `incident_schema_version` = `monitus.incident.v2`, `incident_id`,
  `hash_algorithm` = `sha-256`, `payload_hash`.

Three digests remain separate: `upstream_evidence_hash` from the AI layer (never
invented), `payload_hash` of the canonical payload (anchored in HCS) and
`envelope_sha256` / `submitted_bytes_sha256` of the exact envelope bytes. There
is no circular hash.

`incident_from_assessment` requires an explicit `scenario`, copies an upstream
digest only when genuinely supplied, rejects `confirmed_outbreak=True`, and
returns `anchored_fields` plus `unanchored_fields`. A complete nine-field
assessment always uses v2; only an incomplete legacy assessment uses the v1
adapter. The v2 identity seed contains only immutable context:

```text
schema_version  = monitus.incident.identity.v2
assessment_type = command_center_assessment
scenario        = explicit caller input
assessment_date = canonical assessment["date"]
assessment_id   = optional stable discriminator supplied upstream
```

It is serialized by the shared canonical JSON rules, hashed with SHA-256 and
rendered `INC-<first 24 uppercase hex characters>`. Mutable evidence content and
the upstream digest are deliberately excluded. The current engine emits one
assessment per scenario/date; if a future source emits two, it must supply a
stable `assessment_id`. No UUID or discriminator is invented here.

```python
from hedera_hcs import HCSEvidenceService, build_evidence_query

assessment = {
    "date": "2024-03-18",
    "status": "REGIONAL_SIGNAL_REQUIRES_REVIEW",
    "supporting_hospitals": ["HOSP_SOU", "HOSP_TUN"],
    "num_supporting_sites": 2,
    "explanation": "synthetic regional signal",
    "evidence_dates": ["2024-03-17", "2024-03-18"],
    "checks_passed": ["no_duplicates", "no_duplicates", "persistence_check"],
    "checks_failed": [],
    "data_quality_warnings": [],
}
normalized = HCSEvidenceService.normalize_assessment(
    assessment, scenario="regional_outbreak"
)
query = build_evidence_query(assessment, scenario="regional_outbreak")
print(normalized.to_dict())
print(query.to_dict())
```

For the complete nine-field assessment, all nine fields are anchored and
`unanchored_fields` is empty. Additional display fields such as `sim_id` remain
visible as unanchored and are never silently discarded. The exact four-field
query remains the only supported read identity: no date-only, hash-only,
incident-only, latest-by-incident or v2-to-v1 fallback exists.

## 9. Persistence, recovery and lifecycle

Default store: `data/hedera/evidence.json` (git-ignored). The genuine Sprint 02
store is `data/hedera/evidence-sprint02.json` (also git-ignored). It is a small
atomic JSON document, not a database. Writes use a temporary file plus
`os.replace`, and a corrupt or unknown-schema file raises an error instead of
being silently overwritten. JSON keys are **not** sorted on write, because the
canonical payload/envelope order is part of the byte-level evidence contract.

Record identity is `(incident_id, payload_hash, evidence_version)`. The version
increments for every new evidence material, so a changed incident produces a
new evidence version while the old one remains retrievable. For an exact query,
genuine Hedera records outrank offline simulations; within one source the
highest version wins, and status is only a tie-break within one version. A
later authoritative `mismatch` therefore remains visible instead of being
hidden by an older verified record.

Lifecycle:

```text
pending -> submitted -> verified
                      -> mismatch
                      -> submitted (temporary Mirror Node problem; retryable)
      -> failed (config, authorization or definitive submission failure)
offline_simulation -> simulated (never enters the real lifecycle)
```

Duplicate protection: if an identical `incident_id` + `payload_hash` already has
a real Hedera transaction ID in the store, `submit_testnet` raises
`DuplicateSubmissionError` and instructs the caller to verify instead. Sprint
03 also blocks an identical `(network, topic_id, incident_id, payload_hash)`
publication and serializes the check-then-write window on one host. If a
transaction ID was captured before execution and the outcome is unknown, the
record remains `submitted` with an explicit "do not resubmit" note; recovery
uses the original transaction ID only. A failed real transaction is never
converted to offline simulation.

Recovery after restart uses the same store path:

```python
from hedera_hcs import HCSEvidenceService
from hedera_hcs.persistence import EvidenceStore

service = HCSEvidenceService(
    store=EvidenceStore("data/hedera/evidence-sprint02.json")
)
record = service.get_latest_evidence("SYN-INC-2026-11-29-REGIONAL-001")
data = service.get_evidence_dict("SYN-INC-2026-11-29-REGIONAL-001")
```

`recover_existing` queries the original receipt and requires Mirror transaction
and timestamp correlation before upgrading to `verified`. It never creates a
new transaction. During this sprint it verified the same transaction
`0.0.10621505@1795960683.205219030` without a new HCS write.

## 10. Error handling

| Condition | Behavior |
|---|---|
| Missing credentials/topic | Real `failed` record with clear variable names; no client created. |
| `HEDERA_NETWORK=mainnet` or mainnet mirror URL | `ConfigurationError`; no SDK/client created. |
| Invalid `HEDERA_PRIVATE_KEY_TYPE` | `ConfigurationError`; no SDK/client created. |
| ECDSA key parsed as Ed25519 | `INVALID_SIGNATURE (7)` precheck failure; fixed by explicit `ecdsa` parser. |
| Write without `--allow-submit` | `AuthorizationError`; no persistence or network call. |
| Topic creation without `--allow-topic-create` | `AuthorizationError`; no network call. |
| SDK account query `BUSY (12)` | Read-only Mirror Node account endpoint used as fallback in the account-check script. |
| Non-success receipt | `failed` record with status detail; never `verified`. |
| Exception after transaction ID captured | `submitted` unresolved record; automatic resubmission blocked. |
| Mirror 404 / 429 / 5xx / timeout / malformed JSON | Bounded retry; after exhaustion `submitted` with reason, not `mismatch`. |
| Wrong topic/sequence/timestamp, noncanonical bytes, wrong incident or anchored hash | `mismatch`. |
| Invalid base64 | `failed` verification result; never `verified`. |
| Corrupt local store | `EvidenceStoreError`; existing file is not overwritten. |

## 11. Tests

Normal tests mock the SDK and Mirror Node. They require no credentials,
internet, HBAR or SDK installation. The real test is separate and skipped by
default.

```bash
cd "/home/firas/2 FIRAS/ISIMM/Projects/MONITUS/.worktrees/hedera-hcs"
export PYTHONPATH="$PWD"

# New Hedera tests only, with the branch-local SDK environment
.venv/bin/python -m unittest discover -s tests -p 'test_hedera_*.py' -v

# Complete repository suite, with the existing project dependency environment
/home/firas/2\ FIRAS/ISIMM/Projects/MONITUS/.venv/bin/python \
  -m unittest discover -s tests -p 'test_*.py' -v
```

PowerShell equivalents:

```powershell
$env:PYTHONPATH = (Get-Location).Path
.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_hedera_*.py' -v
& "C:\Users\doudaa\Documents\MONITUS\.venv\Scripts\python.exe" -m unittest discover -s tests -p 'test_*.py' -v
```

Observed results (skips are never counted as passes):

- Sprint 02 Hedera suite in the branch-local `.venv`: `65 discovered`,
  `OK (skipped=1)` — 64 passed, 0 failed, 0 errors, 1 intentional real-testnet
  skip.
- Sprint 02 complete repository suite in the existing project `.venv`:
  `203 discovered`, `OK (skipped=1)` — 202 passed, 0 failed, 0 errors,
  1 skipped.
- Sprint 03 module alone: `Ran 41 tests`, `OK` — 41 passed, 0 failed,
  0 errors, 0 skipped.
- Sprint 03 combined Hedera suite in the branch-local `.venv`:
  `106 discovered`, `OK (skipped=1)` — 105 passed, 0 failed, 0 errors,
  1 intentional real-testnet skip.
- Sprint 03 complete repository suite in the existing project `.venv`:
  `244 discovered`, `OK (skipped=1)` — 243 passed, 0 failed, 0 errors,
  1 skipped.
- Sprint 04 module alone in the branch-local `.venv`: `Ran 33 tests`, `OK` —
  33 passed, 0 failed, 0 errors, 0 skipped.
- Sprint 04 combined Hedera suite after the changes: `Ran 139 tests`,
  `OK (skipped=1)` — 138 passed, 0 failed, 0 errors, 1 intentional
  real-testnet skip.
- Sprint 04 complete repository suite in the existing project `.venv`:
  `Ran 277 tests`, `OK (skipped=1)` — 276 passed, 0 failed, 0 errors,
  1 skipped. The exact command was:
  `PYTHONPATH="$PWD" "/home/firas/2 FIRAS/ISIMM/Projects/MONITUS/.venv/bin/python" -m unittest discover -s tests -v`.

Environment note: the branch-local `.venv` intentionally contains only the
pinned Hedera SDK. A Sprint 04 full-suite run there found 277 tests with
1 failure (`ModuleNotFoundError: No module named 'pandas'`). No unrelated
dependency was installed to change that. The project `.venv` already has the
dashboard dependencies and produced the green result above. No skip is counted
as a pass.

Only with explicit authorization and credentials:

```bash
MONITUS_RUN_REAL_HEDERA_TEST=1 MONITUS_ALLOW_HCS_WRITE=1 \
.venv/bin/python -m unittest tests.test_hedera_real_testnet_optin -v
```

This opt-in test was not executed in Sprint 02; the authorized flow used the
separate CLI commands with explicit flags.

## 12. Consumer handoff

The dashboard should not import `hiero_sdk_python`, recompute hashes or call the
network. It needs the facade plus an exact four-field query:

```python
from hedera_hcs import HCSEvidenceService, build_evidence_query

service = HCSEvidenceService()
query = build_evidence_query(selected_assessment, scenario=selected_scenario)
record = service.get_matching_evidence(query)
if record is None:
    status = "missing"          # dashboard-only presentation state
else:
    evidence = record.to_dict()  # monitus.evidence-record.v1
    status = evidence["verification_status"]
    timestamp = evidence["consensus_timestamp"]
```

Required input structure for creating evidence is the canonical incident object
in `data/synthetic/hedera_incident.json`. For a real assessment, first call
`normalize_assessment` with an explicit scenario, disclose `anchored_fields`
and `unanchored_fields`, and never add patient data.

The returned public object is the exact `monitus.evidence-record.v1` mapping in
`docs/HEDERA_EVIDENCE_CONTRACT_V1.md`, including the original seven required
fields. `get_evidence_dict(incident_id)` still returns the internal persistence
object for diagnostics/recovery, but dashboard consumers should use
`get_matching_evidence(query)`. The read path works from a fresh clone with no
`.env` and no ignored evidence store because the unchanged public artifact is
validated directly.

Do not modify `demo/dashboard.py` to implement Hedera logic. Display the
provided fields and treat `simulated`, `submitted`, `pending`, `failed` and
`mismatch` as distinct from `verified`. `missing` and `unavailable` are local
UI states only and are never persisted as `verification_status`. This handoff
is a proposal: no dashboard change, published-provider interface change or PR
was created in this sprint.

## 13. Verified public proof

`docs/evidence/hedera-testnet-proof.json` contains only sanitized real metadata:

- topic `0.0.11662667`, creation transaction
  `0.0.10621505@1795960582.228306293`;
- one synthetic message, transaction
  `0.0.10621505@1795960683.205219030`, Mirror transaction ID
  `0.0.10621505-1795960683-205219030`, sequence `1`, consensus timestamp
  `1795960689.289430104`;
- payload hash
  `814052a9744f80e7ad848d613c476d6a505b24be55c1623dc2c2aff88c312611`;
- submitted and retrieved bytes SHA-256 both
  `409ce8a5f1f3f130778aa89db998d4fd900d19c96cd7ba2b88384016aee46d23`.

Four Mirror Node URLs were checked with HTTP 200:

```text
https://testnet.mirrornode.hedera.com/api/v1/topics/0.0.11662667
https://testnet.mirrornode.hedera.com/api/v1/transactions/0.0.10621505-1795960683-205219030
https://testnet.mirrornode.hedera.com/api/v1/topics/0.0.11662667/messages/1
https://testnet.mirrornode.hedera.com/api/v1/topics/0.0.11662667/messages?timestamp=1795960689.289430104
```

Sprint 03 did not change this artifact. `hedera_hcs.portable.load_public_proof()`
resolves it relative to the package, rejects secret-like fields, recomputes all
payload/envelope/byte digests and returns a canonical `EvidenceRecord`. It works
in a fresh clone with no `.env` and no ignored `data/hedera/` store;
`HCSEvidenceService.get_matching_evidence()` consults it only after an exact
four-field match.

Portable proof retrieval from a clean checkout, with no `.env` and no ignored
store:

```bash
PYTHONPATH="$PWD" python3 - <<'PY'
from hedera_hcs import HCSEvidenceService
from hedera_hcs.portable import load_public_proof

proof = load_public_proof()
record = HCSEvidenceService().get_matching_evidence(proof.query)
assert record is not None and record.verification_status == "verified"
print(record.to_dict())
PY
```

Verification claims are distinct. The artifact's `verified` value is a
**captured historical verification** from Sprint 02 with provenance
`captured_historical_verification` and no invented `verified_at`. An external
copy of the same JSON becomes `pending` with `unverified_import` unless the
caller explicitly trusts it. `reverify_public_proof()` performs an explicit
**live** read-only Mirror Node check and may return `verified` with provenance
`live_reverification`, temporary `submitted` with `live_check_unverified`, a
definitive `failed`, or authoritative `mismatch` with
`authoritative_integrity_mismatch`; it never writes local state or creates a
transaction.

On 2026-11-29, a read-only live re-verification of the unchanged Sprint 02
proof returned `status=verified`, `verified=true`,
`verified_at=2026-11-29T17:00:41Z`, topic `0.0.11662667`, sequence `1` and
consensus `1795960689.289430104`. This confirms the captured historical proof
again; it does not verify any Command Center assessment.

The proof is a standalone historical synthetic fixture (Outcome B). It is not
attached to a real Command Center assessment, and no real dashboard assessment
was published to HCS in Sprints 02, 03 or 04.

## 14. Known limitations

- The local JSON store is suitable for one application host, not a distributed
  multi-writer database. A shared store would require a future migration.
- Mirror Node indexing is eventual; a fresh submission can remain `submitted`
  until a later verification run succeeds.
- The HCS envelope is public on testnet. It intentionally contains no clinical
  payload, but metadata such as topic and timing is observable.
- The topic uses the operator public key as submit key; publication is not
  restricted to a separate publisher key.
- Exactly one HCS message was submitted. Re-running `submit` against the same
  store is blocked by duplicate protection.
- HashScan candidate URLs returned HTTP 404 during direct checks, so the public
  artifact lists only Mirror Node REST URLs that returned HTTP 200.
- HCS proves integrity, ordering and timestamp of the anchored hash. It does not
  prove medical accuracy, clinical authority or confirmation of an outbreak.
- No smart contracts were deployed and no mainnet or previewnet operation is
  supported.
- Sprints 03 and 04 added no topic, HCS message, contract, wallet, PR,
  force-push or dashboard change. The shared contract remains PROPOSED until
  joint approval.
- The genuine proof is a standalone synthetic fixture and must not be attached
  to a different assessment. Publishing a real dashboard assessment would need
  explicit technical-lead authorization.
- A stable identity is not a clinical identity: it hashes immutable context, not
  patient data. Multiple same-date/same-scenario assessments require a stable
  upstream `assessment_id`; otherwise they are indistinguishable by design.
- HCS integrity does not prove clinical accuracy or outbreak confirmation. A
  `submitted` receipt is not `verified`, and a dry run is not a publication.

## 15. Sprint 04 publication preparation (Sprint 04 status)

The tracked synthetic fixture `data/synthetic/hedera_command_center_assessment.json`
contains exactly the nine known assessment fields. It is used with the explicit
scenario `regional_outbreak` and produces:

| Material | Value |
|---|---|
| Incident ID | `INC-62910CA8065DE496CA113941` |
| Canonical schema | `monitus.incident.v2` |
| Payload SHA-256 | `5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617` |
| Envelope schema | `monitus.hcs.evidence.v2` |
| Envelope SHA-256 | `69901a966aceb8746703c51bff47b67671206ef3371db03742fe1b80f757e2bf` |
| Golden status | `not_published` |

The golden artifact `docs/evidence/hedera-command-center-golden.json` is checked
both internally and against freshly recomputed material before any publication
function can run. The offline dry run was executed with:

```bash
cd "/home/firas/2 FIRAS/ISIMM/Projects/MONITUS/.worktrees/hedera-hcs"
PYTHONPATH="$PWD" .venv/bin/python scripts/hedera_command_center_publication.py prepare
```

Observed output properties: `mode="dry_run"`, `published=false`,
`status="not_published"`, `guard="expected_hashes_match"`,
`canonical_schema_version="monitus.incident.v2"` and
`exact_query.incident_id="INC-62910CA8065DE496CA113941"`. No credentials were
loaded, no Mirror Node was contacted, no HCS message was submitted, and no
`data/hedera/evidence-sprint04.json` file was created.

The exact future command, **not executed**, for a separately authorized testnet
publication is:

```bash
cd "/home/firas/2 FIRAS/ISIMM/Projects/MONITUS/.worktrees/hedera-hcs"
PYTHONPATH="$PWD" .venv/bin/python scripts/hedera_command_center_publication.py \
  --store data/hedera/evidence-sprint04.json publish --allow-testnet-publish
```

It uses the already configured testnet topic and never creates a topic, wallet,
contract, deployment, mainnet or previewnet operation. A resulting `submitted`
receipt would still require separate read-only Mirror verification; the
publication is not evidence of clinical validity.
