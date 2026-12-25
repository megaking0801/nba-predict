// Screens of the streak run game. Needs D (data.json), V (daily.json), RUN, GOALS and L (text_zh.js or text_en.js).
(function () {
  var app = document.getElementById("app"), calm = matchMedia("(prefers-reduced-motion:reduce)").matches, rnd = Math.random, KEY = "streak-run", S;
  var five, lad, k, foe, tries, again, busy, timer, spent, fresh, found, used, banner, prior, ready;
  // day: date of the daily challenge or ""; own: this is the day's first run; blind: numbers hidden in this run; run: counters
  // for the tasks; tickets: redraws left; worn: jerseys used in this run
  var day, version, plan, own, begun, blind, run, pool, tickets, worn, news;
  var JERSEY = { "Trail Blazers": "BLAZERS", SuperSonics: "SONICS", Timberwolves: "WOLVES", Cavaliers: "CAVS", Mavericks: "MAVS" };
  RUN.init(D.F);
  var GROUPS = []; D.F.forEach(function (f) { if (!GROUPS.some(function (g) { return g[0] === f[0]; })) GROUPS.push(f); });

  // the record is read again before every write, so two open tabs do not undo each other
  function load() {
    var x = null; try { x = localStorage.getItem(KEY); } catch (e) {}
    if (x === null && S) return S; // storing is not possible here: this page's own memory is all there is
    try { x = JSON.parse(x); } catch (e) { x = null; }
    return GOALS.clean(x);
  }
  // hard: only given when the player switches expert mode; otherwise the stored setting stays, whichever tab saves
  function save(hard) { S = GOALS.merge(load(), S); if (hard !== undefined) S.hard = hard; try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) {} }
  function add(list, x) { if (list.indexOf(x) >= 0) return false; list.push(x); return true; }
  function hit(name, wins) { if (window.gtag) { var p = { mode: day ? "daily" : blind ? "expert" : "normal" }; if (wins !== undefined) p.wins = wins; gtag("event", name, p); } }
  S = load();

  var esc = function (s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); };
  var SHORT = { "Kobe Bryant": "Kobe", "Shai Gilgeous-Alexander": "SGA", "Giannis Antetokounmpo": "Giannis", "Kareem Abdul-Jabbar": "Kareem", "Magic Johnson": "Magic", "LeBron James": "LeBron", "Yao Ming": "Yao", "Victor Wembanyama": "Wemby", "Fat Lever": "Lever" };
  var last = function (c) { return SHORT[c.n] || c.n.replace(/ (Jr\.|Sr\.)$/, "").split(" ").pop(); }, shown = [];
  // family name, or the full name while another player with the same family name is on the screen
  var short = function (c) { return (five || []).concat(shown).some(function (x) { return x.n !== c.n && last(x) === last(c); }) ? c.n : last(c); };
  var q = function (s) { return app.querySelector(s); }, all = function (s) { return [].slice.call(app.querySelectorAll(s)); };
  var key = function (c) { return c.n + "|" + c.t + "|" + c.d; }, times = function (n) { return n > 1 ? "×" + n : ""; };
  var has = function (c) { return S.got.indexOf(key(c)) >= 0; }, have = function () { return D.C.filter(has).length; };
  var jerseys = function () { return L.jerseys(have(), D.C.length); }, groups = function () { return L.groups(S.duo.length, GROUPS.length); };
  var wait = function (f, ms) { timer = setTimeout(f, calm ? Math.min(ms, 300) : ms); };
  // a new screen: go to its top and let screen readers start at its headline
  function focus() { var h = q("#st h2"); if (h) { h.tabIndex = -1; h.focus({ preventScroll: true }); } }
  function up() { scrollTo({ top: 0, behavior: calm ? "auto" : "smooth" }); focus(); }
  function tell(s) { q("#rd").textContent = s; }
  var TEAMS = {}; D.C.forEach(function (c) { (TEAMS[c.t] = TEAMS[c.t] || []).push(c); });
  var owned = function (t) { return TEAMS[t].filter(has).length; }, plus = function (t) { return GOALS.bonus(owned(t), TEAMS[t].length); };
  // the change the player sees between two shown numbers
  function change(a, b) { var v = Math.round(b) - Math.round(a); return v > 0 ? "+" + v : v < 0 ? "−" + -v : "±0"; }
  // a score is never split over two lines
  function score(g) { return '<span class="nw">' + L.score(g.us, g.them) + "</span>"; }
  function percent(o) { return Math.max(1, Math.min(99, Math.round(100 * RUN.odds(five, o)))); }

  function digits(c, ink) {
    return '<g class="nu" fill="' + ink + '"><path d="M50 60V94" stroke="' + ink + '" opacity=".45"/><text x="32" y="79" font-size="24">' + c.o + '</text><text x="68" y="79" font-size="24">' + c.e + '</text><text x="32" y="94" font-size="11">' + L.off + '</text><text x="68" y="94" font-size="11">' + L.def + "</text></g>";
  }
  function jersey(c, mode) { // "?" numbers hidden, "x" not collected yet, otherwise numbers shown
    var t = D.T[c.t], off = mode === "x", nm = JERSEY[c.t] || c.t.toUpperCase(), fs = Math.min(15, 62 / (nm.length * .68)), ink = off ? "var(--muted)" : t[2];
    return '<svg class="js" viewBox="8 0 84 112" aria-hidden="true"><path d="M31 4L41 4Q50 14 59 4L69 4Q69 27 85 37L85 105Q50 111 15 105L15 37Q31 27 31 4Z" fill="' + (off ? "var(--tile)" : t[1]) + '" stroke="' + (off ? "var(--line2)" : "rgba(255,255,255,.38)") + '"/>' +
      (off ? "" : '<path d="M41 4Q50 14 59 4M31 4Q31 27 15 37M69 4Q69 27 85 37M15 99Q50 105 85 99" fill="none" stroke="' + t[3] + '" stroke-width="3"/><text x="50" y="47" font-size="' + fs.toFixed(1) + '" fill="' + ink + '">' + esc(nm) + "</text>") +
      (mode ? '<text class="nu" x="50" y="86" font-size="42" fill="' + ink + '">?</text>' : digits(c, ink)) + "</svg>";
  }
  function frame() {
    app.innerHTML = '<div class="hd"><h1>' + L.title + (day ? "<em>" + L.daily(L.date(day)) + "</em>" : blind ? "<em>" + L.expert + "</em>" : "") + '</h1><span id="best"></span></div><ol class="ld" aria-hidden="true">' + RUN.LEVELS.map(function () { return "<li></li>"; }).join("") +
      '</ol><p class="vh" id="rd" role="status"></p><section class="st" id="st"></section><section class="me" id="me"></section><p class="ft">' + L.source + "</p>";
    head();
  }
  function head() {
    var b = day ? S.day.last === day && S.day.best : S.best[+blind];
    q("#best").textContent = b ? L.best(b, !!day) : L.rounds;
  }
  function ladder(won, now) { all(".ld li").forEach(function (li, i) { li.className = i < won ? "w" : i === now ? "c" : ""; }); }

  // call after the lineup changed: announces same-team pairs and famous groups that were not there before
  function meet(before) {
    var old = function (p) { return before.indexOf(p[0]) >= 0 && before.indexOf(p[1]) >= 0; }, was = RUN.combos(before);
    var pairs = RUN.pairs(five).filter(function (p) { return !old(p); }), big = RUN.combos(five).filter(function (g) { return was.indexOf(g) < 0; });
    banner = "";
    if (!pairs.length) return;
    var gain = RUN.team(five).bonus - (before.length ? RUN.team(before).bonus : 0), c = pairs[0][0], who = [], first;
    pairs.forEach(function (p) { p.forEach(function (x) { add(who, x); }); });
    S = GOALS.merge(load(), S); first = big.filter(function (g) { return add(S.duo, g); }); found = found.concat(first); big.forEach(function (g) { add(used, g); }); save();
    banner = '<p class="duo' + (big.length ? " top" : "") + '"><b>' + (big.length ? big.map(function (g) { return L.combo[g]; }).join(L.list) : L.pair(c.d, c.t)) + L.bang + "</b>" + who.map(short).join(L.plus) + (gain > 0 ? L.gain(gain) : "") + (first.length ? " <i>" + L.fresh + "</i>" : "") + "</p>";
  }

  // look at the tasks after anything changed; finished ones are announced on the next screen
  function check() {
    S = GOALS.merge(load(), S);
    var t = five.length === 5 ? RUN.team(five) : { o: 0, e: 0 }, did = {}; S.did.forEach(function (x) { did[x] = 1; });
    GOALS.line(run, five); run.o = Math.round(t.o); run.e = Math.round(t.e); run.blind = blind; run.duos = S.duo.length; run.days = S.day.days || 0; run.row = GOALS.row(S.day, GOALS.today());
    GOALS.done(run, did).forEach(function (x) { var was = GOALS.rerolls(S.did.length), now; add(S.did, x[0]); now = GOALS.rerolls(S.did.length); news.push(L.task[x[0]]); run.fin.push(L.task[x[0]]); if (now > was) run.gift = L.gift(now); });
    save();
  }
  function told() { var n = news; news = []; return n.length ? '<p class="duo task"><b>' + L.taskDone + "</b>" + n.join(L.list) + (run.gift && !run.said ? L.stop + (run.said = run.gift) : "") + "</p>" : ""; }
  function tasks() {
    var left = GOALS.TASKS.filter(function (t) { return S.did.indexOf(t[0]) < 0; }), n = S.did.length, more = GOALS.nextReroll(n);
    return '<div class="tk"><h3>' + L.tasks + " <span>" + n + L.of + GOALS.TASKS.length + "</span></h3>" + (left.length ? "<ul>" + left.slice(0, 3).map(function (t) { return "<li>" + L.task[t[0]] + "</li>"; }).join("") + "</ul>" : "<p>" + L.allDone + "</p>") +
      (more ? "<p>" + L.nextGift(more, GOALS.rerolls(n) + 1) + "</p>" : "") + "</div>";
  }
  function dailyButton(text) {
    var now = GOALS.today(), row = GOALS.row(S.day, now);
    return '<button class="bt2 dy" id="dy">' + text(L.date(now)) + "<small>" + (S.day.last === now ? L.dailyOld(S.day.first, S.day.best) : S.day.last > now ? L.dailyPast : L.dailyNew) + (row > 1 ? L.row(row) : "") + "</small></button>";
  }
  function onDaily() { q("#dy").onclick = function () { start(GOALS.today()); }; }
  // the offer of this moment: fixed in the daily challenge, random otherwise
  function deal(big, without) {
    if (day) return five.length < 5 ? plan.draft[five.length] : plan.after[k - 1][big ? 1 : 0];
    return RUN.offer(without ? pool.filter(function (c) { return without.indexOf(c) < 0; }) : pool, five, five.length < 5 ? (five.length ? "mix" : "ace") : big ? "big" : "mix", rnd);
  }
  function redraw() { return tickets && !day ? '<button class="bt2" id="rr">' + L.redraw(tickets) + "</button>" : ""; }
  function onRedraw(f) { var b = q("#rr"); if (b) b.onclick = function () { if (busy) return; tickets--; f(shown); focus(); }; }

  var lost = function (list) { return RUN.seat(list).miss.filter(Boolean).length; };
  // opt.tap(i): players are clickable; opt.swap: the new card, only to warn when nobody would be left for a position; opt.call: only players who have not stepped up yet
  function lineup(opt) {
    opt = opt || {};
    var t = five.length ? RUN.team(five) : null, s = RUN.seat(five), show = !blind || five.length === 5;
    var h = '<div class="cap"><span>' + (opt.cap || L.yours) + (t && show ? ' <strong class="nw">' + L.ratings(Math.round(t.o), Math.round(t.e)) + "</strong>" : "") + "</span>" + (t && t.bonus ? "<b>" + L.bonus(t.bonus) + "</b>" : "<span>" + L.hint + "</span>") + "</div><ol>";
    RUN.SLOTS.forEach(function (p, j) {
      var i = s.at[j], c = five[i], dead = c && spent[c.n], bad = "", sub;
      if (c && opt.swap) bad = lost(five.map(function (x, m) { return m === i ? opt.swap : x; })) > lost(five) ? L.willMiss : "";
      else if (c && !dead && s.miss[i]) bad = L.misses;
      sub = bad ? '<small class="bad">' + bad + "</small>" : dead && !opt.swap ? "<small>" + L.spent + "</small>" : "";
      h += '<li class="' + (c && c === fresh ? "in" : "") + (opt.call && dead ? " off" : "") + '"><div class="sl' + (c ? "" : " op0") + '"><b>' + p + "</b>" + L.pos[p] + "</div>" + (c ? '<button data-i="' + i + '"' + (opt.tap && !(opt.call && dead) ? "" : " disabled") + ' aria-label="' + esc(c.n) + ", " + L.pos[p] + (show ? L.spoken(c.o, c.e) : "") + (sub ? L.comma + sub.replace(/<[^>]+>/g, "") : "") + '">' + jersey(c) + "<span>" + esc(short(c)) + "</span><i>" + L.mini(c.t) + "<br>" + L.era(c.d) + "</i>" + sub + "</button>" : '<div class="em">' + L.empty + "</div>") + "</li>";
    });
    fresh = null;
    var me = q("#me"); me.className = "me" + (opt.tap ? " sw" : ""); me.innerHTML = h + "</ol>";
    if (opt.tap) me.querySelectorAll("button:enabled").forEach(function (x) { x.onclick = function () { opt.tap(+x.dataset.i); }; });
  }
  // facts only: which team and decade, who, positions, numbers. Working out who is worth it is the game.
  function cards(cs) {
    shown = cs;
    var n = five.length, at = n < 5 && n ? RUN.seat(five).at : null, on = function (p) { return day ? n < 5 && p === RUN.SLOTS[n] : at && at[RUN.SLOTS.indexOf(p)] < 0; };
    return '<div class="cs">' + cs.map(function (c, i) {
      var gold = RUN.legend(c), t = blind ? "" : (c.h[1] ? "<i>" + L.mvp + times(c.h[1]) + "</i>" : "") + (c.h[3] ? '<i class="d">' + L.dpoy + times(c.h[3]) + "</i>" : "");
      return '<button class="cd' + (gold ? " gold" : "") + '" data-i="' + i + '"><span class="tm"><b>' + L.team(c.t) + "</b>" + L.era(c.d) + "</span>" + jersey(c, blind ? "?" : "") + "<b" + (/[^ -]{10}/.test(c.n) ? ' class="ln"' : "") + ">" + esc(c.n) + "</b>" + (blind ? "" : '<span class="vh">' + L.spoken(c.o, c.e) + "</span>") +
        '<span class="ps">' + c.q.map(function (p) { return "<u" + (on(p) ? ' class="on"' : "") + ">" + L.chip(p) + "</u>"; }).join("") + '</span><span class="tg">' + (c.b ? '<i class="up">' + L.set(c.b) + "</i>" : "") + (gold ? '<i class="g">' + L.legend + "</i>" : "") + t + "</span></button>";
    }).join("") + "</div>";
  }
  // pick(c) runs after a tap; in expert mode the numbers flip over first and the choice is final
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
        q("#say").textContent = c.o + c.e >= top.o + top.e ? L.bestOfThree : L.better(short(top), top.o, top.e); tell(q("#say").textContent);
        wait(function () { busy = 0; pick(c); }, 1300);
      };
    });
  }
  function draft(without) {
    var n = five.length, cs = deal(0, without);
    ladder(0, -1);
    var h = day ? L.pickSlot(RUN.SLOTS[n]) : n ? L.pickMore(5 - n) : L.pickAce, sub = day ? (n ? L.dailyMore : L.dailyFirst) : n ? L.open : L.intro;
    q("#st").innerHTML = "<h2>" + h + "</h2>" + (banner || '<p class="sub">' + sub + "</p>") + told() + cards(cs) + '<p class="say" id="say"></p>' + redraw() +
      (n ? "" : day ? '<button class="bt2" id="bk">' + L.normal + "</button>" : dailyButton(L.daily) + tasks() +
        '<div class="hv"><button class="bt2" id="md">' + (S.hard ? L.expertOn : L.expertOff) + "<small>" + (S.hard ? L.expertTap : L.expertWhy) + '</small></button><button class="bt2" id="al">' + L.album + "<small>" + jerseys() + "<br>" + groups() + "</small></button></div>");
    banner = ""; lineup(); onRedraw(draft);
    if (!n && day) q("#bk").onclick = function () { start(); };
    if (!n && !day) { onDaily(); q("#al").onclick = album; q("#md").onclick = function () { save(S.hard ? 0 : 1); start(); }; }
    choose(cs, function (c) {
      if (busy) return; busy = 1;
      wait(function () { busy = 0; if (!n) hit("run_start"); var old = five.slice(); five.push(c); worn[key(c)] = c; fresh = c; meet(old); check(); five.length === 5 ? route() : (draft(), up()); }, blind ? 0 : 260);
    });
  }
  function foeCard(o, tag, prize) {
    var t = D.T[D.A[o.t]];
    return '<button class="op" style="background:linear-gradient(150deg,' + t[1] + ',#0b0c0f 135%)"><em>' + tag + "</em><span>" + o.s + '</span><span class="big">' + L.team(D.A[o.t]) + '</span><span class="rc">' + o.w + "–" + o.l + "</span><span>" + L.ranks(o.r[0], o.r[1]) + '</span><span class="ds">' + L.styles[o.x > .55 ? 0 : o.x < -.55 ? 1 : 2] + '</span><span class="od">' + L.chance(percent(o)) + '</span><span class="pz">' + prize + "</span></button>";
  }
  function route(note) {
    // the harder of the two is the one this lineup is less likely to beat, whatever its record
    var two = lad[k].slice().sort(function (a, b) { return RUN.odds(five, b) - RUN.odds(five, a); }), end = two.length === 1;
    ladder(k, k); shown = []; tries = 0;
    q("#st").innerHTML = "<h2>" + L.round(k + 1) + (end ? L.lastRound : L.choose) + "</h2>" + (banner || '<p class="sub">' + (note || (k ? L.streak(k) : L.ready)) + "</p>") + told() + '<div class="rt' + (end ? " one" : "") + '">' +
      (end ? foeCard(two[0], L.last, L.lastPrize) : foeCard(two[0], L.safe, L.safePrize) + foeCard(two[1], L.hard, L.hardPrize)) + "</div>";
    banner = ""; lineup(); up();
    all(".op").forEach(function (b, i) { b.onclick = function () { foe = two[i]; foe.big = i === 1; game(); }; });
  }
  function game() {
    if (day && !begun) { begun = 1; S = GOALS.merge(load(), S); own = GOALS.counts(S.day, day); if (own) S.day = GOALS.open(S.day, day); save(); }
    var dice = day ? RUN.dice(day, version, k, foe, tries) : rnd, free = five.some(function (c) { return !spent[c.n]; }), g = RUN.play(five, foe, dice, free), i = 0, N = g.a.length - 1, mx = 12, W = 600, H = 170;
    g.a.forEach(function (v, j) { mx = Math.max(mx, Math.abs(v - g.b[j])); });
    var X = function (j) { return 12 + (W - 24) * j / N; }, Y = function (v) { return H / 2 - v * (H / 2 - 16) / mx; };
    q("#st").innerHTML = '<h2 id="qt">' + L.quarter(1) + '</h2><p class="sub" id="qs">' + L.round(k + 1) + '</p><div class="sb"><div><span>' + L.yours + '</span><b id="a">0</b></div><em>' + L.colon + "</em><div><span>" + L.foe(foe) + '</span><b id="b">0</b></div></div><svg class="lc" viewBox="0 0 ' + W + " " + H + '" aria-hidden="true"><line x1="0" x2="' + W + '" y1="' + H / 2 + '" y2="' + H / 2 + '"/><text x="12" y="22">' + L.ahead + '</text><text x="12" y="' + (H - 10) + '">' + L.behind + '</text><path id="ln"/></svg><p class="say" id="say"></p><button class="bt2" id="sk">' + L.skip + "</button>";
    lineup(); up();
    function show(j) {
      q("#a").textContent = g.a[j]; q("#b").textContent = g.b[j]; q("#a").className = g.a[j] >= g.b[j] ? "lead" : "b"; q("#b").className = g.b[j] >= g.a[j] ? "lead" : "b";
      q("#qt").textContent = j === N ? L.over : j >= N - 3 && Math.abs(g.a[j] - g.b[j]) <= 6 ? L.minute : L.quarter(1 + Math.floor(j * 4 / N));
      var s = ""; for (var m = 0; m <= j; m++) s += (m ? "L" : "M") + X(m).toFixed(1) + " " + Y(g.a[m] - g.b[m]).toFixed(1); q("#ln").setAttribute("d", s);
    }
    function finish(ms) { show(N); if (g.call) return crunch(); wait(function () { over(g); }, ms); }
    function tick() { if (i === N) return finish(700); show(i); i++; timer = setTimeout(tick, i >= N - 3 && Math.abs(g.a[i] - g.b[i]) <= 6 ? 520 : 100); }
    // last possession: the player decides who takes the shot, or who guards it
    function crunch() {
      var shot = g.call === "shot";
      q("#sk").remove(); q("#qt").textContent = shot ? L.down1 : L.up1; q("#qs").textContent = L.once;
      q("#say").textContent = shot ? L.whoShoots : L.whoGuards; tell(q("#qt").textContent + " " + q("#say").textContent);
      lineup({ cap: shot ? L.capShoot : L.capGuard, call: 1, tap: function (i) {
        var c = five[i]; spent[c.n] = 1; lineup();
        q("#say").textContent = shot ? L.shooting(short(c)) : L.guarding(short(c));
        wait(function () {
          var ok = RUN.settle(g, c, i, dice); show(N);
          q("#qt").textContent = L.results[g.hero[1]][+ok]; q("#say").textContent = ""; tell(q("#qt").textContent);
          wait(function () { over(g); }, 1300);
        }, 1300);
      } });
      q("#me").scrollIntoView({ block: "nearest", behavior: calm ? "auto" : "smooth" });
    }
    q("#sk").onclick = function () { clearTimeout(timer); finish(0); };
    calm ? finish(200) : tick();
  }
  function story(g) {
    if (g.hero) return short(g.hero[0]) + L.hero[g.hero[1]][+g.hero[2]];
    var m = Math.max.apply(0, g.pts); return L.points(short(five[g.pts.indexOf(m)]), m);
  }
  // what the chance shown before the game means: a lost 83% game is one in six, not a mistake
  function why() { var p = percent(foe); return L.odds(p, Math.round(100 / (100 - p))); }
  function over(g) {
    if (!g.win) {
      var free = k < RUN.FREE && !tries;
      if (!free && !again) return end(g);
      q("#st").innerHTML = "<h2>" + L.lost(score(g)) + '</h2><p class="sub">' + story(g) + "</p><p>" + why() + '</p><p class="say ask">' + (free ? L.freeSay : L.againSay) + '</p><button class="bt1" id="re">' + (free ? L.free : L.again) + '</button><button class="bt2" id="qu">' + L.quit + "</button>";
      lineup(); up(); q("#re").onclick = function () { tries++; if (!free) { again = 0; run.rematch = 1; } game(); }; q("#qu").onclick = function () { end(g); };
      return;
    }
    k++; ladder(k, -1); GOALS.won(run, five, foe.big || k === 10, g.hero);
    if (day) { S = GOALS.merge(load(), S); S.day = GOALS.score(S.day, day, k, own); }
    check();
    if (k === 10) return end(g);
    prize(g);
  }
  function prize(g, without) {
    var cs = deal(foe.big, without);
    q("#st").innerHTML = "<h2>" + L.won(score(g), k) + '</h2><p class="sub">' + story(g) + " " + (foe.big ? L.bigPrize : L.prize) + "</p>" + told() + cards(cs) + '<p class="say" id="say"></p><button class="bt2" id="ks">' + L.keep + "</button>" + redraw();
    lineup(); up(); onRedraw(function (old) { prize(g, old); });
    q("#ks").onclick = function () { if (!busy) route(); };
    choose(cs, function (c) {
      q("#say").textContent = L.outWho(short(c)); tell(q("#say").textContent); q("#ks").textContent = L.noSwap; if (q("#rr")) q("#rr").remove();
      lineup({ cap: L.capOut, swap: c, tap: function (i) {
        var old = five.slice(), out = five[i], a = RUN.team(old), b; five[i] = c; worn[key(c)] = c; fresh = c; run.swaps++; meet(old); check(); b = RUN.team(five);
        route(L.swapped(short(c), short(out), change(a.o, b.o), change(a.e, b.e)));
      } });
      q("#me").scrollIntoView({ block: "nearest", behavior: calm ? "auto" : "smooth" });
    });
  }
  function end(g) {
    var lv = {}, fresh1, more = [], top = k > prior, row, line, result, i = +blind;
    S = GOALS.merge(load(), S); if (!day) S.best[i] = Math.max(S.best[i], k);
    Object.keys(worn).forEach(function (x) { lv[worn[x].t] = plus(worn[x].t); });
    fresh1 = Object.keys(worn).filter(function (x) { return add(S.got, x); });
    shown = fresh1.map(function (x) { return worn[x]; }); // two Malones in the list: both with their full names
    Object.keys(lv).forEach(function (t) { var n = plus(t); if (n > lv[t]) more.push(L.setBonus(t, n)); });
    check(); news = []; ladder(k, -1); head(); hit("run_end", k);
    row = GOALS.row(S.day, day);
    var counted = day && S.day.last === day ? S.day.first : k; // the daily result that counts is the first one of the day, whichever run is on the screen
    line = g.win ? L.beatAll(L.foe(foe), foe.w, foe.l) : L.lostTo(k + 1, L.foe(foe), score(g), 10 - k);
    result = day && S.day.last !== day ? L.dailyPast + L.full : day && own ? L.todayIs(k, row) : top ? (day ? L.newToday : L.newBest) : prior ? (day ? L.wasToday : L.wasBest)(prior) : L.tryAgain;
    var next = !day || day !== GOALS.today(), item = function (html, hi) { return "<li" + (hi ? ' class="hi"' : "") + ">" + html + "</li>"; }, called = function (g) { return L.combo[g]; };
    q("#st").innerHTML = "<h2>" + (g.win ? L.clear : L.ended) + '</h2><p class="fin">' + k + "<small>" + L.inRow + "</small></p><p>" + line + "</p>" + (g.win ? "" : "<p>" + why() + "</p>") + '<p class="say res">' + result + '</p><ul class="gt">' +
      item(fresh1.length ? L.newJerseys(fresh1.length) + fresh1.slice(0, 8).map(function (x) { return esc(short(worn[x])); }).join(L.list) + (fresh1.length > 8 ? "…" : "") : L.noJerseys) + more.map(function (x) { return item(x, 1); }).join("") +
      (run.fin.length ? item(L.tasksDone(run.fin.length) + run.fin.join(L.list), 1) : "") + (run.gift ? item(run.gift, 1) : "") +
      item(found.length ? L.newGroups + found.map(called).join(L.list) : used.length ? L.usedGroups + used.map(called).join(L.list) : L.noGroups) + '</ul><button class="bt1" id="ag">' + (day ? L.sameDaily : L.restart) + "</button>" +
      (next ? dailyButton(L.playDaily) : "") + (day ? '<button class="bt2" id="bk">' + L.normal + "</button>" : "") + tasks() + '<div class="hv"><button class="bt2" id="al">' + L.album + "<small>" + jerseys() + "<br>" + groups() + '</small></button><button class="bt2" id="cp">' + L.copy + (counted !== k ? "<small>" + L.copyFirst(counted) + "</small>" : "") + "</button></div>";
    lineup(); up(); if (window.homeTip) homeTip(q(".tk"));
    q("#ag").onclick = function () { start(day); }; if (day) q("#bk").onclick = function () { start(); }; if (next) onDaily(); q("#al").onclick = album;
    q("#cp").onclick = function () {
      var n = counted, say = function (t) { q("#cp").textContent = t; };
      var s = (day ? L.shareDaily(L.date(day), n, row) : L.shareRun(k, blind)) + "\n" + "🟧".repeat(n) + "⬛".repeat(10 - n) + (day ? "" : "\n" + five.map(short).join(L.plus) + "\n" + (g.win ? L.shareWon(L.foe(foe)) : L.shareLost(L.foe(foe), L.score(g.us, g.them)))) + "\n" + L.url;
      if (!navigator.clipboard) return say(L.noCopy);
      navigator.clipboard.writeText(s).then(function () { hit("run_share", n); say(L.copied); }, function () { say(L.copyFailed); });
    };
  }
  function album() {
    clearTimeout(timer); five = []; shown = [];
    var nm = function (n) { return esc(short(D.C.filter(function (c) { return c.n === n; })[0])); }, seen = function (g) { return S.duo.indexOf(g[0]) >= 0; };
    var h3 = function (a, b) { return '<h3 class="ah">' + a + " <span>" + b + "</span></h3>"; };
    app.innerHTML = '<div class="hd"><h1>' + L.album + "</h1><span>" + jerseys() + '</span></div><button class="bt1" id="bk">' + L.playAgain + "</button>" + h3(L.tasks, S.did.length + L.of + GOALS.TASKS.length) + '<ul class="dl tasks">' + GOALS.TASKS.map(function (t) { var ok = S.did.indexOf(t[0]) >= 0; return '<li class="' + (ok ? "ok" : "no") + '"><b>' + (ok ? L.done : "") + "</b>" + L.task[t[0]] + "</li>"; }).join("") + "</ul>" + h3(L.famous, S.duo.length + L.of + GROUPS.length) + '<ul class="dl">' +
      GROUPS.slice().sort(function (a, b) { return seen(b) - seen(a); }).map(function (g) { return seen(g) ? "<li><b>" + L.combo[g[0]] + "</b>" + g[1].map(nm).join(L.plus) + "</li>" : '<li class="no"><b>' + L.hidden + "</b>" + L.clue(g[2], g[3], g[1].length) + "</li>"; }).join("") + "</ul>" + '<h3 class="ah">' + jerseys() + '</h3><p class="sub">' + L.setRule + "</p>" +
      Object.keys(TEAMS).sort(function (a, b) { return owned(b) - owned(a) || TEAMS[b].length - TEAMS[a].length; }).map(function (t) {
        return h3(L.team(t), owned(t) + L.of + TEAMS[t].length + (plus(t) ? L.setNow(plus(t)) : "")) + '<div class="ab">' + TEAMS[t].slice().sort(function (a, b) { return has(b) - has(a); }).map(function (c) { return "<div>" + jersey(c, has(c) ? "" : "x") + "<span>" + (has(c) ? esc(short(c)) : "") + "<br>" + L.era(c.d) + "</span></div>"; }).join("") + "</div>";
      }).join("");
    q("#bk").onclick = function () { start(); }; scrollTo(0, 0);
  }
  function start(date) {
    clearTimeout(timer); S = GOALS.merge(load(), S); day = date || ""; version = day ? RUN.version(V, day) : 0; plan = day ? RUN.daily(D.C, D.O, day, version) : null; blind = !!S.hard && !day;
    pool = D.C.map(function (c) { var b = plus(c.t), x = {}, i; if (!b) return c; for (i in c) x[i] = c[i]; x.o = Math.min(99, c.o + b); x.e = Math.min(99, c.e + b); x.b = b; return x; });
    five = []; k = 0; again = 1; tries = 0; begun = 0; own = false; busy = 0; spent = {}; found = []; used = []; fresh = null; banner = ""; news = []; worn = {}; run = GOALS.begin(); run.fin = []; tickets = GOALS.rerolls(S.did.length);
    prior = day ? (S.day.last === day ? S.day.best : 0) : S.best[+blind];
    lad = plan ? plan.ladder : RUN.ladder(D.O, rnd); frame(); draft(); scrollTo(0, 0); if (ready) focus(); ready = 1; // not when the page has just been opened
  }
  start();
})();
