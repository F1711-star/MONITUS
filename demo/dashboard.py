#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MONITUS Command Center.

A public-health operations view over the existing, unchanged detection
pipeline: robust individual anomalies, cross-hospital corroboration and
deterministic alert verification. Every number shown here is computed from
synthetic scenario data by those engines; nothing is estimated or invented.

Launch:
    .venv\\Scripts\\python.exe -m streamlit run demo\\dashboard.py
"""

from __future__ import annotations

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

COLORS = {
    "navy": "#0B1F33",
    "navy_soft": "#12304A",
    "teal": "#00A9A6",
    "teal_dark": "#007F7D",
    "ink": "#1B3448",
    "muted": "#5B7180",
    "line": "#DCE6EC",
    "surface": "#FFFFFF",
    "canvas": "#F4F8FA",
    "critical": "#B4232E",
    "warning": "#B36B00",
    "info": "#17629B",
    "ok": "#177A5B",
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


def timeseries_figure(
    frame: pd.DataFrame, hospital_id: str, city: str, show_baseline: bool = True
) -> go.Figure:
    """Plot observed cases, rolling median and flagged anomalies."""
    fig = go.Figure()

    if frame.empty:
        fig.update_layout(
            height=350,
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor=COLORS["canvas"],
            font={"color": COLORS["ink"], "size": 12},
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
                    "font": {"size": 14, "color": COLORS["muted"]},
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
            line={"color": COLORS["teal_dark"], "width": 2},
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
                line={"color": COLORS["muted"], "width": 1, "dash": "dot"},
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
                    "color": COLORS["critical"],
                    "size": 10,
                    "symbol": "diamond",
                    "line": {"color": COLORS["surface"], "width": 1},
                },
                customdata=flagged["anomaly_score"],
                hovertemplate=(
                    "%{x|%d %b %Y}<br>Cases: %{y}<br>"
                    "Robust score: %{customdata:.2f}<extra></extra>"
                ),
            )
        )

    fig.update_layout(
        height=360,
        margin={"l": 6, "r": 12, "t": 40, "b": 6},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor=COLORS["canvas"],
        font={"color": COLORS["ink"], "size": 12, "family": "Arial, sans-serif"},
        hovermode="x unified",
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "x": 0,
            "bgcolor": "rgba(0,0,0,0)",
        },
        title={
            "text": f"{city} · {hospital_id} — synthetic daily signals",
            "x": 0,
            "xanchor": "left",
            "font": {"size": 13, "color": COLORS["muted"]},
        },
    )
    fig.update_xaxes(
        showgrid=False,
        linecolor=COLORS["line"],
        tickformat="%d %b",
        nticks=8,
    )
    fig.update_yaxes(
        gridcolor=COLORS["line"],
        zeroline=False,
        title_text="Respiratory cases",
        title_font={"size": 11, "color": COLORS["muted"]},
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

def inject_styles() -> None:
    """Apply scoped, restrained styling without a frontend framework."""
    st.markdown(
        f"""
