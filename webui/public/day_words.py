"""今天 / 明天 and the date line on pages that stay up past midnight in Taipei (the next build is hours away).

The page is built with the right words; the script corrects them when it is opened on a later Taipei day."""
from __future__ import annotations

import datetime as dt

from webui.public.render import esc

SCRIPT = """<script id="day-js">(function(){var D=864e5,now=Math.floor((Date.now()+288e5)/D),W="日一二三四五六";
function p(n){return(n<10?"0":"")+n}
document.querySelectorAll("[data-day]").forEach(function(e){var d=new Date(e.dataset.day),w={"-1":"昨天","0":"今天","1":"明天"}[d/D-now];
e.textContent=w||("other" in e.dataset?e.dataset.other:p(d.getUTCMonth()+1)+"/"+p(d.getUTCDate())+"（"+W[d.getUTCDay()]+"）")});
document.querySelectorAll("[data-today]").forEach(function(e){var d=new Date(now*D);e.textContent=d.getUTCMonth()+1+" 月 "+d.getUTCDate()+" 日星期"+W[d.getUTCDay()]})})();</script>"""


def tag(day: dt.date, word: str, other: str | None = None) -> str:
    """`word` for `day`; `other` replaces it once the day is neither yesterday, today nor tomorrow (default: the date)."""
    extra = "" if other is None else f' data-other="{esc(other)}"'
    return f'<span data-day="{day.isoformat()}"{extra}>{esc(word)}</span>'


def today_tag(text: str) -> str:
    return f"<span data-today>{esc(text)}</span>"
