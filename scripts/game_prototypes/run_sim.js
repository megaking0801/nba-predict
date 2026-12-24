// How far do different kinds of player get? node scripts/game_prototypes/run_sim.js [runs] [normal|daily|late|tasks] (needs run-game.json from make_run)
const R = require("./run_engine.js"), G = require("./run_goals.js"), D = JSON.parse(require("fs").readFileSync("data_local/game_prototypes/run-game.json"));
R.init(D.F);
const rnd = Math.random, any = a => a[Math.floor(rnd() * a.length)], top = (a, f) => a.map(x => [f(x), x]).reduce((x, y) => y[0] > x[0] ? y : x)[1];
const mean = R.LEVELS.map(w => ({ w, l: 82 - w, x: 0 }));
const val = (five, k, known) => R.edge(R.team(five, known), mean[k]);
const swaps = (five, c) => five.map((_, i) => five.map((x, j) => j === i ? c : x));
const smart = known => ({ // reads the numbers and positions; known: what this player sees of the teammate bonus (RUN.team)
  star: (cs, five, k) => five.length < 5 ? top(cs, c => val(five.concat(c), 6, known)) : top(cs, c => Math.max(...swaps(five, c).map(f => val(f, k, known)))),
  swap: (five, c, k) => top([five, ...swaps(five, c)], f => val(f, k, known)),
  route: (os, five) => os.length > 1 && R.odds(five, os[1]) > .72 ? os[1] : os[0], call: (cs, t) => top(cs, c => R.clutch(c, t)),
  poor: (cs, five, k) => five.length === 5 && swaps(five, top(cs, c => Math.max(...swaps(five, c).map(f => val(f, k, known))))).every(f => val(f, k, known) < val(five, k, known) + .05) });
const who = {
  tapper: { star: any, swap: (five, c) => any([five, ...swaps(five, c)]), route: any, call: any, poor: () => false }, // taps anything
  reader: smart(0),      // reads the numbers and positions
  spotter: smart(1),     // also looks for the same team and decade
  fan: smart(),          // also knows the famous groups
};
// late: every team collected (+3) and all three redraws, i.e. somebody who has played for weeks
function run(p, mode, n) {
  const pool = mode === "late" ? D.C.map(c => ({ ...c, o: c.o + 3, e: c.e + 3 })) : D.C, day = mode === "daily" && G.before("2026-" + (1 + n % 12) + "-" + (1 + n % 27)), plan = day && R.daily(D.C, D.O, day);
  let five = [], again = 1, tickets = mode === "late" ? 3 : 0; const lad = plan ? plan.ladder : R.ladder(D.O, rnd), spent = new Set(), s = G.begin(), groups = new Set(), hit = new Set();
  const look = () => { G.line(s, five); R.combos(five).forEach(x => groups.add(x)); const t = R.team(five); Object.assign(s, { o: t.o, e: t.e, duos: groups.size, days: 0, row: 0 }); G.done(s, {}).forEach(t => hit.add(t[0])); };
  while (five.length < 5) five.push(p.star(plan ? plan.draft[five.length] : R.offer(pool, five, five.length ? "mix" : "ace", rnd), five, 0));
  look();
  for (let k = 0; k < 10; k++) {
    const two = lad[k].slice().sort((a, b) => R.odds(five, b) - R.odds(five, a)), o = p.route(two, five), big = two.length > 1 && o === two[1];
    const game = () => {
      const r = day ? R.seeded([day, k, o.s, o.t, again].join("|")) : rnd, free = five.filter(c => !spent.has(c.n)), g = R.play(five, o, r, free.length > 0);
      if (g.call) { const c = p.call(free, g.call); spent.add(c.n); R.settle(g, c, five.indexOf(c), r); }
      if (g.win) G.won(s, five, big || k === 9, g.hero); return g.win;
    };
    if (!(game() || (again-- > 0 && (s.rematch = 1) && game()))) break;
    look(); if (k === 9) break;
    let cs = plan ? plan.after[k][+big] : R.offer(pool, five, big ? "big" : "mix", rnd);
    while (tickets && p.poor(cs, five, k + 1)) { tickets--; cs = R.offer(pool, five, big ? "big" : "mix", rnd); }
    const was = five; five = p.swap(five, p.star(cs, five, k + 1), k + 1); if (five !== was) s.swaps++; look();
  }
  return { k: s.k, hit };
}
const mode = process.argv[3] || "normal", runs = +process.argv[2] || 500, res = {};
for (const name of Object.keys(who)) {
  const rs = res[name] = Array.from({ length: runs }, (_, i) => run(who[name], mode, i)), w = rs.map(r => r.k).sort((a, b) => a - b), q = x => w[Math.floor(runs * x)];
  if (mode !== "tasks") console.log(`${mode} ${name} ${[.1, .25, .5, .75, .9].map(q).join("/")} all10 ${(100 * w.filter(x => x === 10).length / runs).toFixed(1)}%`);
}
if (mode === "tasks") for (const t of G.TASKS) console.log(t[0].padEnd(6), Object.keys(who).map(n => (100 * res[n].filter(r => r.hit.has(t[0])).length / runs).toFixed(0).padStart(4) + "%").join(" "), t[1]);
