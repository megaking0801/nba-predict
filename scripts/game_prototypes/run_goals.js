// Reasons to come back: small tasks, jersey collection bonus, daily challenge dates. No DOM, so run_sim.js can use it.
var GOALS = (function () {
  // s: this run (see begin) plus o/e = team ratings, blind = numbers hidden, duos/days/row = lifetime famous groups, daily challenges, days in a row
  var TASKS = [
    ["w3", "一趟拿 3 連勝", function (s) { return s.k >= 3; }],
    ["duo1", "挖到 1 組名組合", function (s) { return s.duos >= 1; }],
    ["day1", "玩 1 次每日挑戰", function (s) { return s.days >= 1; }],
    ["ball", "靠最後一球贏 1 場", function (s) { return s.clutch >= 1; }],
    ["w5", "一趟拿 5 連勝", function (s) { return s.k >= 5; }],
    ["trio", "湊到 3 個同隊同年代的球員", function (s) { return s.trio; }],
    ["def", "全隊防守到 92", function (s) { return s.e >= 92; }],
    ["era5", "五個人來自五個年代，贏 1 場", function (s) { return s.era5; }],
    ["hard3", "連續打贏 3 場硬仗", function (s) { return s.hardMax >= 3; }],
    ["off", "全隊進攻到 95", function (s) { return s.o >= 95; }],
    ["stay", "不換人拿 3 連勝", function (s) { return s.k >= 3 && !s.swaps; }],
    ["w7", "一趟拿 7 連勝", function (s) { return s.k >= 7; }],
    ["row3", "連續 3 天玩每日挑戰", function (s) { return s.row >= 3; }],
    ["mvp0", "隊上沒有 MVP，連贏 4 場", function (s) { return s.nomvpMax >= 4; }],
    ["blind", "懂球模式拿 4 連勝", function (s) { return s.blind && s.k >= 4; }],
    ["safe", "不用重賽拿 6 連勝", function (s) { return s.k >= 6 && !s.rematch; }],
    ["gold0", "隊上沒有傳奇，連贏 6 場", function (s) { return s.nogoldMax >= 6; }],
    ["ball2", "一趟裡靠最後一球贏 2 場", function (s) { return s.clutch >= 2; }],
    ["duo8", "挖到 8 組名組合", function (s) { return s.duos >= 8; }],
    ["clear", "10 關全過", function (s) { return s.k >= 10; }]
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
  function done(s, had) { return TASKS.filter(function (t) { return !had[t[0]] && t[2](s); }); }

  // the challenge changes at local midnight, so everybody sees the same one on the same date
  function today(now) { var d = now || new Date(); return d.getFullYear() + "-" + ("0" + (d.getMonth() + 1)).slice(-2) + "-" + ("0" + d.getDate()).slice(-2); }
  function before(day) { var p = day.split("-"); return today(new Date(+p[0], p[1] - 1, p[2] - 1, 12)); }
  // rec: last = date, first = first result that day, best = best that day, days = days played, row = days in a row
  function record(rec, day, k) {
    if (rec.last === day) return { last: day, first: rec.first, best: Math.max(rec.best, k), days: rec.days, row: rec.row };
    return { last: day, first: k, best: k, days: (rec.days || 0) + 1, row: rec.last === before(day) ? rec.row + 1 : 1 };
  }
  function row(rec, day) { return rec.last === day || rec.last === before(day) ? rec.row : 0; }
  return { TASKS: TASKS, rerolls: rerolls, nextReroll: nextReroll, bonus: bonus, begin: begin, line: line, won: won, done: done, today: today, before: before, record: record, row: row };
})();
if (typeof module !== "undefined") module.exports = GOALS;
