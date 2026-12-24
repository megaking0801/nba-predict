# Throwaway playable concept: draft five stars, then beat real team seasons one by one until you lose. Not part of the site.
# scripts/run.sh scripts.game_prototypes.make_run  -> data_local/game_prototypes/run-g.html and phone-run.html (390 px frame)
# Needs no DB and no network while data/game_run/run-data.json.gz exists; delete that file to recompute cards and opponents.
# Stars: All-NBA, All-Defensive, MVP, Finals MVP and DPOY lists and career tables on Wikipedia (CC BY-SA 4.0). Opponents: bdl_games, read-only.
import collections, datetime as dt, gzip, json, math, re, statistics as st, urllib.parse, urllib.request
from pathlib import Path

from scripts.game_prototypes import run_stats

HERE = Path(__file__).parent
OUT = Path("data_local/game_prototypes")
CACHE = Path("data/game_run/run-data.json.gz")
SINCE = 1979  # keep a card when its last selection is 1979-80 or later (stars people still know)

# points a team scored per game in that decade, relative to the 1990s (rounded by hand); 20 points were worth more in a slow era
PACE = {1970: 1.07, 1980: 1.08, 1990: 1.0, 2000: .96, 2010: 1.02, 2020: 1.13}

# nickname on Wikipedia -> (Chinese name, jersey colour, lettering colour, trim, current abbreviation or None)
TEAMS = {
    "Lakers": ("湖人", "#552583", "#FDB927", "#FDB927", "LAL"), "Celtics": ("塞爾提克", "#007A33", "#FFFFFF", "#BA9653", "BOS"),
    "Bulls": ("公牛", "#CE1141", "#FFFFFF", "#111111", "CHI"), "76ers": ("76人", "#006BB6", "#FFFFFF", "#ED174C", "PHI"),
    "Pistons": ("活塞", "#1D42BA", "#FFFFFF", "#C8102E", "DET"), "Bucks": ("公鹿", "#00471B", "#EEE1C6", "#EEE1C6", "MIL"),
    "Spurs": ("馬刺", "#1B1D1F", "#C4CED4", "#C4CED4", "SAS"), "Rockets": ("火箭", "#CE1141", "#FFFFFF", "#C4CED4", "HOU"),
    "Jazz": ("爵士", "#3B2A7A", "#FFFFFF", "#F9A01B", "UTA"), "Suns": ("太陽", "#1D1160", "#F9A01B", "#E56020", "PHX"),
    "SuperSonics": ("超音速", "#00653A", "#FFC200", "#FFC200", None), "Thunder": ("雷霆", "#007AC1", "#FFFFFF", "#EF3B24", "OKC"),
    "Trail Blazers": ("拓荒者", "#17181A", "#FFFFFF", "#E03A3E", "POR"), "Warriors": ("勇士", "#1D428A", "#FFC72C", "#FFC72C", "GSW"),
    "Kings": ("國王", "#5A2D81", "#FFFFFF", "#8D949B", "SAC"), "Clippers": ("快艇", "#C8102E", "#FFFFFF", "#1D428A", "LAC"),
    "Knicks": ("尼克", "#006BB6", "#F58426", "#F58426", "NYK"), "Nets": ("籃網", "#1A1A1A", "#FFFFFF", "#8D949B", "BKN"),
    "Bullets": ("子彈", "#C8102E", "#FFFFFF", "#002B5C", None), "Wizards": ("巫師", "#002B5C", "#FFFFFF", "#E31837", "WAS"),
    "Magic": ("魔術", "#0077C0", "#FFFFFF", "#111111", "ORL"), "Heat": ("熱火", "#98002E", "#FFFFFF", "#F9A01B", "MIA"),
    "Hornets": ("黃蜂", "#00788C", "#FFFFFF", "#3B2A7A", "CHA"), "Bobcats": ("山貓", "#F26532", "#FFFFFF", "#2E5A8B", None),
    "Pelicans": ("鵜鶘", "#0C2340", "#C8A86B", "#C8102E", "NOP"), "Raptors": ("暴龍", "#CE1141", "#FFFFFF", "#111111", "TOR"),
    "Mavericks": ("獨行俠", "#00538C", "#FFFFFF", "#B8C4CA", "DAL"), "Nuggets": ("金塊", "#0E2240", "#FEC524", "#FEC524", "DEN"),
    "Timberwolves": ("灰狼", "#0C2340", "#FFFFFF", "#78BE20", "MIN"), "Grizzlies": ("灰熊", "#5D76A9", "#FFFFFF", "#12173F", "MEM"),
    "Pacers": ("溜馬", "#002D62", "#FDBB30", "#FDBB30", "IND"), "Cavaliers": ("騎士", "#6F263D", "#FFB81C", "#FFB81C", "CLE"),
    "Hawks": ("老鷹", "#C8102E", "#FFFFFF", "#FDB927", "ATL"), "Braves": ("勇敢者", "#F58426", "#111111", "#111111", None),
}


