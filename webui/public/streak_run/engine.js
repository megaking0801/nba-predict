// Rules of the streak run game. No DOM in here, so Node can simulate it (scripts/streak_run/sim.js) and test it.
// Changing anything that moves a daily challenge means a new daily table: scripts/streak_run/daily_table.js.
var RUN = (function () {
  var LEVELS = [17, 24, 31, 38, 45, 51, 57, 61, 64, 65]; // wins (of 82) around which the two opponents of a round are drawn
  var TOP = 12;
  var FREE = 3;                                         // a loss in each of the first FREE rounds may be replayed once at no cost
  var SLOTS = ["PG", "SG", "SF", "PF", "C"], OFF = 10;   // a player out of position loses OFF at both ends
  var PAIR = 3, COMBO = 6, CAP = 16;                     // same team and decade: PAIR per pair; a famous group: COMBO on top; CAP at most
  var K = { SPREAD: 13, BASE: 57, SLOPE: 61, TILT: 6, GAP: 4 }, groups = [];

  function gauss(r) { return Math.sqrt(-2 * Math.log(1 - r())) * Math.cos(2 * Math.PI * r()); }
  function cdf(x) {
    var t = 1 / (1 + .2316419 * Math.abs(x)), d = .3989423 * Math.exp(-x * x / 2);
    var p = d * t * (.3193815 + t * (-.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274))));
    return x > 0 ? 1 - p : p;
  }
  function init(famous) { groups = famous; }
  function paired(a, b) { return a !== b && a.t === b.t && a.d === b.d; }
  // ids of the famous groups that are complete in this lineup
  function combos(five) {
    return groups.filter(function (g) { return g[1].every(function (n) { return five.some(function (c) { return c.n === n && c.t === g[2] && c.d === g[3]; }); }); }).map(function (g) { return g[0]; });
  }
  function pairs(five) { var o = []; five.forEach(function (a, i) { five.slice(i + 1).forEach(function (b) { if (paired(a, b)) o.push([a, b]); }); }); return o; }

  // best seating of up to five players: slot -> index in the list (or -1), and who ends up out of position
  function seat(five) {
    var best = { cost: 1e9 }, at = [-1, -1, -1, -1, -1];
    (function go(k, cost) {
      if (cost >= best.cost) return;
      if (k === five.length) { best = { cost: cost, at: at.slice() }; return; }
      for (var s = 0; s < 5; s++) if (at[s] < 0) {
        var j = five[k].q.indexOf(SLOTS[s]); at[s] = k; go(k + 1, cost + (j < 0 ? 1 : j * .01)); at[s] = -1;
      }
    })(0, 0);
    best.miss = five.map(function (c, k) { return c.q.indexOf(SLOTS[best.at.indexOf(k)]) < 0; });
    return best;
  }
  // see (only for the simulated players): 0 ignores the bonus, 1 sees same-team pairs, left out = everything counts
  function team(five, see) {
    var o = 0, e = 0, n = five.length, b = see === 0 ? 0 : Math.min(CAP, PAIR * pairs(five).length + (see === 1 ? 0 : COMBO * combos(five).length));
    five.forEach(function (c) { o += c.o; e += c.e; });
    var out = seat(five).miss.filter(Boolean).length, add = b - OFF * out / n;
    return { o: o / n + add, e: e / n + add, bonus: b };
  }
  function foe(o) { var r = K.BASE + K.SLOPE * o.w / (o.w + o.l); return { o: r + K.TILT * o.x - K.GAP, e: r - K.TILT * o.x }; }
  // being better at one end helps less and less, a hole at the other end costs in full: balance matters
  function end(d) { return d < 0 ? d : 14 * (1 - Math.exp(-d / 14)); }
  function edge(a, o) { var b = foe(o); return (end(a.o - b.e) + end(a.e - b.o)) / K.SPREAD; }
  function odds(five, o) { return cdf(edge(team(five), o)); }

  function near(all, w, r, side) {
    var list = all.map(function (o) { return [Math.abs(o.w / (o.w + o.l) * 82 - w), o]; }).sort(function (a, b) { return a[0] - b[0]; }).slice(0, 18).map(function (x) { return x[1]; });
    var pool = side ? list.filter(function (o) { return o.x * side > .2; }) : list;
    if (!pool.length) pool = list;
    return pool[Math.floor(r() * pool.length)];
  }
  // Each round: a weaker opponent and a stronger one with the opposite style. The last one is drawn from the TOP best
  // teams, so nobody knows it in advance. No team season comes twice in a run.
  function ladder(all, r) {
    var pct = function (o) { return o.w / (o.w + o.l); }, best = all.slice().sort(function (a, b) { return pct(b) - pct(a); }).slice(0, TOP);
    var last = best[Math.floor(r() * TOP)], left = all.filter(function (o) { return o !== last; });
    function take(w, side) { var o = near(left, w, r, side); left = left.filter(function (x) { return x !== o; }); return o; }
    return LEVELS.map(function (w, i) {
      if (i === LEVELS.length - 1) return [last];
      var s = r() < .5 ? 1 : -1;
      return [take(w - 3, s), take(w + 7, -s)];
    });
  }

  function legend(c) { return !!c.g; }
  // Three different players not already in the lineup; well-known ones come up more often, legends rarely.
  // slot (daily challenge) limits all three to one position.
  function offer(cards, five, kind, r, slot) {
    var used = {}, out = [], open = five.length < 5 ? seat(five).at.map(function (x, s) { return x < 0 ? SLOTS[s] : ""; }).filter(Boolean) : SLOTS;
    if (slot) open = [slot];
    var fits = function (c) { return c.q.some(function (p) { return open.indexOf(p) >= 0; }); };
    five.forEach(function (c) { used[c.n] = 1; });
    function draw(ok, gold) {
      var pool = cards.filter(function (c) { return !used[c.n] && legend(c) === !!gold && ok(c); }), sum = 0;
      if (!pool.length) return 0;
      var w = pool.map(function (c) { sum += Math.pow(c.h[0] + 3 * c.h[1] + 3 * c.h[2] + 2 * c.h[3], .9); return sum; });
      var x = r() * sum, c = pool[w.findIndex(function (v) { return v >= x; })];
      used[c.n] = 1; return out.push(c);
    }
    var any = function (c) { return c.h[0] > 1 && fits(c); }, mate = function (c) { return (!slot || fits(c)) && five.some(function (m) { return paired(m, c); }); };
    var fill = function (ok) { while (out.length < 3) if (!draw(ok) && !draw(fits)) draw(fits, 1); };
    if (r() < { ace: .3, mix: .1, big: .4 }[kind]) draw(fits, 1);
    if (kind === "ace") fill(function (c) { return c.o >= 86; });
    else if (kind === "big") { if (r() < .6) draw(mate); fill(function (c) { return c.o >= 88 || c.o + c.e >= 168; }); }
    else {
      draw(function (c) { return c.o >= 80 && fits(c); });
      if (r() < .6) draw(mate);
      if (out.length < 3) draw(function (c) { return c.e >= 83 && fits(c); });
      fill(any);
    }
    for (var k = 2; k > 0; k--) { var j = Math.floor(r() * (k + 1)), t = out[k]; out[k] = out[j]; out[j] = t; }
    return out.slice(0, 3);
  }

  // the same random numbers for everybody who uses the same text
  function seeded(text) {
    var h = 2166136261; for (var i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 16777619);
    return function () { h = h + 0x6D2B79F5 | 0; var t = Math.imul(h ^ h >>> 15, 1 | h); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  }
  // Which version of a date's puzzle to use. table: {from: first date, use: two base-36 digits per day}; the versions were chosen by
  // simulation so that no day is hopeless or a walk-over. Dates outside the table use version 0, unchecked.
  function version(table, day) {
    var n = Math.round((Date.parse(day) - Date.parse(table.from)) / 864e5);
    return n >= 0 && 2 * n < table.use.length ? parseInt(table.use.substr(2 * n, 2), 36) : 0;
  }
  // Daily challenge: every offer is fixed in advance, whatever was picked before. One position at a time, and nobody is offered twice.
  function daily(cards, all, day, v) {
    var r = seeded(day + (v ? "#" + v : "")), seen = [], draft, after = [];
    function deal(kind, slot) { return offer(cards, seen, kind, r, slot); }
    draft = SLOTS.map(function (s) { var o = deal("mix", s); seen = seen.concat(o); return o; });
    for (var i = 1; i < LEVELS.length; i++) { var a = deal("mix", 0), b = deal("big", 0); seen = seen.concat(a, b); after.push([a, b]); }
    return { draft: draft, after: after, ladder: ladder(all, r) };
  }

  // luck of one daily game: the same for everybody who meets this opponent in this round; n counts the replays of the round
  function dice(day, v, k, o, n) { return seeded([day, v, k, o.s, o.t, n].join("|")); }

  // one game. A close one stops at the last possession: g.call is "shot" (down 1) or "stop" (up 1) until settle()
  function play(five, o, r, canCall) {
    var m = Math.round(12 * edge(team(five), o) + 12 * gauss(r)), N = 24;
    if (!m) m = r() < .5 ? 1 : -1;
    m = Math.max(-38, Math.min(38, m));
    var call = canCall && Math.abs(m) <= 6 ? (r() < .5 ? "shot" : "stop") : "";
    if (call) m = call === "shot" ? -1 : 1;
    var total = 2 * Math.round(110 + 5 * gauss(r)) + (m & 1 ? 1 : 0), us = (total + m) / 2, them = (total - m) / 2;
    function path(sum) {
      var w = [], s = 0, c = 0, i;
      for (i = 0; i < N; i++) { var v = .35 + r(); w.push(v); s += v; }
      return [0].concat(w.map(function (v, i) { c += v; return i === N - 1 ? sum : Math.round(sum * c / s); }));
    }
    var share = five.map(function (c) { return Math.pow(Math.max(4, c.o - 48), 1.3) * Math.exp(.35 * gauss(r)); });
    var all = share.reduce(function (a, b) { return a + b; }, 0), pts = share.map(function (v) { return Math.round(us * .84 * v / all); });
    return { us: us, them: them, win: m > 0, a: path(us), b: path(them), pts: pts, call: call };
  }
  function clutch(c, call) {
    var p = call === "shot" ? .5 + (c.o - 84) * .014 + .03 * c.h[2] : .5 + (c.e - 80) * .014 + .03 * c.h[3];
    return Math.max(.25, Math.min(.85, p));
  }
  function settle(g, c, i, r) {
    var ok = r() < clutch(c, g.call);
    if (g.call === "shot") { if (ok) { g.us += 2; g.pts[i] += 2; } } else if (!ok) g.them += 2;
    g.win = ok; g.hero = [c, g.call, ok]; g.call = "";
    g.a[g.a.length - 1] = g.us; g.b[g.b.length - 1] = g.them;
    return ok;
  }
  return { K: K, FREE: FREE, LEVELS: LEVELS, SLOTS: SLOTS, OFF: OFF, init: init, paired: paired, pairs: pairs, combos: combos, seat: seat, team: team, odds: odds, edge: edge, ladder: ladder, legend: legend, offer: offer, seeded: seeded, version: version, daily: daily, dice: dice, play: play, clutch: clutch, settle: settle };
})();
if (typeof module !== "undefined") module.exports = RUN;
