<div align="center">
  <img src="assets/branding/monitus_logo_transparent.png" alt="MONITUS logo" width="420">
</div>

# MONITUS

**Synthetic cross-hospital outbreak-signal dashboard with verifiable Hedera testnet evidence and an isolated federated-learning simulation.**

MONITUS is a hackathon-ready prototype for exploring how hospitals can compare **aggregate, synthetic, non-patient-identifying** signals, review statistical and AI-generated alerts, and preserve an audit trail for later human authorization. It is **not** a clinical product and does **not** contain real patient data.

![Status](https://img.shields.io/badge/data-synthetic--only-blue) ![Dashboard](https://img.shields.io/badge/dashboard-Command%20Center-004C87) ![Hedera](https://img.shields.io/badge/evidence-Hedera%20testnet-009BC4) ![Federated](https://img.shields.io/badge/federated-isolated%20experimental-yellow)

---

## 1. Problem

Public-health teams need early visibility when several sites see a similar rise in respiratory reports. In practice, a single hospital's counts can be noisy: reporting failures produce one-day spikes, while a real regional pattern requires corroboration across sites and time. MONITUS explores that workflow without exposing patient records:

- individual sites keep their own observations;
- a shared dashboard shows only synthetic, aggregated scenarios;
- reviewers see why a signal was produced and what remains uncertain;
- an evidence hash can later be compared with an external ledger record;
- no alert automatically triggers a response.

## 2. Implemented solution

The repository implements:

1. A Streamlit **Command Center** with five sections.
2. Three deterministic synthetic scenarios: `Normal baseline`, `Regional outbreak`, and `Reporting error`.
3. Existing detection components: anomaly, EWMA, regional corroboration, and the Step 3.3 ML detector.
4. A read-only, credential-free Hedera evidence adapter using the shared canonicalization payload and an exact four-field query.
5. A jointly ratified evidence contract and a genuine, independently verifiable Hedera testnet proof.
6. An **isolated, opt-in** federated simulation: three synthetic hospital clients, local logistic regression, and sample-weighted FedAvg.
7. A complete safe regression suite; live blockchain-write tests are opt-in and skipped by default.

## 3. System architecture

```text
data/synthetic/*.csv
        |
        v
ai_service/                 demo/dashboard.py
  anomaly_detector.py         Command Center
  ewma_detector.py            Overview / Hospital Network / Incident Center
  regional_detector.py        Evidence & Audit / Response Coordination
  ml_detector.py
  ml_features.py        <---- evidence adapter (read-only)
        |                           |
        v                           v
reports/ml_evaluation.json    hedera_hcs/
reports/detector_benchmark.json  canonical.py / query.py / service.py
                                   evidence.py / publication.py

ai_service/fl_* modules       scripts/*federated*.py
  (isolated simulation)          reports/fl_*.json
```

The active surveillance path reads synthetic CSV files and renders derived results. The federated modules are imported only by their own scripts and tests; they do not sit between the CSV files and the dashboard.

## 4. Main capabilities

- Deterministic scenario computation rather than estimated or invented metrics.
- Cross-hospital same-date corroboration with persistence checks.
- Explicit treatment of the reporting-error scenario as a data-quality event.
- Transparent threshold metadata shown in the interface; no tuning happens in the dashboard.
- Exact assessment identity derivation: date, scenario, incident ID, and payload hash.
- Credential-free read-only evidence display with provenance notes.
- Separate, reproducible FL scripts and reports.
- Human-review language throughout: signals are not instructions.

## 5. Cross-hospital detection workflow

1. `data/synthetic/normal.csv`, `regional_outbreak.csv`, or `reporting_error.csv` is selected in the dashboard.
2. `demo.dashboard.compute_scenario()` runs the current detection engines on the selected file.
3. `Overview`, `Hospital Network`, and `Incident Center` present daily counts, anomalies, regional signals, and per-hospital context.
4. A regional signal requires multi-hospital support and persistence before it is shown as requiring review.
5. A one-day spike at one site is presented as a reporting error, not as a confirmed outbreak.
6. Anything shown to a reviewer remains a statistical signal for human assessment.

See `docs/ML_REVIEW_NOTES.md` for the detector review and benchmark context.

## 6. Hedera evidence workflow

The [evidence contract](docs/HEDERA_EVIDENCE_CONTRACT.md) is **jointly ratified**. FIRAS-06 anchored the reference assessment on Hedera testnet, topic `0.0.11662667`, sequence `2`.

1. The real assessment is derived from `regional_outbreak` on `2024-03-18`.
2. Shared canonicalization derives incident `INC-62910CA8065DE496CA113941`.
3. The canonical payload SHA-256 is `5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617`.
4. The envelope SHA-256 is `69901a966aceb8746703c51bff47b67671206ef3371db03742fe1b80f757e2bf`.
5. `demo/evidence_adapter.py` builds an exact four-field query and asks the provider for a matching record only.
6. The [bundled proof](docs/evidence/hedera-command-center-proof.json) loads as `pending/unverified_import` in a fresh session. Click **Verify with Hedera Mirror Node (read-only)** to independently authenticate the [message](https://testnet.mirrornode.hedera.com/api/v1/topics/0.0.11662667/messages/2) and [transaction](https://testnet.mirrornode.hedera.com/api/v1/transactions/0.0.10621505-1796070315-251350641).
7. The separate golden preparation fixture retains `not_published` and `upstream_evidence_hash=null`; its status is not a ledger lookup.

The historical Sprint 02 testnet proof uses incident `SYN-INC-2026-11-29-REGIONAL-001`, topic `0.0.11662667`, sequence `1`, and payload hash `814052a9744f80e7ad848d613c476d6a505b24be55c1623dc2c2aff88c312611`. It is a separate simulated incident and must **never** be attached to the `2024-03-18` reference assessment.

See `docs/HEDERA_EVIDENCE_CONTRACT.md`, `docs/HEDERA_EVIDENCE_CONTRACT_V1.md`, and `docs/HEDERA_HCS_INTEGRATION.md`.

## 7. Federated simulation architecture

`docs/FEDERATED_SIMULATION.md` contains the full technical description. In summary:

- participants: `HOSP_TUN`, `HOSP_SOU`, `HOSP_SFX`;
- local partitions generated from synthetic simulations, with train/validation/test isolation;
- 18 causal features from `ai_service/ml_features.py`, using the same 21-observation warmup as Step 3.3;
- `BinaryLogisticRegression` written with NumPy;
- each client starts a round from global parameters, trains only on its own partition, and returns only `hospital_id`, `coef`, `intercept`, and `n_samples`;
- `FederatedAggregator` performs sample-weighted FedAvg;
- no raw data or metadata crosses the client/server boundary;
- no secure aggregation, no differential privacy, no formal privacy guarantee, and no clinical validation.

## 8. Repository structure

```text
assets/branding/        tracked MONITUS logo, symbol and favicon
ai_service/             detectors, feature builder, API, isolated FL modules
data/synthetic/         three scenario CSVs and two Hedera demo JSON files
demo/                   Streamlit dashboard and read-only evidence adapter
docs/                   technical documentation, evidence contract, runbook
docs/evidence/          golden artifact and historical testnet proof
hedera_hcs/             shared canonicalization, query and evidence services
models/                 tracked ML artifacts
reports/                ML, benchmark, and FL evaluation reports
scripts/                training, evaluation and Hedera CLI scripts
tests/                  complete unittest suite
.streamlit/             dashboard theme configuration
```

## 9. Windows PowerShell quickstart

Run all commands from the repository root.

### 9.1 Python

Python **3.12.x** is the validated version; this repository was checked with Python `3.12.10`.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
```

### 9.2 Dependencies

Install in this order:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-ml.txt
.\.venv\Scripts\python.exe -m pip install -r requirements-api.txt
.\.venv\Scripts\python.exe -m pip install -r requirements-dashboard.txt
```

`requirements-hedera.txt` is optional and only needed for the real Hedera adapter:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-hedera.txt
```

The normal dashboard and test suite do not need Hedera credentials, the SDK, internet access, HBAR, or wallet access.

### 9.3 Dashboard startup

```powershell
$env:PYTHONPATH = (Get-Location).Path
$env:MONITUS_RUN_REAL_HEDERA_TEST = '0'
$env:MONITUS_ALLOW_HCS_WRITE = '0'
.\.venv\Scripts\python.exe -m streamlit run demo/dashboard.py --server.address 127.0.0.1 --server.port 8523
```

Open <http://127.0.0.1:8523>. **Appearance** defaults to Dark; Light preserves the same selected scenario and incident. Warm up Plotly by opening the app and clicking through the sections before presenting. See the [Windows runbook](docs/DEMO_RUNBOOK.md).

## 10. Scenario demonstrations

Use the sidebar selector:

1. **Normal baseline** — stable synthetic reporting; no anomalies or regional signals expected.
2. **Reporting error** — one-day synthetic spike at a single site; data-quality interpretation.
3. **Regional outbreak** — sustained synthetic increase at two sites with corroboration and persistence checks.

For the `2024-03-18` reference, choose **Regional outbreak** and open **Evidence & Audit**.

## 11. Evidence verification instructions

Offline preparation is read-only:

```powershell
$env:PYTHONPATH = (Get-Location).Path
.\.venv\Scripts\python.exe scripts/hedera_command_center_publication.py prepare
```

This compares canonical material locally, without network or store writes. Its `not_published` status describes the dry run only.

Verify the genuine proof and run the in-memory tamper comparison without a local store or credentials:

```powershell
.\.venv\Scripts\python.exe scripts/hedera_jury_demo.py --proof docs/evidence/hedera-command-center-proof.json
```

The release demonstration observed original **MATCH**, tampered **MISMATCH**, and zero new transactions. If the public Mirror Node is unavailable, the local hash comparison remains useful, but fresh live verification is inconclusive. See the [offline fallback](docs/DEMO_RUNBOOK.md#offline-fallback-with-accurate-provenance).

## 12. Federated simulation demonstration

Read-only inspection of the tracked evaluation:

```powershell
Get-Content reports\fl_simulation_v2.json -Raw
```

Run the FL tests:

```powershell
$env:PYTHONPATH = (Get-Location).Path
.\.venv\Scripts\python.exe -m unittest tests.test_fl_client tests.test_fl_model `
  tests.test_fl_partitioning tests.test_fl_reporting tests.test_fl_server `
  tests.test_fl_training -v
```

The existing orchestration and evaluation scripts are:

```powershell
.\.venv\Scripts\python.exe scripts/train_federated_sim.py
.\.venv\Scripts\python.exe scripts/eval_federated.py
.\.venv\Scripts\python.exe scripts/eval_federated_v2.py
.\.venv\Scripts\python.exe scripts/diagnose_federated_trainval.py
```

These scripts currently write fixed paths under `reports/` and do not expose an output-directory option. For a non-mutating demonstration, use the tracked reports and the test command above, or run the scripts in a disposable clone. Do not run them as part of dashboard startup.

## 13. Tests and actual results

Complete safe suite from the final-candidate worktree:

```powershell
$env:PYTHONPATH = (Get-Location).Path
$env:MONITUS_RUN_REAL_HEDERA_TEST = '0'
$env:MONITUS_ALLOW_HCS_WRITE = '0'
.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_*.py' -v
```

Final release: `Ran 486 tests`, `OK (skipped=1)` — 485 passed, 0 failures, 0 errors, and 1 intentional real-testnet write opt-in skip.

Federated-only command in section 12: `Ran 101 tests`, `OK`.

## 14. Synthetic-data disclosure

Every dashboard scenario, federated partition, and evidence demonstration in this repository uses synthetic or aggregated non-identifying data. No patient names, patient IDs, medical records, diagnoses, raw clinical observations, or real outbreak information are included. The generator and prompts are in `scripts/generate_hospital_data.py` and `scripts/train_ml_detector.py`.

## 15. Human-in-the-loop safety

MONITUS is a non-clinical hackathon prototype. People review the signals; the simulated Response Coordination checkboxes do not grant authorization, issue clinical instructions, record decisions, or dispatch emergency resources. Hedera verifies evidence integrity and timestamp, not clinical correctness.

## 16. Privacy limitations

The FL path exchanges model parameters only in-process, but ordinary FedAvg is **not** a privacy mechanism. Model updates can leak information about local data. There is no secure aggregation, no differential privacy, no formal privacy guarantee, no real hospital deployment, and no clinical validation. Do not describe the simulation as privacy-preserving.

## 17. Known limitations and future work

- No real hospital integration or production deployment.
- No clinical validation or medical advice.
- The bundled March 18 reference is anchored on testnet only. Fresh authentication depends on access to the public Mirror Node.
- No federated dashboard page; federation stays opt-in and isolated.
- The FL report scripts write fixed `reports/` paths.
- The first Plotly render can be slower than subsequent renders; use the warm-up in the runbook.
- Licensing and asset-ownership decisions are still required; no license is asserted here.
- Future work includes formal privacy mechanisms, transport boundaries, and clinical evaluation.

## 18. Documentation

- `docs/DEMO_RUNBOOK.md` — presentation sequence and offline fallback.
- `docs/FEDERATED_SIMULATION.md` — FL architecture and verified report values.
- `docs/ML_REVIEW_NOTES.md` — detector review.
- `docs/PROJECT_PLAN.md` — implementation history.
- `docs/HEDERA_EVIDENCE_CONTRACT.md` — jointly ratified evidence contract.
- `docs/HEDERA_EVIDENCE_CONTRACT_V1.md` — public evidence record schema.
- `docs/HEDERA_HCS_INTEGRATION.md` — Hedera setup, verification, and limitations.
- `LEARNED.md` — chronological development journal.

No license or contributor ownership claim is made by this README. The repository currently has no `LICENSE`, `COPYING`, or `NOTICE` file; that decision remains with the project owners.
