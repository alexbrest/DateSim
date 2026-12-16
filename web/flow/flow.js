// Date Director, new flow: one big thing per screen. Steps: Girl, Location, First still, Places (then States, Motion, Finales: not built yet).
const $ = (s, r = document) => r.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const api = async (path, body) => {
  const r = await fetch(path, body === undefined ? {} : { method: "POST", body: body instanceof Blob ? body : JSON.stringify(body) });
  const j = await r.json(); if (!r.ok) throw new Error(j.error || r.status); return j;
};
const SECS = [["girl", "Girls"], ["place", "Locations"], ["date", "Dates"]];      // three libraries; a date has its own steps
const STEPS = [["spots", "The date"], ["loop", "Idle loops"], ["states", "Moods"], ["motion", "Motion"], ["react", "Reactions"], ["finale", "Finales"]];
const LATER = ["react"];
const POSES = ["cold", "neutral", "warm", "flirty"], MADE = ["cold", "neutral", "flirty"], CAP = x => x[0].toUpperCase() + x.slice(1);
const CHANGES = ["cold_neutral", "neutral_cold", "neutral_warm", "warm_neutral", "warm_flirty", "flirty_warm"];
const canon = k => { const p = k.split("."); return p[0] === "change" && (p[2] === "warm_neutral" || p[2] === "warm_flirty") ? `state.${p[1]}.${p[2].slice(5)}` : k; };
const isStop = k => k === "first" || k.startsWith("spot:");
const clipOf = (o, k) => (o.clips || {})[canon(k)] || { prompt: "", takes: [], pick: null };
const placesOf = o => [{ id: "first", name: o.first_name || "Start", pick: o.first.pick }, ...o.spots.filter(x => !x.removed && x.loc), ...o.spots.filter(x => !x.removed && !x.loc)];
// every clip a step needs for one date
function wanted(step, o) {
  const P = placesOf(o), out = [];
  P.forEach((pl, i) => {
    if (step === "loop") out.push(`idle.${pl.id}.warm`);
    if (step === "states") MADE.forEach(q => out.push(`state.${pl.id}.${q}`));
    if (step === "motion") { POSES.forEach(q => out.push(`idle.${pl.id}.${q}`)); CHANGES.forEach(q => out.push(canon(`change.${pl.id}.${q}`))); if (i < P.length - 1) POSES.forEach(q => out.push(`walk.${pl.id}.${q}`)); }
    if (step === "finale") out.push(`lose.${pl.id}`);
  });
  if (step === "finale") out.unshift("win");
  return [...new Set(out)];
}
const missing = (step, o) => wanted(step, o).filter(k => !clipOf(o, k).pick);
let L = null, REV = 0, JOBS = [], CARD = {}, VOICES = [], MSG = "";
const S = Object.assign({ step: "girl", tab: "sheet", view: {} }, JSON.parse(localStorage.ddflow || "{}")); S.adding = null; if (S.step === "first") S.step = "spots"; if (S.dstep === "first") S.dstep = "spots";
const keep = () => localStorage.ddflow = JSON.stringify({ step: S.step, girl: S.girl, place: S.place, pair: S.pair, spot: S.spot, lspot: S.lspot, outfit: S.outfit, dstep: S.dstep, tab: S.tab, pid: S.pid, pose: S.pose, mkind: S.mkind, msel: S.msel, fin: S.fin });

// ---- what the screen is about
function ctx() {
  const by = (list, id) => list.find(o => o.id === id) || list[list.length - 1];
  if (S.step === "girl" && S.tab === "outfits") {
    const o = by(L.girls, S.girl), outfits = o ? (o.outfits || []).filter(x => !x.removed) : [], it = outfits.find(x => x.id === S.outfit);
    if (!it || S.outfit === "base") return { kind: "girls", o, key: "sheet", it: o && o.sheet, outfits, list: L.girls, sel: "girl", what: "character sheet" };   // her own sheet is the first outfit
    return { kind: "girls", o, key: "outfit:" + it.id, it, outfits, list: L.girls, sel: "girl", what: it.name };
  }
  if (S.step === "girl") { const o = by(L.girls, S.girl); return { kind: "girls", o, key: "sheet", it: o && o.sheet, list: L.girls, sel: "girl", what: "character sheet" }; }
  if (S.step === "place") {                                 // a location: its main frame, then the places inside it
    const o = by(L.places, S.place), lspots = o ? (o.spots || []).filter(s => !s.removed) : [], sp = lspots.find(s => s.id === S.lspot);
    if (sp) return { kind: "places", o, key: "spot:" + sp.id, it: sp, list: L.places, sel: "place", what: sp.name, lspots };
    return { kind: "places", o, key: "plate", it: o && o.plate, list: L.places, sel: "place", what: "location", lspots };
  }
  const o = by(L.pairs, S.pair);
  if (!o) return { kind: "pairs", o, key: "first", it: o && o.first, list: L.pairs, sel: "pair", what: "first still" };
  if (S.step === "spots") {
    const spots = [{ ...o.first, id: "first", name: o.first_name || "Start", loc: true }, ...o.spots.filter(s => !s.removed && s.loc), ...o.spots.filter(s => !s.removed && !s.loc)], sp = spots.find(s => s.id === S.spot) || spots[0];      // the stops of its location, the first one kept as `first`
    return { kind: "pairs", o, key: sp.id === "first" ? "first" : "spot:" + sp.id, it: sp, list: L.pairs, sel: "pair", what: sp ? sp.name : "places", spots };
  }
  const P = placesOf(o), pl = P.find(p => p.id === S.pid) || P[0], i = P.indexOf(pl), base = { kind: "pairs", o, list: L.pairs, sel: "pair", P, pl, clip: true };
  const fin = (key, more) => ({ ...base, key, it: clipOf(o, key), ...more });
  if (S.step === "loop") return fin(`idle.${pl.id}.warm`, { ctype: "idle", sel2: "warm", label: "What she does while she waits", hint: L.direct.idle, what: `${pl.name}, waiting`, pills: [{ id: "warm", label: "Idle loop", key: `idle.${pl.id}.warm` }] });
  if (S.step === "states") {
    const pose = MADE.includes(S.pose) ? S.pose : "neutral";
    return fin(`state.${pl.id}.${pose}`, { ctype: "state", sel2: pose, label: `How she turns ${pose}`, hint: L.direct.state[pose], what: `${pl.name}, ${pose}`,
      pills: MADE.map(q => ({ id: q, label: CAP(q), key: `state.${pl.id}.${q}` })) });
  }
  if (S.step === "motion") {
    const lastPl = i === P.length - 1, mk = S.mkind === "change" || (S.mkind === "walk" && !lastPl) ? S.mkind : "idle", ids = mk === "change" ? CHANGES : POSES, sel2 = ids.includes(S.msel) ? S.msel : ids[0];
    const [a, b] = sel2.split("_");
    return fin(`${mk}.${pl.id}.${sel2}`, { ctype: mk, sel2, mk, kinds: [["idle", "Idle"], ["change", "Change of state"]].concat(lastPl ? [] : [["walk", "Walk on"]]),
      label: mk === "idle" ? "What she does while she waits" : mk === "change" ? `How she goes from ${a} to ${b}` : `How you get to ${P[i + 1].name}`, hint: L.direct[mk],
      what: `${pl.name}, ${mk === "change" ? a + " to " + b : mk + ", " + sel2}`, pills: ids.map(q => ({ id: q, label: q.split("_").map(CAP).join(" → "), key: `${mk}.${pl.id}.${q}` })) });
  }
  const pills = [{ id: "win", label: "Win", key: "win" }, ...P.map(p => ({ id: "lose." + p.id, label: "Lose at " + p.name, key: "lose." + p.id }))], cur = pills.find(p => p.id === S.fin) || pills[0];
  return fin(cur.key, { ctype: cur.id === "win" ? "win" : "lose", sel2: cur.id, pills, nopl: true, label: cur.id === "win" ? "How the night is won" : "How she ends the night",
    hint: L.direct[cur.id === "win" ? "win" : "lose"], what: cur.label });
}
const takes = it => it ? it.takes.filter(t => !t.dropped) : [];
const src = (c, t, big) => `/lf/${c.kind}/${c.o.id}/${big && t.big ? t.big : t.file}`;
const vkey = c => `${c.kind}/${c.o.id}/${canon(c.key)}`;
const thumb = (c, t) => `/lf/${c.kind}/${c.o.id}/${t.frame || t.last || t.file}${t.at != null ? "?a=" + t.at : ""}`;
const pclip = (c, t) => c.kind === "places" && isVid(t);      // a location clip: he chooses the frame that stands for the place
const isVid = t => t.file.endsWith(".mp4");
function viewed(c) {
  const T = takes(c.it); if (!T.length) return null;
  if (S.follow && S.follow.k === vkey(c) && T.length > S.follow.n && !S.view[vkey(c)]) return T[T.length - 1];
  return T.find(t => t.id === S.view[vkey(c)]) || T.find(t => t.id === c.it.pick) || T[T.length - 1];
}
const thumbOf = (kind, o) => { const it = o[{ girls: "sheet", places: "plate", pairs: "first" }[kind]], t = it.takes.find(t => t.id === it.pick); return t ? `/lf/${kind}/${o.id}/${t.frame || t.last || t.file}` : ""; };
const myJobs = c => c.o && c.key ? JOBS.filter(j => j.kind === c.kind && j.oid === c.o.id && j.key === canon(c.key)) : [];

