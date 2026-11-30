#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MONITUS Command Center.

A public-health operations view over the existing, unchanged detection
pipeline: robust individual anomalies, cross-hospital corroboration and
deterministic alert verification. Every number shown here is computed from
synthetic scenario data by those engines; nothing is estimated or invented.

Launch:
    .venv\\Scripts\\python.exe -m streamlit run demo\\dashboard.py

The visual system is configured in ``.streamlit/config.toml`` so Streamlit
native widgets use the same dark neon plum/violet/magenta tokens as the custom
HTML cards and charts.
"""

from __future__ import annotations

import base64
import html
import sys
from collections import Counter
from collections.abc import Mapping, MutableMapping
from datetime import date, timedelta
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ai_service.anomaly_detector import AnomalyDetector
from ai_service.regional_detector import RegionalDetector
from ai_service.alert_verifier import AlertVerifier
from hedera_hcs.query import EvidenceQuery, build_evidence_query
from demo.evidence_adapter import (
    EXPECTED_NETWORK,
    EVIDENCE_DISPLAY_STATES,
    EVIDENCE_PUBLIC_FIELDS,
    EVIDENCE_RECORD_SCHEMA_VERSION,
    PROVENANCE_NOTES,
    ReadOnlyHederaEvidenceProvider,
    evaluate_evidence_record,
)


DATA_DIR = PROJECT_ROOT / "data" / "synthetic"
CONFIG_PATH = PROJECT_ROOT / ".streamlit" / "config.toml"

# Local branding assets. The original files are never modified or replaced.
# If the official asset set is absent, a typographic wordmark is used instead;
# no external image URL and no invented logo is ever introduced.
ASSETS_DIR = PROJECT_ROOT / "assets" / "branding"
LOGO_ORIGINAL = ASSETS_DIR / "monitus_logo.jpg"
LOGO_TRANSPARENT = ASSETS_DIR / "monitus_logo_transparent.png"
LOGO_SYMBOL = ASSETS_DIR / "monitus_symbol.png"
FAVICON = ASSETS_DIR / "favicon.png"

HOSPITALS = {
    "HOSP_TUN": "Tunis",
    "HOSP_SOU": "Sousse",
    "HOSP_SFX": "Sfax",
}

SCENARIOS = {
    "normal": (
        "Normal baseline",
        "Stable synthetic reporting. No anomalies or regional signals are expected.",
    ),
    "regional_outbreak": (
        "Regional outbreak",
        "Sustained synthetic increase at two sites, with corroboration and persistence checks.",
    ),
    "reporting_error": (
        "Reporting error",
        "One-day synthetic spike at a single site; treated as a data-quality event.",
    ),
}

SECTIONS = (
    "Overview",
    "Hospital Network",
    "Incident Center",
    "Evidence & Audit",
    "Response Coordination",
)

# Detection parameters are displayed in the interface and must match the
# engines instantiated below. No threshold is tuned inside the dashboard.
WINDOW_SIZE = 21
ANOMALY_THRESHOLD = 3.5
MIN_SUPPORTING_HOSPITALS = 2
PERSISTENCE_DAYS = 2
PERSISTENCE_WINDOW = 3
INDICATOR_LABEL = "Respiratory cases (synthetic aggregate)"

# Central design tokens. Streamlit's own theme (config.toml) uses the same
# values so native widgets, tables and custom cards cannot disagree.
# Legacy key names are retained for compatibility; their values now carry the
# approved dark neon palette.
BRAND = {
    "app_bg": "#080511",
    "surface": "#140A24",
    "panel": "#2A0D45",
    "plot_bg": "#0E061A",
    "text": "#F5EEFF",
    "muted": "#C9B8D9",
    "muted_text": "#9B8AAA",
    "plum": "#140A24",
    "violet": "#8A00FF",
    "purple": "#A100FF",
    "magenta": "#D100B8",
    "pink": "#FF3ACD",
    "blue": "#2D7DFF",
    "success": "#37E0B5",
    "review": "#FF3ACD",
    "elevated": "#D100B8",
    "line": "rgba(255, 255, 255, 0.10)",
    "cyan_text": "#D8C7FF",
    "amber_text": "#FF9CE8",
    "red_text": "#FF8BE3",
    "green_text": "#7BF0CF",
    # Backward-compatible aliases used by imports and the native-theme test.
    "navy": "#140A24",
    "cyan": "#8A00FF",
}

STATUS_META = {
    "REGIONAL_SIGNAL_REQUIRES_REVIEW": {
        "label": "Review required",
        "tone": "critical",
        "short": "Multi-site signal with persistence; requires human review.",
    },
    "REGIONAL_SIGNAL_UNCONFIRMED": {
        "label": "Unconfirmed",
        "tone": "warning",
        "short": "Multi-site signal without enough persistence.",
    },
    "ISOLATED_ANOMALY": {
        "label": "Isolated anomaly",
        "tone": "info",
        "short": "Single-site anomaly; no regional corroboration.",
    },
    "NORMAL": {
        "label": "Normal",
        "tone": "ok",
        "short": "No anomaly on this date.",
    },
}

SEVERITY_ORDER = (
    "REGIONAL_SIGNAL_REQUIRES_REVIEW",
    "REGIONAL_SIGNAL_UNCONFIRMED",
    "ISOLATED_ANOMALY",
)

# Shared evidence contract v2 (PROPOSED, pending joint ratification). The
# dashboard renders only provider-supplied fields after an exact query gate.
# See docs/HEDERA_EVIDENCE_CONTRACT.md for the authoritative current document.
EVIDENCE_SCHEMA_VERSION = "monitus.evidence-record.v1"
EVIDENCE_CONTRACT_STATUS = "PROPOSED · pending joint ratification"
EVIDENCE_STATES = EVIDENCE_DISPLAY_STATES
EVIDENCE_OPTIONAL_FIELDS = EVIDENCE_PUBLIC_FIELDS
EVIDENCE_STATE_META = {
    "missing": {
        "label": "Hedera integration pending",
        "tone": "info",
        "detail": (
            "No exact evidence record was found. No transaction ID, "
            "consensus time or verification result is shown."
        ),
    },
    "unavailable": {
        "label": "Evidence unavailable",
        "tone": "warning",
        "detail": (
            "Hedera evidence could not be used, or required metadata is absent. "
            "Detection and all other views remain fully available."
        ),
    },
    "pending": {
        "label": "Evidence pending",
        "tone": "warning",
        "detail": "The exact-query provider reports that verification is pending.",
    },
    "submitted": {
        "label": "Submitted, not verified",
        "tone": "info",
        "detail": "The provider reports a submission. Submission is not proof.",
    },
    "verified": {
        "label": "Evidence verified",
        "tone": "ok",
        "detail": (
            "Exact date, scenario, incident identity and locally derived payload "
            "hash matched, with valid network, provenance and metadata."
        ),
    },
    "simulated": {
        "label": "Offline simulation",
        "tone": "warning",
        "detail": (
            "The provider returned offline simulated evidence. This is not "
            "genuine blockchain proof."
        ),
    },
    "mismatch": {
        "label": "Evidence mismatch",
        "tone": "critical",
        "detail": (
            "The provider response conflicts with the exact query, canonical "
            "schema, network or authoritative integrity checks."
        ),
    },
    "failed": {
        "label": "Verification failed",
        "tone": "critical",
        "detail": "The provider reports a failed verification. No success is implied.",
    },
}
EVIDENCE_FIELD_LABELS = {
    "schema_version": "Provider schema",
    "incident_id": "Incident ID",
    "assessment_date": "Assessment date",
    "scenario": "Scenario",
    "payload_hash": "Canonical payload hash",
    "upstream_evidence_hash": "Upstream evidence hash",
    "evidence_version": "Evidence version",
    "network": "Network",
    "source": "Source",
    "verification_status": "Provider verification status",
    "transaction_id": "Transaction ID",
    "topic_id": "Topic ID",
    "sequence_number": "Sequence number",
    "consensus_timestamp": "Consensus timestamp",
    "explorer_url": "Explorer link",
    "mirror_node_url": "Mirror Node proof link",
    "verified_at": "Verification timestamp",
    "last_error": "Provider detail",
    "canonical_schema_version": "Canonical schema version",
    "verification_provenance": "Verification provenance",
}

# Fixed topology positions: no invented geography, only the real hospital IDs.
NETWORK_POSITIONS = {
    "HOSP_TUN": (0.0, 0.5),
    "HOSP_SOU": (1.0, 0.85),
    "HOSP_SFX": (1.0, 0.15),
}

SHARED_CSS = """
[data-testid="stAppViewContainer"] {
  background-color: var(--mu-bg);
  background-image:
    radial-gradient(ellipse 60% 42% at 6% -6%, rgba(138, 0, 255, 0.22), transparent 70%),
    radial-gradient(ellipse 48% 36% at 96% 4%, rgba(255, 58, 205, 0.17), transparent 72%),
    radial-gradient(ellipse 42% 30% at 72% 100%, rgba(45, 125, 255, 0.10), transparent 70%),
    linear-gradient(180deg, #080511 0%, #140A24 58%, #080511 100%);
  color: var(--mu-text);
  font-family: "Avenir Next", "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  overflow-x: hidden;
}
[data-testid="stAppViewContainer"]::before { content:""; position:fixed; left:-260px; top:-240px; width:680px; height:680px; border-radius:50%; background:radial-gradient(circle, rgba(138,0,255,0.20), transparent 68%); filter:blur(8px); pointer-events:none; z-index:0; }
[data-testid="stAppViewContainer"]::after { content:""; position:fixed; right:-300px; top:160px; width:760px; height:760px; border-radius:50%; background:radial-gradient(circle, rgba(255,58,205,0.15), transparent 62%), radial-gradient(circle at 70% 30%, rgba(45,125,255,0.10), transparent 60%); filter:blur(10px); pointer-events:none; z-index:0; }
[data-testid="stHeader"] { background: rgba(8, 5, 17, 0); }
[data-testid="stDeployButton"] { display: none !important; }
section[data-testid="stSidebar"] { position:relative; z-index:2; background:linear-gradient(180deg, rgba(20,10,36,0.98), rgba(8,5,17,0.98)); border-right:1px solid var(--mu-line); }
section[data-testid="stSidebar"]::before { content:""; position:absolute; inset:0; background:radial-gradient(circle at 20% 0%, rgba(138,0,255,0.16), transparent 60%); pointer-events:none; }
section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] { position:relative; z-index:1; color:var(--mu-text); }
section[data-testid="stSidebar"] [data-testid="stRadio"] { position:relative; z-index:1; background:rgba(255,255,255,0.03); border:1px solid var(--mu-line); border-radius:14px; padding:6px; }
section[data-testid="stSidebar"] [data-testid="stRadio"] label { border-radius:10px; padding:5px 9px; transition:background 140ms ease; }
section[data-testid="stSidebar"] [data-testid="stRadio"] label:hover { background:rgba(138,0,255,0.12); }
section[data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked) { background:linear-gradient(90deg, rgba(138,0,255,0.28), rgba(255,58,205,0.12)); color:var(--mu-text); box-shadow:inset 2px 0 var(--mu-pink); }
section[data-testid="stSidebar"] input[type="radio"] { accent-color:var(--mu-violet); }
[data-testid="stMainBlockContainer"] { position:relative; z-index:1; padding:1rem 2rem 3rem 2rem; max-width:none; }
[data-testid="stWidgetLabel"] label,
[data-testid="stWidgetLabel"] p,
div[data-testid="stSelectbox"] label,
div[data-testid="stRadio"] label,
div[data-testid="stCheckbox"] label { color: var(--mu-text) !important; font-size: 12px !important; font-weight: 600 !important; }
div[data-testid="stSelectbox"] > div[data-baseweb="select"] { background:rgba(20,10,36,0.86); border:1px solid var(--mu-line); border-radius:10px; box-shadow:0 0 0 1px rgba(138,0,255,0.04), 0 8px 22px rgba(0,0,0,0.22); }
div[data-testid="stSelectbox"] input { color: var(--mu-text) !important; }
div[data-testid="stCheckbox"] { padding:2px 0; }
div[data-testid="stCheckbox"] input { accent-color:var(--mu-violet) !important; }
div[data-testid="stDataFrame"] { border:1px solid var(--mu-line); border-radius:12px; overflow:hidden; background:rgba(8,5,17,0.78); }
div[data-testid="stMetric"] { background:linear-gradient(160deg, rgba(42,13,69,0.72), rgba(20,10,36,0.90)); border:1px solid var(--mu-line); border-radius:12px; padding:10px 14px; box-shadow:0 10px 26px rgba(0,0,0,0.24), inset 0 1px rgba(255,255,255,0.04); }
div[data-testid="stMetricLabel"] { color:var(--mu-muted) !important; font-size:11px !important; }
div[data-testid="stMetricValue"] { color:var(--mu-text) !important; }
.mu-topbar { position:relative; isolation:isolate; display:flex; align-items:center; justify-content:space-between; gap:16px; min-height:76px; padding:16px 22px; margin-bottom:18px; overflow:hidden; border:1px solid rgba(255,255,255,0.12); border-radius:18px; background:linear-gradient(135deg, #0B0618 0%, #2A0D45 35%, rgba(138,0,255,0.52) 70%, rgba(209,0,184,0.30) 100%); box-shadow:0 22px 60px rgba(0,0,0,0.42), 0 0 0 1px rgba(138,0,255,0.08), inset 0 1px rgba(255,255,255,0.06); }
.mu-topbar::before { content:""; position:absolute; inset:0; z-index:-1; background-image:linear-gradient(rgba(255,255,255,0.045) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.045) 1px, transparent 1px); background-size:34px 34px; mask-image:linear-gradient(90deg, rgba(0,0,0,0.9), transparent 78%); opacity:0.65; }
.mu-topbar::after { content:""; position:absolute; z-index:-1; right:-80px; top:-120px; width:340px; height:340px; border-radius:50%; background:radial-gradient(circle, rgba(255,58,205,0.20), rgba(138,0,255,0.10) 42%, transparent 70%); filter:blur(4px); }
.mu-topbar-brand { display:flex; align-items:center; gap:10px; min-width:0; }
.mu-topbar-mark { display:inline-flex; align-items:center; justify-content:center; width:30px; height:30px; background:transparent; border:0; color:var(--mu-text); font-size:16px; font-weight:800; flex:0 0 auto; }
.mu-topbar-mark img { width:30px; height:30px; object-fit:contain; display:block; }
.mu-topbar-name { font-size:17px; font-weight:750; letter-spacing:1.8px; color:var(--mu-text); }
.mu-topbar-title { font-size:12px; color:var(--mu-cyan_text); letter-spacing:0.5px; white-space:nowrap; }
.mu-topbar-meta { display:flex; gap:7px; flex-wrap:wrap; justify-content:flex-end; }
.mu-section { display:flex; align-items:center; gap:9px; font-size:12px; letter-spacing:0.6px; text-transform:none; color:var(--mu-cyan_text); font-weight:650; margin:14px 0 10px 0; }
.mu-section::before { content:""; width:18px; height:3px; border-radius:3px; background:linear-gradient(90deg, var(--mu-violet), var(--mu-pink)); box-shadow:0 0 12px rgba(138,0,255,0.6); }
.mu-grid { display:grid; grid-template-columns:repeat(auto-fit, minmax(200px, 1fr)); gap:14px; margin:8px 0 18px 0; }
.mu-workflow { display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:14px; margin:8px 0 18px 0; }
.mu-card { position:relative; background:linear-gradient(160deg, rgba(42,13,69,0.72), rgba(20,10,36,0.90)); border:1px solid var(--mu-line); border-left:3px solid var(--mu-violet); border-radius:16px; padding:15px 17px; min-width:0; box-shadow:0 14px 34px rgba(0,0,0,0.28), inset 0 1px rgba(255,255,255,0.04); backdrop-filter:blur(8px); overflow:hidden; }
.mu-workflow .mu-card::before { content:""; position:absolute; left:0; right:0; top:0; height:2px; background:linear-gradient(90deg, var(--mu-violet), var(--mu-pink)); box-shadow:0 0 14px rgba(255,58,205,0.35); }
.mu-card.critical { border-left-color:var(--mu-pink); box-shadow:0 14px 34px rgba(0,0,0,0.28), 0 0 22px rgba(255,58,205,0.10); }
.mu-card.warning { border-left-color:var(--mu-violet); }
.mu-card.info { border-left-color:var(--mu-blue); }
.mu-card.ok { border-left-color:var(--mu-success); }
.mu-label { font-size:11px; text-transform:none; letter-spacing:0.3px; color:var(--mu-muted_text); font-weight:600; }
.mu-value { font-size:26px; font-weight:700; color:var(--mu-text); line-height:1.2; margin:5px 0 2px 0; letter-spacing:-0.02em; }
.mu-detail { font-size:11.5px; color:var(--mu-muted); line-height:1.45; }
.mu-body { font-size:12.5px; color:var(--mu-text); line-height:1.55; }
.mu-note { background:rgba(42,13,69,0.58); border:1px solid rgba(138,0,255,0.24); border-radius:12px; padding:11px 14px; font-size:12px; color:var(--mu-text); overflow-wrap:anywhere; box-shadow:inset 0 1px rgba(255,255,255,0.03); }
.mu-note.alert { background:rgba(209,0,184,0.10); border-color:rgba(255,58,205,0.30); }
.mu-note.amber { background:rgba(138,0,255,0.10); border-color:rgba(138,0,255,0.28); }
.mu-badge { display:inline-block; padding:4px 10px; border-radius:999px; font-size:9.5px; font-weight:750; letter-spacing:0.7px; text-transform:uppercase; background:rgba(138,0,255,0.12); color:var(--mu-cyan_text); border:1px solid rgba(138,0,255,0.28); box-shadow:0 0 14px rgba(138,0,255,0.10); white-space:nowrap; }
.mu-badge.warning { background:rgba(255,58,205,0.12); color:var(--mu-amber_text); border-color:rgba(255,58,205,0.30); }
.mu-badge.critical { background:rgba(209,0,184,0.14); color:var(--mu-red_text); border-color:rgba(209,0,184,0.34); }
.mu-badge.ok { background:rgba(55,224,181,0.10); color:var(--mu-green_text); border-color:rgba(55,224,181,0.24); }
.mu-pill { display:inline-block; border-radius:999px; padding:3px 10px; font-size:10px; font-weight:750; letter-spacing:0.4px; text-transform:uppercase; }
.mu-pill.critical { background:rgba(255,58,205,0.14); color:var(--mu-red_text); }
.mu-pill.warning { background:rgba(138,0,255,0.14); color:var(--mu-cyan_text); }
.mu-pill.info { background:rgba(45,125,255,0.14); color:var(--mu-cyan_text); }
.mu-pill.ok { background:rgba(55,224,181,0.12); color:var(--mu-green_text); }
.mu-table { width:100%; border-collapse:collapse; table-layout:fixed; font-size:12px; }
.mu-table th { text-align:left; color:var(--mu-muted_text); border-bottom:1px solid var(--mu-line); padding:7px 8px; font-size:10.5px; letter-spacing:0.5px; text-transform:none; }
.mu-table td { border-bottom:1px solid var(--mu-line); padding:8px; color:var(--mu-text); overflow-wrap:anywhere; }
.mu-fields { display:grid; grid-template-columns:repeat(auto-fit, minmax(210px, 1fr)); gap:8px; }
.mu-field { background:rgba(8,5,17,0.55); border:1px solid var(--mu-line); border-radius:10px; padding:9px 11px; overflow-wrap:anywhere; }
.mu-field .mu-value { font-size:12px; margin:4px 0 0 0; }
.mu-evidence { padding:1px; border-radius:17px; background:linear-gradient(135deg, #140A24 0%, #3B0F63 45%, #A100FF 75%, #FF3ACD 100%); box-shadow:0 18px 50px rgba(209,0,184,0.18); }
.mu-evidence > .mu-card { border:0; border-radius:16px; background:linear-gradient(160deg, rgba(20,10,36,0.97), rgba(11,6,24,0.97)); box-shadow:none; }
.mu-sidebar-brand { display:flex; align-items:center; min-height:64px; padding:2px 2px 10px; }
.mu-full-logo { width:132px; height:auto; max-width:100%; display:block; object-fit:contain; filter:drop-shadow(0 6px 16px rgba(0,0,0,0.35)); }
.mu-brand-name { font-size:19px; font-weight:800; letter-spacing:1.8px; color:var(--mu-text); }
.mu-brand-sub { font-size:9.5px; letter-spacing:1.2px; text-transform:none; color:var(--mu-cyan_text); }
.mu-brand-mark { width:32px; height:32px; background:transparent; color:var(--mu-text); font-size:17px; font-weight:800; display:flex; align-items:center; justify-content:center; }
.mu-brand-mark img { width:32px; height:32px; object-fit:contain; display:block; }
.mu-side-note { padding:9px; background:rgba(255,255,255,0.03); border:1px solid var(--mu-line); border-radius:10px; font-size:10.5px; color:var(--mu-muted_text); line-height:1.55; }
@media (max-width: 1020px) { .mu-workflow { grid-template-columns:1fr; } .mu-topbar { flex-direction:column; align-items:flex-start; } .mu-topbar-meta { justify-content:flex-start; } }
@media (max-width: 760px) { [data-testid="stMainBlockContainer"] { padding:0.5rem 0.8rem 2rem; } .mu-grid { grid-template-columns:repeat(auto-fit, minmax(145px, 1fr)); } .mu-full-logo { width:112px; } .mu-topbar { padding:14px 16px; } }
"""


# ---------------------------------------------------------------------------
# Data layer: pure functions, reusable by tests and by the cached view layer.
# ---------------------------------------------------------------------------

def scenario_path(scenario: str) -> Path:
    """Return the synthetic CSV path for a known scenario."""
    if scenario not in SCENARIOS:
        raise ValueError(f"Unknown scenario: {scenario}")
    return DATA_DIR / f"{scenario}.csv"


def compute_scenario(scenario: str) -> Dict:
    """Run the three existing engines on one synthetic scenario.

    The returned assessments are the verifier's own output; no status or count
    is rewritten here.
    """
    path = scenario_path(scenario)
    if not path.exists():
        return {
            "scenario": scenario,
            "available": False,
            "csv_path": str(path),
            "individual": {},
            "regional_reports": [],
            "assessments": [],
        }

    detector = AnomalyDetector(
        window_size=WINDOW_SIZE, threshold=ANOMALY_THRESHOLD
    )
    regional_detector = RegionalDetector(
        min_supporting_hospitals=MIN_SUPPORTING_HOSPITALS
    )
    verifier = AlertVerifier(
        persistence_days=PERSISTENCE_DAYS,
        persistence_window=PERSISTENCE_WINDOW,
    )

    individual = detector.analyze_file(path)
    regional_reports = regional_detector.corroborate(individual)
    assessments = verifier.verify(regional_reports, individual)

    return {
        "scenario": scenario,
        "available": True,
        "csv_path": str(path),
        "individual": individual,
        "regional_reports": regional_reports,
        "assessments": assessments,
    }


@st.cache_data(show_spinner=False)
def load_scenario(scenario: str) -> Dict:
    """Cache the deterministic scenario computation across widget reruns."""
    return compute_scenario(scenario)


def human_status(status: str) -> Tuple[str, str]:
    """Return a readable status label and its visual tone."""
    meta = STATUS_META.get(
        status,
        {"label": status.replace("_", " ").title(), "tone": "neutral"},
    )
    return meta["label"], meta["tone"]


def summarize(data: Dict) -> Dict:
    """Derive display metrics from real engine outputs only."""
    individual: Dict[str, List[Dict]] = data.get("individual", {})
    assessments: List[Dict] = data.get("assessments", [])
    reports: List[Dict] = data.get("regional_reports", [])

    status_counts = Counter(item["status"] for item in assessments)
    flags = {
        hid: sum(1 for row in rows if row.get("anomaly_flag", False))
        for hid, rows in individual.items()
    }
    evaluated_days = max((len(rows) for rows in individual.values()), default=0)
    dates = sorted(
        row["date"]
        for rows in individual.values()
        for row in rows
        if row.get("date")
    )

    priority = None
    for wanted in SEVERITY_ORDER:
        for item in sorted(assessments, key=lambda x: x["date"], reverse=True):
            if item["status"] == wanted:
                priority = item
                break
        if priority is not None:
            break

    warnings = sum(len(item.get("data_quality_warnings", [])) for item in assessments)

    return {
        "sites": len(individual),
        "evaluated_days": evaluated_days,
        "flags_by_hospital": flags,
        "total_flags": sum(flags.values()),
        "regional_days": sum(1 for item in reports if item.get("regional_signal")),
        "review_required": status_counts["REGIONAL_SIGNAL_REQUIRES_REVIEW"],
        "unconfirmed": status_counts["REGIONAL_SIGNAL_UNCONFIRMED"],
        "isolated": status_counts["ISOLATED_ANOMALY"],
        "priority": priority,
        "warnings": warnings,
        "first_date": dates[0] if dates else None,
        "last_date": dates[-1] if dates else None,
    }


def hospital_frame(individual: Dict[str, List[Dict]], hospital_id: str) -> pd.DataFrame:
    """Build a date-sorted frame from one hospital's detector results."""
    columns = [
        "date",
        "observed_cases",
        "baseline_median",
        "anomaly_score",
        "anomaly_flag",
    ]
    rows = individual.get(hospital_id, [])
    if not rows:
        return pd.DataFrame(columns=columns)
    frame = pd.DataFrame(rows)[columns].copy()
    frame["date"] = pd.to_datetime(frame["date"])
    return frame.sort_values("date").reset_index(drop=True)


def flagged_frame(assessments: List[Dict]) -> pd.DataFrame:
    """Compact table of dates that are not NORMAL."""
    rows = []
    for item in assessments:
        if item["status"] == "NORMAL":
            continue
        label, _ = human_status(item["status"])
        rows.append(
            {
                "Date": item["date"],
                "Status": label,
                "Sites": item["num_supporting_sites"],
                "Evidence days": len(item.get("evidence_dates", [])),
            }
        )
    return pd.DataFrame(
        rows, columns=["Date", "Status", "Sites", "Evidence days"]
    )


def signal_progression_frame(reports: List[Dict]) -> pd.DataFrame:
    """Daily corroboration counts straight from the regional detector."""
    rows = [
        {
            "Date": item["date"],
            "Supporting sites": item["num_supporting_sites"],
            "Hospitals": ", ".join(
                HOSPITALS.get(hid, hid) for hid in item["supporting_hospitals"]
            ),
        }
        for item in sorted(reports, key=lambda x: x["date"])
    ]
    return pd.DataFrame(
        rows, columns=["Date", "Supporting sites", "Hospitals"]
    )


def shared_flag_dates(individual: Dict[str, List[Dict]]) -> List[Tuple[str, str, List[str]]]:
    """Dates where two real hospitals were both flagged, per hospital pair."""
    by_hospital = {
        hid: {row["date"] for row in rows if row.get("anomaly_flag", False)}
        for hid, rows in individual.items()
    }
    ids = [hid for hid in HOSPITALS if hid in by_hospital]
    pairs = []
    for index, first in enumerate(ids):
        for second in ids[index + 1:]:
            shared = sorted(by_hospital[first] & by_hospital[second])
            pairs.append((first, second, shared))
    return pairs


def hospital_network_status(
    individual: Dict[str, List[Dict]], assessments: List[Dict]
) -> Dict[str, Dict[str, object]]:
    """Computed posture per hospital, using only real engine output."""
    flags = {
        hid: sum(1 for row in rows if row.get("anomaly_flag", False))
        for hid, rows in individual.items()
    }
    review_support = Counter()
    for item in assessments:
        if item["status"] == "REGIONAL_SIGNAL_REQUIRES_REVIEW":
            review_support.update(item.get("supporting_hospitals", []))
    result = {}
    for hid in HOSPITALS:
        if hid not in individual:
            continue
        if review_support[hid]:
            tone, label = "critical", "Review signal"
        elif flags[hid]:
            tone, label = "info", "Local anomaly"
        else:
            tone, label = "ok", "Stable"
        result[hid] = {
            "tone": tone,
            "label": label,
            "flags": flags[hid],
            "review_days": review_support[hid],
        }
    return result


def group_check_counts(checks: List[str]) -> List[Tuple[str, int]]:
    """Group repeated deterministic checks for display without losing a count.

    The underlying assessment is never modified. Repeated per-hospital checks
    such as ``no_duplicates`` stay visible as ``no_duplicates × 2`` so the
    displayed number remains accurate.
    """
    counts = Counter(checks)
    ordered: List[str] = []
    for name in checks:
        if name not in ordered:
            ordered.append(name)
    return [(name, counts[name]) for name in ordered]


def scenario_comparison(
    loader: Callable[[str], Dict] = compute_scenario,
) -> List[Dict]:
    """Return the three-scenario false-alarm comparison from real outputs.

    Counting units stay separate: ``flagged_site_days`` is a hospital-day
    anomaly flag, ``regional_signal_days`` is a calendar date with at least two
    flagged hospitals, and the review/unconfirmed/isolated values are verifier
    assessment dates. Nothing here is estimated or hardcoded.
    """
    rows: List[Dict] = []
    for key in ("normal", "reporting_error", "regional_outbreak"):
        data = loader(key)
        summary = summarize(data)
        assessments = list(data.get("assessments", []))
        review = [
            item
            for item in assessments
            if item.get("status") == "REGIONAL_SIGNAL_REQUIRES_REVIEW"
        ]
        unconfirmed = [
            item
            for item in assessments
            if item.get("status") == "REGIONAL_SIGNAL_UNCONFIRMED"
        ]
        isolated = [
            item
            for item in assessments
            if item.get("status") == "ISOLATED_ANOMALY"
        ]
        representative = None
        for group in (review, unconfirmed, isolated):
            if group:
                representative = sorted(
                    group, key=lambda item: str(item.get("date"))
                )[0]
                break
        if not data.get("available"):
            headline = "Data unavailable"
        elif summary["review_required"]:
            headline = "Review required"
        elif summary["unconfirmed"]:
            headline = "Unconfirmed"
        elif summary["isolated"]:
            headline = "Isolated only"
        else:
            headline = "No signal"
        rows.append(
            {
                "scenario": key,
                "label": SCENARIOS[key][0],
                "available": bool(data.get("available")),
                "headline": headline,
                "flagged_site_days": summary["total_flags"],
                "regional_signal_days": summary["regional_days"],
                "review_required": summary["review_required"],
                "unconfirmed": summary["unconfirmed"],
                "isolated": summary["isolated"],
                "representative_date": (
                    str(representative["date"]) if representative else None
                ),
                "representative_status": (
                    str(representative.get("status")) if representative else None
                ),
                "representative_hospitals": (
                    list(representative.get("supporting_hospitals", []))
                    if representative
                    else []
                ),
                "first_date": summary["first_date"],
                "last_date": summary["last_date"],
            }
        )
    return rows


def default_inspection_date(assessments: List[Dict]) -> Optional[str]:
    """Pick a useful default date from real assessments, never a fixture.

    Prefer the first review-required date, then an isolated anomaly, then an
    unconfirmed signal, then the earliest available assessment.
    """
    ordered = sorted(
        (item for item in assessments if item.get("date")),
        key=lambda item: str(item["date"]),
    )
    for status in (
        "REGIONAL_SIGNAL_REQUIRES_REVIEW",
        "ISOLATED_ANOMALY",
        "REGIONAL_SIGNAL_UNCONFIRMED",
    ):
        for item in ordered:
            if item.get("status") == status:
                return str(item["date"])
    return str(ordered[0]["date"]) if ordered else None


def resolve_selected_date(
    options: List[str], current: Optional[str], default: Optional[str]
) -> Optional[str]:
    """Keep a shared selection only while it exists in the current view."""
    if isinstance(current, str) and current in options:
        return current
    if isinstance(default, str) and default in options:
        return default
    return options[0] if options else None


def incident_investigation(data: Dict, assessment_date: str) -> Optional[Dict]:
    """Join one real assessment with detector, corroboration and verifier data.

    Only values already produced by the existing engines are returned. A value
    the pipeline did not provide stays ``None`` so the interface can say it is
    unavailable instead of inventing a score, baseline or threshold.
    """
    assessments = list(data.get("assessments", []))
    assessment = next(
        (
            item
            for item in assessments
            if str(item.get("date")) == str(assessment_date)
        ),
        None,
    )
    if assessment is None:
        return None

    individual: Dict[str, List[Dict]] = data.get("individual", {}) or {}
    reports: List[Dict] = data.get("regional_reports", []) or []
    report = next(
        (
            item
            for item in reports
            if str(item.get("date")) == str(assessment_date)
        ),
        None,
    )
    details = (report or {}).get("supporting_hospital_details", {}) or {}
    supporting = [str(hid) for hid in assessment.get("supporting_hospitals", [])]

    hospitals: List[Dict] = []
    for hid, city in HOSPITALS.items():
        if hid not in individual:
            continue
        row = next(
            (
                item
                for item in individual.get(hid, [])
                if str(item.get("date")) == str(assessment_date)
            ),
            None,
        )
        detail = details.get(hid, {}) if isinstance(details, Mapping) else {}
        score = row.get("anomaly_score") if row else detail.get("anomaly_score")
        baseline = (
            row.get("baseline_median") if row else detail.get("baseline_median")
        )
        mad = row.get("mad") if row else detail.get("mad")
        observed = (
            row.get("observed_cases") if row else detail.get("observed_cases")
        )
        hospitals.append(
            {
                "hospital_id": hid,
                "city": city,
                "observed_cases": observed,
                "baseline_median": baseline,
                "mad": mad,
                "anomaly_score": score,
                "threshold": ANOMALY_THRESHOLD,
                "exceeded_threshold": (
                    score is not None and float(score) > ANOMALY_THRESHOLD
                ),
                "contributing": hid in supporting,
            }
        )

    assessment_day = date.fromisoformat(str(assessment_date))
    window_start = assessment_day - timedelta(days=PERSISTENCE_WINDOW - 1)
    persistence_dates: List[str] = []
    for item in reports:
        raw_date = item.get("date")
        if not raw_date:
            continue
        try:
            item_day = date.fromisoformat(str(raw_date))
        except ValueError:
            continue
        if (
            window_start <= item_day <= assessment_day
            and item.get("regional_signal", False)
        ):
            persistence_dates.append(str(raw_date))
    persistence_dates = sorted(persistence_dates)

    return {
        "assessment": assessment,
        "date": str(assessment_date),
        "status": str(assessment.get("status", "")),
        "explanation": str(assessment.get("explanation", "")),
        "supporting_hospitals": supporting,
        "supporting_names": [HOSPITALS.get(hid, hid) for hid in supporting],
        "non_supporting_names": [
            city for hid, city in HOSPITALS.items() if hid not in supporting
        ],
        "quorum_required": MIN_SUPPORTING_HOSPITALS,
        "quorum_met": len(supporting) >= MIN_SUPPORTING_HOSPITALS,
        "hospitals": hospitals,
        "indicator": INDICATOR_LABEL,
        "persistence_window": PERSISTENCE_WINDOW,
        "persistence_required": PERSISTENCE_DAYS,
        "persistence_window_start": window_start.isoformat(),
        "persistence_dates": persistence_dates,
        "evidence_dates": [
            str(item) for item in assessment.get("evidence_dates", [])
        ],
        "persistence_met": len(persistence_dates) >= PERSISTENCE_DAYS,
        "checks_passed": group_check_counts(
            [str(item) for item in assessment.get("checks_passed", [])]
        ),
        "checks_failed": group_check_counts(
            [str(item) for item in assessment.get("checks_failed", [])]
        ),
        "data_quality_warnings": [
            str(item) for item in assessment.get("data_quality_warnings", [])
        ],
    }


def response_simulation_state(local: bool, network: bool) -> str:
    """Return the demonstration-only response state for the two human steps."""
    if local and network:
        return "Both simulated steps acknowledged"
    return "Awaiting simulated steps"


def chart_layout(height: int = 340) -> Dict:
    """Common Plotly layout: dark tokens, legible axes, no title/legend clash."""
    return {
        "height": height,
        "margin": {"l": 8, "r": 12, "t": 34, "b": 54},
        "paper_bgcolor": BRAND["app_bg"],
        "plot_bgcolor": BRAND["plot_bg"],
        "font": {
            "color": BRAND["text"],
            "size": 12,
            "family": "Arial, sans-serif",
        },
        "hoverlabel": {
            "bgcolor": BRAND["panel"],
            "bordercolor": BRAND["violet"],
            "font": {"color": BRAND["text"], "size": 12},
        },
        "legend": {
            "orientation": "h",
            "y": -0.24,
            "x": 0,
            "bgcolor": "rgba(0,0,0,0)",
            "font": {"size": 11, "color": BRAND["text"]},
        },
    }


def timeseries_figure(
    frame: pd.DataFrame, hospital_id: str, city: str, show_baseline: bool = True
) -> go.Figure:
    """Plot observed cases, rolling median and flagged anomalies."""
    fig = go.Figure()

    if frame.empty:
        fig.update_layout(
            **chart_layout(340),
            xaxis={"visible": False},
            yaxis={"visible": False},
            annotations=[
                {
                    "text": "No evaluated observations for this site.",
                    "x": 0.5,
                    "y": 0.5,
                    "xref": "paper",
                    "yref": "paper",
                    "showarrow": False,
                    "font": {"size": 14, "color": BRAND["muted"]},
                }
            ],
        )
        return fig

    fig.add_trace(
        go.Scatter(
            x=frame["date"],
            y=frame["observed_cases"],
            mode="lines",
            name="Observed cases",
            line={"color": BRAND["purple"], "width": 3},
            hovertemplate="%{x|%d %b %Y}<br>Cases: %{y}<extra></extra>",
        )
    )

    if show_baseline and "baseline_median" in frame.columns:
        fig.add_trace(
            go.Scatter(
                x=frame["date"],
                y=frame["baseline_median"],
                mode="lines",
                name="Rolling median",
                line={"color": BRAND["muted"], "width": 2, "dash": "dot"},
                hovertemplate="%{x|%d %b %Y}<br>Median: %{y:.1f}<extra></extra>",
            )
        )

    flagged = frame[frame["anomaly_flag"] == True]  # noqa: E712
    if not flagged.empty:
        fig.add_trace(
            go.Scatter(
                x=flagged["date"],
                y=flagged["observed_cases"],
                mode="markers",
                name="Flagged anomaly",
                marker={
                    "color": BRAND["pink"],
                    "size": 11,
                    "symbol": "diamond",
                    "line": {"color": BRAND["plot_bg"], "width": 2},
                },
                customdata=flagged["anomaly_score"],
                hovertemplate=(
                    "%{x|%d %b %Y}<br>Cases: %{y}<br>"
                    "Robust score: %{customdata:.2f}<extra></extra>"
                ),
            )
        )

    fig.update_layout(
        **chart_layout(360),
        hovermode="x unified",
        title={
            "text": f"{city} · {hospital_id} — synthetic daily signals",
            "x": 0,
            "xanchor": "left",
            "y": 0.96,
            "font": {"size": 12, "color": BRAND["muted"]},
        },
    )
    fig.update_xaxes(
        showgrid=False,
        linecolor=BRAND["line"],
        tickfont={"color": BRAND["text"], "size": 11},
        tickformat="%d %b",
        nticks=8,
    )
    fig.update_yaxes(
        gridcolor=BRAND["line"],
        zeroline=False,
        tickfont={"color": BRAND["text"], "size": 11},
        title_text="Respiratory cases",
        title_font={"size": 11, "color": BRAND["muted"]},
    )
    return fig


def signal_progression_figure(reports: List[Dict]) -> go.Figure:
    """Compact daily corroboration chart from regional detector output."""
    frame = signal_progression_frame(reports)
    fig = go.Figure()
    if frame.empty:
        fig.update_layout(
            **chart_layout(240),
            xaxis={"visible": False},
            yaxis={"visible": False},
            annotations=[
                {
                    "text": "No cross-hospital signal in this scenario.",
                    "x": 0.5,
                    "y": 0.5,
                    "xref": "paper",
                    "yref": "paper",
                    "showarrow": False,
                    "font": {"size": 13, "color": BRAND["muted"]},
                }
            ],
        )
        return fig
    colors = [
        BRAND["pink"] if count >= MIN_SUPPORTING_HOSPITALS else BRAND["blue"]
        for count in frame["Supporting sites"]
    ]
    fig.add_trace(
        go.Bar(
            x=frame["Date"],
            y=frame["Supporting sites"],
            marker={"color": colors},
            customdata=frame["Hospitals"],
            name="Supporting sites",
            hovertemplate=(
                "%{x|%d %b %Y}<br>Sites: %{y}<br>%{customdata}<extra></extra>"
            ),
        )
    )
    fig.update_layout(
        **chart_layout(240),
        title={
            "text": "Daily cross-hospital corroboration",
            "x": 0,
            "xanchor": "left",
            "y": 0.96,
            "font": {"size": 12, "color": BRAND["muted"]},
        },
        showlegend=False,
        bargap=0.35,
    )
    fig.update_xaxes(
        showgrid=False,
        tickfont={"color": BRAND["text"], "size": 10},
        tickformat="%d %b",
        nticks=6,
    )
    fig.update_yaxes(
        gridcolor=BRAND["line"],
        tickfont={"color": BRAND["text"], "size": 10},
        dtick=1,
        title_text="Sites",
        title_font={"size": 10, "color": BRAND["muted"]},
    )
    return fig


def network_figure(
    individual: Dict[str, List[Dict]], assessments: List[Dict]
) -> go.Figure:
    """Topology of the three real hospital IDs and their shared flagged dates."""
    fig = go.Figure()
    if not individual:
        fig.update_layout(
            **chart_layout(240),
            xaxis={"visible": False},
            yaxis={"visible": False},
            annotations=[
                {
                    "text": "No hospital network data available.",
                    "x": 0.5,
                    "y": 0.5,
                    "xref": "paper",
                    "yref": "paper",
                    "showarrow": False,
                    "font": {"size": 13, "color": BRAND["muted"]},
                }
            ],
        )
        return fig

    for first, second, shared in shared_flag_dates(individual):
        if not shared:
            continue
        x0, y0 = NETWORK_POSITIONS[first]
        x1, y1 = NETWORK_POSITIONS[second]
        fig.add_trace(
            go.Scatter(
                x=[x0, x1, None],
                y=[y0, y1, None],
                mode="lines",
                line={"color": BRAND["violet"], "width": 3},
                hoverinfo="skip",
                showlegend=False,
            )
        )
        fig.add_trace(
            go.Scatter(
                x=[(x0 + x1) / 2],
                y=[(y0 + y1) / 2],
                mode="text",
                text=[f"{len(shared)} shared day{'s' if len(shared) != 1 else ''}"],
                textfont={"color": BRAND["cyan_text"], "size": 10},
                customdata=[", ".join(shared)],
                hovertemplate="%{customdata}<extra></extra>",
                showlegend=False,
            )
        )

    status = hospital_network_status(individual, assessments)
    colors = []
    labels = []
    custom = []
    xs = []
    ys = []
    for hid, (x, y) in NETWORK_POSITIONS.items():
        if hid not in individual:
            continue
        info = status[hid]
        colors.append(
            {
                "critical": BRAND["elevated"],
                "info": BRAND["review"],
                "ok": BRAND["success"],
            }[info["tone"]]
        )
        labels.append(HOSPITALS[hid])
        custom.append(
            f"{info['flags']} flagged days · {info['review_days']} review days"
        )
        xs.append(x)
        ys.append(y)

    fig.add_trace(
        go.Scatter(
            x=xs,
            y=ys,
            mode="markers+text",
            marker={
                "size": 22,
                "color": colors,
                "line": {"color": BRAND["plot_bg"], "width": 2},
            },
            text=labels,
            textposition="top center",
            textfont={"color": BRAND["text"], "size": 11},
            customdata=custom,
            hovertemplate="%{text}<br>%{customdata}<extra></extra>",
            showlegend=False,
        )
    )
    fig.update_layout(
        **chart_layout(240),
        title={
            "text": "Hospital network · real hospital IDs",
            "x": 0,
            "xanchor": "left",
            "y": 0.96,
            "font": {"size": 12, "color": BRAND["muted"]},
        },
        showlegend=False,
        xaxis={
            "visible": False,
            "range": [-0.35, 1.35],
        },
        yaxis={
            "visible": False,
            "range": [-0.1, 1.25],
        },
    )
    return fig


# Exact-query integration boundary. The provider is attached at runtime, never
# at import time, and receives the four-field EvidenceQuery derived from the
# real selected assessment. There is no date-only production lookup.
_evidence_provider: Optional[Callable[[EvidenceQuery], Optional[Mapping]]] = None


def set_evidence_provider(
    provider: Optional[Callable[[EvidenceQuery], Optional[Mapping]]],
) -> None:
    """Attach an exact-query provider, or detach it with ``None``."""
    global _evidence_provider
    if provider is not None and not callable(provider):
        raise TypeError("evidence provider must be callable or None")
    _evidence_provider = provider


def ensure_default_evidence_provider(state: Optional[MutableMapping] = None) -> None:
    """Attach the real credential-free provider when no test provider is set.

    Construction is lazy so importing the dashboard has no external side
    effects. If initialization fails the dashboard remains fully usable and
    simply reports missing evidence.
    """
    global _evidence_provider
    if _evidence_provider is not None:
        return
    try:
        provider = state.get("mu_evidence_provider") if state is not None else None
        if provider is None:
            provider = ReadOnlyHederaEvidenceProvider()
            if state is not None:
                state["mu_evidence_provider"] = provider
    except Exception:
        return
    _evidence_provider = provider


def hedera_evidence_for_assessment(
    assessment: Mapping,
    scenario: str,
    *,
    refresh: bool = False,
) -> Optional[Dict]:
    """Look up evidence using the exact shared four-field query."""
    query = build_evidence_query(assessment, scenario=scenario)
    if _evidence_provider is None:
        return None
    try:
        if isinstance(_evidence_provider, ReadOnlyHederaEvidenceProvider):
            raw = _evidence_provider.lookup_query(query, refresh=refresh)
        else:
            if refresh:
                provider_refresh = getattr(_evidence_provider, "refresh", None)
                if callable(provider_refresh):
                    provider_refresh()
            raw = _evidence_provider(query)
    except Exception as exc:
        return {
            "schema_version": EVIDENCE_RECORD_SCHEMA_VERSION,
            "verification_status": "unavailable",
            "network": None,
            "last_error": f"Provider read failed: {type(exc).__name__}",
        }
    return dict(raw) if isinstance(raw, Mapping) else raw


def evidence_readiness_label() -> str:
    """Truthful readiness indicator derived only from provider availability."""
    if _evidence_provider is None:
        return EVIDENCE_STATE_META["missing"]["label"]
    return "Exact-query evidence adapter connected · no claim fabricated"


def normalize_evidence(
    raw: Optional[object],
    query: Optional[EvidenceQuery] = None,
) -> Optional[Dict]:
    """Normalize and gate a provider response without inventing evidence."""
    return evaluate_evidence_record(raw, query, network=EXPECTED_NETWORK)


# ---------------------------------------------------------------------------
# Presentation helpers.
# ---------------------------------------------------------------------------

def local_image_data_uri(path: Path) -> Optional[str]:
    """Embed a local branding asset without any external URL."""
    if not path.is_file():
        return None
    suffix = path.suffix.lower().lstrip(".") or "png"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/{suffix};base64,{encoded}"


def inject_styles() -> None:
    """Apply tokens once; Streamlit's native theme is configured on disk."""
    variables = "".join(
        f"--mu-{name}:{value};"
        for name, value in {
            "plum": BRAND["plum"],
            "panel": BRAND["panel"],
            "plot": BRAND["plot_bg"],
            "purple": BRAND["purple"],
            "violet": BRAND["violet"],
            "magenta": BRAND["magenta"],
            "pink": BRAND["pink"],
            "blue": BRAND["blue"],
            "bg": BRAND["app_bg"],
            "surface": BRAND["surface"],
            "text": BRAND["text"],
            "muted": BRAND["muted"],
            "muted_text": BRAND["muted_text"],
            "line": BRAND["line"],
            "cyan_text": BRAND["cyan_text"],
            "amber_text": BRAND["amber_text"],
            "red_text": BRAND["red_text"],
            "green_text": BRAND["green_text"],
            "success": BRAND["success"],
            "review": BRAND["review"],
            "elevated": BRAND["elevated"],
        }.items()
    )
    st.markdown(
        f"<style>:root{{{variables}}}</style><style>{SHARED_CSS}</style>",
        unsafe_allow_html=True,
    )


def card(label: str, value: object, detail: str, tone: str = "") -> str:
    """Return one compact KPI or status card."""
    tone_class = f" {tone}" if tone in {"critical", "warning", "info", "ok"} else ""
    return (
        f'<div class="mu-card{tone_class}">'
        f'<div class="mu-label">{html.escape(str(label))}</div>'
        f'<div class="mu-value">{html.escape(str(value))}</div>'
        f'<div class="mu-detail">{html.escape(str(detail))}</div>'
        f"</div>"
    )


def option_from_query(value: object, options: Tuple[str, ...], default: str) -> str:
    """Accept a query parameter only when it names a known option."""
    return value if isinstance(value, str) and value in options else default


def apply_pending_navigation() -> None:
    """Apply a queued section/date change before sidebar widgets exist.

    Streamlit forbids writing a widget key after that widget was created, so
    buttons queue a plain key and this runs at the start of the next rerun.
    """
    requested_date = st.session_state.pop("mu_requested_date", None)
    if requested_date:
        st.session_state["mu_selected_date"] = str(requested_date)
    requested_section = st.session_state.pop("mu_requested_section", None)
    if requested_section in SECTIONS:
        st.session_state["mu_section"] = requested_section


def request_navigation(section: str, assessment_date: Optional[str] = None) -> None:
    """Queue cross-section navigation while keeping the selected incident."""
    if section in SECTIONS:
        st.session_state["mu_requested_section"] = section
    if assessment_date:
        st.session_state["mu_requested_date"] = str(assessment_date)
    st.rerun()


def select_shared_date(
    options: List[str], label: str, *, default: Optional[str] = None
) -> str:
    """Render a date selector bound to the cross-section incident context."""
    choice = resolve_selected_date(
        options, st.session_state.get("mu_selected_date"), default
    )
    st.session_state["mu_selected_date"] = choice
    return st.selectbox(label, options, key="mu_selected_date")


def render_sidebar() -> Tuple[str, str]:
    """Compact navigation plus scenario selection.

    Query parameters (``section`` and ``scenario``) only preselect known
    options; all widgets remain user-controlled afterwards. They make exact
    viewport QA possible without changing detection or evidence behaviour.
    """
    params = st.query_params
    section_default = option_from_query(
        params.get("section"), SECTIONS, SECTIONS[0]
    )
    scenario_default = option_from_query(
        params.get("scenario"), tuple(SCENARIOS), "regional_outbreak"
    )
    # Query parameters seed the widgets once. Session state then owns user
    # choices, so a later widget change is not reset by the original URL.
    if "mu_section" not in st.session_state:
        st.session_state["mu_section"] = section_default
    if "mu_scenario" not in st.session_state:
        st.session_state["mu_scenario"] = scenario_default
    full_mark = local_image_data_uri(LOGO_TRANSPARENT)
    symbol_mark = local_image_data_uri(LOGO_SYMBOL)
    if full_mark:
        brand_html = (
            f'<img class="mu-full-logo" src="{full_mark}" alt="MONITUS logo">'
        )
    else:
        mark_html = (
            f'<img src="{symbol_mark}" alt="MONITUS symbol">'
            if symbol_mark
            else "M"
        )
        brand_html = (
            '<div style="display:flex;align-items:center;gap:9px;">'
            f'<div class="mu-brand-mark">{mark_html}</div>'
            '<div><div class="mu-brand-name">MONITUS</div>'
            '<div class="mu-brand-sub">Command Center</div></div></div>'
        )
    st.sidebar.markdown(
        f'<div class="mu-sidebar-brand">{brand_html}</div>',
        unsafe_allow_html=True,
    )
    st.sidebar.markdown("---")
    section = st.sidebar.radio(
        "WORKSPACE", SECTIONS, key="mu_section"
    )
    st.sidebar.markdown("---")
    scenario = st.sidebar.selectbox(
        "SCENARIO",
        list(SCENARIOS),
        format_func=lambda key: SCENARIOS[key][0],
        key="mu_scenario",
    )
    st.sidebar.markdown(
        '<div class="mu-side-note">'
        "SYNTHETIC DEMO · NO PATIENT DATA<br>"
        f"Rolling window {WINDOW_SIZE} days · score &gt; {ANOMALY_THRESHOLD}<br>"
        f"Corroboration ≥ {MIN_SUPPORTING_HOSPITALS} sites · "
        f"{PERSISTENCE_DAYS}/{PERSISTENCE_WINDOW}-day persistence"
        "</div>",
        unsafe_allow_html=True,
    )
    st.sidebar.caption("Prototype · Not a clinical decision system")
    return section, scenario


def render_header(scenario: str, summary: Dict) -> None:
    """One compact operational strip, reused by every section."""
    title, _ = SCENARIOS[scenario]
    mark = local_image_data_uri(LOGO_SYMBOL)
    mark_html = f'<img src="{mark}" alt="MONITUS symbol">' if mark else "M"
    st.markdown(
        '<div class="mu-topbar">'
        '<div class="mu-topbar-brand">'
        f'<span class="mu-topbar-mark">{mark_html}</span>'
        '<span class="mu-topbar-name">MONITUS</span>'
        '<span class="mu-topbar-title">Command Center</span>'
        "</div>"
        '<div class="mu-topbar-meta">'
        '<span class="mu-badge">Synthetic input</span>'
        f'<span class="mu-badge">{html.escape(title)}</span>'
        f'<span class="mu-badge">{summary["evaluated_days"]} days / site</span>'
        '<span class="mu-badge">Hedera read-only</span>'
        "</div></div>",
        unsafe_allow_html=True,
    )


def render_overview(data: Dict, summary: Dict) -> None:
    """KPIs, computed network intelligence and the priority investigation."""
    st.markdown(
        '<div class="mu-note"><strong>Guided demonstration.</strong> '
        "MONITUS monitors synthetic, aggregated respiratory counts from three "
        "hospital sites: Tunis, Sousse and Sfax. Every scenario runs the same "
        "pipeline: per-site robust anomaly detection, same-date cross-hospital "
        "corroboration, then deterministic persistence verification. Use "
        "<em>Incident Center</em> to see why a signal requires human review and "
        "<em>Evidence &amp; Audit</em> for the exact Hedera query. No alert "
        "triggers an automatic response.</div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="mu-section">Operational snapshot · '
        f'{summary["first_date"] or "n/a"} to {summary["last_date"] or "n/a"}</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="mu-grid">'
        + card(
            "Regional signal days",
            summary["regional_days"],
            f"≥ {MIN_SUPPORTING_HOSPITALS} sites on the same date",
            "critical" if summary["regional_days"] else "ok",
        )
        + card(
            "Review required",
            summary["review_required"],
            "Persistent multi-site signals",
            "critical" if summary["review_required"] else "ok",
        )
        + card(
            "Sites monitoring",
            summary["sites"],
            f"{summary['total_flags']} flagged site-days",
        )
        + card(
            "Data-quality notes",
            summary["warnings"],
            "From deterministic verification",
            "warning" if summary["warnings"] else "ok",
        )
        + "</div>",
        unsafe_allow_html=True,
    )

    st.markdown(
        '<div class="mu-section">False-alarm comparison · actual pipeline output</div>',
        unsafe_allow_html=True,
    )
    comparison_cards = ""
    for row in scenario_comparison(load_scenario):
        if row["review_required"]:
            tone = "critical"
        elif row["unconfirmed"] or row["isolated"]:
            tone = "warning"
        else:
            tone = "ok"
        detail = (
            f'{row["flagged_site_days"]} flagged site-days · '
            f'{row["regional_signal_days"]} regional-signal days · '
            f'{row["review_required"]} review · '
            f'{row["unconfirmed"]} unconfirmed · {row["isolated"]} isolated'
        )
        if row["representative_date"]:
            names = (
                ", ".join(
                    HOSPITALS.get(hid, hid)
                    for hid in row["representative_hospitals"]
                )
                or "none"
            )
            detail += (
                f' · e.g. {row["representative_date"]} ({names})'
            )
        comparison_cards += card(
            row["label"], row["headline"], detail, tone
        )
    st.markdown(
        f'<div class="mu-grid">{comparison_cards}</div>',
        unsafe_allow_html=True,
    )
    st.caption(
        "Counting units: flagged site-days are hospital-level anomaly flags; "
        "regional-signal days are calendar dates with at least two flagged "
        "hospitals; review, unconfirmed and isolated counts are verifier "
        "assessment dates. No threshold or dataset was changed."
    )

    st.markdown(
        '<div class="mu-section">Cross-hospital intelligence</div>',
        unsafe_allow_html=True,
    )
    left, right = st.columns([1.05, 1.0])
    with left:
        st.plotly_chart(
            signal_progression_figure(data.get("regional_reports", [])),
            width="stretch",
            config={"displayModeBar": False},
        )
    with right:
        st.plotly_chart(
            network_figure(data.get("individual", {}), data.get("assessments", [])),
            width="stretch",
            config={"displayModeBar": False},
        )

    st.markdown(
        '<div class="mu-section">Hospital posture</div>', unsafe_allow_html=True
    )
    status = hospital_network_status(
        data.get("individual", {}), data.get("assessments", [])
    )
    posture = ""
    for hid, city in HOSPITALS.items():
        if hid not in status:
            continue
        info = status[hid]
        posture += card(
            city,
            info["label"],
            f"{info['flags']} flagged days · {info['review_days']} review days",
            str(info["tone"]),
        )
    st.markdown(f'<div class="mu-grid">{posture}</div>', unsafe_allow_html=True)

    st.markdown(
        '<div class="mu-section">Priority investigation</div>',
        unsafe_allow_html=True,
    )
    left, right = st.columns([1.35, 1.0])
    with left:
        priority = summary["priority"]
        if priority is None:
            st.markdown(
                '<div class="mu-note"><strong>No active signal.</strong> '
                "This scenario has no regional or isolated anomaly requiring "
                "investigation. Nothing is confirmed.</div>",
                unsafe_allow_html=True,
            )
        else:
            label, tone = human_status(priority["status"])
            st.markdown(
                f'<div class="mu-card {tone}">'
                f'<div class="mu-label">{priority["date"]} · {label}</div>'
                '<div class="mu-body">'
                f'{html.escape(priority["explanation"])}</div></div>',
                unsafe_allow_html=True,
            )
    with right:
        st.markdown(
            '<div class="mu-card"><div class="mu-label">Evidence readiness</div>'
            '<div class="mu-body" style="font-size:12.5px;">'
            f'{html.escape(evidence_readiness_label())}<br>'
            f'{summary["unconfirmed"]} unconfirmed · {summary["isolated"]} isolated<br>'
            "Synthetic findings are not verified blockchain records."
            "</div></div>",
            unsafe_allow_html=True,
        )


def render_hospital_network(data: Dict) -> None:
    """Selectable site with a legible Plotly time series and anomaly table."""
    individual: Dict[str, List[Dict]] = data.get("individual", {})
    st.markdown('<div class="mu-section">Hospital network</div>', unsafe_allow_html=True)
    if not individual:
        st.warning("No hospital observations are available for this scenario.")
        return

    selector, toggle = st.columns([1.6, 1.0])
    with selector:
        hospital_id = st.selectbox(
            "Select hospital",
            [hid for hid in HOSPITALS if hid in individual],
            format_func=lambda hid: f"{HOSPITALS.get(hid, hid)} · {hid}",
        )
    with toggle:
        show_baseline = st.checkbox("Show rolling median", value=True)

    city = HOSPITALS.get(hospital_id, hospital_id)
    frame = hospital_frame(individual, hospital_id)
    st.plotly_chart(
        timeseries_figure(frame, hospital_id, city, show_baseline),
        width="stretch",
        config={"displayModeBar": False},
    )
    st.caption(
        f"Detection reference: rolling median over {WINDOW_SIZE} days · "
        f"score above {ANOMALY_THRESHOLD} is flagged · diamonds are flagged observations."
    )

    flagged = frame[frame["anomaly_flag"] == True]  # noqa: E712
    metrics = st.columns(3)
    metrics[0].metric("Evaluated days", len(frame))
    metrics[1].metric("Flagged days", len(flagged))
    metrics[2].metric(
        "Highest robust score",
        f"{frame['anomaly_score'].max():.2f}" if not frame.empty else "n/a",
    )

    st.markdown(
        '<div class="mu-section">Flagged observations · local detail</div>',
        unsafe_allow_html=True,
    )
    if flagged.empty:
        st.info("No individual anomaly was flagged at this site in this scenario.")
    else:
        table = pd.DataFrame(
            {
                "Date": flagged["date"].dt.strftime("%Y-%m-%d"),
                "Cases": flagged["observed_cases"].astype(int),
                "Median": flagged["baseline_median"],
                "Score": flagged["anomaly_score"].map(lambda value: f"{value:.2f}"),
            }
        )
        st.dataframe(table, hide_index=True, width="stretch")


def _format_number(value: object, digits: int = 2) -> str:
    """Format a real numeric value, or state that it is unavailable."""
    if value is None:
        return "n/a"
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return "n/a"


def _format_check_groups(groups: List[Tuple[str, int]]) -> str:
    """Render grouped check counts without collapsing repeated checks."""
    return (
        ", ".join(
            f"{name} × {count}" if count > 1 else name for name, count in groups
        )
        or "none"
    )


def render_incident_center(data: Dict, scenario: str) -> None:
    """Flagged-date table plus an explainable investigation from real output."""
    assessments: List[Dict] = data.get("assessments", [])
    st.markdown('<div class="mu-section">Incident center</div>', unsafe_allow_html=True)
    table = flagged_frame(assessments)
    if table.empty:
        st.info(
            "No flagged dates in this scenario. Normal reporting produces no "
            "regional alert and no isolated anomaly."
        )
        return

    filter_label = st.selectbox(
        "Filter by status",
        ["All flagged dates", "Review required", "Unconfirmed", "Isolated anomaly"],
    )
    if filter_label != "All flagged dates":
        table = table[table["Status"] == filter_label]

    if table.empty:
        st.info("No flagged date matches this filter.")
        return

    tone_by_label = {
        human_status(status)[0]: human_status(status)[1] for status in STATUS_META
    }
    rows = ""
    for _, row in table.iterrows():
        tone = tone_by_label.get(row["Status"], "info")
        rows += (
            "<tr>"
            f'<td>{html.escape(str(row["Date"]))}</td>'
            f'<td><span class="mu-pill {tone}">{html.escape(str(row["Status"]))}</span></td>'
            f'<td>{html.escape(str(row["Sites"]))}</td>'
            f'<td>{html.escape(str(row["Evidence days"]))}</td>'
            "</tr>"
        )
    st.markdown(
        '<div class="mu-card" style="padding:4px 10px 8px;">'
        '<table class="mu-table"><colgroup><col style="width:26%"><col style="width:34%">'
        '<col style="width:18%"><col style="width:22%"></colgroup>'
        "<thead><tr><th>Date</th><th>Status</th><th>Sites</th><th>Evidence days</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></div>",
        unsafe_allow_html=True,
    )
    selected_date = select_shared_date(
        [str(value) for value in table["Date"]],
        "Inspect flagged date",
        default=default_inspection_date(assessments),
    )
    investigation = incident_investigation(data, selected_date)
    if investigation is None:
        return

    query = build_evidence_query(investigation["assessment"], scenario=scenario)
    label, tone = human_status(investigation["status"])
    detail_left, detail_right = st.columns([1.1, 1.0])
    with detail_left:
        st.markdown(
            f'<div class="mu-card {tone}" style="margin:6px 0;">'
            f'<div class="mu-label">{html.escape(str(selected_date))}</div>'
            f'<div class="mu-value" style="font-size:18px;">{label}</div>'
            '<div class="mu-body">'
            f'{html.escape(investigation["explanation"])}</div></div>',
            unsafe_allow_html=True,
        )
        names = ", ".join(investigation["supporting_names"]) or "none"
        quorum_text = "met" if investigation["quorum_met"] else "not met"
        st.markdown(
            '<div class="mu-card"><div class="mu-label">Regional corroboration</div>'
            f'<div class="mu-body">{html.escape(names)}<br>'
            f'{len(investigation["supporting_hospitals"])} of '
            f'{investigation["quorum_required"]} required site(s) · '
            f"quorum {quorum_text}</div></div>",
            unsafe_allow_html=True,
        )
    with detail_right:
        persistence_dates = investigation["persistence_dates"]
        persistence_text = (
            "met" if investigation["persistence_met"] else "not met"
        )
        st.markdown(
            '<div class="mu-card"><div class="mu-label">Persistence evidence</div>'
            '<div class="mu-body">'
            f'{len(persistence_dates)} regional-signal day(s) in the trailing '
            f'{investigation["persistence_window"]}-day window '
            f'(from {investigation["persistence_window_start"]}): '
            f'{html.escape(", ".join(persistence_dates) or "none")}<br>'
            f'Rule requires ≥ {investigation["persistence_required"]} · '
            f"{persistence_text}.</div></div>",
            unsafe_allow_html=True,
        )
        passed = _format_check_groups(investigation["checks_passed"])
        failed = _format_check_groups(investigation["checks_failed"])
        st.markdown(
            '<div class="mu-card"><div class="mu-label">Deterministic checks</div>'
            f'<div class="mu-body">Passed: {html.escape(passed)}<br>'
            f"Failed: {html.escape(failed)}</div></div>",
            unsafe_allow_html=True,
        )

    if investigation["status"] == "REGIONAL_SIGNAL_REQUIRES_REVIEW":
        reason = (
            f'The verifier requires at least {investigation["quorum_required"]} '
            f"supporting hospitals and at least "
            f'{investigation["persistence_required"]} regional-signal days in '
            f'the trailing {investigation["persistence_window"]}-day window. '
            "Both conditions were met, so this assessment is escalated for "
            "human review."
        )
    elif investigation["status"] == "REGIONAL_SIGNAL_UNCONFIRMED":
        reason = (
            "Same-day corroboration was present, but the persistence requirement "
            "was not met in the trailing window. The signal therefore remains "
            "unconfirmed rather than review-required."
        )
    elif investigation["status"] == "ISOLATED_ANOMALY":
        reason = (
            "Only one hospital exceeded its detector threshold on this date. "
            "There is no cross-hospital corroboration, so the verifier keeps it "
            "as an isolated anomaly."
        )
    else:
        reason = "No anomaly was recorded on this date."
    st.markdown(
        '<div class="mu-note"><strong>Why this status.</strong> '
        + html.escape(reason)
        + "</div>",
        unsafe_allow_html=True,
    )

    st.markdown(
        '<div class="mu-section">Hospital-level detection · actual detector output</div>',
        unsafe_allow_html=True,
    )
    if investigation["hospitals"]:
        detector_rows = []
        for hospital in investigation["hospitals"]:
            detector_rows.append(
                {
                    "Hospital": (
                        f'{hospital["city"]} · {hospital["hospital_id"]}'
                    ),
                    "Observed": (
                        hospital["observed_cases"]
                        if hospital["observed_cases"] is not None
                        else "n/a"
                    ),
                    "Baseline median": _format_number(
                        hospital["baseline_median"], 1
                    ),
                    "MAD": _format_number(hospital["mad"], 1),
                    "Robust score": _format_number(
                        hospital["anomaly_score"], 2
                    ),
                    "Threshold": f'> {hospital["threshold"]}',
                    "Score > threshold": (
                        "Yes" if hospital["exceeded_threshold"] else "No"
                    ),
                    "Role": (
                        "Contributing"
                        if hospital["contributing"]
                        else "Not contributing"
                    ),
                }
            )
        st.dataframe(
            pd.DataFrame(detector_rows), hide_index=True, width="stretch"
        )
        st.caption(
            f'Indicator: {investigation["indicator"]} · observation date '
            f"{selected_date} · scores, baselines and flags are the detector's "
            "own values. Values the pipeline did not provide are shown as n/a."
        )
    else:
        st.info(
            "Per-hospital detector output is unavailable for this date. No score "
            "is invented."
        )

    warnings = investigation["data_quality_warnings"]
    if warnings:
        st.markdown(
            '<div class="mu-note amber"><strong>Data-quality notes.</strong> '
            + " ".join(html.escape(w) for w in warnings)
            + "</div>",
            unsafe_allow_html=True,
        )
    st.markdown(
        '<div class="mu-note alert"><strong>What the status means.</strong> '
        "REGIONAL_SIGNAL_REQUIRES_REVIEW means the deterministic verifier found "
        "a multi-site statistical signal with persistence. It is not a clinical "
        "diagnosis, not a confirmed outbreak, and not an instruction to act. A "
        "human must investigate and decide.</div>",
        unsafe_allow_html=True,
    )
    st.caption(f"Canonical incident identity: {query.incident_id}")

    action_left, action_right = st.columns(2)
    with action_left:
        if st.button(
            "Continue to Evidence & Audit", key="incident_to_evidence"
        ):
            request_navigation("Evidence & Audit", selected_date)
    with action_right:
        if st.button(
            "Continue to Response Coordination", key="incident_to_response"
        ):
            request_navigation("Response Coordination", selected_date)


def render_evidence_audit(data: Dict, scenario: str) -> None:
    """Render exact-query provider evidence with explicit, honest states."""
    st.markdown('<div class="mu-section">Evidence &amp; audit</div>', unsafe_allow_html=True)

    assessments = [
        item
        for item in data.get("assessments", [])
        if isinstance(item, Mapping) and item.get("date")
    ]
    if not assessments:
        st.info("No assessment is available for exact-query evidence review.")
        return

    dates = [str(item["date"]) for item in assessments]
    selected_date = select_shared_date(
        dates,
        "Assessment date for evidence review",
        default=default_inspection_date(assessments),
    )
    selected = next(item for item in assessments if str(item["date"]) == selected_date)
    query = build_evidence_query(selected, scenario=scenario)
    investigation = incident_investigation(data, selected_date)
    if investigation is not None:
        label, tone = human_status(investigation["status"])
        names = ", ".join(investigation["supporting_names"]) or "none"
        st.markdown(
            f'<div class="mu-card {tone}"><div class="mu-label">Selected incident</div>'
            f'<div class="mu-body"><strong>{html.escape(selected_date)}</strong> · '
            f"{label}<br>Supporting hospitals: {html.escape(names)}</div></div>",
            unsafe_allow_html=True,
        )
        st.caption(f"Canonical incident identity: {query.incident_id}")
    refresh = st.button("Refresh evidence lookup")
    raw = hedera_evidence_for_assessment(selected, scenario, refresh=refresh)
    provider = _evidence_provider
    if isinstance(provider, ReadOnlyHederaEvidenceProvider) and provider.can_reverify(query, raw):
        if st.button("Verify with Hedera Mirror Node (read-only)"):
            raw = provider.reverify(query)
    evidence = normalize_evidence(raw, query)
    state = evidence["state"] if evidence is not None else "missing"
    meta = EVIDENCE_STATE_META[state]

    st.markdown(
        '<div class="mu-evidence">'
        f'<div class="mu-card {meta["tone"]}">'
        f'<div class="mu-label">Hedera HCS evidence · {EVIDENCE_SCHEMA_VERSION}</div>'
        f'<div class="mu-value" style="font-size:20px;">{meta["label"]}</div>'
        f'<div class="mu-body">{html.escape(meta["detail"])}</div></div></div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="mu-note"><strong>Three distinct layers.</strong> '
        "Input: synthetic aggregated counts, not patient data. "
        "Findings: statistical/AI-generated signals for human review, not "
        "clinical confirmation. Evidence: external Hedera records, shown only "
        "when the provider supplies an exact match.</div>",
        unsafe_allow_html=True,
    )

    st.caption(
        f"Exact query: {query.assessment_date} · {query.scenario} · "
        f"{query.incident_id} · {query.payload_hash}"
    )
    if raw is None:
        st.caption(
            "No exact provider record for this assessment. The reference "
            "assessment remains not_published."
        )

    fields = evidence["fields"] if evidence else {}
    cards = ""
    for key in EVIDENCE_PUBLIC_FIELDS:
        label = EVIDENCE_FIELD_LABELS[key]
        if key in fields:
            value = fields[key]
            if key in ("explorer_url", "mirror_node_url") and value.lower().startswith(
                ("http://", "https://")
            ):
                body = f'<a href="{html.escape(value, quote=True)}" target="_blank" rel="noopener">{html.escape(value)}</a>'
            else:
                body = html.escape(value)
        else:
            body = "Not supplied" if key != "verified_at" else "Not supplied · no exact UTC instant"
        cards += (
            '<div class="mu-field"><div class="mu-label">'
            f"{label}</div><div class=\"mu-value\">{body}</div></div>"
        )
    st.markdown(f'<div class="mu-fields">{cards}</div>', unsafe_allow_html=True)

    if evidence and evidence["note"]:
        st.markdown(
            f'<div class="mu-note alert">{html.escape(evidence["note"])}</div>',
            unsafe_allow_html=True,
        )
    provenance = evidence["provenance"] if evidence else None
    if provenance in PROVENANCE_NOTES:
        st.caption(f"Provenance: {PROVENANCE_NOTES[provenance]}")
    if evidence and evidence["is_verified"]:
        freshness = (
            evidence["verified_at"] or "not supplied · captured verification only"
        )
        st.caption(f"Verification freshness: {freshness}")

    st.caption(
        f"Contract {EVIDENCE_CONTRACT_STATUS}. Consumer compatibility acceptance "
        "passed conditionally; joint ratification and publication remain separate."
    )
    if st.button("Continue to Response Coordination", key="evidence_to_response"):
        request_navigation("Response Coordination", selected_date)


def render_response_coordination(data: Dict, scenario: str) -> None:
    """Human workflow explanation with explicitly simulated controls."""
    st.markdown(
        '<div class="mu-section">Response coordination</div>', unsafe_allow_html=True
    )

    assessments = [
        item
        for item in data.get("assessments", [])
        if isinstance(item, Mapping) and item.get("date")
    ]
    investigation = None
    selected_date = None
    if assessments:
        dates = [str(item["date"]) for item in assessments]
        selected_date = resolve_selected_date(
            dates,
            st.session_state.get("mu_selected_date"),
            default_inspection_date(assessments),
        )
        if selected_date:
            investigation = incident_investigation(data, selected_date)

    if investigation is not None:
        label, tone = human_status(investigation["status"])
        names = ", ".join(investigation["supporting_names"]) or "none"
        query = build_evidence_query(
            investigation["assessment"], scenario=scenario
        )
        st.markdown(
            f'<div class="mu-card {tone}"><div class="mu-label">'
            "Selected incident under review</div>"
            f'<div class="mu-body"><strong>{html.escape(str(selected_date))}</strong> · '
            f"{label}<br>Supporting hospitals: {html.escape(names)}<br>"
            f"Incident ID: {html.escape(query.incident_id)}</div></div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            '<div class="mu-note">No flagged assessment is available in this '
            "scenario, so no incident is awaiting response coordination.</div>",
            unsafe_allow_html=True,
        )

    st.markdown(
        '<div class="mu-workflow">'
        + card("1 · Local validation", "Site review", "A hospital reviews its own flagged counts.")
        + card("2 · Network review", "Cross-hospital", "Sites compare same-date signals and persistence.")
        + card("3 · Authorization", "Human decision", "Authorized representatives decide; nothing is automatic.")
        + "</div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="mu-note"><strong>Human review only.</strong> MONITUS surfaces '
        "signals for people to assess. It does not issue clinical instructions, "
        "escalate emergencies, or execute enforceable authorization. Hedera "
        "logging is planned, not active.</div>",
        unsafe_allow_html=True,
    )

    st.markdown("**Simulated review workflow — demonstration only**")
    local_col, network_col = st.columns(2)
    with local_col:
        local = st.checkbox("Simulated local acknowledgement", value=False)
    with network_col:
        network = st.checkbox("Simulated cross-hospital acknowledgement", value=False)
    state = response_simulation_state(local, network)
    st.markdown(
        f'<div class="mu-card info"><div class="mu-label">Simulation state</div>'
        f'<div class="mu-value" style="font-size:17px;">{state}</div>'
        '<div class="mu-body">These checkboxes are visual only. They are not '
        "blockchain multisig, are not enforceable, and are not recorded. They do "
        "not create an on-chain transaction and do not dispatch any resource."
        "</div></div>",
        unsafe_allow_html=True,
    )

    if investigation is not None and st.button(
        "Back to Evidence & Audit", key="response_to_evidence"
    ):
        request_navigation("Evidence & Audit", selected_date)


def main() -> None:
    """Streamlit entry point."""
    page_icon = str(FAVICON) if FAVICON.is_file() else None
    st.set_page_config(
        page_title="MONITUS | Command Center",
        page_icon=page_icon,
        layout="wide",
        initial_sidebar_state="expanded",
    )
    apply_pending_navigation()
    inject_styles()
    ensure_default_evidence_provider(st.session_state)

    section, scenario = render_sidebar()
    if st.session_state.get("mu_last_scenario") != scenario:
        st.session_state["mu_last_scenario"] = scenario
        # A new scenario must never inherit a stale incident date.
        st.session_state["mu_selected_date"] = None
    data = load_scenario(scenario)
    summary = summarize(data)
    render_header(scenario, summary)

    if not data.get("available"):
        st.warning(
            "Synthetic scenario data is not available. Expected file: "
            f"{data.get('csv_path', 'unknown')}"
        )
        return

    if section == "Overview":
        render_overview(data, summary)
    elif section == "Hospital Network":
        render_hospital_network(data)
    elif section == "Incident Center":
        render_incident_center(data, scenario)
    elif section == "Evidence & Audit":
        render_evidence_audit(data, scenario)
    elif section == "Response Coordination":
        render_response_coordination(data, scenario)


if __name__ == "__main__":
    main()
