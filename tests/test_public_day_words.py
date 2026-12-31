"""今天 / 明天 stay right when a page is opened after midnight in Taipei, hours before the next build."""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import subprocess

import pytest

from tests import public_fakes as F
from tests.test_public_render import make
from webui.public import day_words

NEW_YEAR = dt.date(2027, 1, 1)


def opened(html: str, when: str) -> list:
    """The texts of the tagged words after the script ran at `when` (UTC)."""
    tags = [dict(today=bool(t), day=d, other=o, text=x) for t, d, o, x in
            re.findall(r'<span (?:(data-today)|data-day="([\d-]+)"(?: data-other="([^"]*)")?)>([^<]*)</span>', html)]
    js = re.search(r'<script id="day-js">(.*?)</script>', html, re.S).group(1)
    run = ("const T=%s.map(t=>({today:t.today,textContent:t.text,dataset:t.today?{}:t.other?{day:t.day,other:t.other}:{day:t.day}}));"
           "Date.now=()=>Date.parse(%s);const document={querySelectorAll:q=>T.filter(t=>t.today===(q==='[data-today]'))};%s;"
           "console.log(JSON.stringify(T.map(t=>t.textContent)))") % (json.dumps(tags), json.dumps(when), js)
    return json.loads(subprocess.run(["node", "-e", run], capture_output=True, text=True, encoding="utf-8", check=True).stdout)


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
@pytest.mark.parametrize("when, said", [
    ("2026-12-31T15:29:00Z", ["12 月 31 日星期四", "明天", "明天"]),
    ("2026-12-31T15:59:59Z", ["12 月 31 日星期四", "明天", "明天"]),
    ("2026-12-31T16:00:00Z", ["1 月 1 日星期五", "今天", "今天"]),          # midnight in Taipei
    ("2027-01-02T03:00:00Z", ["1 月 2 日星期六", "昨天", "昨天"]),
    ("2027-01-04T03:00:00Z", ["1 月 4 日星期一", "01/01（五）", "下一個比賽日"]),
])
def test_words_follow_the_day_the_page_is_opened(when, said):
    html = (day_words.today_tag("12 月 31 日星期四") + day_words.tag(NEW_YEAR, "明天")
            + day_words.tag(NEW_YEAR, "明天", "下一個比賽日") + day_words.SCRIPT)
    assert opened(html, when) == said


def test_home_page_tags_every_day_word(tmp_path):
    h = make(F.scenario("sc"), tmp_path).page("/")
    assert h.count('id="day-js"') == 1 and h.count("data-today>") == 1
    hero = re.search(r"<h1>.*?</h1>", h, re.S).group(0)
    assert re.search(r'<span data-day="\d{4}-\d\d-\d\d">(今天|明天)</span>', hero)
    assert not re.search(r"今天|明天", re.sub(r"<span data-day[^>]*>[^<]*</span>", "", hero))
