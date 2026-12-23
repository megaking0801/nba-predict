"""Page description + head / sitemap / robots / JSON-LD. One Page list feeds canonical and sitemap."""
from __future__ import annotations

import datetime as dt
import json
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Union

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
    jsonld: Optional[Union[dict, List[dict]]] = None
    updated_at: Optional[dt.datetime] = None   # data time shown in the footer (set by build_pages)
    now_utc: Optional[dt.datetime] = None      # build time; the footer's copyright year comes from it
    crumbs: Optional[List[Tuple[str, Optional[str]]]] = None   # visible breadcrumb (name, href); last has None
    lang: str = "zh"                                            # "en": English shell, site name and sharing image
    alternate: Optional[Tuple[str, str]] = None                 # (Chinese path, English path) of the same page
    files: Dict[str, str] = field(default_factory=dict)         # extra files the page loads: path -> text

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


def breadcrumb_ld(page: Page) -> Optional[dict]:
    if not page.crumbs:
        return None
    items = []
    for i, (name, href) in enumerate(page.crumbs, 1):
        url = page.url if href is None else site.SITE_URL + href
        items.append({"@type": "ListItem", "position": i, "name": name, "item": url})
    return {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": items}


def site_ld() -> List[dict]:
    ctx = "https://schema.org"
    return [
        {"@context": ctx, "@type": "WebSite", "name": site.SITE_NAME,
         "url": site.SITE_URL + "/", "inLanguage": "zh-TW"},
        {"@context": ctx, "@type": "Organization", "name": site.SITE_NAME,
         "url": site.SITE_URL + "/", "logo": site.SITE_URL + site.OG_IMAGE},
    ]


_GA_ID = re.compile(r"^G-[A-Z0-9]{6,12}$")
_ADSENSE_ID = re.compile(r"^pub-[0-9]{16}$")
_GSC_TOKEN = re.compile(r"^[A-Za-z0-9_-]{20,100}$")


def gsc_meta() -> str:
    token = site.GSC_VERIFICATION_TOKEN
    if not token:
        return ""
    if not _GSC_TOKEN.match(token):
        raise ValueError("GSC_VERIFICATION_TOKEN has an unexpected format")
    return f'<meta name="google-site-verification" content="{token}">'


def ga_snippet() -> str:
    gid = site.GA_MEASUREMENT_ID
    if not gid:
        return ""
    if not _GA_ID.match(gid):
        raise ValueError("GA_MEASUREMENT_ID must look like G-XXXXXXXXXX")
    return (f'<script async src="https://www.googletagmanager.com/gtag/js?id={gid}"></script>\n'
            "<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}"
            f"gtag('js',new Date());gtag('config', '{gid}');</script>")


def _adsense_id() -> str:
    if not _ADSENSE_ID.match(site.ADSENSE_PUBLISHER_ID):
        raise ValueError("ADSENSE_PUBLISHER_ID must look like pub- and 16 digits")
    return site.ADSENSE_PUBLISHER_ID


def ads_txt() -> str:
    """The line AdSense asks for (f08c47fec0942fa0 is Google's own fixed id)."""
    return f"google.com, {_adsense_id()}, DIRECT, f08c47fec0942fa0\n"


def adsense_snippet() -> str:
    if not site.ADS_LIVE:
        return ""
    return ('<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js'
            f'?client=ca-{_adsense_id()}" crossorigin="anonymous"></script>')


def headers_txt() -> str:
    """Cloudflare Pages `_headers`: keep the *.pages.dev copies out of search results (the custom
    domain is not matched by these patterns). Static assets (the self-hosted font) get a long cache."""
    return ("https://:project.pages.dev/*\n  X-Robots-Tag: noindex\n"
            "https://:version.:project.pages.dev/*\n  X-Robots-Tag: noindex\n"
            "/static/*\n  Cache-Control: public, max-age=31536000, immutable\n")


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
        if page.alternate:
            parts += [f'<link rel="alternate" hreflang="{code}" href="{esc(site.SITE_URL + p)}">'
                      for code, p in zip(("zh-Hant-TW", "en"), page.alternate)]
        en = page.lang == "en"
        parts += [
            '<meta property="og:type" content="website">',
            f'<meta property="og:title" content="{t}">',
            f'<meta property="og:description" content="{d}">',
            f'<meta property="og:url" content="{esc(page.url)}">',
            f'<meta property="og:site_name" content="{esc(site.EN_NAME if en else site.SITE_NAME)}">',
            f'<meta property="og:locale" content="{"en_US" if en else site.LOCALE}">',
            f'<meta property="og:image" content="{esc(site.SITE_URL + (site.EN_OG_IMAGE if en else site.OG_IMAGE))}">',
            f'<meta property="og:image:width" content="{site.OG_W}">',
            f'<meta property="og:image:height" content="{site.OG_H}">',
            '<meta name="twitter:card" content="summary_large_image">',
        ]
    lds = page.jsonld if isinstance(page.jsonld, list) else ([page.jsonld] if page.jsonld else [])
    bc = breadcrumb_ld(page)
    if bc:
        lds = lds + [bc]
    parts += [jsonld_script(x) for x in lds]
    parts += [x for x in (gsc_meta(), ga_snippet(), adsense_snippet()) if x]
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