// ---- random content for every prompt
const pick = a => a[Math.random() * a.length | 0];
const BANK = {
  age: ["mid-twenties", "mid-twenties", "late twenties", "early thirties"],
  skin: ["fair freckled", "warm tan", "light olive", "deep brown", "pale porcelain", "golden brown"],
  eyes: ["green", "dark brown", "hazel", "grey-blue", "amber"],
  brows: ["thick dark eyebrows", "soft arched eyebrows", "straight fine eyebrows"],
  hair: ["long straight black hair with a middle parting", "shoulder-length wavy auburn hair", "a short dark bob with a fringe", "long loose chestnut curls",
    "long straight blonde hair with a dark parting", "a sleek low ponytail of dark brown hair", "copper red hair falling in soft waves past her shoulders"],
  build: ["slim", "petite", "slender and tall", "athletic", "softly curvy"],
  outfit: ["a white linen shirt with an open collar, dark blue flared jeans and black sandals", "a black slip dress with thin straps and black heeled sandals",
    "a dark green silk blouse, black tailored trousers and black ankle boots", "a cream knitted sweater falling off one shoulder, light blue jeans and white sneakers",
    "a fitted burgundy turtleneck, a black knee-length skirt and black ankle boots", "a light denim jacket over a white top, a beige midi skirt and white sneakers",
    "a navy wrap dress and tan heeled sandals"],
  fits: ["a black satin evening dress with thin straps and black heeled sandals", "a white lace bra and matching white lace briefs, barefoot",
    "a black lace bodysuit with thin straps, barefoot", "a red silk slip dress and gold heeled sandals", "an oversized white men's shirt worn as a dress, barefoot",
    "a grey cashmere sweater, black leggings and white sneakers", "a short ivory silk robe tied at the waist, barefoot", "a dark blue blazer over a white t-shirt, blue jeans and white sneakers",
    "a burgundy lace bralette and matching high-waisted briefs, barefoot", "a light summer dress with a small flower print and tan sandals"],
  acc: ["a thin gold chain around her neck", "small pearl studs in her ears", "thin gold hoop earrings", "a fine silver pendant", "a narrow black choker"],
  venue: ["A small Italian restaurant at night", "A rooftop bar at sunset", "A quiet bookshop cafe on a rainy afternoon", "A modern art gallery at an evening opening",
    "A jazz bar with a low stage", "A botanical garden greenhouse in late afternoon", "A seaside promenade cafe at dusk", "A wine cellar tasting room"],
  detail: ["dark wood tables with white cloths and small candles", "pale smooth walls and a polished concrete floor", "shelves of old books up to the ceiling and worn leather chairs",
    "a long zinc counter with rows of bottles behind it", "tall palms and hanging ferns between iron columns", "string lights over small round tables"],
  light: ["warm golden side light and deep soft shadows", "soft candle glow with a dim evening exposure", "cool window light mixed with warm lamps", "low orange sun and long shadows", "muted teal shadows and warm highlights"],
  far: ["far behind, a few blurred guests talking", "far behind, a bright doorway", "in the distance, the lights of the city out of focus", "at the back, a waiter passing, soft and blurred"],
  first: ["She sits at a small table, upright, her forearms folded on the table in front of her", "She stands in the open middle of the place, one hand holding the strap of her bag on her shoulder",
    "She sits at the table with a glass of red wine in front of her, one hand resting beside it", "She leans lightly with one hip against the counter, a glass of white wine in her hand at chest height",
    "She stands just inside the entrance, her coat over one arm"],
  spot: ["Later, at the same table: the plates are empty and pushed aside, two half-full wine glasses and a burnt-down candle between you. She leans forward on her elbows",
    "She stands at the bar counter with a fresh cocktail in her hand, rows of bottles glowing behind her, soft and out of focus",
    "She stands beside a tall window, the evening street lights glowing behind her through the glass", "She sits on a low bench in a quieter corner, turned to the camera, her glass resting on her knee",
    "Outside the entrance, later at night: she stands under a street lamp with her coat on, the lit doorway behind her", "Dessert has arrived: one plate with two spoons between you, she holds her spoon over it",
    "She stands in front of the largest piece in the room, close to it, a glass held by its stem at chest height"],
  job: ["Curator at a small gallery", "Pastry chef", "Marine biologist", "Tattoo artist", "Cello teacher", "Architect", "Emergency room nurse", "Bookshop owner", "Travel photographer"],
  vibe: ["Warm but hard to impress; dry humour, listens closely", "Playful and quick, teases first and asks questions later", "Calm and a little shy at first, opens up when the talk gets real",
    "Confident and direct, says what she thinks, laughs loudly", "Dreamy and curious, drifts into stories, notices small things"],
  likes: ["Honest opinions, late walks, red wine", "Bad puns, street food, dancing in the kitchen", "Old films, long train rides, strong coffee", "Dogs, live music, people who cook"],
  dislikes: ["Name-dropping and phones at the table", "Small talk about work, people who never ask back", "Arrogance, being rushed", "Bragging, bad tippers"],
  talks: ["Calm and precise, short sentences, teases lightly", "Fast and lively, jumps between topics", "Soft-spoken, pauses before she answers", "Direct, a little sarcastic, warm underneath"],
};
const RANDOM = {
  outfit: () => Math.random() < .5 ? pick(BANK.fits) : `${pick(BANK.outfit)}, ${pick(BANK.acc)}`,
  girls: () => `A ${pick(BANK.age)}, ${pick(BANK.build)} woman with ${pick(BANK.skin)} skin, ${pick(BANK.eyes)} eyes and ${pick(BANK.brows)}, ${pick(BANK.hair)}`,
  places: () => `${pick(BANK.venue)}: ${pick(BANK.detail)}, ${pick(BANK.light)}; ${pick(BANK.far)}`,
  first: () => pick(BANK.first), spot: () => pick(BANK.spot),
  lspot: () => pick(["A quiet corner at the back: the two of them stand close by the wall, the room glowing behind her", "By the window: they sit side by side on a bench, the window right beside her", "At the bar: they sit side by side on stools, the counter running along the left of the frame under her elbow", "Outside by the door: they stand face to face under the sign, the street behind her"]),
  state: c => pick({ cold: ["her smile fades, she leans back and folds her arms, her chin a little raised", "she looks away for a second, then back at the lens with a flat, cool stare", "her smile drops, she straightens up and her eyebrows lift slightly, unimpressed"],
    neutral: ["her smile settles and her face relaxes into a calm, attentive look", "she breathes out, her shoulders drop and her smile eases into a calm, polite look", "her smile softens to a level, listening look, her head upright"],
    flirty: ["she lowers her chin, turns one shoulder toward the camera and her smile becomes a slow teasing half smile", "she tucks a strand of hair behind her ear and looks up into the lens with a playful half smile", "she leans a little closer, bites her lower lip for a moment and smiles with her lips closed"] }[c.sel2]),
  idle: () => pick(["she breathes calmly and blinks naturally; once, her eyes wander to the side and come back to the lens", "she breathes calmly, shifts her weight a little and brushes her hair back once, her eyes on the lens",
    "she waits, blinking naturally; her fingers turn the stem of her glass slowly, then rest", "she breathes calmly, tilts her head a little to one side and back, her eyes on the lens"]),
  change: () => pick(["her pose and expression change", "she breathes in, shifts her weight and her expression changes", "she glances down for a moment, and when she looks up again her expression has changed"]),
  walk: () => pick(["she turns and walks on, and the camera follows her", "she nods toward the next room, turns and walks ahead, glancing back once over her shoulder", "she takes a step back, turns and strolls on slowly; the camera follows at her side",
    "a waiter's arm with a tray passes close in front of the lens and covers the frame for a moment; when it clears, time has passed"]),
  win: () => pick(["She steps close with a slow smile, takes his hand and leads him toward the door, glancing back over her shoulder into the lens", "She leans in, whispers something with a smile, takes her coat and nods toward the exit; the camera follows her out into the night",
    "She laughs softly, hooks her arm into his and pulls him along toward the door, looking up at the lens"]),
  lose: () => pick(["Her face cools; she looks away, gives one short shake of her head, turns and walks away; the camera stays and watches her leave", "She checks her phone, sighs, gives a thin polite smile, picks up her bag and leaves without looking back",
    "She puts her glass down, says nothing, raises one hand in a flat goodbye and walks off across the room"]),
  person: () => ({ age: String(22 + (Math.random() * 12 | 0)), job: pick(BANK.job), vibe: pick(BANK.vibe), likes: pick(BANK.likes), dislikes: pick(BANK.dislikes), talks: pick(BANK.talks) }),
};
const LABEL = { girls: "Her look", places: "This stop: what is there, and where the two of you are (the woman in the picture is a stand-in)", first: "Anything extra (optional)", lspot: "This stop: what is there, and where the two of you are (the woman in the picture is a stand-in)", spot: "What is new here: another corner, or a later moment", outfit: "What she wears in this outfit" };
const isFit = c => c.kind === "girls" && !!c.key && c.key.startsWith("outfit:");
const fitName = x => (x.prompt || "").trim() ? CAP(x.prompt.trim()).slice(0, 30) + (x.prompt.trim().length > 30 ? "…" : "") : x.name;
const ptype = c => isFit(c) ? "outfit" : c.clip ? c.ctype : c.kind === "pairs" ? (c.key === "first" ? "first" : c.it && c.it.loc ? "first" : "spot") : c.key && c.key.startsWith("spot:") ? "lspot" : c.kind;
const ptext = c => isFit(c) ? c.it.prompt || "" : c.kind === "girls" ? c.o.look || "" : c.it ? c.it.prompt || "" : "";