def nick(team):
    return next((n for n in TEAMS if team.endswith(n)), None)


def wikitext(page):
    q = urllib.parse.urlencode({"action": "parse", "page": page, "prop": "wikitext", "format": "json", "formatversion": 2, "redirects": 1})
    req = urllib.request.Request("https://en.wikipedia.org/w/api.php?" + q, headers={"User-Agent": "nba-game-prototype/0.1"})
    text = json.load(urllib.request.urlopen(req, timeout=30))["parse"]["wikitext"]
    text = re.sub(r"<ref[^>/]*/>|<ref[^>]*>.*?</ref>", "", text, flags=re.S)  # footnotes link to newspapers, national teams...
    return strip_templates(text, ("efn", "#tag:ref", "refn", "cite"))


def strip_templates(text, names):
    """Drop {{name ...}} with everything nested inside it."""
    out, i = [], 0
    while i < len(text):
        if text.startswith("{{", i) and text[i + 2:i + 12].lstrip().lower().startswith(names):
            depth = 0
            while i < len(text):
                if text.startswith("{{", i): depth, i = depth + 1, i + 2
                elif text.startswith("}}", i): depth, i = depth - 1, i + 2
                else: i += 1
                if not depth: break
        else:
            out.append(text[i]); i += 1
    return "".join(out)


LINK = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|([^\]]+))?\]\]")
TITLE = {}  # player -> page title, which can carry a disambiguator: "David Lee (basketball)"


def plain(s):
    n = re.sub(r" \(.*\)$", "", s).strip()
    if n not in TITLE or len(s) > len(TITLE[n]):
        TITLE[n] = s.strip()
    return n



def selections(page):
    """[(season start year, tier 1-3, player, team nickname)] of an All-NBA / All-Defensive page"""
    parts, out = re.split(r"\{\{nbay\|(\d{4})", wikitext(page)), []
    for y, body in zip(parts[1::2], parts[2::2]):
        for row in re.split(r"\n\|-", body.split("\n|}")[0]):
            links = [(plain(a), b or a) for a, b in LINK.findall(row)]
            tier = 0
            for (a, _), (_, b) in zip(links, links[1:]):
                if nick(b) and not nick(a) and "Basketball positions" not in a:
                    tier += 1
                    out.append((int(y), min(tier, 3), a, nick(b)))
    return out


def award(page, key, shift):
    """[(season start year, player, team nickname)]"""
    parts, out = re.split(key, wikitext(page)), []
    for y, body in zip(parts[1::2], parts[2::2]):
        m = re.search(r"\{\{sortname\|([^|}]+)\|([^|}]+)", body)
        team = next((nick(b or a) for a, b in LINK.findall(body[:1500]) if nick(b or a)), None)
        if m and team:
            out.append((int(y) - shift, f"{m[1]} {m[2]}", team))
    return out


def grade(tiers, awards, base, step, top, scale):
    """Rating from selections per tier (best first) and individual awards; saturates below base[0] + top."""
    best = next(i for i, n in enumerate(tiers) if n)
    extra = sum(n * w for n, w in zip(tiers, step)) - step[best] + 5 * awards
    return round(base[best] + top * (1 - math.exp(-extra / scale)))


def attack(x, decade):
    """rating from real averages: points plus assists, flatter above a star's level"""
    v = (x["p"] + 1.2 * (x["a"] or 0)) / PACE[decade]
    return 44 + 1.35 * min(v, 30) + .9 * max(0, v - 30)


def defend(x):
    val = lambda k, d: d if x[k] is None else x[k]  # blocks and steals were not counted before 1973-74
    return 54 + 5 * val("b", .3) + 4.5 * val("s", .7) + .5 * max(0, val("r", 4) - 4)


