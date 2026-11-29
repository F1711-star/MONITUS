# PROPOSED — MONITUS Hedera evidence contract v1

**Status: PROPOSED — awaiting joint technical-lead approval.** This document is
written from the Hedera HCS owner's side. It does **not** modify
`demo/dashboard.py`, `origin/feature/command-center`, PR #2, `master` or `main`.
The downstream contract remains a proposal until the Command Center owner
accepts the dashboard-side changes in section 9.

## 1. Scope and source of truth

This branch inspected `origin/feature/command-center` read-only at exact commit:

```text
832d02b3ddd5dd9fb53b89b81130a8cafe7738b1
2026-11-29 15:04:28 +0100
style: apply final dark neon command center theme
```

The genuine Sprint 02 proof is preserved unchanged in
`docs/evidence/hedera-testnet-proof.json`:

| Property | Verified value |
|---|---|
| Network | `testnet` |
| Operator | `0.0.10621505` |
| Topic | `0.0.11662667` |
| Transaction ID | `0.0.10621505@1795960683.205219030` |
| Mirror transaction ID | `0.0.10621505-1795960683-205219030` |
| Sequence | `1` |
| Consensus timestamp | `1795960689.289430104` |
| Payload hash | `814052a9744f80e7ad848d613c476d6a505b24be55c1623dc2c2aff88c312611` |
| Envelope SHA-256 | `409ce8a5f1f3f130778aa89db998d4fd900d19c96cd7ba2b88384016aee46d23` |
| Incident | `SYN-INC-2026-11-29-REGIONAL-001` |

**Outcome B:** this proof is a standalone historical synthetic fixture. It is
**not** an evidence record for a selectable Command Center assessment and must
not be reinterpreted as one. The fixture's assessment date is `2026-11-29` and
its hospitals are `SYN-HOSP-SOUSSE-002` / `SYN-HOSP-TUNIS-001`. Real Command
Center simulations use 2024 dates and `HOSP_TUN`, `HOSP_SOU`, `HOSP_SFX`. No
synthetic fixture is silently attached to another assessment.

## 2. Observed Command Center data structure

From the inspected upstream commit, an assessment produced by the existing
verifier has these keys:

```text
date, status, supporting_hospitals, num_supporting_sites, explanation,
evidence_dates, checks_passed, checks_failed, data_quality_warnings
```

It does **not** contain `incident_id`, `scenario` or an upstream evidence digest.
Scenarios are `normal`, `regional_outbreak`, `reporting_error`; hospital IDs are
`HOSP_TUN`, `HOSP_SOU`, `HOSP_SFX`. The real `regional_outbreak` dataset has ten
flagged 2024 dates and `regional_outbreak` example `2024-03-18` has status
`REGIONAL_SIGNAL_REQUIRES_REVIEW` with supporting hospitals `HOSP_SOU` and
`HOSP_TUN`.

The dashboard currently exposes a date-only boundary
`set_evidence_provider(provider)` / `hedera_evidence_for_date(date)`. A date
alone is ambiguous and is **not** a sufficient evidence identity. Section 9
specifies the minimal downstream change.

## 3. Identity and exact-match query

`monitus.incident.v1` is unchanged. The only authoritative implementation of
canonical JSON and hashing is `hedera_hcs/canonical.py`
(`canonical_incident`, `canonical_json_bytes`, `sha256_hex`). Consumers must not
reimplement hashing.

`hedera_hcs/query.py` defines:

```python
EvidenceQuery(
    assessment_date: str,   # canonical YYYY-MM-DD
    scenario: str,          # explicit; one of the three supported scenarios
    incident_id: str,       # explicit or deterministically derived
    payload_hash: str,      # lowercase hex SHA-256 of canonical v1 payload
)
```

All four fields must match. There is **no** date-only lookup, hash-only lookup,
incident-only lookup, “latest by incident” fallback or inferred scenario.
`get_matching_evidence(query)` returns `None` when the exact version is absent.

When the assessment does not carry an `incident_id`,
`derive_incident_id(assessment, scenario=...)` builds:

