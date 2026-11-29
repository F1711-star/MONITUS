# MONITUS Hedera Consensus Service (HCS) integration

This document describes the implemented HCS evidence layer, how to reproduce
the demonstrations from a fresh clone, and how the CH AHD Command Center should
consume evidence without implementing Hedera-specific logic.

**Status of this sprint:** offline implementation and automated tests are ready.
Genuine Hedera testnet execution was **NOT EXECUTED** because credentials, an
authorized topic and explicit write authorization were not provided. No
transaction ID, topic ID, sequence number or consensus timestamp in this
document should be treated as observed on Hedera unless the operator has
actually run the authorized commands below.

## 1. Architecture and module responsibilities

The blockchain layer is a Python package independent of Streamlit. MONITUS is
already Python-first (`ai_service/`, `scripts/`, `tests/`), so a separate Node.js
service would add infrastructure without improving the interface. The
instructor repository uses Node `@hiero-ledger/sdk`; this implementation uses
the authoritative Python SDK `hiero-sdk-python` and keeps a clean programmatic
facade.

```text
AI incident (synthetic)
  -> hedera_hcs.canonical.canonical_incident
  -> deterministic canonical payload + SHA-256 payload_hash
  -> minimal HCS envelope {"schema_version","incident_id","hash_algorithm","payload_hash"}
  -> hedera_hcs.testnet.TestnetHCSAdapter.submit (explicit opt-in)
  -> Hedera transaction receipt (transaction_id, sequence number when available)
  -> hedera_hcs.mirror.MirrorNodeVerifier.verify (read-only)
  -> hedera_hcs.evidence.EvidenceRecord
  -> hedera_hcs.persistence.EvidenceStore
  -> CH AHD calls HCSEvidenceService.get_evidence_dict(incident_id)
```

| Module | Responsibility |
|---|---|
| `hedera_hcs/canonical.py` | Strict incident validation, canonical JSON bytes, payload hash, minimal HCS envelope, strict envelope parser. |
| `hedera_hcs/evidence.py` | Stable seven-field dashboard contract and status/source validation. |
| `hedera_hcs/offline.py` | Explicit no-network simulation; never creates real Hedera metadata. |
| `hedera_hcs/testnet.py` | Lazy SDK loading, testnet-only client, env configuration, opt-in submission, receipt extraction, explicit topic creation. |
| `hedera_hcs/mirror.py` | Exact topic/sequence retrieval, base64 decode, schema/byte/hash comparison, bounded retries, authoritative consensus timestamp. |
| `hedera_hcs/persistence.py` | Atomic local JSON storage, lifecycle transitions, duplicate protection, evidence versions. |
| `hedera_hcs/service.py` | Facade used by demos and the future Command Center. |
| `scripts/hedera_hcs_demo.py` | CLI for offline, authorized testnet, verification-only and tamper demonstrations. |

## 2. Why HCS, and what it proves

HCS gives each submitted envelope a consensus order, a consensus timestamp and
a copy retrievable from a Mirror Node. An independent verifier can compare the
retrieved bytes with a locally recomputed canonical hash.

HCS proves:

- the exact envelope bytes were accepted in a specific topic and sequence;
- the consensus ordering and authoritative timestamp of that message;
- that the anchored payload hash in the envelope matches a local canonical
  incident hash.

HCS does **not** prove:

- that an AI prediction is medically correct;
- that an outbreak was confirmed;
- that the upstream hospital data was accurate;
- that an incident contains no false positives.

Only the minimal hash-anchor envelope is public. The canonical incident payload,
hospital IDs, upstream digest and clinical context remain local. No patient
names, patient IDs, medical records, diagnoses, raw clinical observations,
credentials or real outbreak information are submitted.

## 3. Installation and versions

From a fresh clone, on Kali Linux:

```bash
cd "/home/firas/2 FIRAS/ISIMM/Projects/MONITUS/.worktrees/hedera-hcs"
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install --upgrade pip
```

Offline mode and all normal automated tests require no Hedera package. For the
real testnet adapter only:

```bash
python3 -m pip install -r requirements-hedera.txt
```

Pinned dependency:

