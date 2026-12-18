"""Team badge colours for the public site. Pure data + a contrast pick; no DB, no network.

The badge is the only place team colours appear. Keys are the canonical abbreviations from jobs.teams
(looked up through require_abbr). Text on a badge is white or near-black, whichever contrasts more with
the team colour."""
from __future__ import annotations

from jobs.teams import require_abbr

# official primary colours
TEAM_COLORS = {
    "ATL": "#E03A3E", "BOS": "#007A33", "BKN": "#000000", "CHA": "#00788C", "CHI": "#CE1141",
    "CLE": "#860038", "DAL": "#00538C", "DEN": "#0E2240", "DET": "#C8102E", "GSW": "#1D428A",
    "HOU": "#CE1141", "IND": "#002D62", "LAC": "#C8102E", "LAL": "#552583", "MEM": "#5D76A9",
    "MIA": "#98002E", "MIL": "#00471B", "MIN": "#0C2340", "NOP": "#0C2340", "NYK": "#006BB6",
    "OKC": "#007AC1", "ORL": "#0077C0", "PHI": "#006BB6", "PHX": "#1D1160", "POR": "#E03A3E",
    "SAC": "#5A2D81", "SAS": "#C4CED4", "TOR": "#CE1141", "UTA": "#002B5C", "WAS": "#002B5C",
}
LIGHT_TEXT = "#FFFFFF"
DARK_TEXT = "#050505"


def _lum(hex_: str) -> float:
    h = hex_.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4  # noqa: E731
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def badge_colors(abbr: str) -> tuple:
    """(background, text) for a team's badge; text is whichever of white / near-black contrasts more."""
    bg = TEAM_COLORS[require_abbr(abbr)]
    text = LIGHT_TEXT if contrast(LIGHT_TEXT, bg) >= contrast(DARK_TEXT, bg) else DARK_TEXT
    return bg, text