<style>
:root {{
  --mu-navy: {COLORS['navy']};
  --mu-teal: {COLORS['teal']};
  --mu-line: {COLORS['line']};
  --mu-ink: {COLORS['ink']};
}}
[data-testid="stAppViewContainer"] {{
  background: {COLORS['canvas']};
}}
.mu-header {{
  background: {COLORS['navy']};
  border-bottom: 3px solid {COLORS['teal']};
  border-radius: 0 0 12px 12px;
  padding: 18px 24px 16px 24px;
  color: #FFFFFF;
  margin-bottom: 18px;
}}
.mu-kicker {{
  font-size: 11px;
  letter-spacing: 2.2px;
  text-transform: uppercase;
  color: #8ED8D5;
  font-weight: 700;
}}
.mu-title {{
  font-size: clamp(22px, 2.3vw, 31px);
  font-weight: 650;
  letter-spacing: -0.6px;
  line-height: 1.12;
  margin: 5px 0 4px 0;
  overflow-wrap: anywhere;
}}
.mu-subtitle {{
  font-size: 13px;
  color: #C3D4DE;
  max-width: 76ch;
}}
.mu-badge {{
  display: inline-block;
  padding: 4px 9px;
  border-radius: 999px;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 1px;
  text-transform: uppercase;
  background: rgba(0,169,166,0.16);
  color: #A7E6E3;
  border: 1px solid rgba(0,169,166,0.45);
}}
.mu-grid {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(198px, 1fr));
  gap: 12px;
  margin: 10px 0 16px 0;
}}
.mu-card {{
  background: {COLORS['surface']};
  border: 1px solid var(--mu-line);
  border-left: 3px solid var(--mu-teal);
  border-radius: 10px;
  padding: 13px 15px;
  box-shadow: 0 1px 2px rgba(11,31,51,0.05);
  min-width: 0;
}}
.mu-card.critical {{ border-left-color: {COLORS['critical']}; }}
.mu-card.warning {{ border-left-color: {COLORS['warning']}; }}
.mu-card.info {{ border-left-color: {COLORS['info']}; }}
.mu-card.ok {{ border-left-color: {COLORS['ok']}; }}
.mu-label {{
  font-size: 10.5px;
  text-transform: uppercase;
  letter-spacing: 1.1px;
  color: {COLORS['muted']};
  font-weight: 700;
}}
.mu-value {{
  font-size: 26px;
  font-weight: 680;
  color: {COLORS['navy']};
  line-height: 1.15;
  margin: 5px 0 2px 0;
}}
.mu-detail {{ font-size: 11.5px; color: {COLORS['muted']}; }}
.mu-section {{
  font-size: 12px;
  letter-spacing: 1.4px;
  text-transform: uppercase;
  color: {COLORS['teal_dark']};
  font-weight: 750;
  margin: 6px 0 10px 0;
}}
.mu-note {{
  background: #EAF3F4;
  border: 1px solid #C4DEDF;
  border-radius: 8px;
  padding: 10px 13px;
  font-size: 12px;
  color: {COLORS['ink']};
  overflow-wrap: anywhere;
}}
.mu-note.alert {{
  background: #FDECEE;
  border-color: #F0C4C8;
}}
.mu-pill {{
  display: inline-block;
  border-radius: 999px;
  padding: 3px 9px;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.6px;
  text-transform: uppercase;
}}
.mu-pill.critical {{ background: #FDECEE; color: {COLORS['critical']}; }}
.mu-pill.warning {{ background: #FFF3DC; color: {COLORS['warning']}; }}
.mu-pill.info {{ background: #E6F0F8; color: {COLORS['info']}; }}
.mu-pill.ok {{ background: #E6F4EE; color: {COLORS['ok']}; }}
@media (max-width: 900px) {{
  .mu-grid {{ grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); }}
  .mu-header {{ padding: 14px 16px; }}
}}
</style>
""",
        unsafe_allow_html=True,
    )


def card(label: str, value: object, detail: str, tone: str = "") -> str:
    """Return one compact KPI or status card."""
    tone_class = f" {tone}" if tone in {"critical", "warning", "info", "ok"} else ""
    return (
        f'<div class="mu-card{tone_class}">'
        f'<div class="mu-label">{label}</div>'
        f'<div class="mu-value">{value}</div>'
        f'<div class="mu-detail">{detail}</div>'
        f"</div>"
    )


def render_sidebar() -> Tuple[str, str]:
    """Compact navigation plus scenario selection."""
    st.sidebar.markdown(
        '<div style="padding:6px 2px 10px 2px;">'
        '<div style="font-size:20px;font-weight:750;letter-spacing:2px;color:#FFFFFF;">MONITUS</div>'
        '<div style="font-size:10px;letter-spacing:1.6px;text-transform:uppercase;color:#8ED8D5;">Command Center</div>'
        "</div>",
        unsafe_allow_html=True,
    )
    st.sidebar.markdown("---")
    section = st.sidebar.radio("WORKSPACE", SECTIONS, index=0)
    st.sidebar.markdown("---")
    scenario = st.sidebar.selectbox(
        "SCENARIO",
        list(SCENARIOS),
        format_func=lambda key: SCENARIOS[key][0],
        index=1,
    )
    st.sidebar.markdown(
        '<div style="padding:8px;border:1px solid rgba(142,216,213,0.4);'
        'border-radius:8px;font-size:10.5px;color:#C3D4DE;line-height:1.5;">'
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
    """Branded, concise header with scenario context."""
    title, description = SCENARIOS[scenario]
    st.markdown(
        '<div class="mu-header">'
        '<div class="mu-kicker">MONITUS · Public-health signal triage</div>'
        '<div class="mu-title">Command Center</div>'
        f'<div class="mu-subtitle">{description}</div>'
        '<div style="margin-top:9px;">'
        '<span class="mu-badge">Synthetic data</span> '
        f'<span class="mu-badge">{title}</span> '
        f'<span class="mu-badge">{summary["evaluated_days"]} evaluated days / site</span>'
        "</div></div>",
        unsafe_allow_html=True,
    )


def render_overview(data: Dict, summary: Dict) -> None:
    """KPIs, hospital posture and the most important active investigation."""
    st.markdown('<div class="mu-section">Operational snapshot</div>', unsafe_allow_html=True)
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
        '<div class="mu-section">Hospital posture</div>', unsafe_allow_html=True
    )
    cards = ""
    for hid, city in HOSPITALS.items():
        count = summary["flags_by_hospital"].get(hid, 0)
        tone = "info" if count else "ok"
        detail = f"{count} flagged day{'s' if count != 1 else ''} · local review only"
        cards += card(city, count, detail, tone)
    st.markdown(f'<div class="mu-grid">{cards}</div>', unsafe_allow_html=True)

    st.markdown(
        '<div class="mu-section">Priority investigation</div>',
        unsafe_allow_html=True,
    )
    priority = summary["priority"]
    left, right = st.columns([1.35, 1.0])
    with left:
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
                f'<div class="mu-detail" style="font-size:12.5px;color:{COLORS["ink"]};">'
                f'{priority["explanation"]}</div></div>',
                unsafe_allow_html=True,
            )
    with right:
        st.markdown(
            '<div class="mu-card">'
            '<div class="mu-label">Verification posture</div>'
            f'<div class="mu-detail" style="font-size:12.5px;color:{COLORS["ink"]};">'
            f'{summary["unconfirmed"]} unconfirmed · {summary["isolated"]} isolated<br>'
            f'Period: {summary["first_date"] or "n/a"} → {summary["last_date"] or "n/a"}<br>'
            "No outbreak is confirmed by this prototype.</div></div>",
            unsafe_allow_html=True,
        )


def render_hospital_network(data: Dict) -> None:
    """Selectable site with a legible Plotly time series and anomaly table."""
    individual: Dict[str, List[Dict]] = data.get("individual", {})
    st.markdown('<div class="mu-section">Hospital network</div>', unsafe_allow_html=True)
    if not individual:
        st.warning("No hospital observations are available for this scenario.")
        return

    options = [hid for hid in HOSPITALS if hid in individual]
    hospital_id = st.selectbox(
        "Select hospital",
        options,
        format_func=lambda hid: f"{HOSPITALS.get(hid, hid)} · {hid}",
    )
    city = HOSPITALS.get(hospital_id, hospital_id)
    frame = hospital_frame(individual, hospital_id)
    show_baseline = st.checkbox("Show rolling median", value=True)

    st.plotly_chart(
        timeseries_figure(frame, hospital_id, city, show_baseline),
        use_container_width=True,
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
        st.dataframe(table, hide_index=True, use_container_width=True)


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

    st.dataframe(table, hide_index=True, use_container_width=True)
    selected_date = st.selectbox("Inspect flagged date", list(table["Date"]))

    item = next((a for a in assessments if a["date"] == selected_date), None)
    if item is None:
        return

    label, tone = human_status(item["status"])
    st.markdown(
        f'<div class="mu-card {tone}" style="margin:12px 0;">'
        f'<div class="mu-label">{selected_date}</div>'
        f'<div class="mu-value" style="font-size:19px;">{label}</div>'
        f'<div class="mu-detail" style="font-size:12.5px;color:{COLORS["ink"]};">'
        f'{item["explanation"]}</div></div>',
        unsafe_allow_html=True,
    )

    details: List[Dict] = item.get("supporting_hospitals", [])
    names = ", ".join(HOSPITALS.get(hid, hid) for hid in details) or "none"
    evidence = item.get("evidence_dates", [])
    st.markdown("**Same-day corroboration**")
    st.write(f"Supporting sites: {names} ({item['num_supporting_sites']} total).")
    st.markdown("**Persistence evidence**")
    st.write(
        f"{len(evidence)} regional-signal day(s) in the trailing "
        f"{PERSISTENCE_WINDOW}-day window, on: "
        + (", ".join(evidence) if evidence else "none")
        + f". Rule requires ≥ {PERSISTENCE_DAYS}."
    )
    st.markdown("**Checks**")
    st.write(
        "Passed: "
        + (", ".join(item.get("checks_passed", [])) or "none")
        + " · Failed: "
        + (", ".join(item.get("checks_failed", [])) or "none")
    )
    warnings = item.get("data_quality_warnings", [])
    if warnings:
        st.markdown("**Data-quality notes**")
        for warning in warnings:
            st.write(f"• {warning}")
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
        f'<div class="mu-value" style="font-size:19px;">{meta["label"]}</div>'
        f'<div class="mu-detail" style="font-size:12.5px;color:{COLORS["ink"]};">'
        f'{meta["detail"]}</div></div>',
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
        if evidence is None:
            st.markdown(
                '<div class="mu-note">'
                f"Evidence for <strong>{html.escape(str(selected_date))}</strong>: "
                "<strong>pending</strong>. Reserved fields: transaction ID · "
                "topic ID · sequence number · consensus timestamp · payload "
                "hash · explorer URL. None is generated by the dashboard."
                "</div>",
                unsafe_allow_html=True,
            )
        else:
            fields = evidence["fields"]
            if fields:
                st.markdown("**Provider-supplied fields (declared values)**")
                for key, value in fields.items():
                    label = EVIDENCE_FIELD_LABELS[key]
                    if key == "explorer_url" and value.lower().startswith(
                        ("http://", "https://")
                    ):
                        st.markdown(f"- [{label}]({html.escape(value, quote=True)})")
                    else:
                        st.markdown(f"- {label}: `{html.escape(value)}`")
            else:
                st.markdown("No evidence fields were supplied by the provider.")
            if evidence["note"]:
                st.markdown(f'<div class="mu-note alert">{html.escape(evidence["note"])}</div>', unsafe_allow_html=True)
            if evidence["source"]:
                st.caption(f"Evidence source: {evidence['source']}")
            if evidence["schema_version"]:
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
        '<div class="mu-grid">'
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
    local = st.checkbox("Simulated local acknowledgement", value=False)
    network = st.checkbox("Simulated cross-hospital acknowledgement", value=False)
    state = "Both simulated steps acknowledged" if local and network else "Awaiting simulated steps"
    st.markdown(
        f'<div class="mu-card info"><div class="mu-label">Simulation state</div>'
        f'<div class="mu-value" style="font-size:18px;">{state}</div>'
        '<div class="mu-detail">These checkboxes are visual only. They are not '
        "blockchain multisig, are not enforceable, and are not recorded.</div></div>",
        unsafe_allow_html=True,
    )


def main() -> None:
    """Streamlit entry point."""
    st.set_page_config(
        page_title="MONITUS | Command Center",
        page_icon="M",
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