// ---- icons
const I = {
  wand: '<svg viewBox="0 0 24 24"><path d="M5 19L15 9"/><path d="M17 3v4M15 5h4M19.5 11v3M18 12.500h3M9 3.500v3M7.500 5h3"/></svg>',
  down: '<svg viewBox="0 0 24 24"><path d="M6 9l6 6 6-6"/></svg>',
  dice: '<svg viewBox="0 0 24 24"><rect x="4" y="4" width="16" height="16" rx="4"/><circle cx="9" cy="9" r=".6" fill="currentColor"/><circle cx="15" cy="15" r=".6" fill="currentColor"/><circle cx="15" cy="9" r=".6" fill="currentColor"/><circle cx="9" cy="15" r=".6" fill="currentColor"/><circle cx="12" cy="12" r=".6" fill="currentColor"/></svg>',
  more: '<svg viewBox="0 0 24 24"><circle cx="6" cy="12" r=".8" fill="currentColor"/><circle cx="12" cy="12" r=".8" fill="currentColor"/><circle cx="18" cy="12" r=".8" fill="currentColor"/></svg>',
  full: '<svg viewBox="0 0 24 24"><path d="M9 4H4v5M15 4h5v5M9 20H4v-5M15 20h5v-5"/></svg>',
  hide: '<svg viewBox="0 0 24 24"><path d="M3 3l18 18M10.6 6.2A9.5 9.5 0 0112 6c5 0 8.5 4.5 9.5 6a17 17 0 01-3 3.500M6.500 7.800A16 16 0 002.500 12c1 1.500 4.500 6 9.500 6 1.300 0 2.500-.3 3.600-.8M9.900 9.900a3 3 0 004.200 4.200"/></svg>',
  plus: '<svg viewBox="0 0 24 24"><path d="M12 5v14M5 12h14"/></svg>',
  play: '<svg viewBox="0 0 24 24"><path d="M7 4.500v15l12-7.500z"/></svg>',
  text: '<svg viewBox="0 0 24 24"><path d="M5 7h14M5 12h14M5 17h9"/></svg>',
  photo: '<svg viewBox="0 0 24 24"><rect x="3.500" y="5" width="17" height="14" rx="3"/><circle cx="9" cy="10.500" r="1.500"/><path d="M4 17l5-4 4 3 3-2 4 3"/></svg>',
  trash: '<svg viewBox="0 0 24 24"><path d="M5 7h14M10 7V5h4v2M7 7l1 12h8l1-12"/></svg>',
  pen: '<svg viewBox="0 0 24 24"><path d="M5 19l1-4L16 5l3 3L9 18z"/></svg>',
};
const OVER = { girl: "Character sheet", place: "Location", first: "First still", spots: "The whole date as clips: her arrival and the way to every stop, in the outfit of this date", loop: "How she waits at every stop, as a loop on the stop's picture", states: "Her four states, as clips from each still", motion: "Idles, changes of state and walks", finale: "How the night ends" };
const NOUN = { girls: "woman", places: "location", pairs: "date" };

// ---- drawing
function drawTop() {
  const live = p => p.spots.filter(s => !s.removed), inDate = !["girl", "place"].includes(S.step);
  if (inDate) S.dstep = S.step;
  $("#secs").innerHTML = SECS.map(([id, n]) => `<button class="sec ${(id === "date" ? inDate : S.step === id) ? "on" : ""}" data-step="${id === "date" ? S.dstep || "spots" : id}">${n}</button>`).join("");
  const cur = L.pairs.find(p => p.id === S.pair) || L.pairs[L.pairs.length - 1], done = {};
  if (cur) { done.spots = !!cur.first.pick && live(cur).every(s => s.pick) && !(cur.stale || []).some(isStop); for (const st of ["loop", "states", "motion", "finale"]) done[st] = !missing(st, cur).length; }
  $("#steps").hidden = !inDate;
  $("#steps").innerHTML = STEPS.map(([id, n], i) => (i ? '<span class="rail"></span>' : "") +
    `<button class="step ${S.step === id ? "on" : ""} ${done[id] ? "done" : ""} ${LATER.includes(id) ? "later" : ""}" ${LATER.includes(id) ? 'title="Comes later"' : `data-step="${id}"`}><span class="n">${done[id] ? "✓" : "0" + (i + 1)}</span>${n}</button>`).join("");
  $("#card").innerHTML = `<span class="dot ${CARD.ok ? "ok" : "bad"}"></span>${esc(CARD.name === "mock" ? "Stand-in pictures" : (CARD.cards || {})[CARD.name] || "Card")}`;
  $("#card").title = CARD.ok ? "The card answers" : "The card does not answer: pictures cannot be made on it now";
}

function drawHead(c) {
  const person = S.step === "girl" && S.tab === "person";
  $("#over").textContent = person ? "Personality and voice" : S.step === "girl" && S.tab === "outfits" ? "Outfits, each made from her character sheet" : OVER[S.step];
  $("#title").innerHTML = `<span>${esc(c.o ? c.o.name : `No ${NOUN[c.kind]} yet`)}</span>${I.down}`;
  let h = "";
  if (S.step === "girl" && c.o) h = `<button class="tab ${S.tab === "sheet" ? "on" : ""}" data-tab="sheet">Character sheet</button><button class="tab ${S.tab === "outfits" ? "on" : ""}" data-tab="outfits">Outfits</button><button class="tab ${S.tab === "person" ? "on" : ""}" data-tab="person">Personality and voice</button>`;
  if (S.step === "spots" && c.o) {
    const g = L.girls.find(x => x.id === c.o.girl), fits = g ? (g.outfits || []).filter(x => !x.removed) : [], cur = fits.find(x => x.id === c.o.outfit), old = c.o.stale || [];
    const kOf = s => s.id === "first" ? "first" : "spot:" + s.id, todo = c.spots.filter(s => s.loc && (!s.pick || old.includes(kOf(s)))).length, busyAll = JOBS.some(j => j.oid === c.o.id && isStop(j.key));
    h = `<button class="tab" data-fitmenu title="Choose what she wears on this date">Outfit: ${esc(cur ? fitName(cur) : "Character sheet")} ▾</button><span class="tabsep"></span>`
      + c.spots.map(s => S.renaming === s.id ? `<span class="tab on"><input id="rename" value="${esc(s.name)}"></span>`
      : `<button class="tab ${c.it && s.id === c.it.id ? "on" : ""}" data-spot="${s.id}">${esc(s.name)}${!s.pick ? '<i class="nopic" title="No picture chosen yet"></i>' : old.includes(kOf(s)) ? '<i class="nopic old" title="Out of date: made in another outfit, or the picture of this stop in the location has changed"></i>' : ""}</button>${s.id === (c.it || {}).id && !s.loc ? `<span class="tabtools"><button data-rename="${s.id}" title="Rename">${I.pen}</button><button data-rmspot title="Remove this place">${I.trash}</button></span>` : ""}`).join("")
      + `<button class="tab add" data-allstops ${busyAll ? "disabled" : ""} title="One still of her for every stop that has none or is out of date; for every stop when none is">${busyAll ? "Making…" : todo ? `Generate all places · ${todo}` : "Generate all places again"}</button>`
      + `<button class="tab add" data-playdate title="Play the date from her arrival, stop by stop">▶ Play the date</button>`;
  }
  if (S.step === "place" && c.o) {
    const stops = [{ id: "main", name: c.o.plate.name || "Start", pick: c.o.plate.pick }, ...c.lspots], cur = c.key === "plate" ? "main" : c.it.id;      // one row of stops: the first is kept as the location's plate
    const tools = (id, i) => { const first = i === 0, last = i === stops.length - 1, only = stops.length === 1; return `<span class="tabtools">${first ? "" : `<button data-mvspot="-1" title="Move earlier">${I.down}</button>`}${last ? "" : `<button data-mvspot="1" title="Move later">${I.down}</button>`}<button data-rename="${id}" title="Rename">${I.pen}</button>${only ? "" : `<button data-rmspot title="Remove this stop">${I.trash}</button>`}</span>`; };
    h = stops.map((s, i) => S.renaming === s.id ? `<span class="tab on"><input id="rename" value="${esc(s.name)}"></span>`
      : `<button class="tab ${s.id === cur ? "on" : ""}" data-lspot="${s.id}" title="Double-click to rename">${esc(s.name)}${!s.pick ? '<i class="nopic" title="No picture chosen yet"></i>' : (c.o.stale || []).includes("spot:" + s.id) ? '<i class="nopic old" title="Out of date: the frame chosen for the stop before has changed since this clip was made"></i>' : ""}</button>${s.id === cur ? tools(s.id, i) : ""}`).join("")
      + `<button class="tab add" data-addspot>+ Add a stop</button>`;
  }
  if (c.clip && !c.nopl) h = (S.step === "loop" ? `<button class="tab add" data-playdate title="Play the date from her arrival, stop by stop, waiting in the idle loop at each stop">▶ Play the date</button><span class="tabsep"></span>` : "") + c.P.map(p => `<button class="tab ${p.id === c.pl.id ? "on" : ""}" data-pid="${p.id}">${esc(p.name)}${p.pick ? "" : '<i class="nopic" title="No still chosen yet"></i>'}</button>`).join("");
  drawRail(c);
  if ($("#tabs").dataset.h !== h) { $("#tabs").innerHTML = h; $("#tabs").dataset.h = h; const r = $("#rename"); if (r) { r.focus(); r.select(); } }
}

