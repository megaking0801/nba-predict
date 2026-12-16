"""old_site_redirect.yml: manual only, no secrets, neutral redirect page. It must not be run before plan
stage E section 7 holds; these tests only lock its shape."""
from __future__ import annotations

import re

from tests import workflow_text as W

SRC = W.text("old_site_redirect.yml")
NEW = "https://predict.allcorrectlearn.com/"


def test_manual_only_and_no_secrets():
    on = W.triggers(SRC)
    assert "workflow_dispatch:" in on and "schedule" not in on and "push" not in on and "workflow_run" not in on
    assert "pull_request" not in W.code(SRC)
    assert "secrets." not in SRC and "DATABASE_URL" not in SRC and "python" not in W.code(SRC).lower()


def test_pages_permissions_only_in_deploy_job():
    j = W.jobs(SRC)
    assert SRC.count("pages: write") == 1 and "pages: write" in j["deploy"]
    assert SRC.count("id-token: write") == 1 and "id-token: write" in j["deploy"]
    assert "write" not in j["build"]
    assert "name: github-pages" in j["deploy"] and "needs: build" in j["deploy"]
    assert re.search(r"^permissions:\n  contents: read\n", SRC, re.M)


def test_redirect_page_content():
    assert f'<meta http-equiv="refresh" content="0; url={NEW}">' in SRC
    assert f'<link rel="canonical" href="{NEW}">' in SRC
    assert "index.html" in SRC and "404.html" in SRC
    assert "espn" not in SRC.lower()
