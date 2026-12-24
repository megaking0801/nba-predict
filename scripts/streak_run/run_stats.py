# Career tables on the players' Wikipedia pages (CC BY-SA 4.0): per-game averages for one player, team and decade.
import collections, gzip, json, re, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

PAGES = Path("data/game_run/pages")  # in the private data repo: fetching takes minutes because Wikipedia limits bursts
COLS = ("gp", "gs", "mpg", "fg", "p3", "ft", "r", "a", "s", "b", "p")
SEASON = re.compile(r"\[\[\s*(\d{4})\s*[–-]\s*\d{2,4}\s+(?!NBA season)([^\]|]+?)\s+season")


def pages(titles):
    """{title: wikitext}; 20 pages a request, cached on disk, slow on purpose because the server limits bursts"""
    PAGES.mkdir(parents=True, exist_ok=True)
    load = lambda f: json.loads(gzip.decompress(f.read_bytes()))
    titles, out = sorted(titles), {}
    for i in range(0, len(titles), 20):
        part = titles[i:i + 20]
        f = PAGES / f"{i}.json.gz"
        if not f.exists() or load(f)["titles"] != part:
            q = urllib.parse.urlencode(dict(action="query", prop="revisions", rvprop="content", rvslots="main", format="json", formatversion=2, redirects=1, titles="|".join(part)))
            req = urllib.request.Request("https://en.wikipedia.org/w/api.php?" + q, headers={"User-Agent": "nba-game-prototype/0.1"})
            for n in range(1, 7):
                try:
                    data = json.load(urllib.request.urlopen(req, timeout=60))["query"]
                    break
                except urllib.error.HTTPError as e:
                    if e.code != 429 or n == 6:
                        raise
                    time.sleep(n * max(20, min(300, int(e.headers.get("Retry-After") or 0))))
            f.write_bytes(gzip.compress(json.dumps(dict(titles=part, data=data), ensure_ascii=False).encode(), mtime=0))
            time.sleep(8)
        data = load(f)["data"]
        source = {}
        for k in data.get("normalized", []) + data.get("redirects", []):
            source[k["to"]] = source.get(k["from"], k["from"])
        for p in data["pages"]:
            if "revisions" in p:
                out[source.get(p["title"], p["title"])] = p["revisions"][0]["slots"]["main"]["content"]
    return out


def seasons(text):
    """[(season start year, team name, {column: value})] from the first NBA regular season table"""
    heads = [(m.start(), m[1].strip()) for m in re.finditer(r"\n=+([^=\n]+)=+", text)]
    start = next((a for a, h in heads if h.lower() == "regular season"), None)
    if start is None:
        start = next((a for a, h in heads if re.search("(?i)career statistics|NBA statistics", h)), None)
    if start is None:
        return []
    # up to the next heading, so playoffs, college and coaching tables stay out
    table = text[start:next((a for a, _ in heads if a > start), None)]
    if "\n|-" not in table:  # the heading was only the parent of a sub-heading that holds the table
        table = text[start:].split("\n|}")[0]
    out = []
    for row in re.split(r"\n\|-", table):
        team = SEASON.search(row)
        if not team or re.search(r"\(ABA\)|\{\{abay|ABA season", row):
            continue
        cells = [c.split("|")[-1] for c in re.split(r"\|\||\n\s*[|!]", row[team.end():])][1:]
        vals = [re.search(r"\d*\.\d+|\d+", re.sub(r"\{\{[^}]*\}\}|<[^>]+>", "", c)) for c in cells]
        if len(vals) < len(COLS):
            continue
        if len(vals) == 13:  # offensive and defensive rebounds listed before the total
            vals = vals[:6] + vals[8:]
        out.append((int(team[1]), team[2], {k: float(v[0]) if v else None for k, v in zip(COLS, vals[:11])}))
    return out


def averages(rows, nick, team, decade):
    """per-game averages over that player's best four seasons (points + assists) with this team in this decade"""
    mine = [v for y, t, v in rows if nick(t) == team and y // 10 * 10 == decade and v["gp"] and v["p"] is not None]
    for v in mine:  # a table with other columns must stop the build instead of giving somebody wrong numbers
        for k, top in (("gp", 85), ("r", 25), ("a", 15), ("s", 4), ("b", 6), ("p", 40)):
            if (v[k] or 0) > top:
                raise ValueError(f"column {k} is out of range: {team} {decade}s {v}")
    full = [v for v in mine if v["gp"] >= 20] or mine
    best = sorted(full, key=lambda v: -(v["p"] + (v["a"] or 0)))[:4]
    if not best:
        return None
    def avg(k):
        have = [v for v in best if v[k] is not None]
        return round(sum(v[k] * v["gp"] for v in have) / sum(v["gp"] for v in have), 1) if have else None
    return {k: avg(k) for k in ("p", "r", "a", "s", "b")}