function drawRail(c) {
  const r = $("#rail");
  if (c.outfits && c.o) {
    r.hidden = false; const busyO = x => JOBS.some(j => j.oid === c.o.id && j.key === "outfit:" + x.id);
    const h = `<div class="seg"></div><div class="pills"><button class="pill ${isFit(c) ? "" : "on"} ${c.o.sheet.pick ? "done" : ""}" data-outfit="base" title="Her own character sheet: what every outfit is made from"><i></i>Character sheet</button>${c.outfits.map(x => `<button class="pill ${isFit(c) && x.id === c.it.id ? "on" : ""} ${busyO(x) ? "busy" : x.pick ? "done" : ""}" data-outfit="${x.id}"><i></i>${esc(fitName(x))}</button>`).join("")}
      <button class="pill" data-addoutfit>+ Add an outfit</button></div><div class="all"></div>`;
    if (r.dataset.h !== h) { r.innerHTML = h; r.dataset.h = h; } return;
  }
  r.hidden = !c.clip; if (!c.clip) return;
  const st = k => { const it = clipOf(c.o, k), busy = JOBS.some(j => j.oid === c.o.id && j.key === canon(k)); return busy ? "busy" : it.pick ? ((c.o.stale || []).includes(canon(k)) ? "old" : "done") : it.error ? "bad" : ""; };
  const miss = missing(S.step, c.o).length;
  const h = `<div class="seg">${(c.kinds || []).map(([k, n]) => `<button class="${c.mk === k ? "on" : ""}" data-mkind="${k}">${n}</button>`).join("")}</div>
    <div class="pills">${c.pills.map(p => `<button class="pill ${p.id === c.sel2 ? "on" : ""} ${st(p.key)}" data-pill="${p.id}"><i></i>${esc(p.label)}</button>`).join("")}</div>
    <div class="all">${miss ? `<button class="ghost" data-all title="Queue every clip of this step that has no chosen take yet">Generate all missing · ${miss}</button>` : '<span class="cap">All made</span>'}</div>`;
  if (r.dataset.h !== h) { r.innerHTML = h; r.dataset.h = h; }
}

let STAGE = "";
function drawStage(c) {
  const st = $("#stage"), busy = myJobs(c).length > 0;
  const base = null;
  const put = (k, html) => {
    st.classList.toggle("busy", busy);
    if (base) { k += "|" + base.file; html = `<div class="cmp"><div><img src="/lf/girls/${c.o.id}/${base.file}" alt=""><span class="tag">Her character sheet</span></div><div>${html}</div></div>`; }
    if (STAGE !== k) { st.innerHTML = html; STAGE = k; }
  };
  const empty = (t, s) => `<div class="blank"><div class="empty"><h2>${t}</h2>${s}</div></div>`;
  if (!c.o) return put("none" + c.kind, empty(`No ${NOUN[c.kind]} yet`, { girls: "Open the title above and add a woman to begin.", places: "Open the title above and add a location: a place with nobody in it.", pairs: "Open the title above and put a woman and a location together." }[c.kind]));
  if (c.outfits && !c.it) return put("nofit", empty("Only her own outfit so far", "Add another outfit: an evening dress, something for the final film, anything. It is made from her character sheet, so she stays the same woman."));
  if (S.step === "spots" && !c.it) return put("nospot", empty("This location has no further places", "Open Locations and add places to this location: another corner, the bar, the terrace. Each one then appears here for her."));
  if (c.kind === "places" && c.it) {
    const ev = S.view[vkey(c)] === "end" && c.it.end, tv = ev ? null : viewed(c);
    if (ev || (tv && isVid(tv))) {
      const k = "rf|" + (ev ? c.it.end : src(c, tv)), fresh = STAGE !== k;
      put(k, `<div class="pstage"><div class="rf"><div class="rfbox" id="rfbox" title="Drag to move the picture, scroll to zoom">${ev ? `<img src="/lf/places/${c.o.id}/${c.it.end}" draggable="false" alt="">` : `<video src="${src(c, tv)}" muted playsinline preload="auto"></video>`}</div></div>
        <div class="scrub">${ev ? '<span class="cap">The end frame of this stop</span><span class="grow"></span>' : `<button class="icon" data-play title="Play or pause (space)">${I.play || "▶"}</button><input type="range" id="scrub" min="0" max="1" step="0.001" value="1" title="Move to the frame you want ( , and . step one frame)"><span id="scrubt" class="cap"></span>`}<span class="cap">Zoom</span><input type="range" id="rfz" min="1" max="3" step="0.01" value="1"><button class="soft" data-rfreset>Reset framing</button></div></div>`);
      if (fresh) initRF();
      return st.classList.toggle("busy", busy);
    }
  }
  const t = viewed(c);
  if (!t) return put("blank" + vkey(c) + busy, busy ? `<div class="blank"><div class="empty"><h2>Making the first one…</h2></div></div>` : c.clip ? empty("No clip yet", "Press Generate to use the usual direction, or write your own below first.") : empty("Nothing to look at yet", "Write a few words below, or roll the dice for an idea, then press Generate."));
  if (c.kind === "pairs" && !c.clip && t.clip) { put("dc" + t.clip, `<div class="frame"><video src="/lf/pairs/${c.o.id}/${t.clip}" autoplay muted playsinline controls></video></div>`); return st.classList.toggle("busy", busy); }
  put(src(c, t) + "@" + t.at, pclip(c, t) ? `<div class="frame"><video src="${src(c, t)}${t.at != null ? "#t=" + t.at : ""}" ${t.at != null ? "" : "autoplay"} loop muted playsinline controls></video></div>`
    : isVid(t) ? `<div class="frame"><video src="${src(c, t)}" autoplay loop muted playsinline></video></div>` : `<div class="frame"><img src="${src(c, t)}" alt=""></div>`);
  st.classList.toggle("busy", busy);
}

// ---- a location stop: a slider of our own to stop on a frame, and dragging / zooming to reframe it; that framed frame can become the stop's end frame
let RF = { z: 1, x: .5, y: .5 };
const tRF = () => { const v = $("#rfbox video"), e = $("#scrubt"); if (v && e) e.textContent = `${v.currentTime.toFixed(2)} / ${(v.duration || 0).toFixed(2)} s`; };
function applyRF() {
  const m = $("#rfbox > *"); if (!m) return; const h = .5 / RF.z; RF.x = Math.min(1 - h, Math.max(h, RF.x)); RF.y = Math.min(1 - h, Math.max(h, RF.y));
  m.style.transform = `scale(${RF.z}) translate(${(0.5 - RF.x) * 100}%, ${(0.5 - RF.y) * 100}%)`; const z = $("#rfz"); if (z) z.value = RF.z;
}
const cropRF = () => RF.z > 1.005 ? { x: RF.x - .5 / RF.z, y: RF.y - .5 / RF.z, w: 1 / RF.z, h: 1 / RF.z } : null;
function initRF() {
  RF = { z: 1, x: .5, y: .5 }; const v = $("#rfbox video"), s = $("#scrub"), box = $("#rfbox");
  if (v) {
    v.addEventListener("loadedmetadata", () => { s.max = v.duration; s.step = 1 / 24; v.currentTime = Math.max(0, v.duration - 0.06); s.value = v.currentTime; tRF(); });
    v.addEventListener("timeupdate", () => { if (!v.paused) s.value = v.currentTime; tRF(); });
    v.addEventListener("seeked", tRF);
  }
  let d = null;
  box.addEventListener("pointerdown", e => { d = { x: e.clientX, y: e.clientY }; box.setPointerCapture(e.pointerId); box.classList.add("drag"); });
  box.addEventListener("pointermove", e => { if (!d) return; RF.x -= (e.clientX - d.x) / (box.clientWidth * RF.z); RF.y -= (e.clientY - d.y) / (box.clientHeight * RF.z); d = { x: e.clientX, y: e.clientY }; applyRF(); });
  const up = () => { d = null; box.classList.remove("drag"); }; box.addEventListener("pointerup", up); box.addEventListener("pointercancel", up);
  box.addEventListener("wheel", e => { e.preventDefault(); RF.z = Math.min(3, Math.max(1, RF.z * (e.deltaY < 0 ? 1.06 : 1 / 1.06))); applyRF(); }, { passive: false });
  applyRF();
}
document.addEventListener("input", ev => {
  const v = $("#rfbox video");
  if (ev.target.id === "scrub" && v) { v.pause(); v.currentTime = +ev.target.value; tRF(); }
  if (ev.target.id === "rfz") { RF.z = +ev.target.value; applyRF(); }
});
const endHow = c => { const f = c.it.end_from || {}, n = takes(c.it).findIndex(t => t.id === f.take) + 1; return f.kind === "upload" ? "your picture" : f.kind === "take" ? `from take ${n || "?"} at ${(+f.at || 0).toFixed(2)} s` : f.kind === "fix" ? (f.what ? "changed with words" : "sharpened") : "reframed"; };
function pickFile(fn) { const f = document.createElement("input"); f.type = "file"; f.accept = "image/*"; f.onchange = () => { const x = f.files[0]; if (!x) return; const r = new FileReader(); r.onload = () => fn(r.result); r.readAsDataURL(x); }; f.click(); }