```text
schema_version        = monitus.incident.identity.v1
assessment_date       = assessment["date"]
scenario              = explicit caller input
signal_status         = assessment["status"]
supporting_hospitals  = sorted(assessment["supporting_hospitals"])
upstream_evidence_hash = genuine upstream digest, or null
```

That mapping is serialized with the shared canonical JSON rules, SHA-256 hashed,
and rendered as `INC-<first 24 uppercase hex characters>`. It is deterministic
across processes, restarts and operating systems. It never uses a random UUID,
the date alone, free-text explanation fields or any unanchored display value.
If two different assessments need the same derived identity but distinct
evidence, the caller must supply an explicit `incident_id`.

Observed real assessment example:

```python
from hedera_hcs import build_evidence_query

query = build_evidence_query(assessment, scenario="regional_outbreak")
# 2024-03-18:
# incident_id = INC-A0F33A2EA29DDEE2167FE988
# payload_hash = 4ec508725a452768c05a42a52a305141ac05c2e81f4a5a25bf04433edc90277a
```

`NormalizedAssessment.to_dict()` reports both `anchored_fields` and
`unanchored_fields`. Anchored fields are `date`, `status`,
`supporting_hospitals`, `incident_id`, `scenario` and a genuine upstream digest
when present. `explanation`, `num_supporting_sites`, `evidence_dates`,
`checks_passed`, `checks_failed`, `data_quality_warnings`, `sim_id` and similar
fields are reported as unanchored; they are not covered by the HCS hash and are
never silently discarded.

## 4. Canonical payload, envelope and distinct digests

Canonical payload field order:

1. `schema_version` = `monitus.incident.v1`
2. `incident_id`
3. `incident_date`
4. `scenario`
5. `signal_status`
6. `supporting_hospitals` (lexicographically sorted, unique)
7. `upstream_evidence_hash` (copied verbatim or `null`)

Serialization: `json.dumps(payload, ensure_ascii=False,
separators=(",", ":"), allow_nan=False).encode("utf-8")` — no whitespace, no
trailing newline, no locale-dependent formatting.

HCS envelope field order:

1. `schema_version` = `monitus.hcs.evidence.v1`
2. `incident_id`
3. `hash_algorithm` = `sha-256`
4. `payload_hash`

Three digests remain separate:

- `upstream_evidence_hash`: optional AI-layer digest, never overwritten.
- `payload_hash`: SHA-256 of canonical payload bytes; this is anchored in HCS.
- `envelope_sha256` = `submitted_bytes_sha256` = `retrieved_bytes_sha256`:
  SHA-256 of the exact envelope bytes submitted to and retrieved from HCS.

There is no circular hash. The canonical payload never contains its own
`payload_hash` or envelope hash.

## 5. Public schema `monitus.evidence-record.v1`

The public provider response is produced by
`EvidenceRecord.to_public_dict()` / `PublicEvidenceRecord.to_dict()`. It contains
**exactly** these fields, in this order:

| Field | Type | Nullable | Meaning |
|---|---|---|---|
| `schema_version` | string | no | Always `monitus.evidence-record.v1`. |
| `incident_id` | string | no | Exact logical incident identity. |
| `assessment_date` | string | no | Canonical `YYYY-MM-DD`. |
| `scenario` | string | no | Explicit scenario used for identity. |
| `payload_hash` | string | no | Lowercase hex SHA-256 of canonical v1 payload. |
| `upstream_evidence_hash` | string | yes | Genuine upstream digest, never synthesized. |
| `evidence_version` | integer | no | Positive version counter for this incident/hash. |
| `network` | string | yes | `testnet` for real evidence; `null` offline. |
| `source` | string | no | `hedera_testnet` or `offline_simulation` only. |
| `verification_status` | string | no | One persistent state from section 6. |
| `transaction_id` | string | yes | Original Hedera transaction ID; `null` offline/absent. |
| `topic_id` | string | yes | HCS topic ID; `null` offline/absent. |
| `sequence_number` | integer | yes | Positive topic sequence; `null` before receipt. |
| `consensus_timestamp` | string | yes | Exact `seconds.nanos` string; `null` before verification. |
| `explorer_url` | string | yes | Always `null` until an approved URL exists. |
| `mirror_node_url` | string | yes | Approved HTTPS Mirror Node endpoint, usually the transaction lookup. |
| `verified_at` | string | yes | UTC ISO-8601 only when a live verification instant was captured. |
| `last_error` | string | yes | Sanitized single-line diagnostic; `null` when clean. |

