(function () {
  var app = document.getElementById("app"), calm = matchMedia("(prefers-reduced-motion:reduce)").matches, rnd = Math.random;
  var five, lad, k, foe, again, busy, timer, spent, fresh, found, banner, hard, best, got, duo;
  // day: date of the daily challenge or ""; blind: numbers hidden in this run; run: counters for the tasks; tickets: redraws left
  var day, plan, blind, run, pool, tickets, worn, news, did, rec;
  var JERSEY = { "Trail Blazers": "BLAZERS", SuperSonics: "SONICS", Timberwolves: "WOLVES", Cavaliers: "CAVS", Mavericks: "MAVS" };
  var POS = { PG: "控球後衛", SG: "得分後衛", SF: "小前鋒", PF: "大前鋒", C: "中鋒" };
  // the site font has no glyphs for names like Jokić, so show plain letters
  var fold = function (n) { return n.normalize("NFD").replace(/[\u0300-\u036f]/g, ""); };
  D.C.forEach(function (c) { c.n = fold(c.n); }); D.F.forEach(function (f) { f[1] = f[1].map(fold); }); RUN.init(D.F);
  var GROUPS = []; D.F.forEach(function (f) { if (!GROUPS.some(function (g) { return g[0] === f[0]; })) GROUPS.push(f); });

  function read(k, d) { try { return JSON.parse(localStorage.getItem(k)) || d; } catch (e) { return d; } }
  function save() { try { localStorage.setItem("r4-best", JSON.stringify(best)); localStorage.setItem("r4-duo", JSON.stringify(Object.keys(duo))); localStorage.setItem("r4-got", JSON.stringify(Object.keys(got))); localStorage.setItem("r4-hard", hard ? 1 : 0); localStorage.setItem("r4-did", JSON.stringify(Object.keys(did))); localStorage.setItem("r4-day", JSON.stringify(rec)); } catch (e) {} }
  var set = function (a) { var o = {}; a.forEach(function (x) { o[x] = 1; }); return o; };
  best = read("r4-best", [0, 0]); duo = set(read("r4-duo", [])); got = set(read("r4-got", [])); hard = !!read("r4-hard", 0); did = set(read("r4-did", [])); rec = read("r4-day", {});

  var esc = function (s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); };
  var SHORT = { "Kobe Bryant": "Kobe", "Shai Gilgeous-Alexander": "SGA", "Giannis Antetokounmpo": "Giannis", "Kareem Abdul-Jabbar": "Kareem", "Magic Johnson": "Magic", "LeBron James": "LeBron", "Yao Ming": "Yao", "Victor Wembanyama": "Wemby", "Fat Lever": "Lever" };
  var last = function (c) { return SHORT[c.n] || c.n.replace(/ (Jr\.|Sr\.)$/, "").split(" ").pop(); }, shown = [];
  // family name, or the full name while another player with the same family name is on the screen
  var short = function (c) { return (five || []).concat(shown).some(function (x) { return x.n !== c.n && last(x) === last(c); }) ? c.n : last(c); };
  var q = function (s) { return app.querySelector(s); }, all = function (s) { return [].slice.call(app.querySelectorAll(s)); };
  var key = function (c) { return c.n + "|" + c.t + "|" + c.d; }, era = function (d) { return (d < 2000 ? d % 100 : d) + " 年代"; }, times = function (n) { return n > 1 ? "×" + n : ""; };
  var ngroup = function () { return Object.keys(duo).length + "／" + GROUPS.length; }, have = function () { return D.C.filter(function (c) { return got[key(c)]; }).length; };
  var up = function () { scrollTo({ top: 0, behavior: calm ? "auto" : "smooth" }); }, wait = function (f, ms) { timer = setTimeout(f, calm ? Math.min(ms, 300) : ms); };
  var TEAMS = {}; D.C.forEach(function (c) { (TEAMS[c.t] = TEAMS[c.t] || []).push(c); });
  var owned = function (t) { return TEAMS[t].filter(function (c) { return got[key(c)]; }).length; }, plus = function (t) { return GOALS.bonus(owned(t), TEAMS[t].length); };
  var ndone = function () { return Object.keys(did).length; }, md = function (d) { return +d.slice(5, 7) + "/" + +d.slice(8); };
  function sign(v) { v = Math.round(v); return v > 0 ? "+" + v : v < 0 ? "−" + -v : "±0"; }

  function digits(c, ink) {
    return '<g class="nu" fill="' + ink + '"><path d="M50 60V94" stroke="' + ink + '" opacity=".45"/><text x="32" y="79" font-size="24">' + c.o + '</text><text x="68" y="79" font-size="24">' + c.e + '</text><text x="32" y="94" font-size="11">攻</text><text x="68" y="94" font-size="11">守</text></g>';
  }
  function jersey(c, mode) { // "?" numbers hidden, "x" not collected yet, otherwise numbers shown
    var t = D.T[c.t], off = mode === "x", nm = JERSEY[c.t] || c.t.toUpperCase(), fs = Math.min(15, 62 / (nm.length * .68)), ink = off ? "var(--muted)" : t[2];
    return '<svg class="js" viewBox="8 0 84 112" aria-hidden="true"><path d="M31 4L41 4Q50 14 59 4L69 4Q69 27 85 37L85 105Q50 111 15 105L15 37Q31 27 31 4Z" fill="' + (off ? "var(--tile)" : t[1]) + '" stroke="' + (off ? "var(--line2)" : "rgba(255,255,255,.38)") + '"/>' +
      (off ? "" : '<path d="M41 4Q50 14 59 4M31 4Q31 27 15 37M69 4Q69 27 85 37M15 99Q50 105 85 99" fill="none" stroke="' + t[3] + '" stroke-width="3"/><text x="50" y="47" font-size="' + fs.toFixed(1) + '" fill="' + ink + '">' + esc(nm) + "</text>") +
      (mode ? '<text class="nu" x="50" y="86" font-size="42" fill="' + ink + '">?</text>' : digits(c, ink)) + "</svg>";
  }
  function frame() {
    app.innerHTML = '<div class="hd"><h1>連勝闖關' + (day ? "<em>每日挑戰 " + md(day) + "</em>" : blind ? "<em>懂球模式</em>" : "") + '</h1><span id="best"></span></div><ol class="ld" aria-hidden="true">' + RUN.LEVELS.map(function () { return "<li></li>"; }).join("") +
      '</ol><section class="st" id="st" aria-live="polite"></section><section class="me" id="me"></section><p class="ft">比分和得分是模擬的，對手的戰績是真的。攻守看球員在那隊、那個年代的場均數據，再加上年度最佳陣容、年度防守陣容、MVP、總冠軍賽 MVP 和最佳防守球員。數據來源：<a href="https://en.wikipedia.org/wiki/All-NBA_Team">Wikipedia</a>（CC BY-SA 4.0）。</p>';
    head();
  }
  function head() {
    var b = day ? rec.last === day && rec.best : best[+hard];
    q("#best").textContent = b ? (day ? "今天最高 " : "最高 ") + b + " 連勝" : "共 10 關";
  }
  function ladder(won, now) { all(".ld li").forEach(function (li, i) { li.className = i < won ? "w" : i === now ? "c" : ""; }); }

  // call after the lineup changed: announces same-team pairs and famous groups that were not there before
  function meet(before) {
    var has = function (p) { return before.indexOf(p[0]) >= 0 && before.indexOf(p[1]) >= 0; }, was = RUN.combos(before);
    var add = RUN.pairs(five).filter(function (p) { return !has(p); }), big = RUN.combos(five).filter(function (g) { return was.indexOf(g) < 0; });
    banner = "";
    if (!add.length) return;
    var gain = RUN.team(five).bonus - (before.length ? RUN.team(before).bonus : 0), first = big.filter(function (g) { return !duo[g]; }), c = add[0][0], who = [];
    add.forEach(function (p) { p.forEach(function (x) { if (who.indexOf(x) < 0) who.push(x); }); });
    big.forEach(function (g) { duo[g] = 1; }); found = found.concat(first); save();
    banner = '<p class="duo' + (big.length ? " top" : "") + '"><b>' + (big.length ? big.join("、") : era(c.d) + D.T[c.t][0] + "搭檔") + "！</b>" + who.map(short).join("＋") + (gain > 0 ? "，攻守各 +" + gain : "") + (first.length ? " <i>新發現</i>" : "") + "</p>";
  }

  // look at the tasks after anything changed; finished ones are announced on the next screen
  function check() {
    var t = five.length ? RUN.team(five) : { o: 0, e: 0 };
    GOALS.line(run, five); run.o = five.length === 5 ? t.o : 0; run.e = five.length === 5 ? t.e : 0; run.blind = blind; run.duos = Object.keys(duo).length; run.days = rec.days || 0; run.row = GOALS.row(rec, GOALS.today());
    GOALS.done(run, did).forEach(function (x) { var was = GOALS.rerolls(ndone()); did[x[0]] = 1; news.push(x[1]); run.fin.push(x[1]); if (GOALS.rerolls(ndone()) > was) run.gift = "以後每趟可以重抽 " + GOALS.rerolls(ndone()) + " 次！"; });
    save();
  }
  function told() { var n = news; news = []; return n.length ? '<p class="duo task"><b>任務完成！</b>' + n.join("、") + (run.gift && !run.said ? "。" + (run.said = run.gift) : "") + "</p>" : ""; }
  function tasks() {
    var left = GOALS.TASKS.filter(function (t) { return !did[t[0]]; }), more = GOALS.nextReroll(ndone()), have = GOALS.rerolls(ndone());
    return '<div class="tk"><h3>小任務 <span>' + ndone() + "／" + GOALS.TASKS.length + "</span></h3>" + (left.length ? "<ul>" + left.slice(0, 3).map(function (t) { return "<li>" + t[1] + "</li>"; }).join("") + "</ul>" : "<p>全部完成了！</p>") +
      (more ? "<p>再完成 " + more + " 個，每趟可以重抽 " + (have + 1) + " 次。</p>" : "") + "</div>";
  }
  // the offer of this moment: fixed in the daily challenge, random otherwise
  function deal(big, without) {
    if (day) return five.length < 5 ? plan.draft[five.length] : plan.after[k - 1][big ? 1 : 0];
    return RUN.offer(without ? pool.filter(function (c) { return without.indexOf(c) < 0; }) : pool, five, five.length < 5 ? (five.length ? "mix" : "ace") : big ? "big" : "mix", rnd);
  }
  function redraw() { return tickets && !day ? '<button class="bt2" id="rr">重抽這三張（剩 ' + tickets + " 次）</button>" : ""; }
  function onRedraw(f) { var b = q("#rr"); if (b) b.onclick = function () { if (busy) return; tickets--; f(shown); }; }

  var lost = function (list) { return RUN.seat(list).miss.filter(Boolean).length; };
  // opt.tap(i): players are clickable; opt.swap: the new card, only to warn when nobody would be left for a position; opt.call: only players who have not stepped up yet
  function lineup(opt) {
    opt = opt || {};
    var t = five.length ? RUN.team(five) : null, s = RUN.seat(five), show = !blind || five.length === 5;
    var h = '<div class="cap"><span>' + (opt.cap || "你的隊") + (t && show ? "　<strong>攻 " + Math.round(t.o) + "　守 " + Math.round(t.e) + "</strong>" : "") + "</span>" + (t && t.bonus ? "<b>搭檔 +" + t.bonus + "</b>" : "<span>同隊同年代會變強</span>") + "</div><ol>";
    RUN.SLOTS.forEach(function (p, j) {
      var i = s.at[j], c = five[i], dead = c && spent[c.n], sub = "";
      if (c && opt.swap) sub = lost(five.map(function (x, m) { return m === i ? opt.swap : x; })) > lost(five) ? '<small class="bad">位置會不對</small>' : "";
      else if (c && dead) sub = "<small>出過手</small>";
      else if (c && s.miss[i]) sub = '<small class="bad">位置不對</small>';
      h += '<li class="' + (c && c === fresh ? "in" : "") + (opt.call && dead ? " off" : "") + '"><div class="sl' + (c ? "" : " op0") + '"><b>' + p + "</b>" + POS[p] + "</div>" + (c ? '<button data-i="' + i + '"' + (opt.tap && !(opt.call && dead) ? "" : " disabled") + ' aria-label="' + esc(c.n) + "，" + POS[p] + "，進攻 " + c.o + "，防守 " + c.e + '">' + jersey(c) + "<span>" + esc(short(c)) + '</span><i>' + D.T[c.t][0] + "<br>" + era(c.d) + "</i>" + sub + "</button>" : '<div class="em">缺</div>') + "</li>";
    });
    fresh = null;
    var me = q("#me"); me.className = "me" + (opt.tap ? " sw" : ""); me.innerHTML = h + "</ol>";
    if (opt.tap) me.querySelectorAll("button:enabled").forEach(function (x) { x.onclick = function () { opt.tap(+x.dataset.i); }; });
  }
  // facts only: which team and decade, who, positions, numbers. Working out who is worth it is the game.
  function cards(cs) {
    shown = cs;
    var at = five.length < 5 && five.length ? RUN.seat(five).at : null;
    return '<div class="cs">' + cs.map(function (c, i) {
      var gold = RUN.legend(c), t = blind ? "" : (c.h[1] ? "<i>MVP" + times(c.h[1]) + "</i>" : "") + (c.h[3] ? '<i class="d">防守王' + times(c.h[3]) + "</i>" : "");
      return '<button class="cd' + (gold ? " gold" : "") + '" data-i="' + i + '"><span class="tm"><b>' + D.T[c.t][0] + "</b>" + era(c.d) + "</span>" + jersey(c, blind ? "?" : "") + "<b" + (/[^ -]{13}/.test(c.n) ? ' class="ln"' : "") + ">" + esc(c.n) + "</b>" +
        '<span class="ps">' + c.q.map(function (p) { return '<u class="' + (at && at[RUN.SLOTS.indexOf(p)] < 0 ? "on" : "") + '"><b>' + p + "</b> " + POS[p] + "</u>"; }).join("") + '</span><span class="tg">' + (c.b ? '<i class="up">收藏 +' + c.b + "</i>" : "") + (gold ? '<i class="g">傳奇</i>' : "") + t + "</span></button>";
    }).join("") + "</div>";
  }
  // pick(c) runs after a tap; in hard mode the numbers flip over first and the choice is final
  function choose(cs, pick) {
    all(".cd").forEach(function (b) {
      b.onclick = function () {
        if (busy) return;
        var c = cs[+b.dataset.i];
        all(".cd").forEach(function (o) { o.classList.toggle("yes", o === b); o.classList.toggle("no", o !== b); });
        if (!blind) return pick(c);
        busy = 1;
        var top = cs.slice().sort(function (x, y) { return y.o + y.e - x.o - x.e; })[0];
        all(".cd").forEach(function (o, i) { o.disabled = true; o.classList.add("flip"); o.querySelector(".nu").outerHTML = digits(cs[i], D.T[cs[i].t][2]); });
        q("#say").textContent = c === top ? "三個裡最全面的就是他！" : short(top) + " 更全面（攻 " + top.o + "、守 " + top.e + "）。";
        wait(function () { busy = 0; pick(c); }, 1300);
      };
    });
  }
  function draft(without) {
    var n = five.length, cs = deal(0, without), slot = RUN.SLOTS[n], now = GOALS.today(), played = rec.last === now, row = GOALS.row(rec, now);
    ladder(0, -1);
    var h = day ? "挑你的" + POS[slot] + "（" + slot + "）" : n ? "再挑 " + (5 - n) + " 個隊友" : "先選你的王牌";
    var sub = day ? (n ? "每個位置三選一。" : "今天每個人碰到的牌和對手都一樣。") : n ? "亮起來的位置是你還缺的。" : "組一支球星隊，連贏 10 支真實的 NBA 球隊。越後面越強。";
    q("#st").innerHTML = "<h2>" + h + "</h2>" + (banner || '<p class="sub">' + sub + "</p>") + told() + cards(cs) + '<p class="say" id="say"></p>' + redraw() +
      (n ? "" : day ? '<button class="bt2" id="bk">回到一般闖關</button>' :
        '<button class="bt2 dy" id="dy">每日挑戰 ' + md(now) + "<small>" + (played ? "第一次 " + rec.first + " 連勝，最好 " + rec.best + " 連勝" : "每個人的牌和對手都一樣，今天還沒玩") + (row > 1 ? "，連續 " + row + " 天" : "") + "</small></button>" + tasks() +
        '<div class="hv"><button class="bt2" id="md">懂球模式：' + (hard ? "開" : "關") + "<small>" + (hard ? "點一下，數字會攤開" : "藏起數字，考你懂不懂球") + '</small></button><button class="bt2" id="al">圖鑑<small>球衣 ' + have() + "／" + D.C.length + "<br>名組合 " + ngroup() + "</small></button></div>");
    banner = ""; lineup(); onRedraw(draft);
    if (!n && day) q("#bk").onclick = function () { start(); };
    if (!n && !day) { q("#al").onclick = album; q("#dy").onclick = function () { start(GOALS.today()); }; q("#md").onclick = function () { hard = !hard; save(); start(); }; }
    choose(cs, function (c) {
      if (busy) return; busy = 1;
      wait(function () { busy = 0; var old = five.slice(); five.push(c); worn[key(c)] = c; fresh = c; meet(old); check(); five.length === 5 ? route() : draft(); up(); }, blind ? 0 : 260);
    });
  }
  function style(o) { return o.x > .55 ? "攻比守強，防守要頂住" : o.x < -.55 ? "守比攻強，進攻要夠" : "攻守平均"; }
  function foeCard(o, tag, prize) {
    var p = Math.max(1, Math.min(99, Math.round(100 * RUN.odds(five, o)))), t = D.T[D.A[o.t]];
    return '<button class="op" style="background:linear-gradient(150deg,' + t[1] + ',#0b0c0f 135%)"><em>' + tag + "</em><span>" + o.s + '</span><span class="big">' + o.n + '</span><span class="rc">' + o.w + "–" + o.l + "</span><span>得分第 " + o.r[0] + "<br>失分控制第 " + o.r[1] + '</span><span class="ds">' + style(o) + '</span><span class="od">贏面 <b>' + p + "%</b></span>" + (prize ? '<span class="pz">' + prize + "</span>" : "") + "</button>";
  }
  function route(note) {
    // the harder of the two is the one this lineup is less likely to beat, whatever its record
    var two = lad[k].slice().sort(function (a, b) { return RUN.odds(five, b) - RUN.odds(five, a); }), end = two.length === 1;
    ladder(k, k); shown = [];
    q("#st").innerHTML = "<h2>第 " + (k + 1) + " 關" + (end ? "，最後一關" : "：選你的對手") + "</h2>" + (banner || '<p class="sub">' + (note || (k ? k + " 連勝中" : "你的隊組好了")) + "</p>") + told() + '<div class="rt' + (end ? " one" : "") + '">' +
      (end ? foeCard(two[0], "頂級強隊", "贏了：全部過關") : foeCard(two[0], "打穩的", "贏了：球星三選一") + foeCard(two[1], "打硬仗", "贏了：大牌三選一")) + "</div>";
    banner = ""; lineup(); up();
    all(".op").forEach(function (b, i) { b.onclick = function () { foe = two[i]; foe.big = i === 1; game(); }; });
  }
  function game() {
    var dice = day ? RUN.seeded([day, k, foe.s, foe.t, again].join("|")) : rnd, free = five.some(function (c) { return !spent[c.n]; }), g = RUN.play(five, foe, dice, free), i = 0, N = g.a.length - 1, mx = 12, W = 600, H = 170;
    g.a.forEach(function (v, j) { mx = Math.max(mx, Math.abs(v - g.b[j])); });
    var X = function (j) { return 12 + (W - 24) * j / N; }, Y = function (v) { return H / 2 - v * (H / 2 - 16) / mx; };
    q("#st").innerHTML = '<h2 id="qt">第 1 節</h2><p class="sub" id="qs">第 ' + (k + 1) + ' 關</p><div class="sb"><div><span>你的隊</span><b id="a">0</b></div><em>：</em><div><span>' + foe.s + " " + foe.n + '</span><b id="b">0</b></div></div><svg class="lc" viewBox="0 0 ' + W + " " + H + '" aria-hidden="true"><line x1="0" x2="' + W + '" y1="' + H / 2 + '" y2="' + H / 2 + '"/><text x="12" y="22">領先</text><text x="12" y="' + (H - 10) + '">落後</text><path id="ln"/></svg><p class="say" id="say"></p><button class="bt2" id="sk">直接看結果</button>';
    lineup(); up();
    function show(j) {
      q("#a").textContent = g.a[j]; q("#b").textContent = g.b[j]; q("#a").className = g.a[j] >= g.b[j] ? "lead" : "b"; q("#b").className = g.b[j] >= g.a[j] ? "lead" : "b";
      q("#qt").textContent = j === N ? "比賽結束" : j >= N - 3 && Math.abs(g.a[j] - g.b[j]) <= 6 ? "最後一分鐘！" : "第 " + (1 + Math.floor(j * 4 / N)) + " 節";
      var s = ""; for (var m = 0; m <= j; m++) s += (m ? "L" : "M") + X(m).toFixed(1) + " " + Y(g.a[m] - g.b[m]).toFixed(1); q("#ln").setAttribute("d", s);
    }
    function finish(ms) { show(N); if (g.call) return crunch(); wait(function () { over(g); }, ms); }
    function tick() { if (i === N) return finish(700); show(i); i++; timer = setTimeout(tick, i >= N - 3 && Math.abs(g.a[i] - g.b[i]) <= 6 ? 520 : 100); }
    // last possession: the player decides who takes the shot, or who guards it
    function crunch() {
      var shot = g.call === "shot";
      q("#sk").remove(); q("#qt").textContent = "最後 8 秒，" + (shot ? "落後 1 分！" : "領先 1 分！"); q("#qs").textContent = "每個球星整趟只能站出來一次，省著用。";
      q("#say").textContent = shot ? "最後一球，給誰投？" : "他們要投最後一球，派誰去守？";
      lineup({ cap: shot ? "選一個人出手" : "選一個人去守", call: 1, tap: function (i) {
        var c = five[i]; spent[c.n] = 1; lineup();
        q("#say").textContent = shot ? short(c) + " 出手……" : short(c) + " 貼上去……";
        wait(function () {
          var ok = RUN.settle(g, c, i, dice); show(N);
          q("#qt").textContent = shot ? (ok ? "進了！！" : "沒進……") : ok ? "守住了！！" : "被投進了……"; q("#say").textContent = "";
          wait(function () { over(g); }, 1300);
        }, 1300);
      } });
      q("#me").scrollIntoView({ block: "nearest", behavior: calm ? "auto" : "smooth" });
    }
    q("#sk").onclick = function () { clearTimeout(timer); finish(0); };
    calm ? finish(200) : tick();
  }
  function story(g) {
    if (g.hero) { var n = short(g.hero[0]); return g.hero[1] === "shot" ? n + (g.hero[2] ? " 投進致勝球！" : " 最後一球沒進。") : n + (g.hero[2] ? " 守住最後一球！" : " 沒守住最後一球。"); }
    var m = Math.max.apply(0, g.pts); return short(five[g.pts.indexOf(m)]) + " 拿 " + m + " 分。";
  }
  function over(g) {
    var sc = g.us + "：" + g.them;
    if (!g.win) {
      if (!again) return end(g);
      again = 0; run.rematch = 1;
      q("#st").innerHTML = "<h2>輸了，" + sc + '</h2><p class="sub">' + story(g) + '</p><p class="say" style="margin:24px 0 18px">你有一次重賽的機會，整趟只有這一次。</p><button class="bt1" id="re">重賽</button><button class="bt2" id="qu">不打了，看成績</button>';
      lineup(); q("#re").onclick = game; q("#qu").onclick = function () { end(g); };
      return;
    }
    k++; ladder(k, -1); GOALS.won(run, five, foe.big || k === 10, g.hero); check();
    if (k === 10) return end(g);
    prize(g);
  }
  function prize(g, without) {
    var cs = deal(foe.big, without);
    q("#st").innerHTML = "<h2>贏了，" + g.us + "：" + g.them + "！" + k + ' 連勝</h2><p class="sub">' + story(g) + (foe.big ? "打贏硬仗，三個都是大牌：" : "挑一個球星換進來：") + "</p>" + told() + cards(cs) + '<p class="say" id="say"></p><button class="bt2" id="ks">不換，打下一關</button>' + redraw();
    lineup(); up(); onRedraw(function (old) { prize(g, old); });
    q("#ks").onclick = function () { if (!busy) route(); };
    choose(cs, function (c) {
      q("#say").textContent = short(c) + " 要換掉誰？在下面點一個人。"; q("#ks").textContent = "算了，不換"; if (q("#rr")) q("#rr").remove();
      lineup({ cap: "點一個人換下來", swap: c, tap: function (i) {
        var old = five.slice(), out = five[i], a = RUN.team(old), b; five[i] = c; worn[key(c)] = c; fresh = c; run.swaps++; meet(old); check(); b = RUN.team(five);
        route(short(c) + " 上場，" + short(out) + " 離隊。你的隊攻 " + sign(b.o - a.o) + "、守 " + sign(b.e - a.e));
      } });
      q("#me").scrollIntoView({ block: "nearest", behavior: calm ? "auto" : "smooth" });
    });
  }
  function end(g) {
    var first = day && rec.last !== day, b = day ? (first ? 0 : rec.best) : best[+hard], top = k > b, left = 9 - k, lv = {}, add, more = [];
    if (day) rec = GOALS.record(rec, day, k); else if (top) best[+hard] = k;
    Object.keys(worn).forEach(function (x) { lv[worn[x].t] = plus(worn[x].t); });
    add = Object.keys(worn).filter(function (x) { return !got[x]; }); add.forEach(function (x) { got[x] = 1; });
    Object.keys(lv).forEach(function (t) { var n = plus(t); if (n > lv[t]) more.push(D.T[t][0] + (n === 3 ? "收齊" : "收到 3 件") + "，以後" + D.T[t][0] + "球員攻守 +" + n); });
    check(); news = []; ladder(k, -1); head();
    var line = k === 10 ? "你打敗了 " + foe.s + " " + foe.n + "（" + foe.w + "–" + foe.l + "），全部過關！" : "第 " + (k + 1) + " 關輸給 " + foe.s + " " + foe.n + "，" + g.us + "：" + g.them + "。" + (left ? "再贏 " + (left + 1) + " 場就全部過關。" : "就差最後這一場！");
    q("#st").innerHTML = "<h2>" + (k === 10 ? "通關！" : "這趟結束了") + '</h2><p class="fin">' + k + "<small>連勝</small></p><p>" + line + '</p><p class="say" style="margin:10px 0 8px">' + (first ? "今天的成績就是 " + k + " 連勝" + (rec.row > 1 ? "，連續 " + rec.row + " 天！" : "。") : top ? (day ? "今天的新高！" : "你的新紀錄！") : b ? (day ? "你今天最高 " : "你的最高紀錄是 ") + b + " 連勝。" : "換一組人再試一次！") + '</p><ul class="gt"><li>' + (add.length ? "新球衣 " + add.length + " 件：" + add.slice(0, 8).map(function (x) { return short(worn[x]); }).join("、") + (add.length > 8 ? "…" : "") : "這趟用過的球衣你都有了") + "</li>" + more.map(function (x) { return '<li class="hi">' + x + "</li>"; }).join("") + (run.fin.length ? '<li class="hi">完成 ' + run.fin.length + " 個任務：" + run.fin.join("、") + "</li>" : "") + (run.gift ? '<li class="hi">' + run.gift + "</li>" : "") + "<li>" + (found.length ? "新名組合：" + found.join("、") : "這趟沒有挖到名組合。想想看誰是經典搭檔") + '</li></ul><button class="bt1" id="ag">' + (day ? "同一題再試一次" : "再來一次") + "</button>" + (day ? '<button class="bt2" id="bk">回到一般闖關</button>' : "") + tasks() + '<div class="hv"><button class="bt2" id="al">圖鑑<small>球衣 ' + have() + "／" + D.C.length + "<br>名組合 " + ngroup() + '</small></button><button class="bt2" id="cp">複製戰績</button></div>';
    lineup(); up();
    q("#ag").onclick = function () { start(day); }; if (day) q("#bk").onclick = function () { start(); }; q("#al").onclick = album;
    q("#cp").onclick = function () {
      var s = day ? "連勝闖關 每日挑戰 " + md(day) + "：" + rec.first + " 連勝 " + "🟧".repeat(rec.first) + "⬛".repeat(10 - rec.first) + (rec.row > 1 ? "\n連續 " + rec.row + " 天" : "") : "連勝闖關" + (blind ? "（懂球模式）" : "") + "：" + k + " 連勝 " + "🟧".repeat(k) + "⬛".repeat(10 - k) + "\n" + five.map(short).join("／") + (k < 10 ? "\n輸給 " + foe.s + " " + foe.n + " " + g.us + "：" + g.them : "\n最後打敗 " + foe.s + " " + foe.n);
      navigator.clipboard.writeText(s).then(function () { q("#cp").textContent = "已複製"; }, function () { q("#cp").textContent = "複製失敗"; });
    };
  }
  function album() {
    clearTimeout(timer); five = []; shown = [];
    var nm = function (n) { return esc(short(D.C.filter(function (c) { return c.n === n; })[0])); };
    app.innerHTML = '<div class="hd"><h1>圖鑑</h1><span>球衣 ' + have() + "／" + D.C.length + '</span></div><button class="bt1" id="bk" style="margin-top:14px">再打一趟</button><h3 class="ah">小任務 <span>' + ndone() + "／" + GOALS.TASKS.length + '</span></h3><ul class="dl tasks">' + GOALS.TASKS.map(function (t) { return '<li class="' + (did[t[0]] ? "ok" : "no") + '"><b>' + (did[t[0]] ? "完成" : "") + "</b>" + t[1] + "</li>"; }).join("") + '</ul><h3 class="ah">名組合 <span>' + ngroup() + '</span></h3><ul class="dl">' +
      GROUPS.slice().sort(function (a, b) { return (duo[b[0]] || 0) - (duo[a[0]] || 0); }).map(function (g) { return duo[g[0]] ? "<li><b>" + g[0] + "</b>" + g[1].map(nm).join("＋") + "</li>" : '<li class="no"><b>？？？</b>' + D.T[g[2]][0] + "，" + era(g[3]) + "，" + g[1].length + " 個人</li>"; }).join("") + '</ul><h3 class="ah">球衣 <span>' + have() + "／" + D.C.length + '</span></h3><p class="sub">一支球隊收到 3 件，這隊的球員攻守 +1；收齊 +3。每日挑戰不加。</p>' +
      Object.keys(TEAMS).sort(function (a, b) { return owned(b) - owned(a) || TEAMS[b].length - TEAMS[a].length; }).map(function (t) {
        return '<h3 class="ah">' + D.T[t][0] + " <span>" + owned(t) + "／" + TEAMS[t].length + (plus(t) ? "，攻守 +" + plus(t) : "") + '</span></h3><div class="ab">' + TEAMS[t].slice().sort(function (a, b) { return (got[key(b)] || 0) - (got[key(a)] || 0); }).map(function (c) { return "<div>" + jersey(c, got[key(c)] ? "" : "x") + "<span>" + (got[key(c)] ? esc(short(c)) : "") + "<br>" + era(c.d) + "</span></div>"; }).join("") + "</div>";
      }).join("");
    q("#bk").onclick = function () { start(); }; scrollTo(0, 0);
  }
  function start(date) {
    clearTimeout(timer); day = date || ""; plan = day ? RUN.daily(D.C, D.O, day) : null; blind = hard && !day;
    pool = D.C.map(function (c) { var b = plus(c.t), x = {}, i; if (!b) return c; for (i in c) x[i] = c[i]; x.o = Math.min(99, c.o + b); x.e = Math.min(99, c.e + b); x.b = b; return x; });
    five = []; k = 0; again = 1; busy = 0; spent = {}; found = []; fresh = null; banner = ""; news = []; worn = {}; run = GOALS.begin(); run.fin = []; tickets = GOALS.rerolls(ndone());
    lad = plan ? plan.ladder : RUN.ladder(D.O, rnd); frame(); draft(); scrollTo(0, 0);
  }
  start();
})();
