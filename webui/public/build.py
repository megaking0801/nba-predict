"""Build the public static site: `python -m webui.public.build --out site_public [--now ISO]`.

The DB connection is opened read-only here (own implementation; nothing from the research build is
imported). Pages are written to <out>.tmp, self-checked, then swapped into place; a failed self-check
exits non-zero and leaves the previous output untouched.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import List, Optional

from jobs.config import BDL_CURRENT_SEASON
from jobs.db_utils import db_connect

from webui.public import pages as pages_mod
from webui.public import en_pages, queries, render, seo, site
from webui.public.model import Run, View
from webui.public.stats import et_date, season_label

REPO_ROOT = Path(__file__).resolve().parents[2]
STATIC_DIR = Path(__file__).resolve().parent / "static"
STATIC_FILES = ("fonts/archivo-latin.woff2", "fonts/OFL.txt", "og.png", "og-en.png", "og-run.png", "og-run-en.png",
                "icon-180.png", "icon-192.png", "icon-512.png")     # emitted to <out>/static/<same path>


class BuildError(Exception):
    pass


def connect_readonly():
    """One read-only connection with connect and statement timeouts. REPEATABLE READ gives every page
    of one build the same snapshot; set_session must come before the first query."""
    os.environ.setdefault("PGCONNECT_TIMEOUT", "10")
    conn = db_connect()
    conn.set_session(isolation_level="REPEATABLE READ", readonly=True)
    with conn.cursor() as cur:
        cur.execute("SET statement_timeout = 30000")
    return conn


def make_run(conn) -> Run:
    def run(sql: str, params: tuple = ()) -> List[dict]:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]
    return run


def load_view(run: Run, now_utc: dt.datetime) -> View:
    today = et_date(now_utc)
    reg = queries.registry_active(run)
    mode = queries.model_mode(reg)
    season = season_label(BDL_CURRENT_SEASON)
    lo, hi = today - dt.timedelta(days=site.RECORD_DAYS - 1), today + dt.timedelta(days=1)
    v = View(now_utc=now_utc, today_et=today, current_season=season, mode=mode, registry=reg)
    v.window_games = queries.games_window(run, lo, hi)
    v.page_live = queries.live_season(run, season)
    v.all_final = queries.all_final(run)
    v.season_games = queries.season_schedule(run, season)
    v.updated_at = queries.data_updated_at(run)
    if mode != "none":
        name = reg.model_name
        v.window_live = queries.live_window(run, name, lo, hi)
        v.bt_run_id = queries.backtest_run(run, name)
        if v.bt_run_id is not None:
            v.bt_rows = queries.backtest_rows(run, v.bt_run_id)
            v.bt_coverage = queries.backtest_coverage(run, v.bt_run_id)
        v.first_live_at = queries.first_live_at(run, name)
    return v


# ---------------------------------------------------------------- output
def safe_out_dir(path: Path, repo_root: Path = REPO_ROOT) -> Path:
    """Refuse '/', the home dir (or its parents), '.', the repo root (or its parents) and any existing
    non-empty directory whose name does not contain 'site'."""
    if str(path) in ("", "."):
        raise ValueError("refusing --out '.'")
    p = path.expanduser().resolve()
    home = Path.home().resolve()
    root = Path(repo_root).resolve()
    for bad in (home, root):
        if p == bad or p in bad.parents:
            raise ValueError(f"refusing --out {p}")
    if p.exists() and not p.is_dir():
        raise ValueError(f"--out {p} is not a directory")
    if p.is_dir() and any(p.iterdir()) and "site" not in p.name.lower():
        raise ValueError(f"refusing to wipe non-empty directory {p} (name must contain 'site')")
    return p


def _write(out: Path, rel: str, text: str) -> None:
    f = out / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, encoding="utf-8")


def write_site(pages: List[seo.Page], out: Path) -> None:
    has_daily = any(p.path == "/daily/" for p in pages)      # no daily index yet: no menu link to a missing page
    data_pages = frozenset(p.path for p in pages if p.path in ("/schedule/", "/guess/", "/standings/", "/record/", "/playoffs/",
                                                          "/overrated/", "/hardest/", "/en/"))
    paths = frozenset(p.path for p in pages)
    for p in pages:
        html = (en_pages.document(seo.head(p), p, paths) if p.lang == "en" else
                render.document(seo.head(p), p.body, p.path, p.updated_at, p.now_utc, has_daily, data_pages))
        for path, text in p.files.items():
            _write(out, path.lstrip("/"), text)
        if p.app:
            _write(out, seo.manifest_path(p).lstrip("/"), seo.manifest(p))
        _write(out, p.file, html)
    _write(out, "sitemap.xml", seo.sitemap_xml(pages))
    _write(out, "robots.txt", seo.robots_txt())
    _write(out, "_headers", seo.headers_txt())
    if site.ADSENSE_PUBLISHER_ID:
        _write(out, "ads.txt", seo.ads_txt())
    _write(out, f"{site.INDEXNOW_KEY}.txt", site.INDEXNOW_KEY)
    for rel in STATIC_FILES:
        dst = out / "static" / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(STATIC_DIR / rel, dst)


_HREF = re.compile(r'<a [^>]*?href="(/[^"#?]*)"')
_STATIC_URL = re.compile(r'url\("(/static/[^"]+)"\)')
_CANON = re.compile(r'<link rel="canonical" href="([^"]+)"')


def _target_exists(out: Path, href: str) -> bool:
    if href.endswith("/"):
        return (out / href.lstrip("/") / "index.html").is_file()
    return (out / href.lstrip("/")).is_file()


def check_site(out: Path) -> List[str]:
    """Self-check; returns a list of problems (empty = fine)."""
    errs: List[str] = []
    htmls = {p.relative_to(out).as_posix(): p.read_text(encoding="utf-8") for p in out.rglob("*.html")}
    for name, text in htmls.items():
        for href in _HREF.findall(text):
            if not _target_exists(out, href):
                errs.append(f"{name}: broken internal link {href}")
        for url in _STATIC_URL.findall(text):
            if not (out / url.lstrip("/")).is_file():
                errs.append(f"{name}: missing static file {url}")
        m = _CANON.search(text)
        if m:
            rel = name[: -len("index.html")] if name.endswith("index.html") else name
            want = site.SITE_URL + "/" + rel
            if m.group(1) != want:
                errs.append(f"{name}: canonical {m.group(1)} != {want}")
    sm = out / "sitemap.xml"
    locs = re.findall(r"<loc>([^<]+)</loc>", sm.read_text(encoding="utf-8")) if sm.is_file() else []
    if len(locs) != len(set(locs)):
        errs.append("sitemap has duplicate URLs")
    for u in locs:
        if not u.startswith(site.SITE_URL):
            errs.append(f"sitemap URL outside the site: {u}")
            continue
        rel = u[len(site.SITE_URL):]
        if not _target_exists(out, rel or "/"):
            errs.append(f"sitemap URL without a file: {u}")
            continue
        text = htmls.get((rel.strip("/") + "/index.html") if rel.strip("/") else "index.html", "")
        if "noindex" in text:
            errs.append(f"sitemap URL is noindex: {u}")
    return errs


def data_age_hours(updated_at: Optional[dt.datetime], now_utc: dt.datetime) -> Optional[float]:
    if updated_at is None:
        return None
    if updated_at.tzinfo is None:
        updated_at = updated_at.replace(tzinfo=dt.timezone.utc)
    return round((now_utc - updated_at).total_seconds() / 3600, 1)


def build(run: Run, out_dir: Path, now_utc: dt.datetime, meta_out: Optional[Path] = None) -> List[seo.Page]:
    out = safe_out_dir(Path(out_dir))
    view = load_view(run, now_utc)
    pages = pages_mod.build_pages(view)
    tmp = out.with_name(out.name + ".tmp")
    old = out.with_name(out.name + ".old")
    for d in (tmp, old):
        shutil.rmtree(d, ignore_errors=True)
    try:
        tmp.mkdir(parents=True)
        write_site(pages, tmp)
        errs = check_site(tmp)
        if errs:
            raise BuildError("self-check failed: " + "; ".join(errs[:10]))
        if out.exists():
            out.rename(old)
        try:
            tmp.rename(out)
        except Exception:
            if old.exists() and not out.exists():
                old.rename(out)
            raise
        shutil.rmtree(old, ignore_errors=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if meta_out is not None:       # written only after a successful swap; no secrets, no DSN
        meta = {"data_age_hours": data_age_hours(view.updated_at, now_utc), "pages": len(pages),
                "indexable": sum(1 for p in pages if p.indexable), "built_at": now_utc.isoformat()}
        Path(meta_out).write_text(json.dumps(meta, sort_keys=True) + "\n", encoding="utf-8")
    return pages


def _parse_now(s: Optional[str]) -> dt.datetime:
    if not s:
        return dt.datetime.now(dt.timezone.utc)
    t = dt.datetime.fromisoformat(s)
    return t.replace(tzinfo=dt.timezone.utc) if t.tzinfo is None else t


def main(argv: Optional[list] = None) -> int:
    ap = argparse.ArgumentParser(description="Build the public static site.")
    ap.add_argument("--out", default="site_public")
    ap.add_argument("--now", default=None, help="ISO timestamp (UTC if naive); default: current time")
    ap.add_argument("--meta-out", default=None, help="write build metadata JSON (data age, page counts) here")
    args = ap.parse_args(argv)
    try:
        out = safe_out_dir(Path(args.out))
        now = _parse_now(args.now)
    except ValueError as exc:
        print(f"Bad arguments: {exc}")
        return 2
    try:
        conn = connect_readonly()
    except Exception as exc:  # message may contain a DSN: print the class only
        print(f"DB connection failed ({type(exc).__name__}); check the DB credentials.")
        return 1
    try:
        pages = build(make_run(conn), out, now, Path(args.meta_out) if args.meta_out else None)
    except Exception as exc:
        print(f"Public site build failed: {type(exc).__name__}: {exc}")
        return 1
    finally:
        conn.close()
    print(f"Public site written to {out} ({len(pages)} pages, "
          f"{sum(1 for p in pages if p.indexable)} indexable)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
