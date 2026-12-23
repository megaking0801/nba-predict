"""English daily game (/en/), data only: the same engine and facts as guess.py, with English clues, US Eastern days and
its own order of answers. Also the practice puzzles: every team of the past seasons in the data."""
from __future__ import annotations

import datetime as dt
from collections import Counter
from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple

from jobs.score_features import OFF_MARKERS
from jobs.teams import require_abbr

from webui.public import guess
from webui.public.guess import SAMPLES, TEAMS, Facts, Puzzle, _foe, _hue, _km, _mix, _n, _playoffs, _winner
from webui.public.model import View
from webui.public.playoffs import ratings_now
from webui.public.standings import counts
from webui.public.stats import ET
from webui.public.team_meta import TEAM_META
from webui.public.usmap import CITY_XY, H, US, W, _path

EPOCH = dt.date(2026, 12, 23)       # puzzle number 1 (US Eastern date)

# abbreviation -> (home city, nickname)
NAMES = {
    "ATL": ("Atlanta", "Hawks"), "BKN": ("Brooklyn", "Nets"), "BOS": ("Boston", "Celtics"), "CHA": ("Charlotte", "Hornets"),
    "CHI": ("Chicago", "Bulls"), "CLE": ("Cleveland", "Cavaliers"), "DAL": ("Dallas", "Mavericks"), "DEN": ("Denver", "Nuggets"),
    "DET": ("Detroit", "Pistons"), "GSW": ("San Francisco", "Warriors"), "HOU": ("Houston", "Rockets"),
    "IND": ("Indianapolis", "Pacers"), "LAC": ("the Los Angeles area", "Clippers"), "LAL": ("Los Angeles", "Lakers"),
    "MEM": ("Memphis", "Grizzlies"), "MIA": ("Miami", "Heat"), "MIL": ("Milwaukee", "Bucks"), "MIN": ("Minneapolis", "Timberwolves"),
    "NOP": ("New Orleans", "Pelicans"), "NYK": ("New York", "Knicks"), "OKC": ("Oklahoma City", "Thunder"),
    "ORL": ("Orlando", "Magic"), "PHI": ("Philadelphia", "76ers"), "PHX": ("Phoenix", "Suns"), "POR": ("Portland", "Trail Blazers"),
    "SAC": ("Sacramento", "Kings"), "SAS": ("San Antonio", "Spurs"), "TOR": ("Toronto", "Raptors"),
    "UTA": ("Salt Lake City", "Jazz"), "WAS": ("Washington", "Wizards"),
}
CONF = {"東區": "East", "西區": "West"}
DIV = {"大西洋組": "Atlantic", "中央組": "Central", "東南組": "Southeast", "西北組": "Northwest", "太平洋組": "Pacific", "西南組": "Southwest"}
COLOUR = {"紅色": "red", "藍色": "blue", "綠色": "green", "紫色": "purple", "黑色": "black", "銀灰色": "silver"}
NAME_KIND = {
    "is an animal": ("ATL", "CHA", "CHI", "MEM", "MIL", "MIN", "NOP", "TOR"),
    "is a kind of person": ("BOS", "CLE", "GSW", "NYK", "PHI", "POR", "SAC", "WAS"),
    "is an object": ("BKN", "DEN", "DET", "HOU", "SAS"),
    "does not end in S": ("MIA", "OKC", "ORL", "UTA"),
}


def nickname(t: str) -> str:
    return NAMES[t][1]


def ordinal(n: int) -> str:
    return f"{n}{'th' if n % 100 in (11, 12, 13) else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def md(d: dt.date) -> str:
    return f"{d:%b} {d.day}"


def _wl(won: List[bool]) -> str:
    return _n(f"{sum(won)}-{len(won) - sum(won)}")


# ---------------------------------------------------------------- clues: facts, team -> safe HTML, or None when it says nothing
def close_games(f: Facts, t: str) -> Optional[str]:
    won = [a > b for a, b in f.scores(t) if abs(a - b) <= 5]
    return f"Record in games decided by 5 points or fewer: {_wl(won)}" if len(won) >= 3 else None


def biggest_win(f: Facts, t: str) -> Optional[str]:
    top = max(a - b for a, b in f.scores(t))
    return f"Biggest win of the season: by {_n(top)} points" if top > 1 else None


def biggest_loss(f: Facts, t: str) -> Optional[str]:
    top = max(b - a for a, b in f.scores(t))
    return f"Worst loss of the season: by {_n(top)} points" if top > 1 else None


def high_and_low(f: Facts, t: str) -> str:
    own = [a for a, _ in f.scores(t)]
    return f"Most points in a game: {_n(max(own))}. Fewest: {_n(min(own))}"


