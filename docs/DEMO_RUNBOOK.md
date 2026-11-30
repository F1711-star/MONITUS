# MONITUS final demonstration runbook

Use this runbook for a Windows / PowerShell demonstration from the final-candidate worktree. All data is synthetic. No Hedera credentials, signing, wallet, or write flag is needed for the dashboard.

## 1. Fresh clone setup

```powershell
git clone https://github.com/chahd17/MONITUS.git
cd MONITUS
```

For this delivery, use the provided `integration/monitus-final-candidate` worktree rather than modifying `integration/monitus-release` or `master`. The candidate branch is intentionally left unpushed until its report is reviewed and FIRAS coordination is confirmed.

If a fresh worktree is needed from a repository that already has the candidate branch:

```powershell
git worktree add ..\MONITUS-final-candidate integration/monitus-final-candidate
cd ..\MONITUS-final-candidate
```

## 2. Dependency installation

Python 3.12.x is required for the validated environment; Python `3.12.10` was used for verification.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-ml.txt
.\.venv\Scripts\python.exe -m pip install -r requirements-api.txt
.\.venv\Scripts\python.exe -m pip install -r requirements-dashboard.txt
```

The Hedera SDK is optional and is not used by the normal dashboard:

```powershell
# Optional, only for real Hedera adapter work
.\.venv\Scripts\python.exe -m pip install -r requirements-hedera.txt
```

## 3. Credential-free startup

Set a repository-scoped Python path and explicitly disable live paths for the session:

```powershell
$env:PYTHONPATH = (Get-Location).Path
$env:MONITUS_RUN_REAL_HEDERA_TEST = '0'
$env:MONITUS_ALLOW_HCS_WRITE = '0'
Remove-Item Env:HEDERA_ACCOUNT_ID -ErrorAction SilentlyContinue
Remove-Item Env:HEDERA_PRIVATE_KEY -ErrorAction SilentlyContinue
Remove-Item Env:HEDERA_TOPIC_ID -ErrorAction SilentlyContinue
```

No `.env` file is required. `demo/evidence_adapter.py` builds an exact query and reads evidence through the provider; it does not load credentials, call publication code, or write a local store.

## 4. Dashboard launch

```powershell
.\.venv\Scripts\python.exe -m streamlit run demo/dashboard.py --server.port 8504
```

Open <http://127.0.0.1:8504>.

If port `8504` is busy, choose a verified free port and use it consistently:

```powershell
$port = 8513
if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
    Write-Output "Port $port busy: choose another."
} else {
    .\.venv\Scripts\python.exe -m streamlit run demo/dashboard.py --server.port $port
}
```

### Plotly warm-up

The first Plotly chart render can be slower than later interactions. Before presenting:

1. Open the URL and wait for the Command Center header and first chart to finish rendering.
2. Click through all five sections: **Overview**, **Hospital Network**, **Incident Center**, **Evidence & Audit**, **Response Coordination**.
3. Select each scenario once: **Normal baseline**, **Regional outbreak**, **Reporting error**.
4. Return to **Regional outbreak** → **Overview** and leave the tab open during the demonstration. **Appearance** in the sidebar defaults to **Dark**; switch to **Light** during the jury demo to show the same scenario and investigation context, then switch back if preferred.

This is a presentation warm-up only; no application change is required.

## 5. Five-minute jury sequence

Total target: 4–5 minutes. The sequence is reproducible and uses only runtime outputs; every number below comes from the same pipeline the dashboard runs.

| Time | Section | What to show | What to say |
| --- | --- | --- | --- |
| 0:00–0:40 | Overview | Guided note, operational snapshot, three comparison cards | "One pipeline, three synthetic scenarios. No scenario is hardcoded; all counts come from the live detectors." |
| 0:40–1:30 | Overview → Hospital Network | Comparison counts, then per-site timeseries | "Normal produces no signal, a reporting error stays isolated, and the regional scenario produces a persistent multi-site signal." |
| 1:30–2:50 | Incident Center | Review-required date, hospital-level table, corroboration, persistence, checks | "Tunis and Sousse both exceed their own thresholds on the same date; two flagged sites meet quorum, and two regional days meet persistence." |
| 2:50–3:40 | Evidence & Audit | Exact four-field query, canonical incident ID, honest unavailable state | "The audit view asks for one exact incident identity. No matching published record exists, so the dashboard says so instead of inventing proof." |
| 3:40–4:20 | Response Coordination | Selected incident context, three-step workflow, simulated checkboxes | "The signal reaches people, not automation. Nothing is dispatched, signed, or recorded." |
| 4:20–5:00 | Close | Recap and boundaries | "Explainable statistics, exact evidence identity, and a human authorization boundary." |

### 5.1 Normal baseline

Select **Normal baseline** in the sidebar. Point out stable synthetic reporting and the absence of a regional signal. The comparison card reads `0 flagged site-days · 0 regional-signal days · 0 review · 0 unconfirmed · 0 isolated`. This establishes that the dashboard does not manufacture alerts.

### 5.2 Reporting error

Select **Reporting error**. Show the one-day synthetic spike at a single site. The comparison card reads `1 flagged site-days · 0 regional-signal days · 0 review · 0 unconfirmed · 1 isolated · e.g. 2024-02-28 (Tunis)`. Explain that an isolated anomaly is a data-quality event, not a confirmed outbreak.

### 5.3 Regional outbreak

Select **Regional outbreak**. The comparison card reads `19 flagged site-days · 9 regional-signal days · 8 review · 1 unconfirmed · 1 isolated · e.g. 2024-03-18 (Sousse, Tunis)`. Show the sustained synthetic increase at two sites, cross-hospital corroboration, persistence checks, and the `2024-03-18` assessment row. Keep the language as “signal requiring review”.

Counting units are deliberately different: a *flagged site-day* is one hospital-day anomaly flag; a *regional-signal day* is a calendar date with at least two flagged hospitals; *review*, *unconfirmed*, and *isolated* counts are verifier assessment dates. Do not add these units together.

## 6. March 18, 2024 incident investigation

In **Regional outbreak**:

1. Open **Overview** and locate `2024-03-18` in the comparison card and chart.
2. Open **Incident Center** and keep the shared date at `2024-03-18`.
3. Review the compact investigation panels:
   - **Regional corroboration**: Sousse and Tunis, `2 of 2 required site(s) · quorum met`.
   - **Persistence evidence**: `2 regional-signal day(s) in the trailing 3-day window (from 2024-03-16): 2024-03-17, 2024-03-18`, rule requires ≥ 2, met.
   - **Deterministic checks**: `no_duplicates × 2, persistence_check`; no failures.
   - **Hospital-level detection** table:
     - Tunis · HOSP_TUN — observed 35, baseline median 16.0, MAD 1.0, robust score 12.82, threshold > 3.5, contributing.
     - Sousse · HOSP_SOU — observed 33, baseline median 17.0, MAD 1.0, robust score 10.79, threshold > 3.5, contributing.
     - Sfax · HOSP_SFX — observed 16, baseline median 15.0, MAD 1.0, robust score 0.67, threshold > 3.5, not contributing.
4. Use **Continue to Evidence & Audit** to carry the same incident forward.
5. In **Evidence & Audit**, confirm the exact query: assessment date `2024-03-18`, scenario `regional_outbreak`, incident ID `INC-62910CA8065DE496CA113941`, payload hash `5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617`.

The `2024-03-18` date is the default the interface derives from the assessments, not a hardcoded fixture. Selecting another date updates the same shared context across sections.

Do **not** claim this assessment is published. The golden artifact remains `not_published` with `upstream_evidence_hash=null`.

## 7. Evidence & Audit

The panel uses a credential-free, read-only adapter and a four-field exact query. Explain:

- `PROPOSED · pending joint ratification` is the contract status;
- a matching record is shown only when all four fields match;
- provenance text distinguishes captured historical, live, offline prepared, unavailable, and mismatch states;
- when no exact record exists, the panel states “No exact provider record for this assessment”; the local view cannot establish publication status;
- Hedera does not prove clinical correctness or human authorization.

If an exact portable proof is available, use **Verify with Hedera Mirror Node (read-only)** for an independent check. **Refresh evidence lookup** only rereads local evidence. An indexing delay or unavailable Mirror Node cannot establish verification or clear an authoritative mismatch. The selected incident remains investigable in the other sections.

Offline preparation can be repeated safely:

```powershell
$env:PYTHONPATH = (Get-Location).Path
.\.venv\Scripts\python.exe scripts/hedera_command_center_publication.py prepare
```

Expected result includes `status="not_published"`, `published=false`, `mode="dry_run"`, and matching expected hashes. It performs no network request and creates no evidence store.

The historical Sprint 02 proof remains isolated: incident `SYN-INC-2026-11-29-REGIONAL-001`, topic `0.0.11662667`, sequence `1`, payload hash `814052a9744f80e7ad848d613c476d6a505b24be55c1623dc2c2aff88c312611`. Never present it as evidence for the `2024-03-18` assessment.

## 8. Human response coordination

Select **Response Coordination** from the continuation action, or open it from the sidebar. The panel shows the selected incident under review (date, status, supporting hospitals, incident ID), the three-step review flow — local validation, network review, and human authorization — and two simulated acknowledgement checkboxes. State clearly that:

- checkboxes are visual only;
- nothing is recorded or sent;
- this is not blockchain multisig or enforceable authorization;
- MONITUS does not issue clinical instructions or escalate emergencies;
- no alert triggers an automatic dispatch.

The **Back to Evidence & Audit** action returns to the same assessment date.

## 9. Recovery and troubleshooting

- **Port already in use**: pick a verified free port with the snippet in section 4.
- **Blank or partially rendered page**: wait for the first Plotly render, then press `R` in the browser or use the Streamlit menu → *Rerun*.
- **Scenario switch looks stale**: the dashboard resets the selected incident date on scenario change by design; reselect the date in **Incident Center**.
- **Evidence lookup slow or failing**: use *Refresh evidence lookup*; if the provider is unavailable, keep the honest unavailable state and continue with sections 5–8. Use the offline fallback in section 11.
- **Chart does not appear**: confirm the synthetic scenario data file is present; the dashboard shows the expected path in a warning if it is missing.
- **Session frozen**: stop Streamlit with `Ctrl+C` and relaunch with the section 4 command; the demonstration reads committed data and needs no cleanup.

## 10. Separate federated simulation demonstration

Do not present federation as part of the active dashboard. Open a separate PowerShell session from the same worktree:

```powershell
$env:PYTHONPATH = (Get-Location).Path
.\.venv\Scripts\python.exe -m unittest tests.test_fl_client tests.test_fl_model `
  tests.test_fl_partitioning tests.test_fl_reporting tests.test_fl_server `
  tests.test_fl_training -v