// ---- the date played through (user, 2026-12-14): her arrival, then stop by stop; at a stop the idle loop runs (or the stop's picture holds) until
// he moves on. Next plays the way to the next stop; a jump to any other stop is a cut.
let PD = null;
function playDate(o) {
  const P = placesOf(o).filter(p => p.id === "first" || p.loc), f = n => `/lf/pairs/${o.id}/${n}`;
  const pickOf = it => it && it.takes.find(t => t.id === it.pick);
  const stops = P.map((p, i) => { const st = pickOf(p.id === "first" ? o.first : p), idle = pickOf(clipOf(o, `idle.${p.id}.warm`)), way = st && st.clip;
    return { name: p.name, pic: st && f(st.file), idle: idle && f(idle.file), way: way && f(way) }; });
  if (!stops.some(s => s.pic)) { MSG = "Generate the places first."; return draw(); }
  PD = { stops, i: 0 }; const z = $("#pd"); z.hidden = false; pdGo(0, true);
}
function pdGo(i, walk) {
  const s = PD.stops[i], v = $("#pd video"), im = $("#pd img"); PD.i = i;
  const hold = () => { if (s.idle) { im.hidden = true; v.hidden = false; v.loop = true; v.src = s.idle; v.play(); } else { v.pause(); v.hidden = true; im.hidden = false; im.src = s.pic || ""; } PD.moving = false; pdBar(); };
  if (walk && s.way) { PD.moving = true; im.hidden = true; v.hidden = false; v.loop = false; v.src = s.way; v.onended = hold; v.play(); pdBar(); } else hold();
}
function pdBar() {
  const n = PD.stops.length, i = PD.i;
  $("#pd .pdbar").innerHTML = `<button data-pdgo="${i - 1}" ${i ? "" : "disabled"}>← Back</button>` + PD.stops.map((s, k) => `<button class="${k === i ? "on" : ""}" data-pdjump="${k}">${esc(s.name)}${s.idle ? "" : " ·"}</button>`).join("")
    + `<button data-pdgo="${i + 1}" ${i < n - 1 ? "" : "disabled"}>Next →</button><span>${PD.moving ? "on the way" : PD.stops[i].idle ? "idle loop" : "no idle loop yet: picture"}</span><button data-pdclose>Close</button>`;
}
document.addEventListener("click", ev => {
  const b = ev.target.closest("#pd button"); if (!b || !PD) return; ev.stopPropagation();
  if ("pdclose" in b.dataset) { $("#pd").hidden = true; $("#pd video").pause(); PD = null; return; }
  if (b.dataset.pdjump) return pdGo(+b.dataset.pdjump, false);
  if (b.dataset.pdgo) { const k = +b.dataset.pdgo; return pdGo(k, k > PD.i); }
}, true);

function drawUnder(c) {
  const u = $("#under"), T = takes(c.it), v = c.o && c.it ? viewed(c) : null, jobs = myJobs(c), making = jobs.find(j => j.state === "making");
  if (!c.o || !c.it) { u.innerHTML = ""; return; }
  let cap = v ? `<b>Take ${T.indexOf(v) + 1}</b> of ${T.length}${v.id === c.it.pick ? ' · <span class="chosen">chosen</span>' : ""}` : "";
  if (v && v.id === c.it.pick && c.kind !== "girls" && (c.o.stale || []).includes(canon(c.key))) cap += ` · <span class="oldcap" title="${c.kind === "places" ? "It continues from a frame that is no longer the one chosen for the stop before" : c.clip ? "The still or state it starts from has changed since it was made" : "Made in another outfit, or the picture of this stop in the location has changed"}">out of date</span>`;
  if (jobs.length) cap = (making ? `<b>Making…</b> ${Math.round(making.secs)} s` : "<b>Waiting for the card</b>") + (jobs.length > 1 ? ` · ${jobs.length - 1} more in line` : "");
  const th = T.map(t => `<button class="take ${v && t.id === v.id ? "view" : ""} ${t.id === c.it.pick ? "pick" : ""}" data-take="${t.id}" style="background-image:url('${thumb(c, t)}')"></button>`).join("") + jobs.map(() => `<span class="take ghost"></span>`).join("");
  let a = "";
  const stop = c.kind === "places", ev = stop && S.view[vkey(c)] === "end" && c.it.end;
  let th2 = th;
  if (stop) {
    th2 = `<button class="take end ${ev ? "view" : ""}" data-take="end" title="${c.it.end ? "The end frame of this stop: its picture in a date, where its clips end and where the next stop's clip starts" : "No end frame set: the last frame of the chosen clip is used. Click to give a picture of your own"}" ${c.it.end ? `style="background-image:url('/lf/places/${c.o.id}/${c.it.end}')"` : ""}><span>${c.it.end ? "END" : "+ END"}</span></button>`
      + (ev ? th.replace(' view "', ' "').replace(" view ", " ") : th);
    if (ev && !jobs.length) cap = `<b>End frame</b> · ${endHow(c)}`;
    else if (v && !jobs.length) cap += c.it.end ? "" : ` · <span title="Set an end frame to choose the exact picture of this stop">end frame: its last frame</span>`;
    if (ev) a += `<button class="accent" data-endcrop title="Cut the end frame to the framing you dragged and zoomed to">Apply framing</button>`
      + (S.edit === "end" ? `<input id="editwhat" placeholder="What should change? higher view angle, camera closer, more intimate…"><button class="soft" data-endfixgo>Make it</button>`
        : `<button class="soft" data-endfix title="The image model draws the end frame again in full sharpness: for a frame you zoomed into">Sharpen</button><button class="icon" data-edit="end" title="Change the end frame with words">${I.pen}</button>`)
      + `<button class="icon" data-endclear title="Remove the end frame: the last frame of the chosen clip is used again">${I.trash}</button>`;
    else if (v && isVid(v)) a += `<button class="accent" data-endfrom="${v.id}" title="The frame the slider is on, framed as you dragged it, becomes the end frame of this stop. Generate then makes clips that end on it">Use as end frame</button>` + (v.id !== c.it.pick ? `<button class="soft" data-use="${v.id}">Use this take</button>` : "");
    else if (v && v.id !== c.it.pick) a += `<button class="accent" data-use="${v.id}">Use this take</button>`;
    a += `<button class="soft" data-endup title="Give a picture of your own as the end frame of this stop">Upload end frame</button>`;
  }
  else if (v && v.id !== c.it.pick) a += `<button class="accent" data-use="${v.id}">Use this take</button>`;
  if (v && c.kind === "pairs" && isStop(c.key) && c.it.loc !== false && (c.key === "first" || c.it.loc)) a += `<button class="soft" data-redofrom title="Make this stop and every stop after it again: each clip starts on the picture the one before ended on">Redo from this stop</button>`;
  if (v && !ev) a += `<button class="icon" data-hide="${v.id}" title="Hide this take">${I.hide}</button><button class="icon" data-zoom title="Full screen (F)">${I.full}</button>`;
  const k = cap + th2 + a;
  if (u.dataset.k === k) return; u.dataset.k = k;
  u.innerHTML = `<div class="cap">${cap}</div><div class="takes">${th2}</div><div class="acts">${a}</div>`;
}

let DOCK = null;
function drawComposer(c, force) {
  const d = $("#composer"), want = c.o && c.it && !(S.step === "girl" && S.tab === "person") ? vkey(c) : null;
  d.hidden = !want; if (!want) { DOCK = null; return; }
  if (DOCK !== want || force) {
    DOCK = want; const p = ptype(c);
    const sub = c.kind === "places" && !!c.o, from = sub && c.key !== "plate" ? "prev" : "", stopsL = sub ? [{ id: "plate", name: c.o.plate.name || "Start" }, ...c.lspots] : [], iS = sub ? (c.key === "plate" ? 0 : 1 + c.lspots.findIndex(x => x.id === c.it.id)) : 0, prevS = iS > 0 ? stopsL[iS - 1] : null, fname = from && from !== "prev" && (from === "plate" ? c.o.plate.name || "Start" : (c.lspots.find(x => x.id === from) || {}).name);
    d.innerHTML = `<label for="prompt">${esc(c.clip ? c.label : fname ? `What is different from "${fname}" (the rest of that picture is kept)` : sub && from === "prev" && prevS ? `The clip of this stop: the action from the end frame of "${prevS.name}"${c.it.end ? " to this stop's end frame" : ""}. The wand writes simple words out as a full prompt` : sub ? "The clip of this stop: what happens, and how it arrives at the end frame. The wand writes simple words out as a full prompt" : LABEL[p])}</label>
      <textarea id="prompt" spellcheck="false" placeholder="${c.clip ? esc(CAP(c.hint)) + "  (the usual direction: write here to change it)" : p === "girls" ? "Her face, hair and build (her clothes are made under Outfits)…  or add a reference photo and leave this empty" : p === "first" ? "Nothing is needed here: the woman, her outfit and the location are enough. Write only to add something, for example what she holds or how she sits" : fname ? "For example: the plate is half eaten and two empty glasses stand next to it" : "A few plain words are enough"}">${esc(ptext(c))}</textarea>
      <div class="row"><button class="icon" data-dice title="Fill in a random idea">${I.dice}</button>${c.clip && c.ctype === "walk" ? `<select id="secs" class="pillbtn" title="How long the walk to the next place is. A longer walk takes longer to make">${[[5, "5 seconds"], [7, "7 seconds"], [10, "10 seconds"]].map(([v, t]) => `<option value="${v}" ${(c.it.secs || 5) === v ? "selected" : ""}>${t}</option>`).join("")}</select>` : ""}${sub && !fname ? `<select id="secs" class="pillbtn" title="How long the clip is">${[[3, "3 seconds"], [5, "5 seconds"], [7, "7 seconds"], [10, "10 seconds"]].map(([v, t]) => `<option value="${v}" ${(c.it.secs || 5) === v ? "selected" : ""}>${t}</option>`).join("")}</select><select id="best" class="pillbtn" title="Fast: the quick model, for trying prompts (a 7-second clip in about 20 seconds). Best: the full model, sharper and cleaner, about five times slower">${[["", "Fast"], ["1", "Best quality"]].map(([v, t]) => `<option value="${v}" ${(c.it.best ? "1" : "") === v ? "selected" : ""}>${t}</option>`).join("")}</select><button class="icon" data-fix title="Write the prompt out from your words now, so you can read and change it before generating. Generate sends the box exactly as it stands">${I.wand}</button>` : ""}<button class="icon" data-more title="More">${I.more}</button>
      ${p === "girls" ? `<button class="pillbtn" data-upload="ref" title="The character sheet is then made from this photo of her">${I.photo} Reference photo</button>` : ""}
      <span id="extra"></span><span class="sp"></span><button class="soft" data-make="3">3 takes</button><button class="primary" data-make="1">Generate</button></div>`;
  }
  const ta = $("#prompt");                                   // the writer may have changed the words on the server
  if (ta && c.kind === "places" && document.activeElement !== ta && !saveT && !WRITING && ta.value !== (c.it.prompt || "")) ta.value = c.it.prompt || "";
  const e = MSG || c.it.error;
  $("#extra").innerHTML = e ? `<span class="msg err" title="${esc(e)}">${esc(e)}</span>` : c.kind === "girls" && !isFit(c) && c.o.ref ? `<span class="ref"><img src="/lf/girls/${c.o.id}/${c.o.ref}?${L.rev}">made from this photo<button class="fdice" data-noref title="Stop using this photo">&times;</button></span>` : "";
}