def second_nights(f: Facts, t: str) -> Optional[str]:
    gs, sc = f.games[t], f.scores(t)
    won = [sc[i][0] > sc[i][1] for i in range(1, len(gs)) if (gs[i].game_date_et - gs[i - 1].game_date_et).days == 1]
    return f"Record on the second night of back-to-backs: {_wl(won)}" if len(won) >= 2 else None


def points_rank(f: Facts, t: str) -> str:
    return f"{_n(ordinal(f.rank(lambda x: f.mean(x, 0), t)))} of 30 teams in points per game"


def allowed_rank(f: Facts, t: str) -> str:
    return f"{_n(ordinal(f.rank(lambda x: -f.mean(x, 1), t)))} of 30 teams in fewest points allowed"


def home_record(f: Facts, t: str) -> str:
    w, l = f.rows[t].home
    return f"Home record: {_n(f'{w}-{l}')}"


def away_record(f: Facts, t: str) -> str:
    w, l = f.rows[t].away
    return f"Road record: {_n(f'{w}-{l}')}"


def strength_rank(f: Facts, t: str) -> Optional[str]:
    if f.closed:
        return None
    return f"{_n(ordinal(f.rank(ratings_now(f.finals, season=f.season).get, t)))} of 30 teams in our power ratings"


def season_before(f: Facts, t: str) -> Optional[str]:
    past = f.past()
    gs = [g for g in f.finals if counts(g, past[-1]) and t in (require_abbr(g.home), require_abbr(g.away))] if past else []
    return f"Went {_wl([(g.margin > 0) == (require_abbr(g.home) == t) for g in gs])} in {past[-1]}" if len(gs) >= 60 else None


def playoff_years(f: Facts, t: str) -> Optional[str]:
    po = _playoffs(f)
    if len(po) < 5:
        return None
    n = sum(any(t in (require_abbr(g.home), require_abbr(g.away)) for g in gs) for gs in po.values())
    return (f"Made the playoffs in {_n(n)} of the previous {_n(len(po))} seasons" if n
            else f"Missed the playoffs in all of the previous {_n(len(po))} seasons")


def titles(f: Facts, t: str) -> Optional[str]:
    po = _playoffs(f)
    n = sum(_winner(gs[-1]) == t for gs in po.values())
    return f"Won {_n(n)} championship{'s' if n > 1 else ''} in the previous {_n(len(po))} seasons" if n and len(po) > 1 else None


def last_ten(f: Facts, t: str) -> str:
    won = [a > b for a, b in f.scores(t)[-10:]]
    tiles = "".join(f'<i class="{"w" if w else "l"}"></i>' for w in won)
    when = "Final 10 games of the regular season" if f.closed else "Last 10 games"
    said = ", ".join("win" if w else "loss" for w in won)
    return f'{when}: high is a win, low is a loss, latest on the right<span class="gs-w" role="img" aria-label="{said}">{tiles}</span>'


def streak(f: Facts, t: str) -> Optional[str]:
    n = f.rows[t].streak
    if f.closed or abs(n) < 3:
        return None
    return f"On a {_n(abs(n))}-game {'winning' if n > 0 else 'losing'} streak through {md(f.until)}"


def colour(f: Facts, t: str) -> str:
    return f'Main color: {COLOUR[_hue(t)]}<span class="gs-s" style="background:{SAMPLES[_hue(t)]}" aria-hidden="true"></span>'


def name_kind(f: Facts, t: str) -> Optional[str]:
    kind = next((k for k, ts in NAME_KIND.items() if t in ts), None)
    return f"The nickname {kind}" if kind else None


def _old_oakland(f: Facts, t: str) -> bool:
    return t == "GSW" and f.season < "2019-20"


def neighbour(f: Facts, t: str) -> Optional[str]:
    if _old_oakland(f, t):
        return None
    km = min(_km(t, x) for x in TEAMS if x != t)
    return f"The nearest other team is about {_n(round(km * 0.06214) * 10)} miles away" if km >= 30 else "Another team plays in the same metro area"


def record(f: Facts, t: str) -> str:
    return f"Record: {_n(f'{f.rows[t].w}-{f.rows[t].l}')}"


def last_game(f: Facts, t: str) -> str:
    g, (a, b) = f.games[t][-1], f.scores(t)[-1]
    where = "at home" if require_abbr(g.home) == t else "on the road"
    return f"{md(g.game_date_et)}: {'beat' if a > b else 'lost to'} the {nickname(_foe(g, t))} {_n(f'{a}-{b}')} {where}"


def head_to_head(f: Facts, t: str) -> Optional[str]:
    met = Counter(_foe(g, t) for g in f.games[t])
    foe = sorted(met, key=lambda x: (-met[x], _mix(f"{f.day} {x}")))[0]
    won = [a > b for g, (a, b) in zip(f.games[t], f.scores(t)) if _foe(g, t) == foe]
    return f"{_wl(won)} against the {nickname(foe)}" if len(won) >= 2 else None


