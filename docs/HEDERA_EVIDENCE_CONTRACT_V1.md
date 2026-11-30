# SUPERSEDED SOURCE — MONITUS Hedera evidence contract v1

**Status: historical source only.** This document was `PROPOSED` and is retained
unchanged for provenance. The single authoritative current contract is
`docs/HEDERA_EVIDENCE_CONTRACT.md`, which harmonizes this v1 source with the
Command Center consumer proposal and records conditional acceptance. It was
written from the Hedera HCS owner's side. It does **not** modify
`demo/dashboard.py`, `origin/feature/command-center`, PR #2, `master` or `main`.
The downstream contract remains a proposal until the Command Center owner
accepts the dashboard-side changes in section 9.

**Sprint 04 update (2026-11-29):** the public record schema remains
`monitus.evidence-record.v1` and is extended only with two compatible fields.
For selectable Command Center assessments, the canonical payload is now
`monitus.incident.v2`, which covers all nine assessment fields. The unchanged
`monitus.incident.v1` rules remain authoritative only for the genuine Sprint 02
historical proof and incomplete legacy assessments. This historical source was
**PROPOSED**; no dashboard file was modified by FIRAS and no new HCS message was
published.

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

`hedera_hcs/canonical.py` is the single authoritative canonicalization and
hashing dispatch layer. It preserves the byte-for-byte `monitus.incident.v1`
schema for the genuine Sprint 02 proof and uses `monitus.incident.v2` for a
complete Command Center assessment. Consumers must not reimplement hashing or
choose a schema locally.

`hedera_hcs/query.py` defines exactly four fields:

```python
EvidenceQuery(
    assessment_date: str,   # canonical YYYY-MM-DD
    scenario: str,          # explicit; one of the three supported scenarios
    incident_id: str,       # explicit or deterministically derived
    payload_hash: str,      # lowercase hex SHA-256 of the canonical payload
)
```

All four fields must match. There is **no** date-only lookup, hash-only lookup,
incident-only lookup, “latest by incident” fallback, v2-to-v1 fallback or
inferred scenario. `get_matching_evidence(query)` returns `None` when the exact
version is absent. Provider reads never load credentials or contact a network.

For a complete nine-field assessment, `derive_incident_id(assessment,
scenario=...)` builds a v2 identity seed from immutable context only:

```text
schema_version  = monitus.incident.identity.v2
assessment_type = command_center_assessment
scenario        = explicit caller input
assessment_date = canonical assessment["date"]
assessment_id   = optional stable discriminator supplied by the caller
```

That mapping is serialized with the shared canonical JSON rules, SHA-256 hashed,
and rendered as `INC-<first 24 uppercase hex characters>`. Mutable evidence
(status, hospitals, explanation, upstream digest) is deliberately excluded from
logical identity. The current detection engine emits one assessment per
scenario/date; if a future source emits two independent assessments for the same
date/scenario, it must supply a stable upstream `assessment_id`. This module
never invents a UUID or discriminator.

Observed real assessment example:

```python
from hedera_hcs import build_evidence_query

query = build_evidence_query(assessment, scenario="regional_outbreak")
# 2024-03-18:
# incident_id = INC-62910CA8065DE496CA113941
# payload_hash = 5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617
```

For historical comparison only, the superseded Sprint 03 v1 identity was
`INC-A0F33A2EA29DDEE2167FE988` with payload hash
`4ec508725a452768c05a42a52a305141ac05c2e81f4a5a25bf04433edc90277a`. It
included mutable evidence and must not be used for a complete v2 assessment.

`NormalizedAssessment.to_dict()` reports both `anchored_fields` and
`unanchored_fields`. For the standard complete assessment, all nine fields are
anchored and `unanchored_fields` is empty. Any additional display field such as
`sim_id` is reported as unanchored; it is not covered by the HCS hash and is
never silently discarded.

## 4. Canonical payload, envelope and distinct digests

Canonical `monitus.incident.v2` payload field order:

