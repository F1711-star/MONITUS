# MONITUS federated simulation

**Status: isolated experimental module. Synthetic data only. Not active surveillance. Not clinically validated.**

This document describes the code that was included from `feature/federated-simulation` at pinned commit
`1087ac477b84626d15cbc98a771adbe15e05c443`. It is an in-process simulation of federated learning; it is not a deployed multi-hospital system.

## 1. Participants and local data

The simulation uses three synthetic hospitals defined by `scripts/train_ml_detector.py`:

| Participant | Label |
|---|---|
| `HOSP_TUN` | Tunis |
| `HOSP_SOU` | Sousse |
| `HOSP_SFX` | Sfax |

`ai_service/fl_utils.py` builds one local partition per hospital from the existing synthetic generator. Each record includes provenance metadata (`sim_id`, `sim_seed`, `hospital_id`, `date`, `scenario`, `split`, `is_reporting_error`) but that metadata remains local to the partition.

A local client accepts only `train` records and validates that every metadata item matches its hospital ID. Reporting-error samples are labelled negative, consistent with Step 3.3.

## 2. Inputs and feature construction

- 18 causal features are imported from `ai_service/ml_features.py`.
- A 21-observation warmup is reused from Step 3.3.
- Feature names, in order: `median_hist`, `mean_hist`, `std_hist`, `mad_hist`, `q25`, `q75`, `iqr`, `current`, `current_minus_median`, `robust_zscore`, `current_over_mean`, `mean_last7`, `mean_last7_minus_prev7`, `last7_over_prev7`, `diff1`, `diff2`, `range_hist`, `trend_slope`.
- The v2 configuration applies a fixed winsorisation of `robust_zscore` to `±10.0`. No mean or scale is fitted on pooled hospital data. This is a hyperparameter, **not** a privacy mechanism.

## 3. Local model

`ai_service/fl_model.py` implements `BinaryLogisticRegression` with NumPy:

- explicit `coef_` and `intercept_`;
- binary cross-entropy gradient descent;
- `set_params()` and `get_params()` for round boundaries;
- optional gradient clipping;
- no class balancing in the reported configuration, because the Sfax training partition is all-negative.

## 4. Round mechanics

1. The aggregator creates or holds global `coef` and `intercept`.
2. `LocalFederatedClient.train_round(global_params)` calls `set_params()` **before** local `fit()`.
3. The client trains only on its own partition.
4. It returns only `hospital_id`, `coef`, `intercept`, and `n_samples`.
5. `FederatedAggregator.aggregate()` rejects raw-data fields, duplicate hospital IDs, non-positive sample counts, non-finite coefficients, incompatible dimensions, and unexpected fields.
6. The new global parameters are the sample-weighted average `Σ(n_k / Σn) × θ_k`.

No raw `X`, `y`, metadata, feature history, or patient-identifying value is accepted by the server.

## 5. Train / validation / test isolation

`ai_service/fl_utils.py` validates that the split structure is exactly `train`, `val`, and `test`, reuses the existing simulation-split validation, and rejects reused simulation seeds.

The v2 evaluation report records disjoint seed blocks:

| Split | Seeds | Purpose |
|---|---|---|
| train | `4xxx` (`sim_4001`–`sim_4008`) | local fitting |
| validation | `5xxx` (`sim_5001`–`sim_5005`) | configuration selection |
| test | `6xxx` (`sim_6001`–`sim_6006`) | held-out evaluation |

These blocks are disjoint from Step 3.3 and from the v1 seeds (`1xxx`/`2xxx`/`3xxx`). `reports/fl_frozen_config.json` records `"selected_on_test": false`.

The frozen configuration used for v2 is:

```json
{
  "clip": 10.0,
  "learning_rate": 0.5,
  "local_iterations": 20,
  "rounds": 20,
  "threshold": 0.5,
  "random_state": 42,
  "class_weight": null,
  "n_features": 18,
  "window_size": 21,
  "selected_on_test": false
}
```

## 6. Source files and reports

