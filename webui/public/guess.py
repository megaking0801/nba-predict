"""Daily guess-the-team puzzle (data only): one team a day and five clues, from vague to nearly giving it away.
Pure: View + Taipei date -> Puzzle, no DB. The same day gives the same puzzle in every build: the answer comes from the
date, and the clues use only games up to two ET days earlier, which are all final when that day starts in Taiwan.
One exception: next_game reads the schedule, so a game postponed during the day can change that clue."""
from __future__ import annotations

import datetime as dt
import hashlib
import math
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple

from jobs.score_features import OFF_MARKERS
from jobs.teams import require_abbr

from webui.public import site
from webui.public.model import Game, View
from webui.public.playoffs import ratings_now
from webui.public.render import badge_colors, esc, team_name
from webui.public.schedule import taipei_day
from webui.public.standings import Row, counts, standings
from webui.public.stats import taipei
from webui.public.team_meta import TEAM_META
from webui.public.usmap import CITY_XY, H, LL, US, W, _path

EPOCH = dt.date(2026, 12, 24)       # puzzle number 1 (Taipei date)
TRIES = 5
MIN_GAMES = 10                      # every team needs this many games, or the clues use the season before
APART = 10                          # a team does not come back within this many days
TEAMS = sorted(TEAM_META)

# what the Chinese team name means; names that fit no group have no such clue
NAME_KIND = {
    "是一種動物": ("ATL", "CHA", "CHI", "MEM", "MIL", "MIN", "NOP", "TOR"),
    "是一種人": ("CLE", "DAL", "GSW", "LAL", "PHI", "POR", "SAC", "WAS"),
    "是一樣東西": ("BKN", "DEN", "DET", "HOU", "LAC", "SAS"),
    "是音譯": ("BOS", "NYK"),
    "和天空有關": ("OKC", "PHX"),
}


@dataclass(frozen=True)
class Puzzle:
    day: dt.date
    number: int
    answer: str
    season: str
    until: dt.date                  # ET date of the last game used
    clues: Tuple[str, ...]          # safe HTML