1. `schema_version` = `monitus.incident.v2`
2. `incident_id`
3. `incident_date`
4. `scenario`
5. `signal_status`
6. `supporting_hospitals` (lexicographically sorted, unique)
7. `num_supporting_sites` (must equal the unique hospital count)
8. `explanation`
9. `evidence_dates` (source order preserved)
10. `checks_passed` (order and multiplicity preserved)
11. `checks_failed`
12. `data_quality_warnings`
13. `upstream_evidence_hash` (copied verbatim or explicitly `null`)

Serialization: `json.dumps(payload, ensure_ascii=False,
separators=(",", ":"), allow_nan=False).encode("utf-8")` — no whitespace, no
trailing newline, no locale-dependent formatting. `canonical.py` never invents
an upstream digest: when no genuine digest exists, the field is explicitly
`null`.

The historical `monitus.incident.v1` field order is unchanged for
`docs/evidence/hedera-testnet-proof.json`: `schema_version`, `incident_id`,
`incident_date`, `scenario`, `signal_status`, `supporting_hospitals`,
`upstream_evidence_hash`.

HCS envelope field order:

- v1: `schema_version` = `monitus.hcs.evidence.v1`, `incident_id`,
  `hash_algorithm` = `sha-256`, `payload_hash`.
- v2: `schema_version` = `monitus.hcs.evidence.v2`,
  `incident_schema_version` = `monitus.incident.v2`, `incident_id`,
  `hash_algorithm` = `sha-256`, `payload_hash`.

The strict parser rejects extra fields, duplicate JSON keys, non-canonical
bytes and an envelope/payload schema mismatch.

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
| `payload_hash` | string | no | Lowercase hex SHA-256 of the canonical v1 or v2 payload. |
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
| `canonical_schema_version` | string | yes | Sprint 04 extension: `monitus.incident.v1` or `monitus.incident.v2`; `null` only for an old local record without canonical payload. |
| `verification_provenance` | string | yes | Sprint 04 extension: one of the six values in section 6; `null` only when an old record has no explicit claim. |

The first 18 fields are the unchanged Sprint 03 contract. The last two are
compatible Sprint 04 extensions: existing consumers can ignore them, and no
field was renamed, removed or repurposed. The original seven required fields
are preserved with identical names: `transaction_id`, `topic_id`,
`sequence_number`, `consensus_timestamp`, `payload_hash`,
`verification_status`, `source`. There is no second `state` field.

`verified_at` is `null` in the public proof: the artifact records only
`captured_date`, not a precise UTC verification instant. Inventing one would
fabricate evidence. `explorer_url` remains `null`: HashScan candidates returned
HTTP 404 during direct checks, so only verified Mirror Node REST URLs are used.

Internal persistence fields (`canonical_payload`, `envelope`,
`envelope_sha256`, `submitted_bytes_sha256`, `retrieved_bytes_sha256`) remain
local implementation detail and are not required consumer fields. `network`,
`mirror_node_url` and `verified_at` are already part of the public schema.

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

`verification_status` answers *what state is recorded*. The Sprint 04 extension
`verification_provenance` answers *how that claim was obtained*. They are
orthogonal: a `verified` state may be a captured historical result, a live
re-verification result or an explicitly trusted import; an inconclusive recheck
does not silently become a definitive failure.

| Provenance | Meaning |
|---|---|
| `captured_historical_verification` | Sanitized Sprint 02 artifact verified once with read-only Mirror calls; no invented `verified_at`. |
| `live_reverification` | Fresh read-only Mirror check completed in the current process; `verified_at` is set only here. |
| `unverified_import` | Externally supplied proof is locally consistent but has no trusted capture history; state is `pending`. |
| `offline_prepared` | Explicit offline preparation; no network, credentials or Hedera metadata. |
| `authoritative_integrity_mismatch` | Exact authoritative comparison found different bytes, topic, sequence, timestamp or hash. |
| `live_check_unverified` | Temporary/inconclusive recheck or unknown verifier status; no definitive integrity claim. |

A definitive submission failure is `failed`, not `simulated`. A portable unknown
verifier status is mapped to `failed` in a live result and to
`live_check_unverified` in a persisted record. For a stored `verified` record, a
temporary `pending` or unknown outcome preserves the prior verified state and
records the inconclusive recheck in `last_error`; otherwise the record remains
`submitted` with `live_check_unverified`. Provenance is never upgraded by a
receipt alone.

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