function drawPerson(c) {
  const p = c.o.person || {}, t = takes(c.o.sheet).find(t => t.id === c.o.sheet.pick);
  const f = (k, lab, area, wide) => `<div class="f ${wide ? "wide" : ""}"><label>${lab}<button type="button" class="fdice" data-dicef="${k}" title="A random ${lab.toLowerCase()}">${I.dice}</button></label>${area ? `<textarea data-p="${k}" spellcheck="false">${esc(p[k])}</textarea>` : `<input type="text" data-p="${k}" value="${esc(p[k])}">`}</div>`;
  $("#stage").innerHTML = `<div id="person"><div class="pic">${t ? `<div class="frame"><img src="/lf/girls/${c.o.id}/${t.file}"></div>` : '<div class="blank"><div class="empty"><h2>No sheet chosen yet</h2></div></div>'}</div>
    <form onsubmit="return false"><div class="line"><h3>Who she is</h3><button type="button" class="pillbtn" data-dicep title="Fill every field with a random idea">${I.dice} Fill all at random</button></div>
    <div class="f"><label>Name</label><div class="fixed" title="Her name is set when she is created; rename her from the title menu">${esc(c.o.name)}</div></div>${f("age", "Age")}${f("job", "Work", 0, 1)}${f("vibe", "Personality", 1, 1)}${f("likes", "Likes", 1)}${f("dislikes", "Dislikes", 1)}${f("talks", "How she talks", 1, 1)}
    <div class="line" style="margin-top:10px"><h3>Her voice</h3><span class="cap">each one says the same sentence</span></div>
    <div class="voices">${VOICES.map(v => `<div class="voice ${v === c.o.voice ? "on" : ""}" data-voice="${v}"><button type="button" data-play="${v}">${I.play}</button>${esc(v.split("_")[0])}</div>`).join("")}</div></form></div>`;
  STAGE = "person";
}

let LASTKEY = "";
function draw(force) {
  if (!L) return;
  const c = ctx(); drawTop(); drawHead(c);
  const person = S.step === "girl" && S.tab === "person" && c.o;
  $("#under").hidden = !!person;
  if (person) { const k = "person/" + c.o.id; if (LASTKEY !== k || force) drawPerson(c); LASTKEY = k; }
  else { LASTKEY = ""; drawStage(c); drawUnder(c); }
  drawComposer(c, force);
}

// ---- popover
function pop(anchor, html, right) {
  const p = $("#pop"); p.innerHTML = html; p.hidden = false;
  const r = anchor.getBoundingClientRect(), w = p.offsetWidth, hgt = p.offsetHeight;
  let x = right ? r.right - w : r.left, y = r.bottom + 10;
  if (y + hgt > innerHeight - 12) y = r.top - hgt - 10;
  p.style.left = Math.max(12, Math.min(x, innerWidth - w - 12)) + "px"; p.style.top = Math.max(12, y) + "px";
  const i = $("input", p); if (i) i.focus();
}
const closePop = () => { S.del = S.ren = null; $("#pop").hidden = true; };
function renameNow(c, id) {
  const v = ($("#rn") || {}).value || ""; if (!v.trim()) return;
  return api("/api2/set", { kind: c.kind, id, name: v }).then(async () => { closePop(); LASTKEY = ""; await refresh(true); });
}
document.addEventListener("keydown", ev => { if (ev.target.id === "rn" && ev.key === "Enter") { ev.preventDefault(); renameNow(ctx(), S.ren); } });
function switcher(c, adding) {
  let h = c.list.map(o => S.del === o.id
    ? `<div class="row ask"><span>Delete ${esc(o.name)}?</span><button class="soft" data-delno>Keep</button><button class="danger" data-delyes="${o.id}">Delete</button></div>${S.delErr ? `<div class="hint err">${esc(S.delErr)}</div>` : ""}`
    : S.ren === o.id ? `<div class="row ask"><input type="text" id="rn" value="${esc(o.name)}"><button class="primary" data-renyes="${o.id}">Save</button></div>`
    : `<div class="row"><button class="item ${c.o && o.id === c.o.id ? "on" : ""}" data-sel="${o.id}"><span class="th" style="background-image:url('${thumbOf(c.kind, o)}')"></span>${esc(o.name)}</button>${c.kind === "pairs" ? "" : `<button class="del" data-ren="${o.id}" title="Rename">${I.pen}</button>`}<button class="del bin" data-del="${o.id}" title="Delete this ${NOUN[c.kind]}">${I.trash}</button></div>`).join("");
  if (c.list.length) h += "<hr>";
  if (!adding) h += `<button class="item plain" data-new>${I.plus} New ${c.kind === "pairs" ? "date: a woman at a location" : NOUN[c.kind]}</button>`;
  else if (c.kind !== "pairs") h += `<div class="form"><input type="text" id="nn" placeholder="${c.kind === "girls" ? "Her name" : "Name of the location"}"><button class="primary" data-create>Create</button></div>`;
  else if (!L.girls.length || !L.places.length) h += `<div class="hint">A date needs a woman and a location first.</div>`;
  else h += `<div class="form"><select id="ng">${L.girls.map(g => `<option value="${g.id}">${esc(g.name)}</option>`).join("")}</select><select id="np">${L.places.map(p => `<option value="${p.id}">${esc(p.name)}</option>`).join("")}</select><button class="primary" data-create>Create</button></div>`;
  pop($("#title"), h); fillFits();
}
function fillFits() {                                         // the outfits of the woman chosen in the new-date form
  const g = L.girls.find(x => x.id === ($("#ng") || {}).value), no = $("#no"); if (!no) return;
  const fits = g ? (g.outfits || []).filter(x => !x.removed) : [];
  no.innerHTML = fits.map(x => `<option value="${x.id}">${esc(fitName(x))}</option>`).join("") + `<option value="">As on her character sheet</option>`;
}
document.addEventListener("change", ev => { if (ev.target.id === "ng") fillFits();
  if (ev.target.id === "side" || ev.target.id === "pose" || ev.target.id === "secs" || ev.target.id === "best") { const c = ctx(); act(async () => { await savePrompt(); await set(c, { key: canon(c.key), [ev.target.id]: ev.target.value }); }); }
  if (ev.target.id === "from") { const c = ctx(); act(async () => { await savePrompt(); await set(c, { key: c.key, from: ev.target.value }); DOCK = null; }); } });
function moreMenu(c) {
  let h = `<button class="item plain" data-full>${I.text} See the full prompt</button>`;
  if (c.clip) return pop($("[data-more]"), h);
  h += `<button class="item plain" data-upload="${c.key}">${I.photo} Use my own picture as a take</button>`;
  if (c.kind === "girls" && !isFit(c)) h += c.o.ref ? `<button class="item plain" data-noref>${I.trash} Stop using my reference photo</button>` : `<button class="item plain" data-upload="ref">${I.photo} Start from a reference photo</button>`;
  if (isFit(c)) h += `<hr><button class="item plain" data-rmoutfit>${I.trash} Remove this outfit</button>`;
  pop($("[data-more]"), h);
}

