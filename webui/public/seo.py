"""Page description + head / sitemap / robots / JSON-LD. One Page list feeds canonical and sitemap."""
from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass
from typing import List, Optional

from webui.public import site
from webui.public.render import esc


@dataclass
class Page:
    path: str                      # "/", "/game/9003-chi-nyk/", "/404.html"
    title: str
    description: str
    body: str
    indexable: bool = True
    lastmod: Optional[dt.date] = None
    jsonld: Optional[dict] = None

    @property
    def url(self) -> str:
        return site.SITE_URL + self.path

    @property
    def has_canonical(self) -> bool:
        return self.path != "/404.html"

    @property
    def file(self) -> str:
        if self.path == "/":
            return "index.html"
        if self.path.endswith(".html"):
            return self.path.lstrip("/")
        return self.path.strip("/") + "/index.html"


def jsonld_script(data: dict) -> str:
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return f'<script type="application/ld+json">{blob}</script>'


def head(page: Page) -> str:
    t, d = esc(page.title), esc(page.description)
    parts = [
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{t}</title>",
        f'<meta name="description" content="{d}">',
    ]
    if not page.indexable:
        parts.append('<meta name="robots" content="noindex,follow">')
    if page.has_canonical:
        parts.append(f'<link rel="canonical" href="{esc(page.url)}">')
        parts += [
            '<meta property="og:type" content="website">',
            f'<meta property="og:title" content="{t}">',
            f'<meta property="og:description" content="{d}">',
            f'<meta property="og:url" content="{esc(page.url)}">',
            f'<meta property="og:site_name" content="{esc(site.SITE_NAME)}">',
            f'<meta property="og:locale" content="{site.LOCALE}">',
        ]
    if page.jsonld:
        parts.append(jsonld_script(page.jsonld))
    return "\n".join(parts)


def sitemap_xml(pages: List[Page]) -> str:
    rows = []
    for p in pages:
        if not p.indexable or not p.has_canonical:
            continue
        lm = f"<lastmod>{p.lastmod.isoformat()}</lastmod>" if p.lastmod else ""
        rows.append(f"<url><loc>{esc(p.url)}</loc>{lm}</url>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "\n".join(rows) + "\n</urlset>\n")


def robots_txt() -> str:
    return f"User-agent: *\nAllow: /\nSitemap: {site.SITE_URL}/sitemap.xml\n"