def stars():
    sel, dfs = selections("All-NBA Team"), selections("NBA All-Defensive Team")
    prizes = {"m": award("NBA Most Valuable Player Award", r"\{\{nbay\|(\d{4})(?:\|trunc=y)?\}\}", 0),
              "f": award("NBA Finals Most Valuable Player Award", r"\[\[(\d{4}) NBA Finals\|\d{4}\]\]", 1),
              "d": award("NBA Defensive Player of the Year Award", r"\{\{nbay\|(\d{4})(?:\|trunc=y)?\}\}", 0)}
    by = collections.defaultdict(lambda: {"o": [0, 0, 0], "e": [0, 0], "m": 0, "f": 0, "d": 0, "y": []})
    for key, rows, cap in (("o", sel, 3), ("e", dfs, 2)):
        for y, tier, p, tm in rows:
            by[p, tm, y // 10 * 10][key][min(tier, cap) - 1] += 1
            by[p, tm, y // 10 * 10]["y"].append(y)
    for name, rows in prizes.items():
        for y, p, tm in rows:
            if (p, tm, y // 10 * 10) in by:
                by[p, tm, y // 10 * 10][name] += 1
    # one card per player, team and decade: Kobe of the 2000s and Kobe of the 2010s are different cards
    cards, known = [], {p for (p, _, _), h in by.items() if sum(h["o"]) and max(h["y"]) >= SINCE}
    last = collections.defaultdict(int)
    for (p, _, _), h in by.items():
        last[p] = max(last[p], *h["y"])
    for (p, tm, dec), h in by.items():
        # one All-Defensive pick is enough only for somebody who made an All-NBA team elsewhere (Rodman's Bulls year)
        if last[p] < SINCE or dec < 1970 or (not sum(h["o"]) and sum(h["e"]) < (1 if p in known else 2)):
            continue
        cards.append(dict(n=p, t=tm, d=dec, w=TITLE[p], h=[sum(h["o"]) + sum(h["e"]), h["m"], h["f"], h["d"]],
                          o=grade(h["o"], h["m"] + h["f"], (80, 72, 66), (3, 2, 1), 19, 14) if sum(h["o"]) else 0,
                          e=grade(h["e"], h["d"], (83, 76), (2, 1), 16, 9) if sum(h["e"]) else 0))
    text = run_stats.pages({c["w"] for c in cards})
    table = {t: run_stats.seasons(x) for t, x in text.items()}
    for c in cards:
        x = run_stats.averages(table.get(c["w"], []), nick, c["t"], c["d"])
        if not x:
            raise SystemExit(f"no career table row for {c['n']}, {c['t']}, {c['d']}s")
        a, b = attack(x, c["d"]), defend(x)
        c["g"] = int(c["o"] >= 95)  # legend: several first teams and MVPs in that decade
        # Awards and averages count half each, within limits: an award never makes a scorer worse than his averages (-3),
        # and a defender's All-NBA team does not turn him into a scorer (+7). A defensive award beats what box scores show.
        c["o"] = round(max(a - 3, min((c["o"] + a) / 2, a + 7)) if c["o"] else min(a - 3, 81))
        c["e"] = round(max(c["e"], min(b, 84)) if c["e"] else min(b, 78))
        c["x"] = x
    cards.sort(key=lambda x: (-x["o"] - x["e"], x["n"]))
    print(len(sel), "All-NBA;", len(dfs), "All-Defensive;", {k: len(v) for k, v in prizes.items()}, len(cards), "cards;", len({c["n"] for c in cards}), "players")
    return cards, sel


def opponents(sel):
    from webui.public import build
    from webui.public.guess import TEAMS as ABBR, Facts
    from webui.public.render import team_name
    from webui.public.standings import counts
    con = build.connect_readonly()
    v = build.load_view(build.make_run(con), dt.datetime.now(dt.timezone.utc))
    con.close()
    star = collections.defaultdict(list)
    for y, tier, p, tm in sel:
        star[y, TEAMS[tm][4]].append((tier, p))
    out = []
    for s in sorted({g.season for g in v.all_final if g.season < v.current_season}):
        days = [g.game_date_et for g in v.all_final if counts(g, s)]
        if len(days) < 1000:
            continue
        f = Facts(v, max(days) + dt.timedelta(days=2), s)
        pts = [{t: f.mean(t, i) for t in ABBR} for i in (0, 1)]
        z = [{t: (x[t] - st.mean(x.values())) / st.pstdev(x.values()) for t in ABBR} for x in pts]
        for t in ABBR:
            w, n = f.rows[t].w, len(f.games[t])
            # tilt > 0: better at scoring than at defending, compared with that season's league
            out.append(dict(s=s, t=t, n=team_name(t), w=w, l=n - w, x=round((z[0][t] + z[1][t]) / 2, 2),
                            r=[1 + sum(v > pts[0][t] for v in pts[0].values()), 1 + sum(v < pts[1][t] for v in pts[1].values())], k=[p for _, p in sorted(star[int(s[:4]), t])]))
    return out


def names():
    """run_names.txt: Wikipedia name -> (positions, name to show)"""
    rows = [x.split("|") for x in (HERE / "run_names.txt").read_text(encoding="utf-8").splitlines() if x and x[0] != "#"]
    return {r[0]: (r[1].split("/"), r[2] if len(r) > 2 else r[0]) for r in rows}


# famous groups; they add more than an ordinary pair from the same team and decade
FAMOUS = {"OK 連線": "Kobe Bryant+Shaquille O'Neal", "公牛王朝": "Michael Jordan+Scottie Pippen", "公牛三巨頭": "Michael Jordan+Scottie Pippen+Dennis Rodman",
    "猶他雙煞": "Karl Malone+John Stockton", "馬刺雙塔": "Tim Duncan+David Robinson", "GDP 連線": "Tim Duncan+Tony Parker+Manu Ginóbili",
    "浪花兄弟": "Stephen Curry+Klay Thompson", "死亡陣容": "Stephen Curry+Klay Thompson+Kevin Durant+Draymond Green", "熱火雙星": "LeBron James+Dwyane Wade",
    "騎士雙雄": "LeBron James+Kyrie Irving", "詹眉連線": "LeBron James+Anthony Davis", "Showtime": "Magic Johnson+Kareem Abdul-Jabbar",
    "綠軍三巨頭": "Larry Bird+Kevin McHale+Robert Parish", "雨人與手套": "Gary Payton+Shawn Kemp", "魔術雙星": "Shaquille O'Neal+Penny Hardaway",
    "七秒快攻": "Steve Nash+Amar'e Stoudemire", "空拋之城": "Chris Paul+Blake Griffin", "壞孩子軍團": "Isiah Thomas+Joe Dumars",
    "雷霆雙少": "Kevin Durant+Russell Westbrook", "姚麥連線": "Yao Ming+Tracy McGrady", "費城雙雄": "Moses Malone+Julius Erving",
    "雙探花": "Jayson Tatum+Jaylen Brown", "德州雙塔": "Hakeem Olajuwon+Ralph Sampson", "國王雙槍": "Chris Webber+Peja Stojaković",
    "黑白雙熊": "Marc Gasol+Zach Randolph", "鐵血活塞": "Chauncey Billups+Ben Wallace+Tayshaun Prince"}


def combos(cards):
    """famous groups as [nickname, [card names], team, decade], once for every team and decade where all of them have a card"""
    at, out = collections.defaultdict(set), []
    for c in cards:
        at[c["t"], c["d"]].add(c["n"])
    for k, v in FAMOUS.items():
        hits = [(t, d) for (t, d), who in sorted(at.items()) if set(v.split("+")) <= who]
        if not hits:
            raise SystemExit(f"no team and decade has all cards of {k}: {v}")
        out += [[k, v.split("+"), t, d] for t, d in hits]
    return out


def contrast(a, b):
    """WCAG contrast ratio of two #rrggbb (or #rgb) colours"""
    def lum(h):
        h = h.lstrip("#")
        h = "".join(x * 2 for x in h) if len(h) == 3 else h
        v = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        return sum(w * (x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4) for w, x in zip((.2126, .7152, .0722), v))
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + .05) / (lo + .05)


def readable(jersey, ink):
    """the numbers on the jersey are what people decide with, so weak team lettering becomes white or black"""
    return ink if contrast(jersey, ink) >= 4.5 else max(("#ffffff", "#0b0c0f"), key=lambda c: contrast(jersey, c))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if not CACHE.exists():
        cards, sel = stars()
        CACHE.write_bytes(gzip.compress(json.dumps(dict(C=cards, O=opponents(sel)), ensure_ascii=False).encode(), mtime=0))
    data = json.loads(gzip.decompress(CACHE.read_bytes()))
    who = names()
    missing = sorted({c["n"] for c in data["C"]} - set(who))
    if missing:
        raise SystemExit(f"run_names.txt has no line for {missing}")
    data["F"] = [[k, [who[n][1] for n in v], t, d] for k, v, t, d in combos(data["C"])]
    for c in data["C"]:
        c["q"], c["n"] = who[c["n"]]
        c.pop("w"), c.pop("x")
    data["T"] = {k: (v[0], v[1], readable(v[1], v[2]), v[3]) for k, v in TEAMS.items()}
    data["A"] = {v[4]: k for k, v in TEAMS.items() if v[4]}
    (OUT / "run-game.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")  # for run_sim.js
    from webui.public.render import CSS
    read = lambda n: (HERE / n).read_text(encoding="utf-8")
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    (OUT / "run-g.html").write_text(
        f'<!doctype html><html lang="zh-Hant-TW"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>連勝闖關 樣品</title><style>{CSS}{read("run.css")}</style><main id="main"><div id="app"></div></main>'
        f'<script>var D={blob};{read("run_engine.js")};{read("run_goals.js")};{read("run_ui.js")}</script></html>', encoding="utf-8")
    (OUT / "phone-run.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>手機版：連勝闖關</title><style>body{margin:0;padding:16px;background:#2a2d33}'
        'iframe{width:390px;height:740px;border:0}</style><iframe src="run-g.html"></iframe>', encoding="utf-8")
    print("run-g.html", len(blob) // 1024, "KB data")


if __name__ == "__main__":
    main()