// ---- doing
let saveT = null, WRITING = false;
async function writing(btn, fn) {            // one call to the writer: the button turns and the box waits
  if (WRITING) return; WRITING = true; MSG = ""; btn.classList.add("busy"); const ta = $("#prompt"); ta.readOnly = true;
  try { await fn(ta); } catch (e) { MSG = e.message; } finally { WRITING = false; btn.classList.remove("busy"); ta.readOnly = false; }
  await refresh();
}
async function savePrompt() {
  clearTimeout(saveT); saveT = null;
  const ta = $("#prompt"); if (!ta || !DOCK) return;
  const [kind, id, key] = DOCK.split("/");
  await api("/api2/set", kind === "girls" && !key.startsWith("outfit:") ? { kind, id, look: ta.value } : { kind, id, key, prompt: ta.value });
}
const set = (c, body) => api("/api2/set", { kind: c.kind, id: c.o.id, ...body });
async function refresh(force) { L = await api("/api2/lib"); REV = L.rev; draw(force); }
async function act(fn) { MSG = ""; try { await fn(); await refresh(); } catch (e) { MSG = e.message; draw(); } }
const go = () => { MSG = ""; keep(); closePop(); draw(true); };

document.addEventListener("click", ev => {
  const inPop = ev.target.closest("#pop");
  const b = ev.target.closest("button,[data-voice],.frame img,.frame video");
  if (!b) { if (!inPop) closePop(); return; }
  const c = ctx(), D = b.dataset;
  if (b.id === "title") { ev.stopPropagation(); return $("#pop").hidden ? switcher(c) : closePop(); }
  if (b.id === "card") return pop(b, Object.entries(CARD.cards || {}).map(([k, v]) => `<button class="item plain ${k === CARD.name ? "on" : ""}" data-usecard="${k}">${esc(v)}</button>`).join(""), true);
  if ("more" in D) return moreMenu(c);
  if ("new" in D) return switcher(c, true);
  if (D.del) { S.del = D.del; S.ren = null; S.delErr = ""; return switcher(c); }
  if (D.ren) { S.ren = D.ren; S.del = null; return switcher(c); }
  if (D.renyes) return renameNow(c, D.renyes);
  if ("delno" in D) { S.del = null; return switcher(c); }
  if (D.delyes) return api("/api2/delete", { kind: c.kind, id: D.delyes }).then(async () => { S.del = null; closePop(); DOCK = null; await refresh(); }, e => { S.delErr = e.message; switcher(c); });
  if (!inPop) closePop();
  if (b.matches(".frame img,.frame video:not([controls])") && !b.closest("#person") || "zoom" in D) return openZoom();
  if (D.pid) { savePrompt(); S.pid = D.pid; return go(); }
  if (D.mkind) { savePrompt(); S.mkind = D.mkind; return go(); }
  if (D.pill) { savePrompt(); S[{ states: "pose", motion: "msel", finale: "fin" }[S.step]] = D.pill; return go(); }
  if ("allstops" in D) return act(async () => { await savePrompt(); const r = await api("/api2/makeall", { id: c.o.id });
    if (r.skipped.length) setTimeout(() => { MSG = `${r.skipped.length} not started. ${r.skipped[0]}`; draw(); }, 50); });
  if ("all" in D) return act(async () => {
    await savePrompt(); let no = 0;
    for (const k of missing(S.step, c.o)) { if (JOBS.some(j => j.oid === c.o.id && j.key === k)) continue; try { await api("/api2/make", { kind: "pairs", id: c.o.id, key: k, n: 1 }); } catch { no++; } }
    if (no) setTimeout(() => { MSG = `${no} could not start yet: they need a still or a state that is not made. Run this again when the others are done.`; draw(); }, 50);
  });
  if ("closesheet" in D) return $("#sheet").hidden = true;
  if (D.usecard) return api("/api/card", { use: D.usecard }).then(() => { CARD.name = D.usecard; closePop(); loadCard(); });
  if (D.step) { savePrompt(); S.step = D.step; return go(); }
  if (D.tab) { savePrompt(); S.tab = D.tab; return go(); }
  if (D.sel) { savePrompt(); S[c.sel] = D.sel; S.spot = null; S.lspot = null; return go(); }
  if (D.spot) { if (D.spot === S.spot || (c.it && c.it.id === D.spot)) return; savePrompt(); S.spot = D.spot; return go(); }
  if ("create" in D) return act(async () => {
    const o = await api("/api2/new", c.kind === "pairs" ? { kind: "pairs", girl: $("#ng").value, place: $("#np").value } : { kind: c.kind, name: $("#nn").value });
    S[c.sel] = o.id; S.spot = null; keep(); closePop(); DOCK = null;
  });
  if ("addspot" in D) return act(async () => { await savePrompt(); await set({ kind: c.kind, o: c.o, key: null }, { add_spot: `Place ${c.o.spots.length + 2}` }); const o = (await api("/api2/lib"))[c.kind].find(p => p.id === c.o.id); S[c.kind === "places" ? "lspot" : "spot"] = S.renaming = o.spots[o.spots.length - 1].id; keep(); });
  if (D.lspot) { if (D.lspot === (c.key === "plate" ? "main" : c.it.id)) return; savePrompt(); S.lspot = D.lspot; return go(); }
  if (D.outfit) { if (D.outfit === (isFit(c) ? c.it.id : "base")) return; savePrompt(); S.outfit = D.outfit; return go(); }
  if ("addoutfit" in D) return act(async () => { await savePrompt(); await set(c, { add_outfit: `Outfit ${(c.o.outfits || []).length + 1}` }); const o = (await api("/api2/lib")).girls.find(g => g.id === c.o.id); S.outfit = o.outfits[o.outfits.length - 1].id; keep(); });
  if ("rmoutfit" in D) { closePop(); return act(() => set(c, { key: c.key, removed: true })); }
  if ("fitmenu" in D) { const g = L.girls.find(x => x.id === c.o.girl), fits = (g.outfits || []).filter(x => !x.removed);
    const pic = x => { const it = x.id ? x : g.sheet, t = it && (it.takes || []).find(t => t.id === it.pick); return t ? `<img src="/lf/girls/${g.id}/${t.file}" alt="">` : `<span class="none">No sheet yet: make one under Girls, Outfits</span>`; };
    let m = $("#fitmodal"); if (!m) { m = document.createElement("div"); m.id = "fitmodal"; document.body.append(m); m.addEventListener("click", ev => { if (ev.target === m || ev.target.closest("[data-fitclose]")) m.hidden = true; }); }
    m.innerHTML = `<div class="box"><div class="mhead"><h3>What she wears on this date</h3><button class="zclose" data-fitclose aria-label="Close">&times;</button></div><div class="fits">${[{ id: "" }, ...fits].map(x => `<button class="fit ${(c.o.outfit || "") === x.id ? "on" : ""}" data-setfit="${x.id}">${pic(x)}<b>${esc(x.id ? x.prompt || x.name : "Character sheet")}</b></button>`).join("")}</div></div>`;
    m.hidden = false; return; }
  if ("setfit" in D) { closePop(); if ($("#fitmodal")) $("#fitmodal").hidden = true; return act(() => set(c, { outfit: D.setfit })); }
  if (D.rename) { closePop(); S.renaming = D.rename; return draw(); }
  if ("mvspot" in D) { closePop(); const mv = +D.mvspot, i = c.kind === "places" && c.lspots ? (c.key === "plate" ? 0 : 1 + c.lspots.findIndex(x => x.id === c.it.id)) : -1;
    return act(async () => { await savePrompt(); await set(c, { key: c.key, move: mv });
      if (i === 0 && mv === 1 && c.lspots[0]) S.lspot = c.lspots[0].id; else if (i === 1 && mv === -1) S.lspot = "main"; }); }      // the stop keeps the selection when it changes slot with the first one
  if ("rmspot" in D) { closePop(); if (!confirm(`Remove the stop "${c.it.name || "Start"}"?`)) return; return act(async () => { await set(c, { key: c.key, removed: true }); if (c.key === "plate") S.lspot = "main"; }); }
  if ("full" in D) { closePop(); return savePrompt().then(() => api(`/api2/prompt?kind=${c.kind}&id=${c.o.id}&key=${encodeURIComponent(canon(c.key))}`)).then(r => { $("#sheet pre").textContent = r.built || "Not ready yet: " + r.missing + "."; $("#sheet").hidden = false; }); }
  const pk = () => ({ id: c.o.id, key: canon(c.key) });
  if (D.take === "end" && !c.it.end || "endup" in D) return pickFile(data => act(async () => { await api("/api2/end", { ...pk(), data }); S.view[vkey(c)] = "end"; }));
  if (D.take === "end") { S.view[vkey(c)] = "end"; S.edit = null; return draw(); }
  if ("play" in D) { const vd = $("#rfbox video"); if (!vd) return; if (vd.paused) { if (vd.currentTime > vd.duration - 0.1) vd.currentTime = 0; vd.play(); } else vd.pause(); return; }
  if ("rfreset" in D) { RF = { z: 1, x: .5, y: .5 }; return applyRF(); }
  if (D.endfrom) { const vd = $("#rfbox video"); if (!vd) return; vd.pause(); const at = vd.currentTime, crop = cropRF();
    return act(async () => { await api("/api2/end", { ...pk(), take: D.endfrom, at, crop }); S.view[vkey(c)] = "end"; }); }
  if ("endcrop" in D) { const crop = cropRF(); if (!crop) { MSG = "Drag the picture or use Zoom first, then apply the framing."; return draw(); } return act(() => api("/api2/end", { ...pk(), crop })); }
  if ("endclear" in D) return act(async () => { await api("/api2/end", { ...pk(), clear: true }); delete S.view[vkey(c)]; });
  if ("endfix" in D) return act(() => api("/api2/end", { ...pk(), fix: "" }));
  if ("endfixgo" in D) { const what = $("#editwhat").value.trim(); if (!what) return $("#editwhat").focus(); S.edit = null; return act(() => api("/api2/end", { ...pk(), fix: what })); }
  if ("redofrom" in D) return act(async () => { const r = await api("/api2/makeall", { id: c.o.id, from: canon(c.key) }); if (r.skipped && r.skipped.length) MSG = r.skipped[0]; });
  if ("playdate" in D) return playDate(c.o);
  if (D.take) {                                              // look at this take, and bring back the words it was made from
    S.view[vkey(c)] = D.take; const t = takes(c.it).find(t => t.id === D.take), ta = $("#prompt");
    if (t && typeof t.text === "string" && ta && ta.value !== t.text) { ta.value = t.text; savePrompt(); }
    return draw();
  }
  if (D.edit) { S.edit = D.edit; draw(); const i = $("#editwhat"); if (i) i.focus(); return; }
  if (D.editgo) { const what = $("#editwhat").value.trim(); if (!what) return $("#editwhat").focus();
    return act(async () => { S.follow = { k: vkey(c), n: takes(c.it).length }; delete S.view[vkey(c)]; S.edit = null; await api("/api2/edit", { kind: c.kind, id: c.o.id, key: canon(c.key), take: D.editgo, what }); }); }
  if (D.frame) { const vd = $(".frame video"); if (!vd) return; vd.pause(); const at = vd.currentTime;
    return act(() => api("/api2/frame", { kind: c.kind, id: c.o.id, key: canon(c.key), take: D.frame, at })); }
  if (D.use) return act(() => set(c, { key: canon(c.key), pick: D.use }));
  if (D.hide) return act(() => { delete S.view[vkey(c)]; return set(c, { key: canon(c.key), drop: D.hide }); });
  if (D.upload) { closePop(); const f = $("#file"); f.dataset.key = D.upload; f.value = ""; return f.click(); }
  if ("noref" in D) { closePop(); return act(() => set(c, { no_ref: true })); }
  if ("fix" in D) return writing(ev.target.closest("[data-fix]"), async ta => { await savePrompt(); ta.value = (await api("/api2/fix", { id: c.o.id, key: canon(c.key) })).prompt; });
  if ("dice" in D) {                                   // a fresh idea from the writer; the built-in list when it has none for this box or cannot answer
    if (c.clip || !["girls", "places"].includes(c.kind)) { $("#prompt").value = RANDOM[ptype(c)](c); return savePrompt(); }
    return writing(ev.target.closest("[data-dice]"), async ta => {
      try { ta.value = (await api("/api2/idea", { kind: c.kind, id: c.o.id, key: canon(c.key) })).idea; } catch { ta.value = RANDOM[ptype(c)](c); }
      await savePrompt();
    });
  }
  if (D.make) return act(async () => { await savePrompt(); await set(c, { key: canon(c.key), clear_error: true }); delete S.view[vkey(c)]; S.follow = { k: vkey(c), n: takes(c.it).length }; await api("/api2/make", { kind: c.kind, id: c.o.id, key: canon(c.key), n: +D.make }); });
  if ("dicef" in D) return act(async () => { await set(c, { person: { [D.dicef]: RANDOM.person()[D.dicef] } }); LASTKEY = ""; });
  if ("dicep" in D) return act(async () => { await set(c, { person: RANDOM.person() }); LASTKEY = ""; });
  if (D.play) { const a = new Audio("/api/voice_sample?voice=" + encodeURIComponent(D.play)); if (window.AUD) window.AUD.pause(); window.AUD = a; a.play().catch(() => {}); }
  if (D.voice || D.play) return act(async () => { await set(c, { voice: D.voice || D.play }); LASTKEY = ""; });
});
document.addEventListener("dblclick", ev => { const b = ev.target.closest("[data-spot],[data-lspot]"); if (b && !(S.step === "spots")) { S.renaming = b.dataset.spot || b.dataset.lspot; draw(); } });
document.addEventListener("input", ev => {
  const t = ev.target, c = ctx();
  if (t.id === "prompt") { clearTimeout(saveT); saveT = setTimeout(savePrompt, 600); }
  if (t.dataset.p) { clearTimeout(t._t); t._t = setTimeout(() => set(c, { person: { [t.dataset.p]: t.value } }), 500); }
});
function endRename(t, saveIt) {
  const id = S.renaming; if (!id) return; S.renaming = null; const c = ctx();
  if (saveIt && t.value.trim()) act(() => api("/api2/set", { kind: c.kind, id: c.o.id, key: id === "main" ? "plate" : "spot:" + id, spot_name: t.value })); else draw();
}
document.addEventListener("focusout", ev => { if (ev.target.id === "rename") endRename(ev.target, true); });
document.addEventListener("change", ev => {
  const t = ev.target, c = ctx();
  if ("name" in t.dataset) return act(() => set(c, { name: t.value }));
  if (t.id === "file" && t.files[0]) return act(() => api(`/api2/upload?kind=${c.kind}&id=${c.o.id}&key=${encodeURIComponent(t.dataset.key)}`, t.files[0]));
});

