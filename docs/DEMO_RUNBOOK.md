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

### Plotly warm-up

The first Plotly chart render can be slower than later interactions. Before presenting:

1. Open the URL and wait for the Command Center header and first chart to finish rendering.
2. Click through all five sections: **Overview**, **Hospital Network**, **Incident Center**, **Evidence & Audit**, **Response Coordination**.
3. Select each scenario once: **Normal baseline**, **Regional outbreak**, **Reporting error**.
4. Return to **Regional outbreak** → **Evidence & Audit** and leave the tab open during the demonstration.

This is a presentation warm-up only; no application change is required.

## 5. Scenario sequence

### 5.1 Normal baseline

Select **Normal baseline** in the sidebar. Point out stable synthetic reporting and the absence of a regional signal. This establishes that the dashboard does not manufacture alerts.

### 5.2 Reporting error

Select **Reporting error**. Show the one-day synthetic spike at a single site and explain that it is treated as a data-quality event, not a confirmed outbreak.

### 5.3 Regional outbreak

Select **Regional outbreak**. Show the sustained synthetic increase at two sites, cross-hospital corroboration, persistence checks, and the `2024-03-18` assessment row. Keep the language as “signal requiring review”.

## 6. March 18, 2024 incident investigation

In **Regional outbreak**:

1. Open **Overview** and locate `2024-03-18`.
2. Open **Incident Center** to show the review status and hospital context.
3. Open **Evidence & Audit**.
4. Confirm the exact query shown in the interface: assessment date `2024-03-18`, scenario `regional_outbreak`, incident ID `INC-62910CA8065DE496CA113941`, payload hash `5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617`.

Do **not** claim this assessment is published. The golden artifact remains `not_published` with `upstream_evidence_hash=null`.

## 7. Evidence & Audit

The panel uses a credential-free, read-only adapter and a four-field exact query. Explain:

- `PROPOSED · pending joint ratification` is the contract status;
- a matching record is shown only when all four fields match;
- provenance text distinguishes captured historical, live, offline prepared, unavailable, and mismatch states;
- Hedera does not prove clinical correctness or human authorization.

Offline preparation can be repeated safely:

```powershell
$env:PYTHONPATH = (Get-Location).Path
.\.venv\Scripts\python.exe scripts/hedera_command_center_publication.py prepare
```

Expected result includes `status="not_published"`, `published=false`, `mode="dry_run"`, and matching expected hashes. It performs no network request and creates no evidence store.

The historical Sprint 02 proof remains isolated: incident `SYN-INC-2026-11-29-REGIONAL-001`, topic `0.0.11662667`, sequence `1`, payload hash `814052a9744f80e7ad848d613c476d6a505b24be55c1623dc2c2aff88c312611`. Never present it as evidence for the `2024-03-18` assessment.

## 8. Human response coordination

Open **Response Coordination**. Demonstrate the three-step review flow — local validation, network review, and human authorization — and the two simulated acknowledgement checkboxes. State clearly that:

- checkboxes are visual only;
- nothing is recorded or sent;
- this is not blockchain multisig or enforceable authorization;
- MONITUS does not issue clinical instructions or escalate emergencies.

## 9. Separate federated simulation demonstration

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

## 10. Public Mirror Node verification

Only when a genuine matching publication has been independently confirmed and a local evidence store exists:

```powershell
.\.venv\Scripts\python.exe scripts/hedera_hcs_demo.py `
  --store data/hedera/evidence-sprint04.json `
  verify --incident-id INC-62910CA8065DE496CA113941
```

This command is read-only with respect to Hedera and needs no private key. Run it only for a record whose four query fields match the reference assessment. A `submitted` receipt, the Sprint 02 proof, or an offline prepared record is not a verified publication.

## 11. Offline fallback with accurate provenance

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
