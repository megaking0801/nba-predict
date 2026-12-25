"""The hint "keep this game on your home screen", shown on phones under the result of a finished game.

The games call homeTip(element) when a game ends (the hint appears before that element) and homeTip(null) when a new one
starts. It stays away on computers, inside chat apps (they cannot do it), when the page already runs from the home screen,
and for good once it has been closed. The icon and the name come from the manifest of the page (seo.manifest)."""
from __future__ import annotations

import json

KEY = "home-tip"
WORDS = {
    "zh": {"title": "明天也想玩？把遊戲放到主畫面",
           "ios": "按瀏覽器的「分享」，再選「加入主畫面」。從那裡打開會另外存一份紀錄，從零開始。",
           "other": "打開瀏覽器的選單，選「加到主畫面」。", "close": "知道了"},
    "en": {"title": "Playing again tomorrow? Keep it on your home screen",
           "ios": "Tap Share in your browser, then Add to Home Screen. Opened from there, the game keeps a separate record that starts from zero.",
           "other": "Open the browser menu and tap Add to Home screen.", "close": "Got it"},
}

_SCRIPT = r"""<script id="home-js">(function(){var W=__WORDS__,K="__KEY__",U=navigator.userAgent,box=null;
var ios=/iPhone|iPad|iPod/.test(U)||/Macintosh/.test(U)&&navigator.maxTouchPoints>1;
var off=!matchMedia("(pointer:coarse)").matches||matchMedia("(display-mode:standalone)").matches||navigator.standalone===true||/Line\/|FBAN|FBAV|Instagram/.test(U);
function closed(){try{return localStorage.getItem(K)==="1"}catch(e){return false}}
window.homeTip=function(el){if(box)box.remove();if(!el||off||closed())return;
if(!box){box=document.createElement("section");box.className="hs-tip";box.innerHTML="<p><b>"+W.title+"</b></p><p>"+(ios?W.ios:W.other)+'</p><button type="button" class="gs-b">'+W.close+"</button>"}
box.querySelector("button").onclick=function(){off=true;box.remove();try{localStorage.setItem(K,"1")}catch(e){}};
el.parentNode.insertBefore(box,el)}})();</script>"""


def home_tip(lang: str) -> str:
    """The script; it has to come before the script of the game."""
    return _SCRIPT.replace("__WORDS__", json.dumps(WORDS[lang], ensure_ascii=False, separators=(",", ":"))).replace("__KEY__", KEY)