// ---- full screen and keys
function openZoom() {
  const c = ctx(), t = c.o && c.it && viewed(c); if (!t) return;
  const z = $("#zoom"), zi = $("#zoom img"), zv = $("#zoom video"); z.hidden = false; z.classList.remove("one"); zi.hidden = isVid(t); zv.hidden = !isVid(t);
  if (isVid(t)) { zv.src = src(c, t); zv.play(); $(".zinfo").textContent = `Take ${takes(c.it).indexOf(t) + 1} of ${takes(c.it).length}  ·  space: play or pause  ·  , and . one frame back or on  ·  ← → other takes  ·  Esc`; return; }
  zi.src = src(c, t, true);
  $(".zinfo").textContent = `Take ${takes(c.it).indexOf(t) + 1} of ${takes(c.it).length}${t.big ? " · full-size original" : ""}  ·  click for real size  ·  ← → other takes  ·  Esc`;
}
$("#zoom").addEventListener("click", ev => { if (ev.target.tagName !== "VIDEO") shut(); });      // any click but on a clip's own controls: back to the page
const shut = () => { $("#zoom").hidden = true; $("#zoom video").pause(); };
document.addEventListener("keydown", ev => {
  const t = ev.target;
  if (t.id === "rename") { if (ev.key === "Enter") t.blur(); if (ev.key === "Escape") endRename(t, false); return; }
  if (t.id === "nn" && ev.key === "Enter") return $("[data-create]").click();
  if (t.id === "editwhat" && ev.key === "Enter") return $("[data-editgo],[data-endfixgo]").click();
  const sv = $("#rfbox video");
  if (sv && !/INPUT|TEXTAREA|SELECT/.test(t.tagName) || (sv && t.id === "scrub" && (ev.key === "," || ev.key === "."))) {
    if (ev.key === " ") { ev.preventDefault(); return $("[data-play]").click(); }
    if (ev.key === "," || ev.key === ".") { ev.preventDefault(); sv.pause(); sv.currentTime = Math.max(0, Math.min(sv.duration, sv.currentTime + (ev.key === "," ? -1 : 1) / 24)); $("#scrub").value = sv.currentTime; return; }
  }
  if (t.id === "editwhat" && ev.key === "Escape") { S.edit = null; return draw(); }
  if (t.id === "prompt" && ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) return $('[data-make="1"]').click();
  if (ev.key === "Escape") { closePop(); if ($("#fitmodal")) $("#fitmodal").hidden = true; $("#sheet").hidden = true; shut(); return; }
  const zv = $("#zoom video");
  if (!$("#zoom").hidden && !zv.hidden) {
    if (ev.key === " ") { ev.preventDefault(); return zv.paused ? zv.play() : zv.pause(); }
    if (ev.key === "," || ev.key === ".") { zv.pause(); zv.currentTime = Math.max(0, zv.currentTime + (ev.key === "," ? -1 : 1) / 24); return; }
  }
  if (t.matches("input,textarea,select")) return;
  const z = $("#zoom"), c = ctx();
  if ((ev.key === "ArrowLeft" || ev.key === "ArrowRight") && c.o && c.it) {
    const T = takes(c.it), v = viewed(c); if (!v) return;
    const n = T[(T.indexOf(v) + (ev.key === "ArrowLeft" ? -1 : 1) + T.length) % T.length]; S.view[vkey(c)] = n.id; draw(); if (!z.hidden) openZoom();
  }
  if (ev.key === "f" && z.hidden) openZoom();
});

// ---- staying current
async function loadCard() {
  try { const s = await api("/api/card"); CARD.ok = s.ok && !s.error; } catch { CARD.ok = false; }
  if (L) drawTop();
}
async function tick() {
  try {
    const r = await api("/api2/rev"); const had = JOBS.length; JOBS = r.jobs; CARD.name = r.card; CARD.cards = r.cards;
    if (r.rev !== REV) await refresh(); else if ((had || JOBS.length) && !(S.step === "girl" && S.tab === "person")) { const c = ctx(); drawStage(c); drawUnder(c); if (c.clip) drawRail(c); }
  } catch { /* the server is restarting */ }
  setTimeout(tick, 1000);
}
(async () => {
  VOICES = await api("/api/voices").catch(() => []);
  const r = await api("/api2/rev"); CARD.name = r.card; CARD.cards = r.cards; JOBS = r.jobs;
  await refresh(true); loadCard(); api("/api/card", {}).then(loadCard).catch(() => {}); tick();
})();
