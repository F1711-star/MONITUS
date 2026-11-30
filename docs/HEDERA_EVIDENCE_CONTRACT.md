# RATIFIED — MONITUS Hedera evidence contract

**Status: RATIFIED — joint approval by CHAHD and FIRAS.** This is the
single authoritative current contract for the Command Center consumer and the
FIRAS Hedera HCS producer. It harmonizes the earlier dashboard-side v0.1 proposal
with FIRAS Sprint 04 v1. `docs/HEDERA_EVIDENCE_CONTRACT_V1.md` remains as a
superseded historical source document; it must not be treated as a second
authority.

Conditional consumer acceptance was recorded by CHAHD-04B and verified again
during CHAHD-04C. Joint ratification was recorded in the
[FIRAS-06 publication report](evidence/hedera-command-center-publication-report.md)
and explicitly reconfirmed by the project owner for CHAHD-10. This records the
approval without changing the schema, exact-query boundary or verification rules.
Ratification does not authorize further HCS writes.

## 1. Source of truth and immutable boundaries

- `hedera_hcs/canonical.py` is the only canonicalization and hashing dispatcher.
  It preserves byte-for-byte `monitus.incident.v1` for the genuine Sprint 02
  historical proof and uses `monitus.incident.v2` for complete nine-field
  Command Center assessments. Consumers do not reimplement hashing.
- `hedera_hcs/query.py` defines the only lookup type, `EvidenceQuery`.
- `hedera_hcs/service.py::get_matching_evidence()` is the ordinary lookup path.
  It is credential-free, network-free and write-free. The explicit portable
  proof check uses the same exact-query discovery and `reverify_public_proof()`.
- `hedera_hcs/evidence.py` owns `monitus.evidence-record.v1`; the public mapping
  is produced by `to_public_dict()` / `to_dict()`.
- `demo/evidence_adapter.py` is the Command Center adapter. It translates a real
  selected assessment into the shared query and gates the provider response.
  `demo/dashboard.py` only renders the gated result.

The pinned integration sources are master
`4a4aca0f254f1a60b2251f97cf59afdcc2f725b8`, CHAHD
`832d02b3ddd5dd9fb53b89b81130a8cafe7738b1`, and FIRAS
`3509703b9b4ea0d80d5fab1a022247ce93a71460`. The federated branch head
`1087ac477b84626d15cbc98a771adbe15e05c443` is excluded.

## 2. Exact four-field query

```python
EvidenceQuery(
    assessment_date: str,   # canonical YYYY-MM-DD
    scenario: str,          # explicit: normal | regional_outbreak | reporting_error
    incident_id: str,       # derived from immutable identity context
    payload_hash: str,      # lowercase hex SHA-256 of the canonical payload
)
```

All four fields must match. There is **no** date-only lookup, hash-only lookup,
incident-only lookup, “latest by incident” fallback, v2-to-v1 fallback or
inferred scenario. `get_matching_evidence(query)` returns `None` when the exact
version is absent. The dashboard hook receives an `EvidenceQuery`, never a bare
date.

For a complete assessment, identity is derived from
`schema_version=monitus.incident.identity.v2`, `assessment_type`, explicit
scenario, canonical date and an optional stable upstream `assessment_id`.
Mutable evidence (status, hospitals, explanation, upstream digest) is excluded
from identity but is included in the canonical payload hash. For the observed
`2024-03-18` / `regional_outbreak` assessment:

```text
incident_id = INC-62910CA8065DE496CA113941
payload_hash = 5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617
```

The v2 canonical payload order is: `schema_version`, `incident_id`,
`incident_date`, `scenario`, `signal_status`, `supporting_hospitals` (sorted,
unique), `num_supporting_sites`, `explanation`, `evidence_dates`,
`checks_passed`, `checks_failed`, `data_quality_warnings`,
`upstream_evidence_hash` (genuine value or explicit `null`). Serialization is
UTF-8 `json.dumps(..., ensure_ascii=False, separators=(",", ":"),
allow_nan=False)` with no trailing newline. A missing upstream digest is never
invented. The v2 envelope is `monitus.hcs.evidence.v2` with
`incident_schema_version`, `incident_id`, `hash_algorithm` and `payload_hash`.

Distinct digests remain separate: optional `upstream_evidence_hash`,
`payload_hash`, and `envelope_sha256` / submitted / retrieved byte digests.
There is no circular hash.

## 3. Public provider record

`monitus.evidence-record.v1` contains exactly these fields, in order:

| Field | Type | Nullable | Meaning |
| --- | --- | --- | --- |
| `schema_version` | string | no | Always `monitus.evidence-record.v1`. |
| `incident_id` | string | no | Exact logical identity. |
| `assessment_date` | string | no | Canonical `YYYY-MM-DD`. |
| `scenario` | string | no | Explicit scenario used for identity. |
| `payload_hash` | string | no | Lowercase hex SHA-256 of the exact payload. |
| `upstream_evidence_hash` | string | yes | Genuine digest only; never synthesized. |
| `evidence_version` | integer | no | Positive version counter. |
| `network` | string | yes | `testnet` for real evidence, `null` offline. |
| `source` | string | no | `hedera_testnet` or `offline_simulation`. |
| `verification_status` | string | no | One persistent state from section 4. |
| `transaction_id` | string | yes | Original HCS transaction ID. |
| `topic_id` | string | yes | HCS topic ID. |
| `sequence_number` | integer | yes | Positive topic sequence. |
| `consensus_timestamp` | string | yes | Exact `seconds.nanos` string. |
| `explorer_url` | string | yes | Provider-supplied URL only; no derivation. |
| `mirror_node_url` | string | yes | Approved HTTPS Mirror Node endpoint. |
| `verified_at` | string | yes | UTC ISO-8601 only when a live instant was captured. |
| `last_error` | string | yes | Sanitized single-line diagnostic. |
| `canonical_schema_version` | string | yes | `monitus.incident.v1` or `.v2`. |
| `verification_provenance` | string | yes | One of the six values in section 4. |

