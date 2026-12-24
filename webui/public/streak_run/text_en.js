// Every word of the English game (/en/ten-in-a-row/). Same keys as text_zh.js; tests/test_public_run.py compares them.
var L = (function () {
  var POS = { PG: "Point guard", SG: "Shooting guard", SF: "Small forward", PF: "Power forward", C: "Center" };
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var era = function (d) { return d + "s"; }, team = function (t) { return t; }, foe = function (o) { return o.s + " " + D.A[o.t]; };
  var s = function (n, one, many) { return n + " " + (n === 1 ? one : many || one + "s"); };
  return {
    url: "__URL__", title: "Ten in a Row", pos: POS, era: era, team: team, foe: foe,
    mini: function (t) { return { "Trail Blazers": "Blazers", SuperSonics: "Sonics", Timberwolves: "Wolves" }[t] || t; }, // under the small jerseys
    date: function (d) { return MONTHS[+d.slice(5, 7) - 1] + " " + +d.slice(8); },
    list: ", ", plus: " + ", of: " / ",
    daily: function (d) { return "Daily " + d; }, expert: "Expert mode",
    best: function (n, today) { return (today ? "Best today: " : "Best: ") + n; }, rounds: "10 rounds",
    source: 'Scores and points are simulated; the opponents and their records are real. Ratings come from a player\'s averages with that team in that decade, plus All-NBA teams, All-Defensive teams, MVP, Finals MVP and Defensive Player of the Year awards. Data: <a href="https://en.wikipedia.org/wiki/All-NBA_Team">Wikipedia</a> (CC BY-SA 4.0).',
    off: "OFF", def: "DEF", ratings: function (o, e) { return "OFF " + o + "  DEF " + e; }, spoken: function (o, e) { return ", offense " + o + ", defense " + e; },
    chip: function (p) { return POS[p]; },
    yours: "Your team", bonus: function (n) { return "Teammates +" + n; }, hint: "Same team and decade: stronger",
    willMiss: "Wrong spot", spent: "Used", misses: "Out of position", empty: "Open",
    pair: function (d, t) { return era(d) + " " + t + " teammates"; }, bang: "!", gain: function (n) { return ", +" + n + " at both ends"; }, fresh: "New",
    taskDone: "Task done!", stop: ". ", gift: function (n) { return "You now get " + s(n, "redraw") + " in every run!"; },
    tasks: "Tasks", allDone: "All done!", nextGift: function (more, n) { return "Finish " + more + " more to get " + s(n, "redraw") + " in every run."; },
    redraw: function (n) { return "Redraw these three (" + n + " left)"; },
    mvp: "MVP", dpoy: "DPOY", legend: "Legend", set: function (n) { return "Set +" + n; },
    bestOfThree: "That is the best all-round pick of the three!", better: function (n, o, e) { return n + " is better all round (OFF " + o + ", DEF " + e + ")."; },
    pickSlot: function (p) { return "Pick your " + POS[p].toLowerCase() + " (" + p + ")"; }, pickMore: function (n) { return n === 1 ? "Pick one more teammate" : "Pick " + n + " more teammates"; }, pickAce: "Pick your star",
    dailyFirst: "Everyone gets the same cards and opponents today. Once the first game tips off, your result counts, even if you reload.", dailyMore: "One of three for every position.",
    open: "The highlighted positions are still open.", intro: "Build a team of stars from any era and beat 10 real NBA teams in a row. Each one is tougher.",
    normal: "Back to normal runs", playDaily: function (d) { return "Play today's challenge (" + d + ")"; },
    dailyNew: "Same cards and opponents for everyone. Not played yet today", dailyPast: "You have played a newer challenge, so this one does not count", full: ".", comma: ", ", dailyOld: function (a, b) { return "First try: " + a + ", best: " + b; }, row: function (n) { return ". " + n + " days in a row"; },
    expertOn: "Expert mode: on", expertOff: "Expert mode: off", expertTap: "Ratings appear after you pick", expertWhy: "Hides the ratings",
    album: "Collection", famous: "Famous groups", jerseys: function (a, b) { return "Jerseys " + a + " / " + b; }, groups: function (a, b) { return "Famous groups " + a + " / " + b; },
    styles: ["Better on offense: you need stops", "Better on defense: you need points", "Balanced"],
    ranks: function (a, b) { return "#" + a + " in scoring<br>#" + b + " in points allowed"; }, chance: function (p) { return "Win chance <b>" + p + "%</b>"; },
    safe: "Safer", hard: "Tougher", last: "Powerhouse", safePrize: "Win: pick one of three", hardPrize: "Win: pick one of three, more strong cards", lastPrize: "Win: you clear the run",
    round: function (k) { return "Round " + k; }, choose: ": choose your opponent", lastRound: ", the last one",
    ready: "Your team is ready. Each of the first 3 rounds has one free replay.", streak: function (k) { return s(k, "win") + " in a row"; },
    swapped: function (a, b, o, e) { return a + " in, " + b + " out. Your team: OFF " + o + ", DEF " + e; },
    quarter: function (n) { return "Q" + n; }, over: "Final", minute: "Last minute!", ahead: "Ahead", behind: "Behind", skip: "Skip to the result", colon: "–",
    down1: "8 seconds left, down 1!", up1: "8 seconds left, up 1!", once: "Each star can step up only once per run.",
    whoShoots: "Who takes the last shot?", whoGuards: "They have the last shot. Who guards it?", capShoot: "Pick the shooter", capGuard: "Pick the defender",
    shooting: function (n) { return n + " shoots…"; }, guarding: function (n) { return n + " steps up…"; },
    results: { shot: ["No good…", "It's good!!"], stop: ["They score…", "Stopped!!"] },
    hero: { shot: [" missed the last shot.", " hit the game-winner!"], stop: [" could not stop the last shot.", " got the last stop!"] }, points: function (n, p) { return n + " scored " + p + "."; },
    score: function (a, b) { return a + "–" + b; }, lost: function (x) { return "You lost, " + x; }, won: function (x, k) { return "You won, " + x + "! " + (k > 1 ? k + " in a row" : "1 down, 9 to go"); },
    // why a loss is not a bug: what the shown chance means in games
    odds: function (p, n) {
      return p >= 70 ? "Your win chance was " + p + "%. Even so, about 1 game in " + n + " is lost, and this was the one." : p >= 40 ? "Your win chance was " + p + "%, so it could go either way." : "Your win chance was only " + p + "%. This one was always going to be hard.";
    },
    freeSay: "Each of the first 3 rounds has one free replay. It does not use up your rematch.", free: "Free replay", againSay: "You have one rematch for the whole run.", again: "Rematch", quit: "Stop here",
    prize: "Pick a star to bring in:", bigPrize: "Tough win: more strong cards this time. Pick one to bring in:", keep: "No swap, next round", outWho: function (n) { return "Who makes way for " + n + "? Tap a player below."; }, noSwap: "Never mind, no swap", capOut: "Tap who comes out",
    clear: "You cleared it!", ended: "Run over", inRow: "in a row",
    beatAll: function (f, w, l) { return "You beat the " + f + " (" + w + "–" + l + ") and cleared all 10 rounds!"; },
    lostTo: function (k, f, x, left) { return "Lost to the " + f + " in round " + k + ", " + x + ". " + (left > 1 ? left + " more wins would have cleared it." : "One win short!"); },
    todayIs: function (k, row) { return "Your result today: " + k + " in a row" + (row > 1 ? ". " + row + " days in a row!" : "."); },
    newToday: "Your best today!", newBest: "New personal best!", wasToday: function (n) { return "Your best today is " + n + "."; }, wasBest: function (n) { return "Your best is " + n + "."; }, tryAgain: "Try again with another five!",
    newJerseys: function (n) { return s(n, "new jersey") + ": "; }, noJerseys: "You already had every jersey from this run",
    setBonus: function (t, n) { return t + (n === 3 ? " set complete" : ": 3 jerseys") + ". From now on " + t + " players get +" + n + " at both ends"; },
    tasksDone: function (n) { return s(n, "task") + " done: "; }, newGroups: "New famous groups: ", usedGroups: "Famous groups in this run: ", noGroups: "No famous group this time. Think of classic duos",
    sameDaily: "Try the same challenge again", restart: "Play again", copy: "Copy result", copied: "Copied", copyFailed: "Could not copy", copyFirst: function (n) { return "Your first try: " + n; }, noCopy: "Copying is not available",
    shareDaily: function (d, k, row) { return "Ten in a Row, daily " + d + ": " + k + " in a row" + (row > 1 ? " (" + row + " days running)" : ""); },
    shareRun: function (k, expert) { return "Ten in a Row" + (expert ? " (expert)" : "") + ": " + k + " in a row"; },
    shareLost: function (f, x) { return "Lost to the " + f + ", " + x; }, shareWon: function (f) { return "Beat the " + f + " at the end"; },
    playAgain: "Play a run", done: "Done", hidden: "???", clue: function (t, d, n) { return t + ", " + era(d) + ", " + n + " players"; },
    setRule: "Three jerseys of a team give its players +1 at both ends, the full set +3. Not in the daily challenge.", setNow: function (n) { return ", +" + n + " at both ends"; },
    task: { w3: "Win 3 in a row", duo1: "Find 1 famous group", day1: "Play 1 daily challenge", ball: "Win a game on the last possession", w5: "Win 5 in a row", trio: "Have 3 players from the same team and decade", def: "Reach 92 on team defense",
      era5: "Win with five players from five decades", hard3: "Beat 3 tougher opponents in a row", off: "Reach 95 on team offense", stay: "Win 3 in a row without a swap", w7: "Win 7 in a row", row3: "Play the daily challenge 3 days in a row", mvp0: "Win 4 in a row with no MVP on the team",
      blind: "Win 4 in a row in expert mode", safe: "Win 6 in a row without the rematch", gold0: "Win 6 in a row with no legend on the team", ball2: "Win 2 games on the last possession in one run", duo8: "Find 8 famous groups", clear: "Win all 10" },
    combo: { "kobe-shaq": "Shaq and Kobe", "bulls-2": "Bulls Dynasty", "bulls-3": "72-Win Bulls", "jazz-2": "Stockton to Malone", "spurs-towers": "Twin Towers", "spurs-3": "Spurs Big Three", splash: "Splash Brothers", death: "Death Lineup",
      "heat-2": "The Heatles", "cavs-2": "LeBron and Kyrie", "lebron-ad": "LeBron and AD", showtime: "Showtime", "celtics-3": "The Original Big Three", "sonics-2": "The Glove and the Reign Man", "magic-2": "Shaq and Penny", "seven-seconds": "Seven Seconds or Less",
      "lob-city": "Lob City", "bad-boys": "Bad Boys", "okc-2": "KD and Russ", "yao-tmac": "Yao and T-Mac", "sixers-2": "Moses and Dr. J", jays: "The Jays", "rockets-towers": "Houston's Twin Towers", "kings-2": "C-Webb and Peja",
      "grizzlies-2": "Grit and Grind", "pistons-3": "Goin' to Work" }
  };
})();