Six evidence situations must not be conflated:

- **Captured historical verification** (`captured_historical_verification`):
  the unchanged Sprint 02 artifact records one verified result from approved
  read-only Mirror calls. It has no precise UTC instant and `verified_at=null`.
- **Live re-verification** (`live_reverification`): `reverify_public_proof()`
  performs a fresh read-only Mirror check and returns a
  `LiveVerificationResult` with a new `verified_at` only on success. On
  2026-11-29 this returned `status=verified`, `verified=true`,
  `verified_at=2026-11-29T17:00:41Z`, sequence `1` and consensus
  `1795960689.289430104`. It read no credentials and wrote no store.
- **Unverified import** (`unverified_import`): a copied artifact may be
  locally consistent, but only the bundled tracked file is trusted by default;
  an external copy stays `pending` until explicitly re-verified.
- **Offline prepared evidence** (`offline_prepared`): canonical material was
  prepared without credentials, network or submitted bytes digest; status is
  `simulated` and all Hedera metadata stay `null`.
- **Temporary operational failure** (`live_check_unverified`): indexing delay,
  timeout or unknown verifier status keeps `submitted` or preserves a prior
  verified result; it is not a definitive mismatch.
- **Definitive failure / authoritative mismatch**: a failed submission is
  `failed`; a completed authoritative comparison that disagrees is `mismatch`
  with `authoritative_integrity_mismatch`.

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
  topic, message, contract, mainnet or previewnet operation occurred in Sprints
  03 or 04, and no wallet or deployment was created.
- Sprint 04 prepared a complete v2 artifact and ran a dry run only. The golden
  artifact remains `not_published`; no Command Center assessment was submitted
  to HCS and no new evidence store was written.
- A receipt or `submitted` status is not independent verification. Only exact
  Mirror correlation justifies `verified`, and captured verification remains
  distinct from a fresh live check.
- No PR was opened or merged, no force-push was performed and no protected
  branch was modified.
- Joint approval of this PROPOSED contract is still required before declaring
  end-to-end MONITUS integration complete. Hedera works independently; the
  Command Center adapter is not yet implemented.

## 12. Sprint 04 golden artifact and publication preparation

The tracked synthetic fixture
`data/synthetic/hedera_command_center_assessment.json` contains exactly the nine
known assessment fields; no identity, scenario or upstream digest is invented.
The tracked golden artifact
`docs/evidence/hedera-command-center-golden.json` records:

| Property | Expected value |
|---|---|
| Incident ID | `INC-62910CA8065DE496CA113941` |
| Canonical schema | `monitus.incident.v2` |
| Payload SHA-256 | `5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617` |
| Envelope schema | `monitus.hcs.evidence.v2` |
| Envelope SHA-256 | `69901a966aceb8746703c51bff47b67671206ef3371db03742fe1b80f757e2bf` |
| Status | `not_published` |
| `publication.message_published` | `false` |

`hedera_hcs/publication.py` validates the golden artifact against the shared
canonical dispatcher, reproduces every expected value and refuses to publish
without an explicit boolean authorization. The offline dry run reads only the
two tracked JSON files; it loads no credentials, creates no store, contacts no
Mirror Node and submits nothing.

Dry run actually executed:

```bash
PYTHONPATH="$PWD" .venv/bin/python scripts/hedera_command_center_publication.py prepare
```

Observed result: `mode="dry_run"`, `published=false`, `status="not_published"`,
`guard="expected_hashes_match"`. No `data/hedera/evidence-sprint04.json` was
created.

Future publication command, **not executed**, requiring separate technical-lead
authorization and configured testnet credentials:

```bash
PYTHONPATH="$PWD" .venv/bin/python scripts/hedera_command_center_publication.py \
  --store data/hedera/evidence-sprint04.json publish --allow-testnet-publish
```

That command would use the existing configured topic; it never creates a topic,
wallet or contract. Its receipt state would still require separate verification.
