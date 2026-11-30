"""Approved MONITUS palette and shared roles for CSS, native grids and Plotly."""

from pathlib import Path

DEEP = "#0B1A30"
SAPPHIRE = "#004C87"
HEDERA = "#009BC4"
CYAN = "#00E5FF"
GREEN = "#10B981"
MEDICAL = "#E5E7EB"
WHITE = "#FFFFFF"
GRAY = "#374151"

DEFAULT_THEME = "Dark"
THEMES = {
    "Dark": {
        "background": DEEP,
        "surface": DEEP,
        "secondary": GRAY,
        "text": WHITE,
        "muted": "rgba(255,255,255,.78)",
        "heading": CYAN,
        "primary": CYAN,
        "on-primary": DEEP,
        "focus": CYAN,
        "border": "rgba(255,255,255,.19)",
        "grid": "rgba(255,255,255,.15)",
        "observed": CYAN,
        "baseline": "rgba(255,255,255,.72)",
        "warning": "#FCD34D",
        "critical": "#FCA5A5",
        "positive": GREEN,
    },
    "Light": {
        "background": WHITE,
        "surface": WHITE,
        "secondary": MEDICAL,
        "text": DEEP,
        "muted": "rgba(11,26,48,.83)",
        "heading": SAPPHIRE,
        "primary": SAPPHIRE,
        "on-primary": WHITE,
        "focus": SAPPHIRE,
        "border": "rgba(11,26,48,.20)",
        "grid": MEDICAL,
        "observed": SAPPHIRE,
        "baseline": "rgba(11,26,48,.71)",
        "warning": "#854D0E",
        "critical": "#991B1B",
        "positive": DEEP,
    },
}

SHARED_CSS = Path(__file__).with_name("theme.css").read_text(encoding="utf-8")


def stylesheet(mode: str) -> str:
    """Expose the same theme roles to all DOM surfaces, including popovers."""
    colors = {
        "deep": DEEP,
        "sapphire": SAPPHIRE,
        "hedera": HEDERA,
        "cyan": CYAN,
        "green": GREEN,
        **THEMES[mode],
    }
    variables = "".join(f"--mu-{name}:{color};" for name, color in colors.items())
    return f"<style>:root{{{variables}}}{SHARED_CSS}</style>"
