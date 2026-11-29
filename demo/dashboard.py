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
native widgets use the same dark tokens as the custom HTML cards and charts.
"""

from __future__ import annotations

import base64
import html
import sys
from collections import Counter
from collections.abc import Mapping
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

# Central design tokens. Streamlit's own theme (config.toml) uses the same
# values so native widgets, tables and custom cards cannot disagree.
BRAND = {
    "navy": "#07253F",
    "blue": "#005C98",
    "cyan": "#00C5D4",
    "app_bg": "#0B1422",
    "surface": "#142336",
    "text": "#F1F5F9",
    "muted": "#94A3B8",
    "success": "#22C55E",
    "review": "#F59E0B",
    "elevated": "#EF4444",
    "line": "rgba(148, 163, 184, 0.24)",
    "cyan_text": "#67E8F9",
    "amber_text": "#FCD34D",
    "red_text": "#FCA5A5",
    "green_text": "#86EFAC",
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

# Hedera evidence contract (PROPOSED v0.1, awaiting coordination with FIRAS).
# The dashboard never creates any of these values; it only renders fields that
# a real, separately owned adapter supplies. See docs/HEDERA_EVIDENCE_CONTRACT.md.
EVIDENCE_SCHEMA_VERSION = "0.1-proposed"
EVIDENCE_STATES = (
    "missing",
    "pending",
    "submitted",
    "verified",
    "failed",
    "unavailable",
)
EVIDENCE_OPTIONAL_FIELDS = (
    "topic_id",
    "transaction_id",
    "consensus_timestamp",
    "sequence_number",
    "payload_hash",
    "explorer_url",
)
EVIDENCE_STATE_META = {
    "missing": {
        "label": "Hedera integration pending",
        "tone": "info",
        "detail": (
            "No evidence adapter is connected. No transaction ID, consensus "
            "time or verification result is shown because none was supplied."
        ),
    },
    "pending": {
        "label": "Evidence pending",
        "tone": "warning",
        "detail": "An adapter is connected but has not supplied evidence for this date.",
    },
    "submitted": {
        "label": "Submitted, not verified",
        "tone": "info",
        "detail": "Provider reports a submission. Submission is not proof of verification.",
    },
    "verified": {
        "label": "Evidence verified",
        "tone": "ok",
        "detail": (
            "Provider explicitly declares this evidence verified. The dashboard "
            "does not independently verify Hedera records."
        ),
    },
    "failed": {
        "label": "Verification failed",
        "tone": "critical",
        "detail": "Provider reports a failed verification. No success is implied.",
    },
    "unavailable": {
        "label": "Evidence unavailable",
        "tone": "warning",
        "detail": (
            "Hedera evidence could not be used. Detection and all other views "
            "remain fully available."
        ),
    },
}
EVIDENCE_FIELD_LABELS = {
    "topic_id": "Topic ID",
    "transaction_id": "Transaction ID",
    "consensus_timestamp": "Consensus timestamp",
    "sequence_number": "Sequence number",
    "payload_hash": "Payload hash",
    "explorer_url": "Explorer link",
}

# Fixed topology positions: no invented geography, only the real hospital IDs.
NETWORK_POSITIONS = {
    "HOSP_TUN": (0.0, 0.5),
    "HOSP_SOU": (1.0, 0.85),
    "HOSP_SFX": (1.0, 0.15),
}

SHARED_CSS = """
[data-testid="stAppViewContainer"] { background: var(--mu-bg); color: var(--mu-text); }
[data-testid="stHeader"] { background: rgba(11, 20, 34, 0); }
[data-testid="stDeployButton"] { display: none !important; }
section[data-testid="stSidebar"] { background: var(--mu-navy); border-right: 1px solid var(--mu-line); }
[data-testid="stMainBlockContainer"] { padding: 0.6rem 1.6rem 2rem 1.6rem; max-width: none; }
[data-testid="stWidgetLabel"] label,
[data-testid="stWidgetLabel"] p,
div[data-testid="stSelectbox"] label,
div[data-testid="stRadio"] label,
div[data-testid="stCheckbox"] label { color: var(--mu-text) !important; font-size: 12px !important; font-weight: 650 !important; }
div[data-testid="stSelectbox"] > div[data-baseweb="select"] { background: var(--mu-surface); border: 1px solid var(--mu-line); border-radius: 8px; }
div[data-testid="stSelectbox"] input { color: var(--mu-text) !important; }
div[data-testid="stCheckbox"] { padding: 2px 0; }
div[data-testid="stDataFrame"] { border: 1px solid var(--mu-line); border-radius: 10px; overflow: hidden; }
div[data-testid="stMetric"] { background: var(--mu-surface); border: 1px solid var(--mu-line); border-radius: 10px; padding: 9px 12px; }
div[data-testid="stMetricLabel"] { color: var(--mu-muted) !important; font-size: 11px !important; }
div[data-testid="stMetricValue"] { color: var(--mu-text) !important; }
.mu-topbar { display:flex; align-items:center; justify-content:space-between; gap:16px; background:var(--mu-navy); border-bottom:2px solid var(--mu-cyan); border-radius:0 0 10px 10px; padding:11px 18px; margin-bottom:14px; min-height:56px; }
.mu-topbar-brand { display:flex; align-items:center; gap:9px; min-width:0; }
.mu-topbar-mark { display:inline-flex; align-items:center; justify-content:center; width:28px; height:28px; border-radius:7px; background:var(--mu-blue); color:#FFFFFF; font-size:15px; font-weight:800; flex:0 0 auto; }
.mu-topbar-mark img { width:28px; height:28px; object-fit:contain; display:block; }
.mu-topbar-name { font-size:15px; font-weight:800; letter-spacing:2.4px; color:var(--mu-text); }
.mu-topbar-title { font-size:12px; color:var(--mu-cyan-text); letter-spacing:0.8px; white-space:nowrap; }
.mu-topbar-meta { display:flex; gap:6px; flex-wrap:wrap; justify-content:flex-end; }
.mu-section { font-size:11px; letter-spacing:1.5px; text-transform:uppercase; color:var(--mu-cyan-text); font-weight:750; margin:4px 0 9px 0; }
.mu-grid { display:grid; grid-template-columns:repeat(auto-fit, minmax(190px, 1fr)); gap:10px; margin:8px 0 14px 0; }
.mu-workflow { display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:12px; margin:8px 0 14px 0; }
.mu-card { background:var(--mu-surface); border:1px solid var(--mu-line); border-left:3px solid var(--mu-cyan); border-radius:11px; padding:12px 14px; min-width:0; }
.mu-card.critical { border-left-color:var(--mu-elevated); }
.mu-card.warning { border-left-color:var(--mu-review); }
.mu-card.info { border-left-color:var(--mu-blue); }
.mu-card.ok { border-left-color:var(--mu-success); }
.mu-label { font-size:10.5px; text-transform:uppercase; letter-spacing:1.1px; color:var(--mu-muted); font-weight:700; }
.mu-value { font-size:24px; font-weight:700; color:var(--mu-text); line-height:1.2; margin:5px 0 2px 0; }
.mu-detail { font-size:11.5px; color:var(--mu-muted); line-height:1.45; }
.mu-body { font-size:12.5px; color:var(--mu-text); line-height:1.5; }
.mu-note { background:rgba(0, 92, 152, 0.16); border:1px solid rgba(0, 197, 212, 0.28); border-radius:9px; padding:10px 13px; font-size:12px; color:var(--mu-text); overflow-wrap:anywhere; }
.mu-note.alert { background:rgba(239, 68, 68, 0.12); border-color:rgba(239, 68, 68, 0.35); }
.mu-note.amber { background:rgba(245, 158, 11, 0.12); border-color:rgba(245, 158, 11, 0.35); }
.mu-badge { display:inline-block; padding:4px 9px; border-radius:999px; font-size:9.5px; font-weight:750; letter-spacing:0.9px; text-transform:uppercase; background:rgba(0,197,212,0.12); color:var(--mu-cyan-text); border:1px solid rgba(0,197,212,0.32); white-space:nowrap; }
.mu-badge.warning { background:rgba(245,158,11,0.14); color:var(--mu-amber-text); border-color:rgba(245,158,11,0.35); }
.mu-badge.critical { background:rgba(239,68,68,0.14); color:var(--mu-red-text); border-color:rgba(239,68,68,0.35); }
.mu-badge.ok { background:rgba(34,197,94,0.14); color:var(--mu-green-text); border-color:rgba(34,197,94,0.32); }
.mu-pill { display:inline-block; border-radius:999px; padding:3px 9px; font-size:10px; font-weight:750; letter-spacing:0.5px; text-transform:uppercase; }
.mu-pill.critical { background:rgba(239,68,68,0.16); color:var(--mu-red-text); }
.mu-pill.warning { background:rgba(245,158,11,0.16); color:var(--mu-amber-text); }
.mu-pill.info { background:rgba(0,92,152,0.28); color:var(--mu-cyan-text); }
.mu-pill.ok { background:rgba(34,197,94,0.16); color:var(--mu-green-text); }
.mu-table { width:100%; border-collapse:collapse; table-layout:fixed; font-size:12px; }
.mu-table th { text-align:left; color:var(--mu-muted); border-bottom:1px solid var(--mu-line); padding:7px 8px; font-size:10.5px; letter-spacing:0.8px; text-transform:uppercase; }
.mu-table td { border-bottom:1px solid rgba(148,163,184,0.14); padding:8px; color:var(--mu-text); overflow-wrap:anywhere; }
.mu-fields { display:grid; grid-template-columns:repeat(auto-fit, minmax(210px, 1fr)); gap:8px; }
.mu-field { background:rgba(7,37,63,0.55); border:1px solid var(--mu-line); border-radius:8px; padding:9px 11px; overflow-wrap:anywhere; }
.mu-field .mu-value { font-size:12px; margin:4px 0 0 0; }
.mu-brand-name { font-size:19px; font-weight:800; letter-spacing:2.4px; color:#FFFFFF; }
.mu-brand-sub { font-size:9.5px; letter-spacing:1.6px; text-transform:uppercase; color:var(--mu-cyan-text); }
.mu-brand-mark { width:32px; height:32px; border-radius:8px; background:var(--mu-blue); color:#FFFFFF; font-size:17px; font-weight:800; display:flex; align-items:center; justify-content:center; }
.mu-brand-mark img { width:32px; height:32px; object-fit:contain; display:block; }
.mu-side-note { padding:9px; border:1px solid rgba(0,197,212,0.3); border-radius:8px; font-size:10.5px; color:var(--mu-text); line-height:1.55; }
@media (max-width: 1020px) { .mu-workflow { grid-template-columns:1fr; } .mu-topbar { flex-direction:column; align-items:flex-start; } .mu-topbar-meta { justify-content:flex-start; } }
@media (max-width: 760px) { [data-testid="stMainBlockContainer"] { padding:0.5rem 0.8rem 2rem; } .mu-grid { grid-template-columns:repeat(auto-fit, minmax(145px, 1fr)); } }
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


def chart_layout(height: int = 340) -> Dict:
    """Common Plotly layout: dark tokens, legible axes, no title/legend clash."""
    return {
        "height": height,
        "margin": {"l": 8, "r": 12, "t": 34, "b": 54},
        "paper_bgcolor": BRAND["app_bg"],
        "plot_bgcolor": BRAND["surface"],
        "font": {
            "color": BRAND["text"],
            "size": 12,
            "family": "Arial, sans-serif",
        },
        "hoverlabel": {
            "bgcolor": BRAND["navy"],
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
            line={"color": BRAND["cyan"], "width": 2},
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
                line={"color": BRAND["muted"], "width": 1, "dash": "dot"},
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
                    "color": BRAND["elevated"],
                    "size": 10,
                    "symbol": "diamond",
                    "line": {"color": BRAND["surface"], "width": 1},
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
        linecolor=BRAND["muted"],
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
        BRAND["review"] if count >= MIN_SUPPORTING_HOSPITALS else BRAND["blue"]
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
                line={"color": BRAND["cyan"], "width": 2},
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
                "line": {"color": BRAND["surface"], "width": 2},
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


# Dashboard-owned integration boundary. No provider is attached by default, so
# the UI stays usable when Hedera is unavailable and never invents evidence.
_evidence_provider: Optional[Callable[[str], Optional[Dict]]] = None


def set_evidence_provider(provider: Optional[Callable[[str], Optional[Dict]]]) -> None:
    """Attach (or detach with ``None``) a real Hedera evidence provider.

    The provider is owned elsewhere (FIRAS's HCS work). It must accept a date
    string and return a raw evidence mapping or ``None``. The dashboard only
    consumes what it returns; it never constructs identifiers or proofs.
    """
    global _evidence_provider
    if provider is not None and not callable(provider):
        raise TypeError("evidence provider must be callable or None")
    _evidence_provider = provider


def hedera_evidence_for_date(assessment_date: str) -> Optional[Dict]:
    """Return raw evidence from the attached provider, if any.

    With no provider attached this always returns ``None``. Nothing is
    generated, inferred or backfilled here.
    """
    if _evidence_provider is None:
        return None
    return _evidence_provider(assessment_date)


def evidence_readiness_label() -> str:
    """Truthful readiness indicator derived from the provider state only."""
    if _evidence_provider is None:
        return EVIDENCE_STATE_META["missing"]["label"]
    return "Evidence adapter connected · no record verified by dashboard"


def normalize_evidence(raw: Optional[object]) -> Optional[Dict]:
    """Normalize a provider payload without inventing or upgrading evidence.

    ``None`` means no evidence object exists. Any supplied field is copied only
    when it is a non-empty scalar. The state is taken exclusively from an
    explicit ``verification_status`` (or ``state`` alias); a transaction ID
    alone never becomes "verified". Unknown or missing states become
    "unavailable" so unsupported claims are never displayed.
    """
    if raw is None:
        return None

    if not isinstance(raw, Mapping):
        return {
            "state": "unavailable",
            "fields": {},
            "note": "Provider returned an unsupported payload type.",
            "schema_version": None,
            "source": None,
            "is_verified": False,
        }

    status = raw.get("verification_status", raw.get("state"))
    status = status.strip().lower() if isinstance(status, str) else ""
    state = status if status in EVIDENCE_STATES else "unavailable"

    fields: Dict[str, str] = {}
    for key in EVIDENCE_OPTIONAL_FIELDS:
        value = raw.get(key)
        if isinstance(value, (str, int)) and str(value).strip():
            fields[key] = str(value).strip()

    if not status:
        note = "No evidence state was supplied by the provider."
    elif state == "unavailable":
        note = f"Unknown evidence state '{status}' supplied by the provider."
    else:
        note = ""

    version = raw.get("schema_version")
    source = raw.get("source")
    return {
        "state": state,
        "fields": fields,
        "note": note,
        "schema_version": version.strip() if isinstance(version, str) else None,
        "source": source.strip() if isinstance(source, str) else None,
        "is_verified": state == "verified",
    }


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
            "navy": BRAND["navy"],
            "blue": BRAND["blue"],
            "bg": BRAND["app_bg"],
            "surface": BRAND["surface"],
            "text": BRAND["text"],
            "muted": BRAND["muted"],
            "cyan": BRAND["cyan"],
            "cyan-text": BRAND["cyan_text"],
            "amber-text": BRAND["amber_text"],
            "red-text": BRAND["red_text"],
            "green-text": BRAND["green_text"],
            "success": BRAND["success"],
            "review": BRAND["review"],
            "elevated": BRAND["elevated"],
            "line": BRAND["line"],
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
    mark = local_image_data_uri(LOGO_SYMBOL)
    if mark:
        mark_html = f'<img src="{mark}" alt="MONITUS symbol">'
    else:
        mark_html = "M"
    st.sidebar.markdown(
        '<div style="display:flex;align-items:center;gap:9px;padding:4px 2px 10px;">'
        f'<div class="mu-brand-mark">{mark_html}</div>'
        '<div><div class="mu-brand-name">MONITUS</div>'
        '<div class="mu-brand-sub">Command Center</div></div></div>',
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
        '<span class="mu-badge warning">Hedera pending</span>'
        "</div></div>",
        unsafe_allow_html=True,
    )


def render_overview(data: Dict, summary: Dict) -> None:
    """KPIs, computed network intelligence and the priority investigation."""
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


def render_incident_center(data: Dict) -> None:
    """Flagged-date table plus a readable, evidence-based explanation."""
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
    selected_date = st.selectbox("Inspect flagged date", list(table["Date"]))

    item = next((a for a in assessments if a["date"] == selected_date), None)
    if item is None:
        return

    label, tone = human_status(item["status"])
    detail_left, detail_right = st.columns([1.1, 1.0])
    with detail_left:
        st.markdown(
            f'<div class="mu-card {tone}" style="margin:6px 0;">'
            f'<div class="mu-label">{html.escape(str(selected_date))}</div>'
            f'<div class="mu-value" style="font-size:18px;">{label}</div>'
            '<div class="mu-body">'
            f'{html.escape(item["explanation"])}</div></div>',
            unsafe_allow_html=True,
        )
        names = ", ".join(
            HOSPITALS.get(hid, hid) for hid in item.get("supporting_hospitals", [])
        ) or "none"
        st.markdown(
            f'<div class="mu-card"><div class="mu-label">Same-day corroboration</div>'
            f'<div class="mu-body">{html.escape(names)} · '
            f'{item["num_supporting_sites"]} site(s)</div></div>',
            unsafe_allow_html=True,
        )
    with detail_right:
        evidence_dates = item.get("evidence_dates", [])
        st.markdown(
            '<div class="mu-card"><div class="mu-label">Persistence evidence</div>'
            '<div class="mu-body">'
            f"{len(evidence_dates)} regional-signal day(s) in the trailing "
            f"{PERSISTENCE_WINDOW}-day window: "
            f'{html.escape(", ".join(evidence_dates) or "none")}<br>'
            f"Rule requires ≥ {PERSISTENCE_DAYS}.</div></div>",
            unsafe_allow_html=True,
        )
        passed = ", ".join(item.get("checks_passed", [])) or "none"
        failed = ", ".join(item.get("checks_failed", [])) or "none"
        st.markdown(
            '<div class="mu-card"><div class="mu-label">Deterministic checks</div>'
            f'<div class="mu-body">Passed: {html.escape(passed)}<br>'
            f"Failed: {html.escape(failed)}</div></div>",
            unsafe_allow_html=True,
        )

    warnings = item.get("data_quality_warnings", [])
    if warnings:
        st.markdown(
            '<div class="mu-note amber"><strong>Data-quality notes.</strong> '
            + " ".join(html.escape(w) for w in warnings)
            + "</div>",
            unsafe_allow_html=True,
        )
    st.markdown(
        '<div class="mu-note alert"><strong>Unconfirmed by design.</strong> '
        "This is a statistical signal on synthetic aggregated counts. It is not "
        "a clinically confirmed outbreak, and the dashboard does not trigger "
        "any response action.</div>",
        unsafe_allow_html=True,
    )


def render_evidence_audit(data: Dict) -> None:
    """Render provider-declared Hedera evidence states; never fabricate any."""
    st.markdown('<div class="mu-section">Evidence &amp; audit</div>', unsafe_allow_html=True)

    table = flagged_frame(data.get("assessments", []))
    if table.empty:
        st.info("No flagged date available to associate with future evidence.")
        selected_date = None
    else:
        selected_date = st.selectbox("Flagged date for evidence review", list(table["Date"]))

    raw = hedera_evidence_for_date(selected_date) if selected_date else None
    evidence = normalize_evidence(raw)
    state = evidence["state"] if evidence is not None else "missing"
    meta = EVIDENCE_STATE_META[state]

    st.markdown(
        f'<div class="mu-card {meta["tone"]}">'
        f'<div class="mu-label">Hedera HCS evidence · schema {EVIDENCE_SCHEMA_VERSION}</div>'
        f'<div class="mu-value" style="font-size:20px;">{meta["label"]}</div>'
        f'<div class="mu-body">{html.escape(meta["detail"])}</div></div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="mu-note"><strong>Three distinct layers.</strong> '
        "Input: synthetic aggregated counts, not patient data. "
        "Findings: statistical/AI-generated signals for human review, not "
        "clinical confirmation. Evidence: external Hedera records; none is "
        "present in this prototype.</div>",
        unsafe_allow_html=True,
    )

    if selected_date:
        st.caption(f"Selected flagged date: {selected_date}")
        fields = evidence["fields"] if evidence else {}
        cards = ""
        for key in EVIDENCE_OPTIONAL_FIELDS:
            label = EVIDENCE_FIELD_LABELS[key]
            if key in fields:
                value = fields[key]
                if key == "explorer_url" and value.lower().startswith(
                    ("http://", "https://")
                ):
                    body = f'<a href="{html.escape(value, quote=True)}" target="_blank" rel="noopener">{html.escape(value)}</a>'
                else:
                    body = html.escape(value)
            else:
                body = "Unavailable · not supplied"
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
        if evidence and evidence["source"]:
            st.caption(f"Evidence source: {evidence['source']}")
        if evidence and evidence["schema_version"]:
            st.caption(f"Provider schema: {evidence['schema_version']}")

    st.caption(
        "Contract PROPOSED v0.1 — awaiting coordination with FIRAS. "
        "set_evidence_provider() attaches a real adapter; with none attached "
        "this view stays usable and shows no Hedera identifiers or proofs."
    )


def render_response_coordination() -> None:
    """Human workflow explanation with explicitly simulated controls."""
    st.markdown(
        '<div class="mu-section">Response coordination</div>', unsafe_allow_html=True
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
    state = "Both simulated steps acknowledged" if local and network else "Awaiting simulated steps"
    st.markdown(
        f'<div class="mu-card info"><div class="mu-label">Simulation state</div>'
        f'<div class="mu-value" style="font-size:17px;">{state}</div>'
        '<div class="mu-body">These checkboxes are visual only. They are not '
        "blockchain multisig, are not enforceable, and are not recorded.</div></div>",
        unsafe_allow_html=True,
    )


def main() -> None:
    """Streamlit entry point."""
    page_icon = str(FAVICON) if FAVICON.is_file() else None
    st.set_page_config(
        page_title="MONITUS | Command Center",
        page_icon=page_icon,
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_styles()

    section, scenario = render_sidebar()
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
        render_incident_center(data)
    elif section == "Evidence & Audit":
        render_evidence_audit(data)
    elif section == "Response Coordination":
        render_response_coordination()


if __name__ == "__main__":
    main()