- `hiero-sdk-python==0.3.0` (PyPI package `hiero-sdk-python`; authoritative
  repository <https://github.com/hiero-ledger/hiero-sdk-python>).
- Python 3.11+ is recommended by the SDK README. The worktree was verified with
  Python 3.13.7.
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

`.env`, `*.env`, `*.key`, `*.pem` and `secrets/` are ignored by Git;
`.env.example` contains placeholders only.

| Variable | Meaning |
|---|---|
| `HEDERA_NETWORK` | Must be `testnet`. `mainnet` and `previewnet` are rejected. |
| `HEDERA_ACCOUNT_ID` | Operator account ID, e.g. `0.0.xxxxx`. |
| `HEDERA_PRIVATE_KEY` | Operator private key. Never print, commit or paste into a report. |
| `HEDERA_TOPIC_ID` | Existing HCS topic, e.g. `0.0.xxxxx`. |
| `HEDERA_MIRROR_NODE_URL` | Default `https://testnet.mirrornode.hedera.com`; mainnet URLs are rejected. |

`OPERATOR_ID` and `OPERATOR_KEY` are accepted as compatibility aliases. Process
environment takes precedence over `.env`. `TestnetConfig.__repr__` redacts the
private key, and submission exception text redacts a configured private key.

Credentials alone never cause a write. Every network-writing command requires
its explicit flag (`--allow-submit` or `--allow-topic-create`).

## 5. Topic creation (separate explicit authorization)

Use an existing authorized topic if one was provided. To create a new testnet
topic, fill `.env` with operator credentials, leave `HEDERA_TOPIC_ID` empty,
then run:

```bash
cd "/home/firas/2 FIRAS/ISIMM/Projects/MONITUS/.worktrees/hedera-hcs"
source .venv/bin/activate
export PYTHONPATH="$PWD"
python3 scripts/hedera_hcs_demo.py create-topic --allow-topic-create
```

The command prints only the resulting public topic ID and transaction ID. Set
`HEDERA_TOPIC_ID` in `.env` to the printed topic before submitting. Topic
creation was **NOT EXECUTED** in this sprint.

## 6. Demonstration commands

All commands are run from the worktree root.

### A. Offline demonstration

No credentials, internet access, SDK install or HBAR required.

```bash
cd "/home/firas/2 FIRAS/ISIMM/Projects/MONITUS/.worktrees/hedera-hcs"
export PYTHONPATH="$PWD"
python3 scripts/hedera_hcs_demo.py offline \
  --incident data/synthetic/hedera_incident.json
```

This creates canonical evidence, computes the SHA-256 payload hash, creates a
persisted `offline_simulation` record with all real Hedera metadata as `null`,
and prints structured JSON. Running it twice on the same fixture is
deterministic.

### B. Authorized testnet demonstration

Do **not** run this unless the operator owns the credentials, has an authorized
topic and explicitly accepts a small testnet HBAR spend.

```bash
cd "/home/firas/2 FIRAS/ISIMM/Projects/MONITUS/.worktrees/hedera-hcs"
source .venv/bin/activate
export PYTHONPATH="$PWD"
cp .env.example .env    # only if .env does not already exist
# Edit .env with the authorized testnet account, private key and topic ID.
python3 scripts/hedera_hcs_demo.py submit \
  --incident data/synthetic/hedera_incident.json \
  --allow-submit
```

The command submits only the minimal envelope, stores the receipt state as
`submitted` (not `verified`), and prints the evidence record. Independent
verification is the next command. Removing `--allow-submit` causes a recorded
real failure and no network call.

### C. Verification-only demonstration

This performs a read-only Mirror Node request and never publishes another
message. Credentials are not required.

```bash
python3 scripts/hedera_hcs_demo.py verify \
  --incident-id SYN-INC-2026-11-29-REGIONAL-001 \
  --payload-hash 93f6fd798e77bf1c5d7e42f52264787ffb06ba7949afea1909f6101a412572c5
```

For a genuine testnet run, use the `payload_hash` printed by the actual
`submit` command. If only one version exists, `--payload-hash` may be omitted:

```bash
python3 scripts/hedera_hcs_demo.py verify \
  --incident-id SYN-INC-2026-11-29-REGIONAL-001
```

Temporary 404/429/timeouts are retried with a fixed bound and remain
recoverable `submitted` state; an anchored hash mismatch becomes `mismatch`.

### D. Tamper demonstration

```bash
python3 scripts/hedera_hcs_demo.py tamper \
  --incident data/synthetic/hedera_incident.json \
  --incident-id SYN-INC-2026-11-29-REGIONAL-001
```

A local copy is modified, re-hashed and compared with the anchored hash. The
tampered copy is never submitted.

## 7. Evidence contract

The stable field names and semantics are:

| Field | Type | Nullable | Semantics |
|---|---|---|---|
| `transaction_id` | `string` | yes | Hedera transaction ID from receipt; `null` when absent/offline. |
| `topic_id` | `string` | yes | HCS topic ID; `null` when absent/offline. |
| `sequence_number` | `integer` | yes | Positive topic sequence from receipt/Mirror Node; `null` when absent. |
| `consensus_timestamp` | `string` | yes | Exact Mirror Node timestamp `seconds.nanos`, preserved as a string; `null` until authoritative verification. |
| `payload_hash` | `string` | no | Lowercase hex SHA-256 of canonical incident payload bytes. |
| `verification_status` | `string` | no | `pending`, `submitted`, `verified`, `failed`, `mismatch`, `simulated`. |
| `source` | `string` | no | `hedera_testnet` or `offline_simulation`. |

Additional internal fields: `incident_id`, `evidence_version`,
`upstream_evidence_hash`, `envelope`, `envelope_sha256`,
`submitted_bytes_sha256`, `canonical_payload`, `last_error`.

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

## 8. Canonicalization and hash specification

Accepted incident input keys are:

```text
incident_id, incident_date, scenario, signal_status, supporting_hospitals,
evidence_hash | payload_hash | upstream_evidence_hash (at most one consistent value),
schema_version (only when equal to monitus.incident.v1, for stored-payload re-hashing)
```

Any other key, missing required key or conflicting upstream hashes is rejected.

Canonical payload field order:

1. `schema_version` = `monitus.incident.v1`
2. `incident_id` — opaque synthetic ID, pattern `^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$`
3. `incident_date` — canonical `YYYY-MM-DD` date only; no timezone ambiguity
4. `scenario` — one of `normal`, `regional_outbreak`, `reporting_error`
5. `signal_status` — uppercase snake case, e.g. `REGIONAL_SIGNAL_REQUIRES_REVIEW`
6. `supporting_hospitals` — unique opaque uppercase IDs, lexicographically sorted; duplicates rejected
7. `upstream_evidence_hash` — copied verbatim from the AI layer or `null`

Serialization: `json.dumps(payload, ensure_ascii=False,
separators=(",", ":"), allow_nan=False).encode("utf-8")`. No pretty printing,
no trailing newline, no float values, no locale-dependent timestamps.

Submitted envelope field order:

1. `schema_version` = `monitus.hcs.evidence.v1`
2. `incident_id`
3. `hash_algorithm` = `sha-256`
4. `payload_hash`

Three digests are distinct:

- `upstream_evidence_hash`: produced by the AI layer; never overwritten.
- `payload_hash`: SHA-256 of the canonical payload bytes above. This is the
  value anchored in the HCS envelope and exposed by `payload_hash`.
- `envelope_sha256` / `submitted_bytes_sha256`: SHA-256 of the exact bytes
  submitted to HCS; stored locally so Mirror retrieval can compare exact bytes.

There is no circular hash: the canonical payload contains the upstream digest
only, never its own `payload_hash` or envelope hash.

## 9. Persistence and lifecycle

Default store: `data/hedera/evidence.json` (git-ignored). It is a small atomic
JSON document, not a database. Writes use a temporary file plus `os.replace`,
and a corrupt or unknown-schema file raises an error instead of being silently
overwritten.

Record identity is `(incident_id, payload_hash, evidence_version)`. The version
increments for every new evidence material, so a changed incident produces a
new evidence version while the old one remains retrievable.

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
`DuplicateSubmissionError` and instructs the caller to verify instead. If a
transaction ID was captured before execution and the outcome is unknown, the
record remains `submitted` with an explicit "do not resubmit" note. A failed
real transaction is never converted to offline simulation.

Recovery after restart uses the same store path:

```python
from hedera_hcs import HCSEvidenceService

service = HCSEvidenceService()  # or EvidenceStore("/absolute/path/evidence.json")
record = service.get_latest_evidence("SYN-INC-2026-11-29-REGIONAL-001")
data = service.get_evidence_dict("SYN-INC-2026-11-29-REGIONAL-001")
```

## 10. Error handling

| Condition | Behavior |
|---|---|
| Missing credentials/topic | Real `failed` record with clear variable names; no client created. |
| `HEDERA_NETWORK=mainnet` or mainnet mirror URL | `ConfigurationError`; no SDK/client created. |
| Write without `--allow-submit` | `AuthorizationError`; real `failed` record; no SDK loaded. |
| Topic creation without `--allow-topic-create` | `AuthorizationError`; no network call. |
| Non-success receipt | `failed` record with status detail; never `verified`. |
| Exception after transaction ID captured | `submitted` unresolved record; automatic resubmission blocked. |
| Mirror 404 / 429 / 5xx / timeout / malformed JSON | Bounded retry; after exhaustion `submitted` with reason, not `mismatch`. |
| Wrong topic/sequence, noncanonical bytes, wrong incident or anchored hash | `mismatch`. |
| Invalid base64 or invalid consensus timestamp | `failed` verification result; never `verified`. |
| Corrupt local store | `EvidenceStoreError`; existing file is not overwritten. |

## 11. Tests

Normal tests mock the SDK and Mirror Node. They require no credentials,
internet, HBAR or SDK installation. The real test is separate and skipped by
default.

```bash
cd "/home/firas/2 FIRAS/ISIMM/Projects/MONITUS/.worktrees/hedera-hcs"
export PYTHONPATH="$PWD"

# New Hedera tests only
python3 -m unittest discover -s tests -p 'test_hedera_*.py' -v

# Complete repository suite
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

Only with explicit authorization and credentials:

```bash
MONITUS_RUN_REAL_HEDERA_TEST=1 MONITUS_ALLOW_HCS_WRITE=1 \
python3 -m unittest tests.test_hedera_real_testnet_optin -v
```

## 12. CH AHD handoff

The dashboard should not import `hiero_sdk_python` or call the network. It only
needs the facade and an incident ID:

```python
from hedera_hcs import HCSEvidenceService

service = HCSEvidenceService()
evidence = service.get_evidence_dict(incident_id)
if evidence is None:
    status = "no evidence"
else:
    status = evidence["verification_status"]
    timestamp = evidence["consensus_timestamp"]
```

Required input structure for creating evidence is the canonical incident object
in `data/synthetic/hedera_incident.json`. For a real incident, CH AHD should
first map its internal record into that minimal, non-identifying structure; no
patient data may be added.

Returned structure is the `EvidenceRecord.to_dict()` object documented in
section 7. The exact seven required fields are always present. After an
application restart, `get_evidence_dict(incident_id)` reads
`data/hedera/evidence.json`; if the dashboard runs from another directory,
construct the service with `EvidenceStore("/absolute/path/evidence.json")`.

Do not modify `demo/dashboard.py` to implement Hedera logic. Display the
provided fields and treat `simulated`, `submitted`, `pending`, `failed` and
`mismatch` as distinct from `verified`.

## 13. Known limitations

- The local JSON store is suitable for one application host, not a distributed
  multi-writer database. A shared store would require a future migration.
- Mirror Node indexing is eventual; a fresh submission can remain `submitted`
  until a later verification run succeeds.
- The HCS envelope is public on testnet. It intentionally contains no clinical
  payload, but metadata such as topic and timing is observable.
- No smart contracts were deployed and no mainnet operation is supported.
- Real testnet readiness depends on installing the pinned SDK, providing an
  authorized operator/topic and reviewing the exact write command.
- Genuine testnet status for this sprint remains **NOT EXECUTED**; no valid
  public Hedera transaction metadata is available to report.