| Area | Paths |
|---|---|
| Local model | `ai_service/fl_model.py` |
| Client | `ai_service/fl_client.py` |
| Aggregator | `ai_service/fl_server.py` |
| Partitioning / transformation | `ai_service/fl_utils.py` |
| Training orchestration | `scripts/train_federated_sim.py` |
| v1 evaluation | `scripts/eval_federated.py` → `reports/fl_simulation.json` |
| v2 evaluation | `scripts/eval_federated_v2.py` → `reports/fl_simulation_v2.json` |
| Train/validation diagnostics | `scripts/diagnose_federated_trainval.py` → `reports/fl_trainval_diagnostics.json`, `reports/fl_frozen_config.json` |
| Tests | `tests/test_fl_client.py`, `test_fl_model.py`, `test_fl_partitioning.py`, `test_fl_reporting.py`, `test_fl_server.py`, `test_fl_training.py` |

## 7. Reproducible demonstration

### 7.1 Non-mutating review command sequence

Run from the repository root with the project virtual environment:

```powershell
$env:PYTHONPATH = (Get-Location).Path
.\.venv\Scripts\python.exe -m unittest tests.test_fl_client tests.test_fl_model `
  tests.test_fl_partitioning tests.test_fl_reporting tests.test_fl_server `
  tests.test_fl_training -v
Get-Content reports\fl_frozen_config.json -Raw
Get-Content reports\fl_simulation_v2.json -Raw
```

Observed on the final candidate: `Ran 101 tests`, `OK`.

### 7.2 Existing script sequence

```powershell
$env:PYTHONPATH = (Get-Location).Path
.\.venv\Scripts\python.exe scripts/train_federated_sim.py
.\.venv\Scripts\python.exe scripts/diagnose_federated_trainval.py
.\.venv\Scripts\python.exe scripts/eval_federated.py
.\.venv\Scripts\python.exe scripts/eval_federated_v2.py
```

These are the existing scripts and they accept no CLI arguments. They write fixed paths under `reports/`; use a disposable clone if tracked reports must remain untouched. During CHAHD-05B verification, an attempted `--help` probe executed these scripts and rewrote four FL reports; all four were restored from the final-candidate merge commit before documentation or the final commit. No tracked report change is part of the final documentation commit.

## 8. Verified reported metrics

Values below were read from the tracked reports on the final candidate; no model was retrained for this document.

### v1 — `reports/fl_simulation.json`

| Method | TP | TN | FP | FN | Precision | Recall | F1 | n |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Federated | 3 | 1194 | 10 | 53 | 0.231 | 0.054 | 0.087 | 1260 |
| Centralized | 3 | 1192 | 12 | 53 | 0.200 | 0.054 | 0.085 | 1260 |

The report explicitly warns that ordinary FedAvg has no formal privacy guarantee and states low recall. The v1 report is preserved unchanged as history.

### v2 — `reports/fl_simulation_v2.json`

| Method | TP | TN | FP | FN | Precision | Recall | F1 | n |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Federated | 52 | 1204 | 0 | 4 | 1.000 | 0.929 | 0.963 | 1260 |
| Centralized | 53 | 1198 | 6 | 3 | 0.898 | 0.946 | 0.922 | 1260 |

The v2 report discloses that it was produced after review of v1 test results using reserved disjoint seed blocks. It does not replace v1 and must not be presented as a clinical result.

## 9. Boundary from active surveillance

- The dashboard imports no `fl_client`, `fl_server`, `fl_model`, or `fl_utils` module.
- No federated prediction or parameter enters `compute_scenario()`.
- The Step 3.3 detectors, thresholds, synthetic CSVs, models, canonicalization, and evidence adapter are unchanged by the federated inclusion.
- There is no automatic federated training at startup.
- There is no federated page or visual control in the Command Center.

## 10. What this simulation does not provide

- no real hospital network or deployment;
- no secure aggregation;
- no differential privacy;
- no formal privacy guarantee — model updates can leak information;
- no clinical validation, medical advice, or outbreak confirmation;
- no transport, authentication, Byzantine tolerance, or production key management.

Use the phrase **federated simulation** in every demonstration. Do not call it privacy-preserving, deployed, or clinically ready.