# ---------------------------------------------------------------- answer
def _mix(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def answer(number: int, salt: str = "guess") -> str:
    """Every team once in 30 days; the order changes each round and nobody returns within APART days.
    salt: another game gets another order."""
    order: List[str] = []
    for c in range((number - 1) // 30 + 1):
        base = sorted(TEAMS, key=lambda t: _mix(f"{salt} {c} {t}"))
        late = set(order[-APART:])
        first = [t for t in base if t not in late][:APART]
        order = first + [t for t in base if t not in first]
    return order[(number - 1) % 30]


# ---------------------------------------------------------------- facts of one day
class Facts:
    """Everything the clues of one day may use, for all 30 teams."""

    def __init__(self, v: View, day: dt.date, season: str):
        self.v, self.day, self.season = v, day, season
        self.po: Optional[Dict[str, List[Game]]] = None          # filled by _playoffs
        cutoff = day - dt.timedelta(days=2)
        self.finals = [g for g in v.all_final if g.game_date_et <= cutoff]
        self.games: Dict[str, List[Game]] = {t: [] for t in TEAMS}
        for g in sorted((g for g in self.finals if counts(g, season)), key=lambda g: (g.game_date_et, g.bdl_id)):
            self.games[require_abbr(g.home)].append(g)
            self.games[require_abbr(g.away)].append(g)
        # the regular season of the clues is over: nothing may be said about "now"
        self.closed = season != v.current_season or any(g.season == season and g.season_type != "regular" for g in self.finals)
        self.until = max((gs[-1].game_date_et for gs in self.games.values() if gs), default=cutoff)
        self.rows: Dict[str, Row] = {r.abbr: r for rs in standings(self.finals, season, {}).values() for r in rs}

    @property
    def ready(self) -> bool:
        return min(len(gs) for gs in self.games.values()) >= MIN_GAMES

    def scores(self, t: str) -> List[Tuple[int, int]]:
        """(own, other) points of each game, oldest first."""
        return [(g.home_score, g.away_score) if require_abbr(g.home) == t else (g.away_score, g.home_score)
                for g in self.games[t]]

    def rank(self, value: Callable[[str], float], t: str) -> int:
        """1 = highest; ties share the better rank."""
        mine = value(t)
        return 1 + sum(value(x) > mine for x in TEAMS)

    def mean(self, t: str, side: int) -> float:
        sc = self.scores(t)
        return sum(s[side] for s in sc) / len(sc)

    def past(self) -> List[str]:
        return sorted({g.season for g in self.finals if g.season < self.season})


def _wl(won: List[bool]) -> str:
    return f'<b class="n">{sum(won)}</b> 勝 <b class="n">{len(won) - sum(won)}</b> 敗'


def _n(x) -> str:
    return f'<b class="n">{x}</b>'


def _foe(g: Game, t: str) -> str:
    return require_abbr(g.away) if require_abbr(g.home) == t else require_abbr(g.home)


def _date(d: dt.date) -> str:
    return f"{d.month}/{d.day}（{site.WEEKDAYS_ZH[d.weekday()]}）"


# ---------------------------------------------------------------- clues: facts, team -> safe HTML, or None when it says nothing
def close_games(f: Facts, t: str) -> Optional[str]:
    won = [a > b for a, b in f.scores(t) if abs(a - b) <= 5]
    return f"分差 5 分以內的比賽，{_wl(won)}" if len(won) >= 3 else None


def biggest_win(f: Facts, t: str) -> Optional[str]:
    top = max(a - b for a, b in f.scores(t))
    return f"贏最多的一場，贏了 {_n(top)} 分" if top > 0 else None


def biggest_loss(f: Facts, t: str) -> Optional[str]:
    top = max(b - a for a, b in f.scores(t))
    return f"輸最多的一場，輸了 {_n(top)} 分" if top > 0 else None


def high_and_low(f: Facts, t: str) -> str:
    own = [a for a, _ in f.scores(t)]
    return f"單場最多拿 {_n(max(own))} 分，最少只拿 {_n(min(own))} 分"


def second_nights(f: Facts, t: str) -> Optional[str]:
    gs, sc = f.games[t], f.scores(t)
    won = [sc[i][0] > sc[i][1] for i in range(1, len(gs)) if (gs[i].game_date_et - gs[i - 1].game_date_et).days == 1]
    return f"連兩天比賽的第二天，{_wl(won)}" if len(won) >= 2 else None


def points_rank(f: Facts, t: str) -> str:
    return f"平均得分在 30 隊中第 {_n(f.rank(lambda x: f.mean(x, 0), t))} 多"


def allowed_rank(f: Facts, t: str) -> str:
    return f"平均失分在 30 隊中第 {_n(f.rank(lambda x: -f.mean(x, 1), t))} 少"


def home_record(f: Facts, t: str) -> str:
    w, l = f.rows[t].home
    return f"主場 {_n(w)} 勝 {_n(l)} 敗"


def away_record(f: Facts, t: str) -> str:
    w, l = f.rows[t].away
    return f"客場 {_n(w)} 勝 {_n(l)} 敗"


def strength_rank(f: Facts, t: str) -> Optional[str]:
    if f.closed:                    # the ratings would include games the page says it does not use
        return None
    elo = ratings_now(f.finals, season=f.season)
    return f"本站的實力評分在 30 隊中第 {_n(f.rank(elo.get, t))} 高"


def season_before(f: Facts, t: str) -> Optional[str]:
    past = f.past()
    gs = [g for g in f.finals if counts(g, past[-1]) and t in (require_abbr(g.home), require_abbr(g.away))] if past else []
    return f"{past[-1]} 球季 {_wl([(g.margin > 0) == (require_abbr(g.home) == t) for g in gs])}" if len(gs) >= 60 else None


def _winner(g: Game) -> str:
    return require_abbr(g.home if g.margin > 0 else g.away)


def _playoffs(f: Facts) -> Dict[str, List[Game]]:
    """Seasons whose playoffs are complete in the data (an East team against a West team, four wins), oldest game first."""
    if f.po is None:
        f.po = _complete_playoffs(f)
    return f.po


def _complete_playoffs(f: Facts) -> Dict[str, List[Game]]:
    by: Dict[str, List[Game]] = defaultdict(list)
    for g in f.finals:
        if g.season_type == "playoffs" and g.margin is not None:
            by[g.season].append(g)
    out = {}
    for s, gs in by.items():
        gs = sorted(gs, key=lambda g: (g.game_date_et, g.bdl_id))
        pair = {require_abbr(gs[-1].home), require_abbr(gs[-1].away)}
        champion = _winner(gs[-1])
        wins = sum(_winner(g) == champion for g in gs if {require_abbr(g.home), require_abbr(g.away)} == pair)
        if len(gs) >= 60 and len({TEAM_META[t][0] for t in pair}) == 2 and wins == 4:
            out[s] = gs
    return out


def playoff_years(f: Facts, t: str) -> Optional[str]:
    po = _playoffs(f)
    if len(po) < 5:
        return None
    n = sum(any(t in (require_abbr(g.home), require_abbr(g.away)) for g in gs) for gs in po.values())
    return f"最近 {_n(len(po))} 季，打進季後賽 {_n(n)} 次" if n else f"最近 {_n(len(po))} 季都沒打進季後賽"


def titles(f: Facts, t: str) -> Optional[str]:
    po = _playoffs(f)
    n = sum(_winner(gs[-1]) == t for gs in po.values())
    return f"最近 {_n(len(po))} 季，拿過 {_n(n)} 次總冠軍" if n else None


def last_ten(f: Facts, t: str) -> str:
    won = [a > b for a, b in f.scores(t)[-10:]]
    said = "、".join("勝" if w else "敗" for w in won)
    tiles = "".join(f'<i class="{"w" if w else "l"}"></i>' for w in won)
    when = "例行賽最後" if f.closed else "近"
    return f'{when} 10 場，高的贏、低的輸，最右邊最近<span class="gs-w" role="img" aria-label="{said}">{tiles}</span>'


def streak(f: Facts, t: str) -> Optional[str]:
    n = f.rows[t].streak
    if f.closed or abs(n) < 3:
        return None
    return f"計至 {f.until.month}/{f.until.day}（美東），{_n(abs(n))} 連{'勝' if n > 0 else '敗'}"


SAMPLES = {"紅色": "#D22630", "藍色": "#2458B8", "綠色": "#0B7A3E", "紫色": "#6A35A0", "黑色": "#141414", "銀灰色": "#B4BCC2"}


def _hue(t: str) -> str:
    r, g, b = (int(badge_colors(t)[0][i:i + 2], 16) / 255 for i in (1, 3, 5))
    top, low = max(r, g, b), min(r, g, b)
    if top - low < 0.1:
        return "黑色" if top < 0.3 else "銀灰色"
    if top == r:
        return "紫色" if b - g > 0.5 * (top - low) else "紅色"
    if top == g:
        return "綠色"
    return "紫色" if r - g > 0.15 * (top - low) else "藍色"


def colour(f: Facts, t: str) -> str:
    """One sample per colour word: the exact team colour would match a single button of the picker."""
    return f'代表色是{_hue(t)}<span class="gs-s" style="background:{SAMPLES[_hue(t)]}" aria-hidden="true"></span>'


def name_kind(f: Facts, t: str) -> Optional[str]:
    kind = next((k for k, ts in NAME_KIND.items() if t in ts), None)
    return f"中文隊名{kind}" if kind else None


def _km(a: str, b: str) -> int:
    (p, q), (r, s) = (tuple(math.radians(x) for x in LL[t]) for t in (a, b))
    h = math.sin((r - p) / 2) ** 2 + math.cos(p) * math.cos(r) * math.sin((s - q) / 2) ** 2
    return round(12742 * math.asin(math.sqrt(h)))


def neighbour(f: Facts, t: str) -> str:
    km = min(_km(t, x) for x in TEAMS if x != t)
    return f"離最近的另一隊約 {_n(round(km, -1))} 公里" if km >= 30 else "同一個城市還有另一隊"


def record(f: Facts, t: str) -> str:
    return f"戰績 {_n(f.rows[t].w)} 勝 {_n(f.rows[t].l)} 敗"


def last_game(f: Facts, t: str) -> str:
    g, (a, b) = f.games[t][-1], f.scores(t)[-1]
    side = "主場" if require_abbr(g.home) == t else "客場"
    return f"台灣時間 {_date(taipei_day(g))}{side}{'贏' if a > b else '輸'}{esc(team_name(_foe(g, t)))}，{_n(f'{a}–{b}')}"


def head_to_head(f: Facts, t: str) -> Optional[str]:
    met = Counter(_foe(g, t) for g in f.games[t])
    foe = sorted(met, key=lambda x: (-met[x], _mix(f"{f.day} {x}")))[0]
    won = [a > b for g, (a, b) in zip(f.games[t], f.scores(t)) if _foe(g, t) == foe]
    return f"對{esc(team_name(foe))} {_wl(won)}" if len(won) >= 2 else None


def division(f: Facts, t: str) -> str:
    return f"在{TEAM_META[t][0]}{TEAM_META[t][1]}"


def on_the_map(f: Facts, t: str) -> str:
    x, y = CITY_XY[t]
    return (f'主場在這裡<svg class="gs-m" viewBox="0 0 {W} {H}" role="img" aria-label="地圖上的位置，在{TEAM_META[t][0]}'
            f'{TEAM_META[t][1]}"><path d="{_path(US)}"/><circle cx="{x:.0f}" cy="{y:.0f}" r="20"/></svg>')


def next_game(f: Facts, t: str) -> Optional[str]:
    if f.closed:
        return None
    ahead = [g for g in f.v.season_games if g.season_type == "regular" and t in (require_abbr(g.home), require_abbr(g.away)) and g.tipoff_utc
             and taipei_day(g) >= f.day and not any(m in (g.status_raw or "").lower() for m in OFF_MARKERS)]
    if not ahead:
        return None
    g = min(ahead, key=lambda g: (g.tipoff_utc, g.bdl_id))
    side = "主場" if require_abbr(g.home) == t else "客場"
    return f"{f.day.month}/{f.day.day} 起第一場：{_date(taipei_day(g))}{taipei(g.tipoff_utc):%H:%M} {side}打{esc(team_name(_foe(g, t)))}"


def city(f: Facts, t: str) -> str:
    return f"主場在{TEAM_META[t][2]}"


def rivals(f: Facts, t: str) -> str:
    same = [x for x in TEAMS if x != t and TEAM_META[x][:2] == TEAM_META[t][:2]]
    return f"同組的其他 4 隊：{'、'.join(esc(team_name(x)) for x in same)}"


def first_character(f: Facts, t: str) -> str:
    name = team_name(t)
    return f"中文隊名 {_n(len(name))} 個字，第一個是「{esc(name[0])}」"


# level -> (topic, clue); one clue per level, never two of the same topic on one day
LEVELS: List[List[Tuple[str, Callable[[Facts, str], Optional[str]]]]] = [
    [("比分", close_games), ("賽程", second_nights), ("比分", biggest_win), ("得分", high_and_low), ("比分", biggest_loss)],
    [("歷史", playoff_years), ("得分", points_rank), ("戰績", home_record), ("歷史", season_before), ("實力", strength_rank),
     ("得分", allowed_rank), ("戰績", away_record)],
    [("外觀", colour), ("近況", last_ten), ("地點", neighbour), ("隊名", name_kind), ("歷史", titles), ("近況", streak)],
    [("對戰", head_to_head), ("地點", on_the_map), ("戰績", record), ("近況", last_game), ("地點", division)],
    [("下一場", next_game), ("地點", city), ("隊名", first_character), ("同組", rivals)],
]


def clues(f: Facts, t: str, number: int, levels=None) -> Tuple[str, ...]:
    """Walk each level's list from a start that moves every day, so the kinds of clue change from day to day."""
    out: List[str] = []
    used = set()
    for kinds in levels or LEVELS:
        turn = [kinds[(number + i) % len(kinds)] for i in range(len(kinds))]
        for topic, fn in turn:
            html = fn(f, t) if topic not in used else None
            if html:
                used.add(topic)
                out.append(html)
                break
    if len(out) != TRIES:
        raise ValueError(f"guess: only {len(out)} clues for {t}")
    return tuple(out)


# ---------------------------------------------------------------- puzzles
def number_of(day: dt.date) -> int:
    return (day - EPOCH).days + 1


def puzzle(v: View, day: dt.date) -> Optional[Puzzle]:
    """None before the first puzzle, or while no season has enough games."""
    n = number_of(day)
    if n < 1:
        return None
    seasons = sorted({g.season for g in v.all_final if g.season <= v.current_season} | {v.current_season}, reverse=True)
    for season in seasons[:2]:
        f = Facts(v, day, season)
        if f.ready:
            t = answer(n)
            return Puzzle(day, n, t, season, f.until, clues(f, t, n))
    return None
