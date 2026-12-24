// Reasons to come back: small tasks, jersey collection bonus, daily challenge dates, and the record kept in the browser.
// No DOM in here. The wording of the tasks is in text_zh.js and text_en.js, by id.
var GOALS = (function () {
  // s: this run (see begin) plus o/e = team ratings, blind = numbers hidden, duos/days/row = lifetime famous groups, daily challenges, days in a row
  var TASKS = [
    ["w3", function (s) { return s.k >= 3; }],
    ["duo1", function (s) { return s.duos >= 1; }],
    ["day1", function (s) { return s.days >= 1; }],
    ["ball", function (s) { return s.clutch >= 1; }],
    ["w5", function (s) { return s.k >= 5; }],
    ["trio", function (s) { return s.trio; }],
    ["def", function (s) { return s.e >= 92; }],
    ["era5", function (s) { return s.era5; }],
    ["hard3", function (s) { return s.hardMax >= 3; }],
    ["off", function (s) { return s.o >= 95; }],
    ["stay", function (s) { return s.k >= 3 && !s.swaps; }],
    ["w7", function (s) { return s.k >= 7; }],
    ["row3", function (s) { return s.row >= 3; }],
    ["mvp0", function (s) { return s.nomvpMax >= 4; }],
    ["blind", function (s) { return s.blind && s.k >= 4; }],
    ["safe", function (s) { return s.k >= 6 && !s.rematch; }],
    ["gold0", function (s) { return s.nogoldMax >= 6; }],
    ["ball2", function (s) { return s.clutch >= 2; }],
    ["duo8", function (s) { return s.duos >= 8; }],
    ["clear", function (s) { return s.k >= 10; }]
  ];
  var REROLL = [3, 8, 14]; // this many finished tasks give one, two, three redraws in every run
  function rerolls(done) { return REROLL.filter(function (n) { return done >= n; }).length; }
  function nextReroll(done) { var n = REROLL.filter(function (x) { return x > done; })[0]; return n ? n - done : 0; }
  // jerseys of one team: three of them, or the whole set, make every player of that team better at both ends
  function bonus(have, total) { return have >= total ? 3 : have >= 3 ? 1 : 0; }

  function begin() { return { k: 0, swaps: 0, rematch: 0, clutch: 0, trio: false, era5: false, hard: 0, hardMax: 0, nomvp: 0, nomvpMax: 0, nogold: 0, nogoldMax: 0 }; }
  function line(s, five) {
    var n = {}; five.forEach(function (c) { var t = c.t + c.d; n[t] = (n[t] || 0) + 1; if (n[t] >= 3) s.trio = true; });
  }
  function won(s, five, big, hero) {
    function count(key, ok) { s[key] = ok ? s[key] + 1 : 0; s[key + "Max"] = Math.max(s[key + "Max"], s[key]); }
    s.k++; if (hero) s.clutch++;
    count("hard", big); count("nomvp", !five.some(function (c) { return c.h[1]; })); count("nogold", !five.some(function (c) { return c.g; }));
    if (five.every(function (c, i) { return five.every(function (x, j) { return i === j || x.d !== c.d; }); })) s.era5 = true;
  }
  function done(s, had) { return TASKS.filter(function (t) { return !had[t[0]] && t[1](s); }); }

  // the challenge changes at local midnight, so everybody sees the same one on the same date
  function today(now) { var d = now || new Date(); return d.getFullYear() + "-" + ("0" + (d.getMonth() + 1)).slice(-2) + "-" + ("0" + d.getDate()).slice(-2); }
  function before(day) { var p = day.split("-"); return today(new Date(+p[0], p[1] - 1, p[2] - 1, 12)); }
  // rec: last = date, first = result of the first run that day, best = best that day, days = days played, row = days in a row.
  // A day counts from the tip-off of its first game, so reloading the page does not give a second first run.
  function counts(rec, day) { return !rec.last || rec.last < day; }
  function open(rec, day) { return { last: day, first: 0, best: 0, days: (rec.days || 0) + 1, row: rec.last === before(day) ? rec.row + 1 : 1 }; }
  // k wins so far; own: this is the day's first run. A run of an older date changes nothing.
  function score(rec, day, k, own) {
    return rec.last !== day ? rec : { last: day, first: own ? Math.max(rec.first, k) : rec.first, best: Math.max(rec.best, k), days: rec.days, row: rec.row };
  }
  function row(rec, day) { return rec.last === day || rec.last === before(day) ? rec.row : 0; }

  // The saved record: best = [normal, numbers hidden], hard = numbers hidden is switched on, duo / got / did = ids of famous
  // groups, jerseys and tasks, day = see above. clean() accepts anything that was stored and returns a usable record.
  function clean(x) {
    x = x && typeof x === "object" ? x : {};
    var num = function (v, top) { return typeof v === "number" && v > 0 ? Math.min(top, Math.floor(v)) : 0; };
    var ids = function (a) { return Array.isArray(a) ? a.filter(function (v, i) { return typeof v === "string" && a.indexOf(v) === i; }) : []; };
    var b = Array.isArray(x.best) ? x.best : [], d = x.day && /^\d{4}-\d\d-\d\d$/.test(x.day.last) ? x.day : null;
    return { best: [num(b[0], 10), num(b[1], 10)], hard: x.hard ? 1 : 0, duo: ids(x.duo), got: ids(x.got), did: ids(x.did),
      day: d ? { last: d.last, first: num(d.first, 10), best: num(d.best, 10), days: num(d.days, 1e5) || 1, row: num(d.row, 1e5) || 1 } : {} };
  }
  // Two tabs: nothing either of them earned is lost, and an older date never replaces a newer one. a is what is
  // stored, b the tab that saves now; the expert mode switch is the stored one (ui.js changes it when the player does).
  function merge(a, b) {
    var both = function (p, q) { return p.concat(q.filter(function (v) { return p.indexOf(v) < 0; })); }, x = a.day, y = b.day, d;
    if (!x.last || !y.last) d = x.last ? x : y;
    else if (x.last !== y.last) d = x.last > y.last ? x : y;
    else d = { last: x.last, first: Math.max(x.first, y.first), best: Math.max(x.best, y.best), days: Math.max(x.days, y.days), row: Math.max(x.row, y.row) };
    return { best: [Math.max(a.best[0], b.best[0]), Math.max(a.best[1], b.best[1])], hard: a.hard, duo: both(a.duo, b.duo), got: both(a.got, b.got), did: both(a.did, b.did), day: d };
  }
  return { TASKS: TASKS, rerolls: rerolls, nextReroll: nextReroll, bonus: bonus, begin: begin, line: line, won: won, done: done, today: today, before: before, counts: counts, open: open, score: score, row: row, clean: clean, merge: merge };
})();
if (typeof module !== "undefined") module.exports = GOALS;
