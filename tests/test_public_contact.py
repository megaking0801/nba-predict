"""The contact page shows the configured address as a working mail link."""
from __future__ import annotations

from webui.public import pages, site


def test_contact_page_links_the_configured_address():
    p = next(p for p in pages.static_pages() if p.path == "/contact/")
    assert p.body.count(f'<a href="mailto:{site.CONTACT_EMAIL}">{site.CONTACT_EMAIL}</a>') == 1
    assert "準備中" not in p.body