def division(f: Facts, t: str) -> str:
    return f"Plays in the {CONF[TEAM_META[t][0]]}, {DIV[TEAM_META[t][1]]} Division"


def on_the_map(f: Facts, t: str) -> str:
    x, y = CITY_XY[t]
    return (f'Home is here<svg class="gs-m" viewBox="0 0 {W} {H}" role="img" aria-label="Map: {DIV[TEAM_META[t][1]]} Division, '
            f'{CONF[TEAM_META[t][0]]}"><path d="{_path(US)}"/><circle cx="{x:.0f}" cy="{y:.0f}" r="20"/></svg>')


def next_game(f: Facts, t: str) -> Optional[str]:
    if f.closed:
        return None
    ahead = [g for g in f.v.season_games if g.season_type == "regular" and t in (require_abbr(g.home), require_abbr(g.away)) and g.tipoff_utc
             and g.game_date_et >= f.day and not any(m in (g.status_raw or "").lower() for m in OFF_MARKERS)]
    if not ahead:
        return None
    g = min(ahead, key=lambda g: (g.tipoff_utc, g.bdl_id))
    tip = g.tipoff_utc.astimezone(ET)
    where = "home against" if require_abbr(g.home) == t else "away at"
    return f"First game from {md(f.day)} on: {md(g.game_date_et)}, {tip.hour % 12 or 12}:{tip:%M} {tip:%p} ET, {where} the {nickname(_foe(g, t))}"


def city(f: Facts, t: str) -> str:
    return f"Plays its home games in {'Oakland' if _old_oakland(f, t) else NAMES[t][0]}"


def rivals(f: Facts, t: str) -> str:
    same = [nickname(x) for x in TEAMS if x != t and TEAM_META[x][:2] == TEAM_META[t][:2]]
    return f"In the same division: {', '.join(same)}"


def first_letter(f: Facts, t: str) -> str:
    name = nickname(t).replace(" ", "")
    return f"The nickname has {_n(len(name))} characters and starts with {_n(name[0])}"


LEVELS: List[List[Tuple[str, Callable[[Facts, str], Optional[str]]]]] = [
    [("margin", close_games), ("schedule", second_nights), ("margin", biggest_win), ("points", high_and_low), ("margin", biggest_loss)],
    [("history", playoff_years), ("points", points_rank), ("record", home_record), ("history", season_before), ("strength", strength_rank),
     ("points", allowed_rank), ("record", away_record)],
    [("look", colour), ("form", last_ten), ("place", neighbour), ("name", name_kind), ("history", titles), ("form", streak)],
    [("rival", head_to_head), ("place", on_the_map), ("record", record), ("form", last_game), ("place", division)],
    [("next", next_game), ("place", city), ("name", first_letter), ("group", rivals)],
]
# practice: no map (the outline would be repeated in every puzzle of the file)
PRACTICE_LEVELS = [[x for x in kinds if x[1] is not on_the_map] for kinds in LEVELS]


# ---------------------------------------------------------------- puzzles
def puzzle(v: View, day: dt.date) -> Optional[Puzzle]:
    """day: US Eastern date. The clues use games up to two days earlier, all final well before that day starts."""
    n = (day - EPOCH).days + 1
    if n < 1:
        return None
    seasons = sorted({g.season for g in v.all_final if g.season <= v.current_season} | {v.current_season}, reverse=True)
    for season in seasons[:2]:
        f = Facts(v, day, season)
        if f.ready:
            t = guess.answer(n, "five clues")
            return Puzzle(day, n, t, season, f.until, guess.clues(f, t, n, LEVELS))
    return None


@dataclass(frozen=True)
class Practice:
    season: str
    answer: str
    clues: Tuple[str, ...]


FULL_SEASON = 1000                  # games; the first season in the data may be partial
SKIPPED = ("2019-20",)              # finished on one neutral court: home and road records mean little


def practice(v: View) -> List[Practice]:
    """Every team of every full past season, in an order that looks random but is the same in every build."""
    out = []
    for season in sorted({g.season for g in v.all_final if g.season < v.current_season}):
        days = [g.game_date_et for g in v.all_final if counts(g, season)]
        if len(days) < FULL_SEASON or season in SKIPPED:
            continue
        f = Facts(v, max(days) + dt.timedelta(days=2), season)
        for k, t in enumerate(TEAMS):
            if (t, season) != ("TOR", "2020-21"):                      # played its home games in Tampa
                out.append(Practice(season, t, guess.clues(f, t, k + int(season[:4]), PRACTICE_LEVELS)))
    return sorted(out, key=lambda p: _mix(f"practice {p.season} {p.answer}"))
