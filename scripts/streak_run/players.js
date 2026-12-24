// Simulated players for the streak run game; used by sim.js and daily_table.js. They are not people: use the numbers to compare rules.
const path = require("path"), fs = require("fs"), dir = path.join(__dirname, "../../webui/public/streak_run");
const R = require(path.join(dir, "engine.js")), G = require(path.join(dir, "goals.js")), D = JSON.parse(fs.readFileSync(path.join(dir, "data.json")));
R.init(D.F);
const top = (a, f) => a.map(x => [f(x), x]).reduce((x, y) => y[0] > x[0] ? y : x)[1];
const mean = R.LEVELS.map(w => ({ w, l: 82 - w, x: 0 }));
const swaps = (five, c) => five.map((_, i) => five.map((x, j) => j === i ? c : x));
const fame = c => c.h[0] + 3 * c.h[1] + 3 * c.h[2] + 2 * c.h[3];

// rnd: random numbers of the player; slip: how far a player misjudges a lineup (0 = never; .15 is about 5 points of win chance)
function make(rnd, slip) {
  const any = a => a[Math.floor(rnd() * a.length)], off = s => s ? s * Math.sqrt(-2 * Math.log(1 - rnd())) * Math.cos(2 * Math.PI * rnd()) : 0;
  const smart = known => { // reads the numbers and positions; known: what this player sees of the teammate bonus (RUN.team)
    const val = (five, k) => R.edge(R.team(five, known), mean[k]) + off(slip);
    return {
      star: (cs, five, k) => five.length < 5 ? top(cs, c => val(five.concat(c), 6)) : top(cs, c => Math.max(...swaps(five, c).map(f => val(f, k)))),
      swap: (five, c, k) => top([five, ...swaps(five, c)], f => val(f, k)),
      route: (os, five) => os.length > 1 && R.odds(five, os[1]) + off(slip / 3) > .72 ? os[1] : os[0],
      call: (cs, t) => top(cs, c => R.clutch(c, t) + off(slip / 3)),
      poor: (cs, five, k) => five.length === 5 && swaps(five, top(cs, c => Math.max(...swaps(five, c).map(f => val(f, k))))).every(f => val(f, k) < val(five, k) + .05)
    };
  };
  return {
    tapper: { star: any, swap: (five, c) => any([five, ...swaps(five, c)]), route: any, call: any, poor: () => false }, // taps anything
    namer: { // knows the stars and the positions, ignores the numbers
      star: (cs, five) => top(cs, c => fame(c) * (1 + off(slip))), poor: () => false, call: cs => top(cs, c => fame(c) * (1 + off(slip))), route: os => os.length > 1 && rnd() < .2 ? os[1] : os[0],
      swap: (five, c) => { const weak = top(swaps(five, c), f => f.reduce((s, x) => s + fame(x), 0) - 1e3 * R.seat(f).miss.filter(Boolean).length); return weak.reduce((s, x) => s + fame(x), 0) > five.reduce((s, x) => s + fame(x), 0) ? weak : five; } },
    reader: smart(0),  // reads the numbers and positions
    spotter: smart(1), // also looks for the same team and decade
    fan: smart()       // also knows the famous groups
  };
}

// One run. opt: day and v (daily challenge), pool, tickets, free (rounds with a free replay), rnd, look(five) after every change
function run(p, opt) {
  const rnd = opt.rnd || Math.random, day = opt.day, plan = day && (opt.plan || R.daily(D.C, D.O, day, opt.v || 0)), pool = opt.pool || D.C, free = opt.free === undefined ? R.FREE : opt.free;
  const lad = plan ? plan.ladder : R.ladder(D.O, rnd), spent = new Set(), s = G.begin();
  let five = [], again = 1, tickets = opt.tickets || 0;
  const look = () => opt.look && opt.look(s, five);
  while (five.length < 5) five.push(p.star(plan ? plan.draft[five.length] : R.offer(pool, five, five.length ? "mix" : "ace", rnd), five, 0));
  look();
  for (let k = 0; k < 10; k++) {
    const two = lad[k].slice().sort((a, b) => R.odds(five, b) - R.odds(five, a)), o = p.route(two, five), big = two.length > 1 && o === two[1];
    const game = n => {
      const r = day ? R.dice(day, opt.v || 0, k, o, n) : rnd, left = five.filter(c => !spent.has(c.n)), g = R.play(five, o, r, left.length > 0);
      if (g.call) { const c = p.call(left, g.call); spent.add(c.n); R.settle(g, c, five.indexOf(c), r); }
      if (g.win) G.won(s, five, big || k === 9, g.hero); return g.win;
    };
    let n = 0, ok = game(n);
    if (!ok && k < free) ok = game(++n);
    if (!ok && again) { again = 0; s.rematch = 1; ok = game(++n); }
    if (!ok) break;
    look(); if (k === 9) break;
    let cs = plan ? plan.after[k][+big] : R.offer(pool, five, big ? "big" : "mix", rnd);
    while (tickets && p.poor(cs, five, k + 1)) { tickets--; cs = R.offer(pool, five, big ? "big" : "mix", rnd); }
    const was = five; five = p.swap(five, p.star(cs, five, k + 1), k + 1); if (five !== was) s.swaps++; look();
  }
  return s;
}
module.exports = { R, G, D, make, run };
