"""Shared chart style (design principles from Week 4): one highlight colour, action titles,
no chart junk, direct labels, thousands formatting."""
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
FIG_DIR = ROOT / "reports" / "figures"
NAVY, ORANGE, GREY, LIGHT, TEAL, RED = "#1F3A5F", "#E8743B", "#9AA5B1", "#D9DEE4", "#2A9D8F", "#C0392B"


def apply_style() -> None:
    mpl.rcParams.update({
        "figure.dpi": 100, "savefig.dpi": 150, "font.family": "DejaVu Sans",
        "axes.spines.top": False, "axes.spines.right": False, "axes.titleweight": "bold",
        "axes.titlesize": 13, "axes.titlelocation": "left", "axes.labelcolor": "#444444",
        "xtick.color": "#444444", "ytick.color": "#444444", "axes.grid": True, "grid.color": "#E6E9ED",
        "grid.linewidth": 0.8, "axes.axisbelow": True, "axes.facecolor": "white", "figure.facecolor": "white",
        "legend.frameon": False,
    })


def human(x, pos=None) -> str:
    a = abs(x)
    if a >= 1e6:
        return f"{x / 1e6:.1f}M"
    if a >= 1e3:
        return f"{x / 1e3:.0f}k"
    return f"{x:.0f}"


def save(fig, name: str) -> Path:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    path = FIG_DIR / name
    fig.savefig(path, bbox_inches="tight")
    return path