The first 18 fields are unchanged from Sprint 03; the last two are compatible
Sprint 04 extensions. Internal persistence fields are not consumer fields.
`verified_at` is `null` for the captured historical proof because only a capture
date, not a precise UTC instant, was recorded. `explorer_url` remains `null`
unless the provider supplies an approved URL.

## 4. States and provenance

Persistent provider states: `pending`, `simulated`, `submitted`, `verified`,
`mismatch`, `failed`. Dashboard-only presentation states: `missing`,
`unavailable`. Those two are never persisted or returned as
`verification_status`.

| State | Required consumer interpretation |
| --- | --- |
| `pending` | Prepared, not verified. |
| `simulated` | Offline demonstration, never blockchain proof. |
| `submitted` | Transaction ID only; never verified. |
| `verified` | Exact four-field match plus valid source, network, provenance, metadata and canonical schema. |
| `mismatch` | Authoritative conflict; never an upgrade. |
| `failed` | Definitive failure; no success implied. |
| `missing` | No exact provider record. |
| `unavailable` | Provider absent, failed, timed out, malformed or gated. |

Provenance is orthogonal to state: `captured_historical_verification`,
`live_reverification`, `unverified_import`, `offline_prepared`,
`authoritative_integrity_mismatch`, `live_check_unverified`. Only
`captured_historical_verification` and `live_reverification` may support a
dashboard `verified` state, and both require complete transaction ID, topic ID,
sequence number and consensus timestamp. A captured result must be labelled as
not a fresh Mirror Node check; a live result may report `verified_at` only when
captured. A transaction ID or receipt alone never verifies anything.

## 5. Implemented consumer boundary

```python
from hedera_hcs import build_evidence_query

query = build_evidence_query(selected_assessment, scenario=selected_scenario)
record = service.get_matching_evidence(query)  # read-only
```

The attached adapter exposes `lookup(assessment, scenario, refresh=False)`.
`set_evidence_provider()` accepts an exact-query callable or `None`; the real
credential-free provider is attached lazily at dashboard startup. The Evidence &
Audit view lets the user choose one of the real synthetic assessments, builds
the exact query from that assessment and the selected scenario, and displays only
provider-supplied fields after gating. `Refresh evidence lookup` clears only the
in-memory cache for the full query; it does not submit, sign or write anything.

An exact portable v2 proof is initially unverified unless previously checked
in this dashboard session. **Verify with Hedera Mirror Node (read-only)** is
available only for the matching portable record and checks the public testnet
transaction, topic, timestamp, sequence and exact message bytes. The result is
session-local and bound to the exact query and anchor. Ordinary reruns and
lookup refreshes do not contact Mirror Node. An inconclusive retry cannot clear
an authoritative mismatch for the same anchor.

Displayed values are copied verbatim from the public record and HTML-escaped.
Unknown fields are ignored. Missing fields show “Not supplied”; no identifier,
hash, URL, timestamp or verification claim is generated by the dashboard. If no
exact record exists the view reports its absence without making a claim about
the public ledger.

## 6. Safety constraints

- Synthetic, aggregated, non-identifying data only; no patient data.
- No credentials, private keys, wallet material or secrets in code, logs or QA.
- No dashboard-side Hedera SDK import, topic creation, submit, signing, store
  write or publication command. The explicit check uses only public Mirror Node
  reads.
- The Sprint 02 proof (`SYN-INC-2026-11-29-REGIONAL-001`, date `2026-11-29`,
  topic `0.0.11662667`, sequence `1`) is an isolated historical artifact. It must
  never be attached to a 2024 Command Center assessment.
- Detection logic, synthetic datasets, canonicalization and publication guards
  are unchanged by the integration.
- If evidence is unavailable, all other Command Center sections remain usable.

## 7. Ratification and publication scope

Accepted conditionally by the consumer: the exact-query interface, the 20-field
public record, distinct state/provenance semantics, and the adapter behaviour
above. Verified during CHAHD-04C: exact identity and hashes, scenario isolation,
historical proof isolation, all evidence states, cache isolation, credential-free
initialization, malformed/timeouts and no-write behavior.

FIRAS-06 separately authorized and completed one assessment-specific testnet
submission, topic `0.0.11662667`, sequence `2`. The
[portable proof](evidence/hedera-command-center-proof.json) is independently
verifiable; a fresh dashboard session still imports it as `pending/unverified_import`.
The golden artifact's `not_published` is the unchanged offline fixture state,
and the preparation command remains a dry run. No additional write, topic
creation, or wallet/key access is authorized for this release.

## 8. Historical references

- `docs/HEDERA_EVIDENCE_CONTRACT_V1.md`: superseded FIRAS Sprint 04 source,
  retained for provenance and detailed rationale.
- `docs/evidence/hedera-testnet-proof.json`: genuine Sprint 02 synthetic proof.
- `docs/evidence/hedera-command-center-golden.json`: expected v2 material used
  only by checks and offline dry run, never as production input.
