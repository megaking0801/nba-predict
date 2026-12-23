"""Write the IndexNow request body for the pages that changed since the live version (stdlib only, no DB).

    python scripts/indexnow_payload.py --site site_public --out indexnow/indexnow.json

Each build publishes /indexnow-state.json ({url: hash of its content} for every sitemap URL). A URL is submitted when
its hash is new or differs from the live state file. The hash covers title, description and <main> only: the footer
carries the data time and the styles are inline, so hashing the whole file reported every page on every refresh. <lastmod> is not used: a game page keeps its game date there, so the
arrival of the result would be missed. No live state file yet (404) = first run, submit everything; any other problem
reading it = submit nothing. A submission that fails after the deploy is not retried (those pages are already live, so
the next build sees no change); search engines still find them through the sitemap.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from webui.public import site  # noqa: E402

STATE_FILE = "indexnow-state.json"
USER_AGENT = "allcorrectlearn-site-build/1.0"     # Cloudflare answers 403 to urllib's default agent
MAX_URLS = 10000                                  # IndexNow limit per request


CONTENT = (r"<title>.*?</title>", r'<meta name="description"[^>]*>', r"<main\b.*?</main>")


def content(html: str) -> str:
    """The parts of a page a search engine should know about; ValueError when one is missing."""
    found = [re.search(p, html, re.S) for p in CONTENT]
    if not all(found):
        raise ValueError("page without title, description or <main>")
    return "\n".join(m.group(0) for m in found)


def page_hashes(site_dir: Path) -> Dict[str, str]:
    """{sitemap url: short hash of its content}"""
    urls = re.findall(r"<loc>([^<]+)</loc>", (site_dir / "sitemap.xml").read_text(encoding="utf-8"))
    pages = {u: (site_dir / urlsplit(u).path.lstrip("/") / "index.html").read_text(encoding="utf-8") for u in urls}
    return {u: hashlib.sha256(content(html).encode()).hexdigest()[:16] for u, html in pages.items()}


def fetch_live() -> Dict[str, str]:
    req = urllib.request.Request(f"{site.SITE_URL}/{STATE_FILE}", headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return {}
        raise


def changed_urls(new: Dict[str, str], live: Dict[str, str]) -> List[str]:
    return [u for u, h in new.items() if live.get(u) != h]


def payload(urls: List[str]) -> dict:
    return {"host": urlsplit(site.SITE_URL).netloc, "key": site.INDEXNOW_KEY,
            "keyLocation": f"{site.SITE_URL}/{site.INDEXNOW_KEY}.txt", "urlList": urls[:MAX_URLS]}


def main(argv: Optional[list] = None, fetch=fetch_live) -> int:
    ap = argparse.ArgumentParser(description="Build the IndexNow payload for changed pages.")
    ap.add_argument("--site", default="site_public")
    ap.add_argument("--out", default="indexnow/indexnow.json")
    args = ap.parse_args(argv)
    site_dir, out = Path(args.site), Path(args.out)
    new = page_hashes(site_dir)
    try:
        urls = changed_urls(new, fetch())
    except Exception as exc:       # network, HTTP or JSON problem on the live side
        print(f"::warning title=IndexNow::live state not readable ({type(exc).__name__}); nothing to submit")
        urls = []
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload(urls)), encoding="utf-8")
    (site_dir / STATE_FILE).write_text(json.dumps(new), encoding="utf-8")
    print(f"IndexNow: {len(urls)} of {len(new)} URLs changed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