The original seven required fields are preserved with identical names:
`transaction_id`, `topic_id`, `sequence_number`, `consensus_timestamp`,
`payload_hash`, `verification_status`, `source`. There is no second `state`
field.

`verified_at` is `null` in the public proof: the artifact records only
`captured_date`, not a precise UTC verification instant. Inventing one would
fabricate evidence. `explorer_url` remains `null`: HashScan candidates returned
HTTP 404 during direct checks, so only verified Mirror Node REST URLs are used.

Internal persistence fields (`canonical_payload`, `envelope`,
`envelope_sha256`, `submitted_bytes_sha256`, `retrieved_bytes_sha256`,
`mirror_node_url`, `network`, `verified_at`) remain local implementation detail
and are not required consumer fields.

## 6. States

Persistent states:

| State | Meaning |
|---|---|
| `pending` | Real path prepared, no write attempt recorded yet. |
| `simulated` | Explicit offline simulation; never real Hedera metadata. |
| `submitted` | Transaction ID captured; receipt/Mirror correlation unresolved. |
| `verified` | Exact HCS bytes correlated with transaction, topic, sequence and consensus timestamp. |
| `mismatch` | Authoritative conflict: wrong topic, sequence, timestamp, bytes or hash. |
| `failed` | Definitive configuration, authorization or submission failure. |

`missing` and `unavailable` are **dashboard-only presentation states**. They
are never written to the store and never returned as `verification_status`.
No record may be upgraded to `verified` from receipt data alone. Offline
records must use `source=offline_simulation`, `verification_status=simulated`
and null network/submission metadata. Only `hedera_testnet` on approved
`testnet` may be `verified`.

An uncertain transaction remains `submitted` with a “do not resubmit
automatically” note. Reconciliation always uses the original transaction ID and
never creates a new transaction.

## 7. Selection, duplicates and read-only retrieval

Record identity is `(incident_id, payload_hash, evidence_version)`. Selection
for an exact query is deterministic:

1. genuine Hedera records outrank offline simulations;
2. within one source, the highest `evidence_version` wins;
3. status is only a final tie-break for records sharing one version.

Therefore a later authoritative `mismatch` remains visible, while an old
`verified` record cannot hide a newer version. All versions stay independently
retrievable by their exact hash/version. A duplicate publication is blocked by
`(network, topic_id, incident_id, payload_hash)` in addition to the original
incident/hash guard, with a single-host serialization lock. No automatic retry
or resubmission exists.

`get_matching_evidence()` is read-only: it never loads credentials, creates an
SDK client, writes the evidence store, submits a message or falls back to a
weaker identity. A corrupt or legacy local store is caught and ignored for this
read; it is not silently repaired. The unchanged public proof is consulted only
after exact four-field match.

## 8. Portable proof and verification distinction

`hedera_hcs/portable.py` loads `docs/evidence/hedera-testnet-proof.json` by a
path resolved relative to the installed package, not the current directory.
It rejects secret-like keys, validates the schema, recomputes the canonical
payload hash, envelope, envelope digest, submitted/retrieved byte digests,
Mirror transaction ID conversion and transaction/message correlation metadata.
A modified artifact is rejected.

Portable retrieval in a clean environment with no `.env` and no ignored
`data/hedera/` store:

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

Two different verification claims must not be conflated:

- **Captured verification** (`verification_status=verified` in the public
  proof): performed with approved read-only Mirror Node REST calls during
  Sprint 02 and preserved in the unchanged artifact.
- **Live re-verification** (`service.reverify_public_proof()` or
  `portable.reverify_public_proof()`): an explicit fresh read-only Mirror Node
  check. It returns a `LiveVerificationResult` with a fresh
  `verified_at`. Temporary indexing absence stays `submitted`; a malformed
  authoritative response becomes `failed`; an authoritative conflict becomes
  `mismatch`. It never writes the store or creates a transaction.