Get-Content reports\fl_frozen_config.json -Raw
Get-Content reports\fl_simulation_v2.json -Raw
```

Observed result: `Ran 101 tests`, `OK`. Explain the three synthetic clients, local logistic regression, sample-weighted FedAvg, train/validation/test isolation, and report values in `docs/FEDERATED_SIMULATION.md`. State explicitly: ordinary FedAvg only; no secure aggregation; no differential privacy; no formal privacy guarantee; no real hospitals; no clinical validation.

The existing scripts are:

```powershell
.\.venv\Scripts\python.exe scripts/train_federated_sim.py
.\.venv\Scripts\python.exe scripts/eval_federated.py
.\.venv\Scripts\python.exe scripts/eval_federated_v2.py
.\.venv\Scripts\python.exe scripts/diagnose_federated_trainval.py
```

They write fixed paths under `reports/` and accept no output-directory argument. Use a disposable clone for a non-mutating script demonstration.

## 11. Public Mirror Node verification

Only when a genuine matching publication has been independently confirmed and a local evidence store exists:

```powershell
.\.venv\Scripts\python.exe scripts/hedera_hcs_demo.py `
  --store data/hedera/evidence-sprint04.json `
  verify --incident-id INC-62910CA8065DE496CA113941
```

This command is read-only with respect to Hedera and needs no private key. Run it only for a record whose four query fields match the reference assessment. A `submitted` receipt, the Sprint 02 proof, or an offline prepared record is not a verified publication.

### Offline fallback with accurate provenance

If the network or ledger is unavailable:

1. Keep the dashboard in **Evidence & Audit** and show the exact four-field query.
2. State that no matching published record is claimed.
3. Run the `prepare` command from section 7 and show `not_published`.
4. Refer to `docs/evidence/hedera-command-center-golden.json` as the tracked canonical reference, not as an on-chain record.
5. If showing the Sprint 02 proof, label it explicitly as a separate historical simulated incident.

## 12. Safe close

Before ending the demonstration, confirm that:

- no write flag was used;
- no credentials were entered;
- no wallet, signing key, or topic creation was accessed;
- the federated scripts were not started from the dashboard;
- canonical data, detection thresholds, and source branches were not modified.

## 13. Mandated disclosures

State all of the following during the jury demonstration:

- All data is synthetic and aggregated; no real patient data is used.
- Detections are statistical signals, not clinical diagnoses or confirmed outbreaks.
- The dashboard surfaces signals for human review; it does not diagnose, prescribe, or dispatch resources.
- Hedera logging is not active for this assessment; the golden artifact is `not_published`.
- No blockchain transaction, wallet, signing, or mainnet/testnet interaction occurs in this demonstration.
- The federated module is a separate simulation using ordinary FedAvg, without secure aggregation or differential privacy, and without clinical validation.
- Contract status is proposed and awaiting joint ratification; consumer acceptance is conditional.
- The candidate branch is intentionally unpushed pending review and FIRAS coordination.
