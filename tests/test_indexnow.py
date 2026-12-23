"""IndexNow: key file in the build, changed-URL payload, and the workflow steps. No DB, no network.
Deliberately not named test_public_*: those files gate the deploy and the daily pipeline, and IndexNow must not."""
from __future__ import annotations

import datetime as dt
import io
import json
import re
import urllib.error

import pytest

from scripts import indexnow_payload as I
from tests import public_fakes as F
from tests import workflow_text as W
from webui.public import build, site

U = site.SITE_URL


def _build(tmp_path, name, final=False, fetched=None):
    db = F.scenario("sc")
    for g in db.games if fetched else ():
        g["fetched_at"] = fetched
    if final:
        for g in db.games:
            if g["bdl_id"] == F.G_TODAY:
                g.update(status="final", home_score=100, away_score=90, margin=10)
    out = tmp_path / name
    build.build(db.run, out, F.NOW)
    return out


def _run(site_dir, tmp_path, fetch):
    out = tmp_path / "x" / "indexnow.json"
    assert I.main(["--site", str(site_dir), "--out", str(out)], fetch=fetch) == 0
    return json.loads(out.read_text(encoding="utf-8")), json.loads((site_dir / I.STATE_FILE).read_text(encoding="utf-8"))


def test_build_serves_the_key_file(tmp_path):
    assert re.fullmatch(r"[0-9a-f]{32}", site.INDEXNOW_KEY)
    out = _build(tmp_path, "site_public")
    assert (out / f"{site.INDEXNOW_KEY}.txt").read_text(encoding="utf-8") == site.INDEXNOW_KEY


def test_first_run_submits_all_then_only_pages_a_result_changed(tmp_path):
    p, state = _run(_build(tmp_path, "site_a"), tmp_path, lambda: {})
    assert p["urlList"] == list(state) and U + "/" in state and len(state) > 30
    assert {k: v for k, v in p.items() if k != "urlList"} == {
        "host": "predict.allcorrectlearn.com", "key": site.INDEXNOW_KEY, "keyLocation": f"{U}/{site.INDEXNOW_KEY}.txt"}
    assert _run(_build(tmp_path, "site_b"), tmp_path, lambda: state)[0]["urlList"] == []       # same data, no change
    urls = _run(_build(tmp_path, "site_c", final=True), tmp_path, lambda: state)[0]["urlList"]
    assert U + "/game/9003-chi-nyk/" in urls and U + "/team/chi/" in urls                      # lastmod is unchanged here
    assert U + "/team/bos/" in urls                 # a result moves the playoff odds, which every team page shows
    assert U + "/about/" not in urls and U + "/game/9001-lal-bos/" not in urls


def test_a_refresh_without_new_results_submits_nothing(tmp_path):
    """Every page shows the data time in its footer; that alone is not a change (it once reported the whole site)."""
    a = _build(tmp_path, "site_a")
    b = _build(tmp_path, "site_b", fetched=F.NOW - dt.timedelta(minutes=2))
    page = "about/index.html"
    assert (a / page).read_text(encoding="utf-8") != (b / page).read_text(encoding="utf-8")
    _, state = _run(a, tmp_path, lambda: {})
    assert _run(b, tmp_path, lambda: state)[0]["urlList"] == []


def test_title_description_and_main_text_count_as_changes():
    page = '<title>T</title><meta name="description" content="D"><style>a{}</style><main id="main">M</main><footer>F</footer>'
    base = I.content(page)
    for old, new, changed in (("T<", "U<", True), ('"D"', '"E"', True), (">M<", ">N<", True), ("F<", "G<", False), ("a{}", "b{}", False)):
        assert (I.content(page.replace(old, new)) != base) is changed, old
    with pytest.raises(ValueError):
        I.content("<html>no main</html>")


def test_unreadable_live_state_submits_nothing_and_does_not_fail(tmp_path, capsys):
    def boom():
        raise OSError("down")
    p, state = _run(_build(tmp_path, "site_public"), tmp_path, boom)
    assert p["urlList"] == [] and state
    assert "::warning" in capsys.readouterr().out


@pytest.mark.parametrize("code", [404, 503])
def test_only_404_means_first_run(monkeypatch, code):
    def fail(req, timeout):
        assert req.get_header("User-agent") == I.USER_AGENT
        raise urllib.error.HTTPError(req.full_url, code, "x", {}, io.BytesIO())
    monkeypatch.setattr(I.urllib.request, "urlopen", fail)
    if code == 404:
        assert I.fetch_live() == {}
    else:
        with pytest.raises(urllib.error.HTTPError):
            I.fetch_live()


def test_workflow_steps_cannot_block_the_deploy_and_notify_only_from_main():
    jobs = W.jobs(W.text("site_public.yml"))
    build_steps, deploy_steps = W.steps(jobs["build"]), W.steps(jobs["deploy"])
    b, d = list(build_steps), list(deploy_steps)
    assert b.index("Build public site") < b.index("List changed URLs for IndexNow") < b.index("Upload site artifact")
    assert d.index("Deploy to Cloudflare Pages") < d.index("Notify IndexNow")
    for body in (build_steps["List changed URLs for IndexNow"], build_steps["Upload IndexNow payload"],
                 deploy_steps["Download IndexNow payload"], deploy_steps["Notify IndexNow"]):
        assert "continue-on-error: true" in body
    for n in ("Download IndexNow payload", "Notify IndexNow"):
        assert "if: ${{ env.TARGET_BRANCH == 'main' }}" in deploy_steps[n]
    assert "https://api.indexnow.org/indexnow" in deploy_steps["Notify IndexNow"]
