"""Static team facts for the home-page team map: conference, division and home city, keyed by the canonical
abbreviation from jobs.teams (tests/test_public_usmap.py checks the keys match). Pure data."""
from __future__ import annotations

from typing import Dict, List, Tuple

EAST, WEST = "東區", "西區"

# (conference, division, home city); names in Traditional Chinese
TEAM_META: Dict[str, Tuple[str, str, str]] = {
    "ATL": (EAST, "東南組", "亞特蘭大"), "BOS": (EAST, "大西洋組", "波士頓"), "BKN": (EAST, "大西洋組", "紐約布魯克林"),
    "CHA": (EAST, "東南組", "夏洛特"), "CHI": (EAST, "中央組", "芝加哥"), "CLE": (EAST, "中央組", "克里夫蘭"),
    "DAL": (WEST, "西南組", "達拉斯"), "DEN": (WEST, "西北組", "丹佛"), "DET": (EAST, "中央組", "底特律"),
    "GSW": (WEST, "太平洋組", "舊金山"), "HOU": (WEST, "西南組", "休士頓"), "IND": (EAST, "中央組", "印第安納波利斯"),
    "LAC": (WEST, "太平洋組", "洛杉磯"), "LAL": (WEST, "太平洋組", "洛杉磯"), "MEM": (WEST, "西南組", "曼菲斯"),
    "MIA": (EAST, "東南組", "邁阿密"), "MIL": (EAST, "中央組", "密爾瓦基"), "MIN": (WEST, "西北組", "明尼亞波利斯"),
    "NOP": (WEST, "西南組", "紐奧良"), "NYK": (EAST, "大西洋組", "紐約"), "OKC": (WEST, "西北組", "奧克拉荷馬市"),
    "ORL": (EAST, "東南組", "奧蘭多"), "PHI": (EAST, "大西洋組", "費城"), "PHX": (WEST, "太平洋組", "鳳凰城"),
    "POR": (WEST, "西北組", "波特蘭"), "SAC": (WEST, "太平洋組", "沙加緬度"), "SAS": (WEST, "西南組", "聖安東尼奧"),
    "TOR": (EAST, "大西洋組", "多倫多"), "UTA": (WEST, "西北組", "鹽湖城"), "WAS": (EAST, "東南組", "華盛頓"),
}

# conference -> divisions (display order) -> team abbreviations (alphabetical)
LAYOUT: List[Tuple[str, List[Tuple[str, List[str]]]]] = [
    (conf, [(div, sorted(a for a, m in TEAM_META.items() if m[0] == conf and m[1] == div))
            for div in divs])
    for conf, divs in ((EAST, ("大西洋組", "中央組", "東南組")), (WEST, ("西北組", "太平洋組", "西南組")))
]
