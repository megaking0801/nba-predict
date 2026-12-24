// Opens the real script of the streak run page in a page just big enough for it, and plays it. Used by test_public_run.py:
//   node tests/run_page_player.js <file with the script> <scenario> ...   prints one JSON line
const fs = require("fs");

// ---- a very small document: tags, attributes, text, and the selectors the game uses
const VOID = /^(br|path|line)$/;
class El {
  constructor(tag, at) { this.tag = tag; this.at = at || {}; this.kids = []; this.up = null; this.style = {}; }
  get className() { return this.at.class || ""; } set className(v) { this.at.class = v; }
  get classList() { const e = this, has = n => e.className.split(" ").includes(n); return { contains: has, add: n => { if (!has(n)) e.className += " " + n; }, toggle: (n, on) => { e.className = e.className.split(" ").filter(x => x && x !== n).concat(on ? n : []).join(" "); } }; }
  get dataset() { const o = {}; for (const k in this.at) if (k.startsWith("data-")) o[k.slice(5)] = this.at[k]; return o; }
  get disabled() { return "disabled" in this.at; } set disabled(v) { if (v) this.at.disabled = ""; else delete this.at.disabled; }
  get textContent() { return this.kids.map(k => typeof k === "string" ? k : k.textContent).join(""); } set textContent(v) { this.kids = [String(v)]; }
  get innerHTML() { return this.raw || ""; } set innerHTML(h) { this.raw = h; El.html.push(h); this.kids = parse(h, this); }
  set outerHTML(h) { const i = this.up.kids.indexOf(this); this.up.kids.splice(i, 1, ...parse(h, this.up)); }
  setAttribute(k, v) { this.at[k] = v; } focus() {} scrollIntoView() {} remove() { this.up.kids.splice(this.up.kids.indexOf(this), 1); }
  all() { return this.kids.flatMap(k => typeof k === "string" ? [] : [k, ...k.all()]); }
  is(s) { const m = s.match(/^([a-z0-9]*)((?:[.#][\w-]+)*)(:enabled)?$/i); if (!m) throw new Error("selector " + s); return (!m[1] || this.tag === m[1]) && (m[2].match(/[.#][\w-]+/g) || []).every(x => x[0] === "#" ? this.at.id === x.slice(1) : this.className.split(" ").includes(x.slice(1))) && (!m[3] || !this.disabled); }
  querySelectorAll(s) { const p = s.split(" "), last = p.pop(); return this.all().filter(e => { if (!e.is(last)) return false; let a = e.up, i = p.length - 1; for (; a && i >= 0; a = a.up) if (a.is(p[i])) i--; return i < 0; }); }
  querySelector(s) { return this.querySelectorAll(s)[0] || null; }
  click() { if (this.disabled) throw new Error("clicked a disabled button"); this.onclick(); }
}
El.html = [];
function parse(h, up) {
  const root = new El("root"), stack = [root], plain = s => s.replace(/&quot;/g, '"').replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&");
  for (const m of h.matchAll(/<\/([a-z0-9]+)>|<([a-z0-9]+)((?:\s+[\w-]+(?:="[^"]*")?)*)\s*(\/?)>|([^<]+)/gi)) {
    const top = stack[stack.length - 1];
    if (m[5]) top.kids.push(plain(m[5]));
    else if (m[1]) { if (stack.pop().tag !== m[1]) throw new Error("tags do not match near " + h.slice(Math.max(0, m.index - 60), m.index + 20)); }
    else { const at = {}; for (const a of m[3].matchAll(/([\w-]+)(?:="([^"]*)")?/g)) at[a[1]] = plain(a[2] || ""); const e = new El(m[2], at); e.up = top; top.kids.push(e); if (!m[4] && !VOID.test(m[2])) stack.push(e); }
  }
  if (stack.length > 1) throw new Error("tag not closed: " + stack.pop().tag);
  root.kids.forEach(k => { if (typeof k !== "string") k.up = up; });
  return root.kids;
}

let h = 20261225; // fixed luck: a test that fails today fails tomorrow too
const luck = () => { h = h + 0x6D2B79F5 | 0; let t = Math.imul(h ^ h >>> 15, 1 | h); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };

// ---- one browser tab. store: shared by all tabs of a browser; clock.now: its date and time
const code = fs.readFileSync(process.argv[2], "utf8");
function tab(store, clock, opt) {
  opt = opt || {};
  const app = new El("div", { id: "app" }), body = new El("body"), todo = [], events = [], copied = []; body.kids = [app]; app.up = body;
  class Day extends Date { constructor(...a) { a.length ? super(...a) : super(clock.now); } }
  const ls = { getItem: k => { if (opt.blocked) throw new Error("blocked"); return k in store ? store[k] : null; }, setItem: (k, v) => { if (opt.blocked) throw new Error("blocked"); store[k] = String(v); } };
  const math = Object.create(Math); math.random = opt.random || luck;
  const win = { gtag: (...a) => events.push(a.slice(1)) };
  new Function("document", "window", "gtag", "localStorage", "matchMedia", "setTimeout", "clearTimeout", "navigator", "scrollTo", "Date", "Math", code)(
    { getElementById: i => body.querySelector("#" + i) }, win, win.gtag, ls, () => ({ matches: true }), f => { todo.push(f); return todo.length; }, () => { todo.length = 0; },
    { clipboard: { writeText: t => { copied.push(t); return { then: ok => ok() }; } } }, () => {}, Day, math);
  const q = s => app.querySelector(s), all = s => app.querySelectorAll(s), rest = () => { let n = 0; while (todo.length) { if (++n > 5000) throw new Error("timers never end"); todo.shift()(); } };
  const nums = e => e.querySelectorAll(".nu text").slice(0, 2).reduce((a, x) => a + +x.textContent, 0) || 0;
  const t = { q, all, events, copied, app, seen: new Set(), wins: () => all(".ld .w").length,
    // plays until the end screen, or until stop(screen, tab) is true. bad: always takes the weakest card and the harder opponent
    play(o) {
      o = o || {}; const pick = (list, v) => list[list.map(v).reduce((b, x, i, a) => (o.bad ? x < a[b] : x > a[b]) ? i : b, 0)];
      for (let n = 0; n < 500; n++) {
        rest(); const s = q(".fin") ? "end" : q("#re") ? "lost" : q(".rt") ? "route" : q("#ks") ? "prize" : q(".sb") ? "crunch" : q(".cd") ? "draft" : "?";
        t.seen.add(s); if (s === "end" || o.stop && o.stop(s, t)) return s;
        if (s === "draft") pick(all(".cd"), nums).click();
        else if (s === "route") { const two = all(".op"); two[o.bad && two[1] ? 1 : 0].click(); }
        else if (s === "lost") q("#re").click();
        else if (s === "crunch") all("#me button:enabled")[0].click();
        else if (s === "prize") {
          if (o.keep || o.bad) { q("#ks").click(); continue; }
          pick(all(".cd"), nums).click(); rest();
          const five = all("#me button:enabled"), out = five.reduce((a, b) => nums(b) < nums(a) ? b : a); nums(q(".cd.yes")) > nums(out) ? out.click() : q("#ks").click();
        } else throw new Error("unknown screen");
      }
      throw new Error("the run never ends");
    } };
  return t;
}
const record = store => JSON.parse(store["streak-run"] || "null");
module.exports = { tab, record, El };

// ---- scenarios
const NOON = "2026-12-25T12:00:00", SCENES = {
  // whole runs of every mode; every piece of HTML that was shown comes back for the text checks
  screens() {
    const store = {}, clock = { now: NOON }, seen = new Set(), t = tab(store, clock), ends = []; t.seen = seen;
    for (let i = 0; i < 12; i++) { t.play({ bad: i % 3 === 0 }); ends.push(t.wins()); t.q("#cp").click(); if (i === 5) { t.q("#dy").click(); t.play(); t.q("#cp").click(); t.q("#bk").click(); t.q("#md").click(); } else t.q("#ag").click(); }
    t.play(); t.q("#al").click(); t.q("#bk").click();
    return { seen: [...seen], ends, copied: t.copied, events: t.events, html: [...new Set(El.html)].join("\n"), record: record(store) };
  },
  // the same choices on the same day give the same games, whatever the browser's own luck
  daily(day) {
    const full = { "streak-run": JSON.stringify({ best: [9, 9], got: JSON.parse(code.match(/var D=(.*),V=\{/)[1]).C.map(c => c.n + "|" + c.t + "|" + c.d), did: ["w3", "w5", "w7"] }) };
    const one = (r, had) => { const s = { ...had }, t = tab(s, { now: day + "T12:00:00" }, { random: () => r }), log = []; t.q("#dy").click(); t.play({ stop: x => { log.push([x, ...["#st h2", ".cd", ".op", "#me li", ".fin"].flatMap(s => t.all(s).map(e => e.textContent))]); return false; } }); return [log, t.wins(), record(s).day]; };
    const a = one(.2), b = one(.7, full); // the second one has every jersey and redraws: no advantage here
    return { same: JSON.stringify(a) === JSON.stringify(b), wins: a[1], day: a[2], games: a[0].length };
  },
  // reload in the middle, then a second run: the first one of the day stays
  reload() {
    const store = {}, clock = { now: NOON }, out = {}; let t = tab(store, clock);
    t.q("#dy").click(); t.play({ stop: s => s === "route" }); out.before = record(store).day;                      // drafted, not started
    t.all(".op")[0].click(); out.tip = record(store).day;                                                         // tipped off
    t.play({ stop: (s, x) => s === "route" && x.wins() === 2 }); out.two = record(store).day;
    t = tab(store, clock); out.button = t.q("#dy").textContent; t.q("#dy").click(); t.play(); out.again = record(store).day; out.wins = t.wins(); t.q("#cp").click(); out.copied = t.copied[0];
    clock.now = "2026-12-26T12:00:00"; t = tab(store, clock); t.q("#dy").click(); t.play({ bad: 1 }); out.next = record(store).day; out.nextWins = t.wins();
    return out;
  },
  // two tabs of one browser
  tabs() {
    const store = {}, clock = { now: "2026-12-25T23:50:00" }, a = tab(store, clock), b = tab(store, clock), out = {};
    a.q("#dy").click(); a.play({ stop: (s, x) => s === "route" && x.wins() === 1 }); const first = record(store);
    b.play(); const second = record(store);
    out.kept = first.got.concat(first.duo, first.did).every(x => second.got.concat(second.duo, second.did).includes(x)) && JSON.stringify(second.day) === JSON.stringify(first.day); out.best = second.best[0]; out.bWins = b.wins();
    clock.now = "2026-12-26T00:10:00"; const c = tab(store, clock); c.q("#dy").click(); c.play({ stop: (s, x) => s === "route" && x.wins() === 1 }); out.today = record(store).day;
    a.play(); out.after = record(store).day; out.aWins = a.wins(); // yesterday's tab goes on after midnight
    return out;
  },
  // whatever is stored, or when storing is forbidden, the game can be played
  stored(list) {
    return JSON.parse(list).map(x => { const s = { "streak-run": x }, t = tab(s, { now: NOON }); t.play(); return record(s); }).concat((() => { const t = tab({}, { now: NOON }, { blocked: true }); t.play(); return t.q(".fin") ? "played" : "stuck"; })());
  },
  // what a loss offers, round by round, for a player who loses early
  losses() {
    const out = [];
    for (let i = 0; i < 40; i++) { const t = tab({}, { now: NOON }), one = []; t.play({ bad: 1, stop: (s, x) => { if (s === "lost") one.push([x.wins() + 1, x.q("#re").textContent, x.q("#st").textContent]); return false; } }); out.push([one, t.wins() + 1]); }
    return out;
  }
};
if (require.main === module) console.log(JSON.stringify(SCENES[process.argv[3]](...process.argv.slice(4))));