Only these Mirror Node URL forms are used; all were verified HTTP 200:

```text
https://testnet.mirrornode.hedera.com/api/v1/topics/0.0.11662667
https://testnet.mirrornode.hedera.com/api/v1/transactions/0.0.10621505-1795960683-205219030
https://testnet.mirrornode.hedera.com/api/v1/topics/0.0.11662667/messages/1
https://testnet.mirrornode.hedera.com/api/v1/topics/0.0.11662667/messages?timestamp=1795960689.289430104
```

## 9. Exact dashboard-side changes required from CH AHD

These changes are **proposed only** and were not made on this branch:

1. Keep `demo/dashboard.py` free of Hedera SDK imports, credentials, hashing,
   topic IDs and network calls.
2. Replace the date-only provider hook with an assessment-scoped hook, e.g.
   `set_evidence_provider(provider)` where `provider` accepts an `EvidenceQuery`
   (or an equivalent explicit four-tuple) and returns the public mapping or
   `None`.
3. In the selected assessment view, require the user-selected scenario; build
   the query with `build_evidence_query(selected_assessment,
   scenario=selected_scenario)`. Do not derive identity from the date alone.
4. Display only the section 5 fields. Show `missing` when the exact record is
   absent and `unavailable` when the provider cannot be consulted. Both are
   local UI labels only and are never persisted or returned as
   `verification_status`.
5. Treat `simulated`, `submitted`, `pending`, `failed` and `mismatch` as
   distinct from `verified`. Never label a receipt as verified without the
   exact Mirror correlation.
6. Show `anchored_fields` / `unanchored_fields` from normalization when an
   assessment is prepared for publication, so display text is not mistaken for
   anchored evidence.
7. Do not create a new HCS message for a real dashboard assessment without
   explicit technical-lead authorization. Outcome B applies to the existing
   proof: no attachment or reinterpretation is permitted.

## 10. Minimal copy-paste adapter for CH AHD

This is the smallest proposed consumer-side adapter. It belongs in the Command
Center code only after approval; it is not implemented by this branch.

```python
from hedera_hcs import HCSEvidenceService, build_evidence_query

_service = HCSEvidenceService()  # no credentials and no network on read


def evidence_for_assessment(assessment: dict, scenario: str) -> dict | None:
    """Return the exact public evidence record, or None when absent.

    ``scenario`` must come from the selected Command Center scenario; it is
    never inferred from a date. No Hedera logic belongs in the dashboard.
    """
    query = build_evidence_query(assessment, scenario=scenario)
    record = _service.get_matching_evidence(query)
    return record.to_dict() if record is not None else None


# Proposed dashboard provider shape:
# set_evidence_provider(lambda query: _service.get_matching_evidence(query))
```

For the unchanged historical fixture, the exact query is:

```python
{
    "assessment_date": "2026-11-29",
    "scenario": "regional_outbreak",
    "incident_id": "SYN-INC-2026-11-29-REGIONAL-001",
    "payload_hash": "814052a9744f80e7ad848d613c476d6a505b24be55c1623dc2c2aff88c312611",
}
```

It must not be returned for a 2024 real assessment, even if both are labelled
`regional_outbreak`.

## 11. Limitations and approvals

- HCS proves integrity, ordering and timestamp of the anchored hash only. It
  does not prove medical accuracy, clinical authority or outbreak confirmation.
- The local JSON store is for one application host, not a distributed database.
- Mirror Node indexing is eventual; unresolved states remain `submitted`.
- The topic uses the operator key as submit key; it is not restricted to a
  separate publisher key.
- Exactly one synthetic HCS message was submitted in Sprint 02. No additional
  topic, message, contract, mainnet or previewnet operation occurred in Sprint
  03, and no wallet or deployment was created.
- No PR was opened or merged, no force-push was performed and no protected
  branch was modified.
- Joint approval of this PROPOSED contract is still required before declaring
  end-to-end MONITUS integration complete. Hedera works independently; the
  Command Center adapter is not yet implemented.
