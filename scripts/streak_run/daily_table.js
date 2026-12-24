// Chooses which version of every daily challenge the game uses, so that no date is hopeless, a walk-over or without real choices.
//   node scripts/streak_run/daily_table.js            -> webui/public/streak_run/daily.json (a few minutes, ten workers)
//   node scripts/streak_run/daily_table.js check      -> measures the saved table again with other random numbers
// Run it again after a change to engine.js or data.json that moves a daily challenge: tests/test_public_run.py says when.
// That also changes challenges people may be playing today, so do it before a release, not in the middle of a day.
const { Worker, isMainThread, workerData, parentPort } = require("worker_threads"), fs = require("fs"), path = require("path");
const { R, G, D, make, run } = require("./players.js");
const FILE = path.join(__dirname, "../../webui/public/streak_run/daily.json"), FROM = "2026-12-25", DAYS = 738, VERSIONS = 1296, RUNS = 500, WORKERS = 10; // to 2028-12-31
const date = i => new Date(Date.parse(FROM) + i * 864e5).toISOString().slice(0, 10);

// one card at least as good as the other two at both ends: nothing to decide
const obvious = plan => plan.draft.filter(cs => cs.some(c => cs.every(x => c.o >= x.o && c.e >= x.e))).length;
function measure(day, v, runs, salt) {
  const plan = R.daily(D.C, D.O, day, v), who = make(R.seeded("players" + salt + day + v), .15), out = { obvious: obvious(plan) };
  for (const name of ["fan", "namer"]) { // the player who knows everything, and the one who only knows the stars
    const w = Array.from({ length: runs }, () => run(who[name], { day, v, plan }).k);
    out[name] = { mean: w.reduce((a, b) => a + b, 0) / runs, low: w.filter(x => x <= 2).length / runs, all: w.filter(x => x === 10).length / runs };
  }
  return out;
}
// s: how much stricter than the rule. A version is chosen with s = 1, because 500 runs are a noisy measurement; check uses 0.
const RULES = [
  ["at most two of the five picks are obvious", m => m.obvious <= 2],
  ["clearing it is possible: 2% to 35% of good runs", (m, s) => m.fan.all >= .02 + .02 * s && m.fan.all <= .35 - .04 * s],
  ["good players rarely stop at two wins or fewer: 10%", (m, s) => m.fan.low <= .1 - .02 * s],
  ["neither do players who only know the stars: 20%, and they average 4 wins", (m, s) => m.namer.low <= .2 - .03 * s && m.namer.mean >= 4 + .15 * s]
];
function choose(day) {
  for (let v = 0; v < VERSIONS; v++) {
    if (obvious(R.daily(D.C, D.O, day, v)) > 2) continue;
    const quick = measure(day, v, 80, "quick"); // most versions fail here
    if (!quick.fan.all || quick.fan.all > .45 || quick.fan.low > .2 || quick.namer.low > .3) continue;
    const m = measure(day, v, RUNS, "");
    if (RULES.every(r => r[1](m, 1))) return v;
  }
  throw new Error("no version of " + day + " keeps the rules");
}
// changes when a daily challenge changes: cards, opponents, luck or the way a game is played
function fingerprint(table) {
  let h = 2166136261;
  for (let i = 0; i < DAYS; i++) {
    const day = date(i), v = R.version(table, day), p = R.daily(D.C, D.O, day, v), five = p.draft.map(o => o[0]), id = c => c.n + c.t + c.d;
    const text = JSON.stringify([v, five.map(c => [R.clutch(c, "shot"), R.clutch(c, "stop")]), p.draft.map(o => o.map(id)), p.after.map(o => o.map(x => x.map(id))), p.ladder.map(l => l.map(o => o.s + o.t)), p.ladder.map((l, k) => { const g = R.play(five, l[0], R.dice(day, v, k, l[0], 0), true); return [g.us, g.them, g.call]; }), five.map(c => [c.o, c.e])]);
    for (let j = 0; j < text.length; j++) h = Math.imul(h ^ text.charCodeAt(j), 16777619);
  }
  return (h >>> 0).toString(16);
}
module.exports = { FROM, DAYS, FILE, date, measure, fingerprint };

if (require.main === module && isMainThread) {
  const check = process.argv[2] === "check", table = check ? JSON.parse(fs.readFileSync(FILE)) : null, out = [], t0 = Date.now(); let left = WORKERS;
  for (let w = 0; w < WORKERS; w++) new Worker(__filename, { workerData: { w, table } }).on("message", m => out.push(...m)).on("exit", () => {
    if (--left) return;
    out.sort((a, b) => a.i - b.i);
    const secs = ((Date.now() - t0) / 1000).toFixed(0) + " s";
    if (check) {
      const n = f => out.filter(x => f(x.m)).length, q = f => out.map(x => f(x.m)).sort((a, b) => a - b), at = (a, p) => a[Math.floor(p * a.length)].toFixed(2);
      console.log(out.length, "days, new random numbers,", secs);
      for (const r of RULES) console.log(String(n(m => !r[1](m, 0))).padStart(4), "days outside:", r[0]);
      console.log("nobody clears it:", n(m => !m.fan.all), "| half of the good runs end at two or fewer:", n(m => m.fan.low >= .5), "| half of the good runs clear it:", n(m => m.fan.all >= .5));
      console.log("average wins of good players, 5% / median / 95% of days:", [.05, .5, .95].map(p => at(q(m => m.fan.mean), p)).join(" / "));
    } else {
      const t = { from: FROM, use: out.map(x => x.v.toString(36).padStart(2, "0")).join("") }; t.made = fingerprint(t);
      fs.writeFileSync(FILE, JSON.stringify(t) + "\n");
      console.log(DAYS, "days, highest version", Math.max(...out.map(x => x.v)) + ",", secs);
    }
  });
} else if (!isMainThread) {
  const days = Array.from({ length: DAYS }, (_, i) => i).filter(i => i % WORKERS === workerData.w);
  parentPort.postMessage(days.map(i => workerData.table ? { i, m: measure(date(i), R.version(workerData.table, date(i)), RUNS, "check") } : { i, v: choose(date(i)) }));
}
