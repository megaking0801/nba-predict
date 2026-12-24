// How far do different kinds of player get?
//   node scripts/streak_run/sim.js [runs] [normal|daily|late|tasks] [free]
// daily: one run on each of `runs` dates from the start of the daily table. late: every jersey collected (+3) and all three
// redraws, i.e. somebody who has played for weeks. free: rounds with a free replay (default: the game's own rule).
const { R, G, D, make, run } = require("./players.js"), fs = require("fs"), path = require("path");
const runs = +process.argv[2] || 500, mode = process.argv[3] || "normal", free = process.argv[4] === undefined ? R.FREE : +process.argv[4];
const file = path.join(__dirname, "../../webui/public/streak_run/daily.json"), table = fs.existsSync(file) ? JSON.parse(fs.readFileSync(file)) : { from: "2026-12-25", use: "" };
const who = make(Math.random, 0), late = D.C.map(c => ({ ...c, o: Math.min(99, c.o + 3), e: Math.min(99, c.e + 3) })), res = {};
const date = i => new Date(Date.parse(table.from) + i * 864e5).toISOString().slice(0, 10);
for (const name of Object.keys(who)) {
  const rs = res[name] = Array.from({ length: runs }, (_, i) => {
    const groups = new Set(), hit = new Set(), look = (s, five) => {
      G.line(s, five); R.combos(five).forEach(x => groups.add(x)); const t = five.length === 5 ? R.team(five) : { o: 0, e: 0 };
      Object.assign(s, { o: Math.round(t.o), e: Math.round(t.e), duos: groups.size, days: 0, row: 0 }); G.done(s, {}).forEach(t => hit.add(t[0]));
    };
    const day = mode === "daily" ? date(i) : "", s = run(who[name], { day, v: day ? R.version(table, day) : 0, free, look, ...(mode === "late" ? { pool: late, tickets: 3 } : {}) });
    return { k: s.k, hit };
  });
  const w = rs.map(r => r.k).sort((a, b) => a - b), pc = f => (100 * w.filter(f).length / runs).toFixed(1).padStart(5) + "%";
  if (mode !== "tasks") console.log(`${mode} free=${free} ${name.padEnd(7)} mean ${(w.reduce((a, b) => a + b, 0) / runs).toFixed(2)}  median ${w[runs >> 1]}  two or fewer ${pc(x => x <= 2)}  all ten ${pc(x => x === 10)}`);
}
if (mode === "tasks") for (const t of G.TASKS) console.log(t[0].padEnd(6), Object.keys(who).map(n => (100 * res[n].filter(r => r.hit.has(t[0])).length / runs).toFixed(0).padStart(4) + "%").join(" "));
