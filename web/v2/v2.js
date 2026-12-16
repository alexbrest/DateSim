// Date Director, v2 (2026-12-15): the chain of stops is the thing on screen. Every screen is a strip of cards (the stops of a location, the
// stops of a date, a woman's sheet and outfits), the one chosen shown big with its takes beside it, and the prompt box under it.
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const api = async (path, body) => {
  const r = await fetch(path, body === undefined ? {} : { method: "POST", body: body instanceof Blob ? body : JSON.stringify(body) });
  const j = await r.json(); if (!r.ok) throw new Error(j.error || r.status); return j;
};
const SECS = [["girls", "Girls"], ["places", "Locations"], ["pairs", "Dates"]];
const POSES = ["cold", "neutral", "warm", "flirty"], MADE = ["cold", "neutral", "flirty"], CAP = x => x[0].toUpperCase() + x.slice(1);
const LAYERS = [["walk", "Walk here"], ["idle", "Idle loops"], ["side", "Sidelooks"], ["state", "States"], ["react", "Reactions"], ["lose", "Leave"], ["win", "Win"]];
// the looks sit in a row, cold - neutral - warm - flirty; a change goes between neighbours only, both ways (user, 2026-12-15)
const INTO = { neutral: "warm", flirty: "warm", cold: "neutral" }, REACTS = [["like", "Like"], ["dislike", "Dislike"]];
const stateKey = (pid, q, dir) => q === "warm" ? null : dir === "back" ? `change.${pid}.${q}_${INTO[q]}` : `state.${pid}.${q}`;
const PERSON = [["age", "Age"], ["job", "Work"], ["city", "Lives in"], ["vibe", "Personality", 1], ["bio", "Her bio on the app", 1], ["likes", "Likes", 1], ["dislikes", "Dislikes", 1], ["looking", "Looking for", 1], ["fun", "A fun fact", 1], ["date", "Her ideal first date", 1], ["talks", "How she talks", 1]];
// a sidelook has two modes (user, 2026-12-15): quick = the look and the look back in one clip; long = look away, hold on it, look back
const PARTS3 = [["quick", "Quick look"], ["away", "Look away"], ["hold", "Hold"], ["back", "Look back"]];
const sidesOf = (o, pid) => ((o.sides || {})[pid] || []).filter(x => !x.removed);
const sideName = x => x.what.length > 28 ? x.what.slice(0, 27) + "…" : x.what;
const NOUN = { girls: "woman", places: "location", pairs: "date" }, FPS = 24, PLEN = [3, 5, 7, 10];
const isStop = k => k === "first" || k.startsWith("spot:");
const isVid = t => t.file.endsWith(".mp4");
const takes = it => it ? it.takes.filter(t => !t.dropped) : [];
const pickOf = it => it && it.takes.find(t => t.id === it.pick);
const clipOf = (o, k) => (o.clips || {})[k] || { prompt: "", takes: [], pick: null };
let L = null, REV = 0, JOBS = [], CARD = {}, VOICES = [], MSG = "";
const S = Object.assign({ sec: "places", ptab: "action", layer: "walk", pose: "neutral", view: {}, mode: {} }, JSON.parse(localStorage.ddv2 || "{}"));
const keep = () => localStorage.ddv2 = JSON.stringify({ loop: S.loop, rate: S.rate, side: S.side, spart: S.spart, sdir: S.sdir, rdir: S.rdir, beats: S.beats, sec: S.sec, girl: S.girl, place: S.place, pair: S.pair, gsel: S.gsel, lstop: S.lstop, dstop: S.dstop, layer: S.layer, pose: S.pose, ptab: S.ptab });

// ---- what the screen is about: the kind, the object, the chosen card (key + item), and for a date the layer's clip
function ctx() {
  const by = (list, id) => list.find(o => o.id === id) || list[list.length - 1];
  if (S.sec === "girls") {
    const o = by(L.girls, S.girl); if (!o) return { kind: "girls", o: null, list: L.girls };
    const outfits = (o.outfits || []).filter(x => !x.removed), photos = (o.photos || []).filter(x => !x.removed), fit = outfits.find(x => x.id === S.gsel);
    const cards = [{ key: "sheet", name: "Character sheet", it: o.sheet, sq: true }, ...outfits.map(x => ({ key: "outfit:" + x.id, name: x.name, it: x, sq: true })), ...photos.map(x => ({ key: "photo:" + x.id, name: x.name, it: x, pt: true }))];
    const cur = fit ? cards.find(c => c.it === fit) : cards.find(c => c.key === S.gsel) || cards[0];
    return { kind: "girls", o, list: L.girls, cards, key: cur.key, it: cur.it, sq: !!cur.sq, pt: !!cur.pt, fit: !!fit, photo: !!cur.pt, outfits, photos, dates: L.pairs.filter(d => d.girl === o.id) };
  }
  if (S.sec === "places") {
    const o = by(L.places, S.place); if (!o) return { kind: "places", o: null, list: L.places };
    const live = o.spots.filter(s => !s.removed);
    const cards = [{ key: "plate", id: "plate", name: o.plate.name || "Entrance", it: o.plate }, ...live.map(s => ({ key: "spot:" + s.id, id: s.id, name: s.name, it: s }))];
    const cur = cards.find(c => c.id === S.lstop) || cards[0], i = cards.indexOf(cur);
    return { kind: "places", o, list: L.places, cards, key: cur.key, it: cur.it, i, prev: i > 0 ? cards[i - 1] : null, old: o.stale || [] };
  }
  const o = by(L.pairs, S.pair); if (!o) return { kind: "pairs", o: null, list: L.pairs };
  const stops = [{ key: "first", id: "first", name: o.first_name || "Start", it: o.first }, ...o.spots.filter(s => !s.removed && s.loc).map(s => ({ key: "spot:" + s.id, id: s.id, name: s.name, it: s }))];
  const cur = stops.find(c => c.id === S.dstop) || stops[0], i = stops.indexOf(cur), last = i === stops.length - 1;
  const layer = (S.layer === "win" && !last) || S.layer === "still" ? "walk" : S.layer;
  const pose = ["idle", "state", "react"].includes(layer) ? (POSES.includes(S.pose) ? S.pose : "neutral") : null;
  const sdir = S.sdir === "back" ? "back" : "into", rdir = S.rdir === "dislike" ? "dislike" : "like";
  const sides = sidesOf(o, cur.id), side = sides.find(x => x.id === S.side) || sides[0], part = ["quick", "away", "hold", "back"].includes(S.spart) ? S.spart : "quick";
  const ck = layer === "walk" ? cur.key : layer === "still" ? `still.${cur.id}` : layer === "idle" ? `idle.${cur.id}.${pose}` : layer === "side" ? (side ? `side.${cur.id}.${side.id}.${part}` : null) : layer === "state" ? stateKey(cur.id, pose, sdir) : layer === "react" ? `react.${cur.id}.${pose}.${rdir}` : layer === "lose" ? `lose.${cur.id}` : "win";
  const it = layer === "walk" ? cur.it : ck ? clipOf(o, ck) : null;
  const g = L.girls.find(x => x.id === o.girl), p = L.places.find(x => x.id === o.place);
  return { kind: "pairs", o, list: L.pairs, cards: stops, stop: cur, i, last, layer, pose, sdir, rdir, key: ck, it, clip: layer !== "walk" && layer !== "still", still: layer === "still", g, p, old: o.stale || [], sides, side, part };
}
const statesAt = pid => ["neutral", "flirty", "cold"].map(q => `state.${pid}.${q}`).concat(["neutral", "flirty", "cold"].map(q => stateKey(pid, q, "back")));
const idlesAt = pid => POSES.map(q => `idle.${pid}.${q}`);
const reactsAt = pid => POSES.flatMap(q => REACTS.map(([r]) => `react.${pid}.${q}.${r}`));
function wantedAt(c, stop, last) {                        // every clip a stop of a date needs, in the order they are made (each after what it starts from)
  const out = [stop.key, `idle.${stop.id}.warm`, ...sidesOf(c.o, stop.id).flatMap(x => PARTS3.map(([pt]) => `side.${stop.id}.${x.id}.${pt}`)), ...statesAt(stop.id), ...idlesAt(stop.id).slice(0, 2), idlesAt(stop.id)[3], ...reactsAt(stop.id), `lose.${stop.id}`];
  if (last) out.push("win"); return out;
}
const itemOf = (c, k) => isStop(k) ? (k === "first" ? c.o.first : c.o.spots.find(s => "spot:" + s.id === k)) : clipOf(c.o, k);
const busyKey = (c, k) => JOBS.some(j => j.kind === c.kind && j.oid === c.o.id && j.key === k);
function status(c, k) {                                   // none | busy | bad | old | done
  const it = itemOf(c, k); if (!it) return "none";
  if (busyKey(c, k)) return "busy";
  if (!it.pick) return it.error ? "bad" : "none";
  return (c.old || []).includes(k) ? "old" : "done";
}
const src = (c, t, big) => `/lf/${c.kind}/${c.o.id}/${big && t.big ? t.big : t.file}`;
const thumb = (c, t) => `/lf/${c.kind}/${c.o.id}/${t.frame || t.last || t.file}`;
const girlCardSub = (c, card, i) => i === 0 ? (c.o.ref ? "from a reference photo" : "from her look") : `${takes(card.it).length} takes`;
const vkey = c => `${c.kind}/${c.o.id}/${c.key}`;
function viewed(c) {
  const T = takes(c.it); if (!T.length) return null;
  if (S.follow && S.follow.k === vkey(c) && T.length > S.follow.n && !S.view[vkey(c)]) return T[T.length - 1];
  return T.find(t => t.id === S.view[vkey(c)]) || T.find(t => t.id === c.it.pick) || T[T.length - 1];
}
const thumbOf = (kind, o) => { const it = o[{ girls: "sheet", places: "plate", pairs: "first" }[kind]], t = pickOf(it); return t ? `/lf/${kind}/${o.id}/${t.frame || t.last || t.file}` : ""; };
const cardPic = (c, card) => {                             // what a card shows: a stop's end frame, else its chosen take's frame
  if (c.kind === "places" && card.it.end) return `/lf/places/${c.o.id}/${card.it.end}`;
  const t = pickOf(card.it); return t ? thumb(c, t) : "";
};
const myJobs = c => c.o && c.key ? JOBS.filter(j => j.kind === c.kind && j.oid === c.o.id && j.key === c.key) : [];
const fitName = x => (x.prompt || "").trim() ? CAP(x.prompt.trim()).slice(0, 34) + (x.prompt.trim().length > 34 ? "…" : "") : x.name;

// ---- random content
const pick = a => a[Math.random() * a.length | 0];
const BANK = {
  age: ["mid-twenties", "mid-twenties", "late twenties", "early thirties"], skin: ["fair freckled", "warm tan", "light olive", "deep brown", "pale porcelain", "golden brown"],
  eyes: ["green", "dark brown", "hazel", "grey-blue", "amber"], brows: ["thick dark eyebrows", "soft arched eyebrows", "straight fine eyebrows"],
  hair: ["long straight black hair with a middle parting", "shoulder-length wavy auburn hair", "a short dark bob with a fringe", "long loose chestnut curls", "long straight blonde hair with a dark parting", "a sleek low ponytail of dark brown hair", "copper red hair falling in soft waves past her shoulders"],
  build: ["slim", "petite", "slender and tall", "athletic", "softly curvy"],
  fits: ["a black satin evening dress with thin straps and black heeled sandals", "a white lace bra and matching white lace briefs, barefoot", "a black lace bodysuit with thin straps, barefoot", "a red silk slip dress and gold heeled sandals", "an oversized white men's shirt worn as a dress, barefoot", "a grey cashmere sweater, black leggings and white sneakers", "a short ivory silk robe tied at the waist, barefoot", "a dark blue blazer over a white t-shirt, blue jeans and white sneakers", "a light summer dress with a small flower print and tan sandals"],
  venue: ["A small Italian restaurant at night", "A rooftop bar at sunset", "A quiet bookshop cafe on a rainy afternoon", "A modern art gallery at an evening opening", "A jazz bar with a low stage", "A botanical garden greenhouse in late afternoon", "A seaside promenade cafe at dusk", "A wine cellar tasting room"],
  detail: ["dark wood tables with white cloths and small candles", "pale smooth walls and a polished concrete floor", "shelves of old books up to the ceiling and worn leather chairs", "a long zinc counter with rows of bottles behind it", "tall palms and hanging ferns between iron columns", "string lights over small round tables"],
  light: ["warm golden side light and deep soft shadows", "soft candle glow with a dim evening exposure", "cool window light mixed with warm lamps", "low orange sun and long shadows", "muted teal shadows and warm highlights"],
  action: ["She stands up and walks on ahead; you follow her through the place to the bar, where she turns, leans back on the counter and looks at you", "She nods toward the window and leads the way; by the glass she turns to you, the lights of the street behind her", "She picks up both glasses and walks to a quieter corner at the back; she sits down on the low bench and looks up at you", "She takes your hand and pulls you outside the door; under the sign she turns, lets go and smiles at you"],
  job: ["Curator at a small gallery", "Pastry chef", "Marine biologist", "Tattoo artist", "Cello teacher", "Architect", "Emergency room nurse", "Bookshop owner", "Travel photographer"],
  vibe: ["Warm but hard to impress; dry humour, listens closely", "Playful and quick, teases first and asks questions later", "Calm and a little shy at first, opens up when the talk gets real", "Confident and direct, says what she thinks, laughs loudly", "Dreamy and curious, drifts into stories, notices small things"],
  likes: ["Honest opinions, late walks, red wine", "Bad puns, street food, dancing in the kitchen", "Old films, long train rides, strong coffee", "Dogs, live music, people who cook"],
  dislikes: ["Name-dropping and phones at the table", "Small talk about work, people who never ask back", "Arrogance, being rushed", "Bragging, bad tippers"],
  talks: ["Calm and precise, short sentences, teases lightly", "Fast and lively, jumps between topics", "Soft-spoken, pauses before she answers", "Direct, a little sarcastic, warm underneath"],
  city: ["Lisbon", "Berlin", "Barcelona", "Amsterdam", "Vienna", "Copenhagen", "Milan", "Prague"],
  bio: ["Will judge you by your playlist. Looking for someone who can keep up on a long walk and a longer dinner.", "Pastry by day, bad horror films by night. Teach me something I don't know.", "I take photos of doors. Yes, doors. Ask me why over a drink.", "Fluent in sarcasm and three real languages. Bring your best bad joke."],
  looking: ["Something real, no rush; someone curious who shows up", "A partner in crime for weekends away and quiet Sundays", "Someone who laughs easily and argues fairly", "Slow and honest; I'd rather have one good date than ten quick ones"],
  fun: ["I once got lost in Venice for six hours and loved every minute", "I can name every bone in the hand", "I've never finished a crossword, and I keep buying them", "I beat my dad at chess when I was nine and he still brings it up"],
  date: ["A walk through a market, then cooking what we bought", "A small gig in a basement bar, then a late pizza", "Mini golf with a lot of trash talk", "A museum at the quiet hour, then coffee and an argument about one painting"],
};
const RANDOM = {
  girls: () => `A ${pick(BANK.age)}, ${pick(BANK.build)} woman with ${pick(BANK.skin)} skin, ${pick(BANK.eyes)} eyes and ${pick(BANK.brows)}, ${pick(BANK.hair)}`,
  outfit: () => pick(BANK.fits), places: () => `${pick(BANK.venue)}: ${pick(BANK.detail)}, ${pick(BANK.light)}`, action: () => pick(BANK.action),
  state: q => pick({ cold: ["her smile fades, she leans back and folds her arms, her chin a little raised", "she looks away for a second, then back at the lens with a flat, cool stare", "her smile drops, she straightens up and her eyebrows lift slightly, unimpressed"],
    neutral: ["her smile settles and her face relaxes into a calm, attentive look", "she breathes out, her shoulders drop and her smile eases into a calm, polite look", "her smile softens to a level, listening look, her head upright"],
    flirty: ["she lowers her chin, turns one shoulder toward the camera and her smile becomes a slow teasing half smile", "she tucks a strand of hair behind her ear and looks up into the lens with a playful half smile", "she leans a little closer, bites her lower lip for a moment and smiles with her lips closed"] }[q]),
  idle: () => pick(["she breathes calmly and blinks naturally; once, her eyes wander to the side and come back to the lens", "she breathes calmly, shifts her weight a little and brushes her hair back once, her eyes on the lens", "she waits, blinking naturally; her fingers turn the stem of her glass slowly, then rest"]),
  win: () => pick(["She steps close with a slow smile, takes his hand and leads him toward the door, glancing back over her shoulder into the lens", "She leans in, whispers something with a smile, takes her coat and nods toward the exit; the camera follows her out into the night"]),
  lose: () => pick(["Her face cools; she looks away, gives one short shake of her head, turns and walks away; the camera stays and watches her leave", "She checks her phone, sighs, gives a thin polite smile, picks up her bag and leaves without looking back", "She puts her glass down, says nothing, raises one hand in a flat goodbye and walks off across the room"]),
  side: c => ({ quick: pick([`she glances toward ${c.side.what}; the camera follows her eyes to it and comes straight back to her smile`, `a quick look at ${c.side.what} and back; she is already smiling when the camera returns`, `the camera darts to ${c.side.what}, rests a breath, and swings back to her eyes`]), away: pick([`she glances toward ${c.side.what} and the camera follows her eyes, slowly, until it fills the frame`, `she nods toward ${c.side.what}; the camera pans over to it and settles`, `the camera drifts from her face to ${c.side.what} and comes to rest on it`]),
    hold: pick(["the camera breathes, almost still; the light shifts a little", "a slow, tiny drift of the handheld camera over it, nothing else moves", "held still; a small natural flicker of the lights"]),
    back: pick([`the camera pans back from ${c.side.what} to her; she is already looking at you, smiling`, `the camera swings back to her; she catches your eye as it settles`]) }[c.part]),
  react: r => pick(r === "like" ? ["her eyes brighten and the corners of her lips lift for a moment, with a tiny nod", "a quick pleased smile with her lips closed, and one slow blink", "she raises her eyebrows a little, pleasantly surprised, and gives a small approving nod"]
    : ["her eyes narrow a touch and her lips press together for a moment", "one eyebrow lifts and she gives the smallest shake of her head", "her gaze slips aside for a second with a flat face, then comes back to the lens"]),
  change: () => pick(["her face eases and her smile comes back, warm and open", "she breathes out, her shoulders drop and her look softens", "she lets the look go with a small laugh and settles into the new one"]),
  photo: () => pick(["A selfie in a sunlit kitchen, flour on her cheek, laughing, in an apron over a striped t-shirt", "A friend's photo of her on a hiking trail, turning back with a grin, a backpack and a cap", "A mirror photo in a hallway before going out, a black dress and a small smile", "At a cafe table with a book and a cappuccino, looking up at the camera, soft window light", "On a beach at golden hour in a sundress, hair blowing, squinting happily at the camera"]),
  person: () => ({ age: String(22 + (Math.random() * 12 | 0)), job: pick(BANK.job), city: pick(BANK.city), vibe: pick(BANK.vibe), bio: pick(BANK.bio), likes: pick(BANK.likes), dislikes: pick(BANK.dislikes), looking: pick(BANK.looking), fun: pick(BANK.fun), date: pick(BANK.date), talks: pick(BANK.talks) }),
};
const I = {
  clock: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/></svg>',
  down: '<svg viewBox="0 0 24 24"><path d="M6 9l6 6 6-6"/></svg>',
  dice: '<svg viewBox="0 0 24 24"><rect x="4" y="4" width="16" height="16" rx="4"/><circle cx="9" cy="9" r=".6" fill="currentColor"/><circle cx="15" cy="15" r=".6" fill="currentColor"/><circle cx="15" cy="9" r=".6" fill="currentColor"/><circle cx="9" cy="15" r=".6" fill="currentColor"/><circle cx="12" cy="12" r=".6" fill="currentColor"/></svg>',
  wand: '<svg viewBox="0 0 24 24"><path d="M5 19L15 9"/><path d="M17 3v4M15 5h4M19.5 11v3M18 12.500h3M9 3.500v3M7.500 5h3"/></svg>',
  more: '<svg viewBox="0 0 24 24"><circle cx="6" cy="12" r=".8" fill="currentColor"/><circle cx="12" cy="12" r=".8" fill="currentColor"/><circle cx="18" cy="12" r=".8" fill="currentColor"/></svg>',
  full: '<svg viewBox="0 0 24 24"><path d="M9 4H4v5M15 4h5v5M9 20H4v-5M15 20h5v-5"/></svg>',
  plus: '<svg viewBox="0 0 24 24"><path d="M12 5v14M5 12h14"/></svg>',
  play: '<svg viewBox="0 0 24 24"><path d="M7 4.500v15l12-7.500z"/></svg>',
  text: '<svg viewBox="0 0 24 24"><path d="M5 7h14M5 12h14M5 17h9"/></svg>',
  photo: '<svg viewBox="0 0 24 24"><rect x="3.500" y="5" width="17" height="14" rx="3"/><circle cx="9" cy="10.500" r="1.500"/><path d="M4 17l5-4 4 3 3-2 4 3"/></svg>',
  trash: '<svg viewBox="0 0 24 24"><path d="M5 7h14M10 7V5h4v2M7 7l1 12h8l1-12"/></svg>',
  pen: '<svg viewBox="0 0 24 24"><path d="M5 19l1-4L16 5l3 3L9 18z"/></svg>',
  first: '<svg viewBox="0 0 24 24"><path d="M6 5v14M18 6l-8 6 8 6z"/></svg>', last: '<svg viewBox="0 0 24 24"><path d="M18 5v14M6 6l8 6-8 6z"/></svg>',
  prev: '<svg viewBox="0 0 24 24"><path d="M15 6l-6 6 6 6"/></svg>', next: '<svg viewBox="0 0 24 24"><path d="M9 6l6 6-6 6"/></svg>',
  pause: '<svg viewBox="0 0 24 24"><path d="M8 5v14M16 5v14"/></svg>',
  loop: '<svg viewBox="0 0 24 24"><path d="M17 4l3 3-3 3"/><path d="M4 11V9a2 2 0 012-2h14"/><path d="M7 20l-3-3 3-3"/><path d="M20 13v2a2 2 0 01-2 2H4"/></svg>',
};

// ---- drawing: the top bar, the title, the strip
function drawTop() {
  $("#secs").innerHTML = SECS.map(([id, n]) => `<button class="sec ${S.sec === id ? "on" : ""}" data-sec="${id}">${n}</button>`).join("");
  $("#card").innerHTML = `<span class="dot ${CARD.ok ? "ok" : "bad"}"></span>${esc(CARD.name === "mock" ? "Stand-in pictures" : (CARD.cards || {})[CARD.name] || "Card")}`;
  $("#card").title = CARD.ok ? "The card answers" : "The card does not answer: pictures cannot be made on it now";
}
function drawHead(c) {
  $("#over").textContent = { girls: "Girl", places: "Location", pairs: "Date" }[c.kind];
  $("#title").innerHTML = `<span>${esc(c.o ? c.o.name : `No ${NOUN[c.kind]} yet`)}</span>${I.down}`;
  let h = "";
  if (c.kind === "pairs" && c.o) {
    const fits = c.g ? (c.g.outfits || []).filter(x => !x.removed) : [], cur = fits.find(x => x.id === c.o.outfit) || fits.find(x => x.pick);
    h = `<button class="chip" data-gosec="girls" data-goid="${c.o.girl}" title="Open her under Girls"><span class="th sq" style="background-image:url('${c.g ? thumbOf("girls", c.g) : ""}')"></span>${esc(c.g ? c.g.name : c.o.girl)}</button>`
      + `<button class="chip" data-gosec="places" data-goid="${c.o.place}" title="Open the location"><span class="th" style="background-image:url('${c.p ? thumbOf("places", c.p) : ""}')"></span>${esc(c.p ? c.p.name : c.o.place)}</button>`
      + `<button class="chip" data-fitmenu title="What she wears on this date">Outfit <b>${esc(cur ? fitName(cur) : "as on her sheet")}</b> ▾</button>`;
  }
  if ($("#chips").dataset.h !== h) { $("#chips").innerHTML = h; $("#chips").dataset.h = h; }
}
function drawStrip(c) {
  const el = $("#strip"); el.classList.toggle("sheets", c.kind === "girls");
  if (!c.o) { el.innerHTML = ""; el.dataset.h = ""; return; }
  const dotOf = k => { const s = status(c, k); return s === "done" ? "" : s; };
  let h = "";
  const cardHtml = (card, i, extra, sub, cls) => `<div class="card ${card.key === c.key ? "on" : ""} ${cls || ""}" data-card="${card.key}" draggable="${c.kind === "places" && card.key !== "plate" ? "true" : "false"}"><div class="pic" style="background-image:url('${cardPic(c, card)}')">${i != null ? `<span class="n">${i}</span>` : ""}<span class="st ${dotOf(card.key)}"></span>${extra || ""}</div>
    <div class="name">${S.renaming === card.key ? `<input id="rename" value="${esc(card.name)}">` : esc(card.name)}</div><div class="sub" title="${esc((sub || "").replace(/<[^>]+>/g, ""))}">${sub || ""}</div>${c.kind === "girls" && card.pt && card.key === c.key ? `<div class="tools"><button data-rmphoto title="Delete this photo">${I.trash}</button></div>` : ""}${c.kind === "places" && card.key === c.key ? `<div class="tools">${i > 1 ? `<button data-move="-1" title="Move earlier">${I.down}</button>` : ""}${i < c.cards.length ? `<button data-move="1" title="Move later">${I.down}</button>` : ""}<button data-rename="${card.key}" title="Rename">${I.pen}</button>${c.cards.length > 1 ? `<button data-rmcard="${card.key}" title="Remove this stop">${I.trash}</button>` : ""}</div>` : ""}</div>`;
  if (c.kind === "girls") {
    const sheets = c.cards.filter(x => !x.pt), photos = c.cards.filter(x => x.pt);
    h = sheets.map((card, i) => cardHtml(card, null, "", girlCardSub(c, card, i))).join('<span class="link"></span>')
      + `<span class="link"></span><div class="card add" data-addcard="outfit"><div class="pic">+ Outfit</div></div><span class="gap"></span>`
      + photos.map(card => cardHtml(card, null, "", `${takes(card.it).length} takes`, "pt")).join("")
      + `<div class="card add pt" data-addcard="photo" title="A photo for her dating-app profile, from who she is"><div class="pic">+ Profile photo</div></div>`
      + `<div class="card add pt" data-photos5 title="Five new photos at once: a card each, an idea from who she is, one picture each"><div class="pic">5 random photos</div></div>`;
  }
  if (c.kind === "places") {
    h = c.cards.map((card, i) => { const st = status(c, card.key), secs = card.it.secs || 5;
      const sub = st === "busy" ? "making…" : st === "old" ? `<span class="old">out of date · ${c.cards[i - 1] ? esc(c.cards[i - 1].name) + " changed" : "redo it"}</span>` : st === "bad" ? `<span style="color:var(--bad)">failed</span>` : !card.it.pick ? "no clip yet" : card.it.end ? "end frame set" : "ends on its chosen frame";
      return cardHtml(card, i + 1, card.it.pick ? `<span class="secs">${secs} s</span>` : "", sub); }).join('<span class="link"></span>')
      + `<span class="link"></span><div class="card add" data-addcard><div class="pic">+ Stop</div></div>`;
    h = `<button class="play" data-playchain title="Play the chosen clip of every stop, one after the other">${I.play}</button>` + h;
  }
  if (c.kind === "pairs") {
    const n = (keys) => keys.filter(k => status(c, k) === "done").length;
    h = `<button class="play" data-playdate title="Play the date from her arrival, stop by stop">${I.play}</button>` + c.cards.map((card, i) => {
      const last = i === c.cards.length - 1, w = wantedAt(c, card, last), done = n(w), st = status(c, card.key);
      const bits = [st === "done" ? (i ? "walk ✓" : "arrival ✓") : st === "busy" ? "making…" : st === "old" ? `<span class="old">${i ? "walk" : "arrival"} out of date</span>` : `no ${i ? "walk" : "arrival"}`,
        ...(sidesOf(c.o, card.id).length ? [`sidelooks ${n(sidesOf(c.o, card.id).flatMap(x => PARTS3.map(([pt]) => `side.${card.id}.${x.id}.${pt}`)))}/${sidesOf(c.o, card.id).length * 4}`] : []),
        `states ${n(statesAt(card.id))}/6`, `idles ${n(idlesAt(card.id))}/4`, `reactions ${n(reactsAt(card.id))}/8`, status(c, `lose.${card.id}`) === "done" ? "leave ✓" : "no leave"].concat(last ? [status(c, "win") === "done" ? "win ✓" : "win missing"] : []);
      return cardHtml(card, i + 1, "", `<span class="${done === w.length ? "ok" : ""}">${bits.join(" · ")}</span>`); }).join('<span class="link"></span>');
  }
  if (el.dataset.h !== h) { el.innerHTML = h; el.dataset.h = h; const r = $("#rename"); if (r) { r.focus(); r.select(); } }
}

// ---- the body: stage column + takes + prompt box; the girl screen adds the side column
let BODY = "", STAGE = "", RF = { z: 1, x: .5, y: .5 };
function drawBody(c, force) {
  const shape = c.kind === "girls" ? "girl" : "clip";
  if (BODY !== shape + (c.o ? 1 : 0) || force) {
    BODY = shape + (c.o ? 1 : 0); STAGE = ""; DOCK = null;
    const grid = `<div class="stagegrid"><div class="stagewrap"><div class="above" id="above"></div><div class="stage" id="stage"></div><div id="ruler"></div><div class="takesrow" id="under"></div></div><div class="tcol" id="tcol"></div></div><div class="box" id="box"></div>`;
    $("#body").innerHTML = !c.o ? `<div class="stage" id="stage"></div>` : shape === "girl" ? `<div class="girlgrid"><div class="col">${grid}</div><div class="side" id="side"></div></div>` : grid;
  }
  if (!c.o) { $("#stage").innerHTML = `<div class="empty"><h2>No ${NOUN[c.kind]} yet</h2>${{ girls: "Open the title above and add a woman to begin.", places: "Open the title above and add a location.", pairs: "Open the title above and put a woman and a location together." }[c.kind]}</div>`; return; }
  drawAbove(c); drawStage(c); drawUnder(c); drawTakes(c); drawBox(c, force); if (shape === "girl") drawSide(c, force); fit();
}
function fit() {                                         // the stage column is exactly as wide as the picture: as tall as the room allows, never cropped
  const g = $(".stagegrid"), w = g && $(".stagewrap", g), s = w && $("#stage"); if (!s) return;
  w.style.setProperty("--sw", "100%");
  const c = ctx(), ar = c.kind === "girls" ? (c.pt ? 0.8 : 2) : 1216 / 512, avail = g.clientWidth - 20 - 160, wd = Math.min(avail, Math.floor(s.clientHeight * ar));
  w.style.setProperty("--sw", Math.max(300, wd) + "px");
}
addEventListener("resize", fit);
function drawAbove(c) {
  const a = $("#above"); let h = "";
  if (c.kind === "places") {
    const ev = S.mode[vkey(c)] === "end";
    h = `<div class="row1"><span class="cap">Stop ${c.i + 1} · ${esc(c.cards[c.i].name)}${c.prev ? ` · continues from ${esc(c.prev.name)}` : ""}</span><div class="seg"><button class="${ev ? "" : "on"}" data-mode="clip">Clip</button><button class="${ev ? "on" : ""}" data-mode="end" title="${c.it.end ? "The end frame of this stop: where its clip ends and the next stop's clip starts" : "No end frame set yet: the clip ends on the chosen frame"}">End frame${c.it.end ? "" : " ·"}</button></div></div>`;
  }
  if (c.kind === "pairs") {
    const lst = k => { const s = status(c, k); return s; };
    const lay = LAYERS.map(([id, n]) => {
      if (id === "win" && !c.last) return "";
      const keys = id === "walk" ? [c.stop.key] : id === "still" ? [`still.${c.stop.id}`] : id === "idle" ? idlesAt(c.stop.id) : id === "side" ? c.sides.flatMap(x => PARTS3.map(([pt]) => `side.${c.stop.id}.${x.id}.${pt}`)) : id === "state" ? statesAt(c.stop.id) : id === "react" ? reactsAt(c.stop.id) : id === "lose" ? [`lose.${c.stop.id}`] : ["win"];
      const sts = keys.map(lst), cls = sts.some(s => s === "busy") ? "busy" : sts.length && sts.every(s => s === "done") ? "done" : sts.some(s => s === "done" || s === "old") ? "part" : "";
      return `<button class="layer ${c.layer === id ? "on" : ""} ${cls}" data-layer="${id}"><i></i>${n}</button>`; }).join("");
    const miss = wantedAt(c, c.stop, c.last).filter(k => !["done", "busy"].includes(status(c, k))).length, busyAll = JOBS.some(j => j.oid === c.o.id);
    h = `<div class="row1"><div class="layers">${lay}</div>${miss ? `<button class="ghost" data-allstop ${busyAll ? "disabled" : ""} title="Queue every clip of this stop that is missing or out of date, in order">Generate everything missing at this stop · ${miss}</button>` : '<span class="cap">All made at this stop</span>'}</div>`;
    if (c.layer === "side") {
      h += `<div class="states">` + c.sides.map(x => { const sts = PARTS3.map(([pt]) => status(c, `side.${c.stop.id}.${x.id}.${pt}`)), st = sts.some(q => q === "busy") ? "busy" : sts.every(q => q === "done") ? "done" : sts.some(q => q === "done") ? "old" : "";
        return `<button class="pill ${c.side && x.id === c.side.id ? "on" : ""} ${st}" data-side="${x.id}" title="${esc(x.what)}"><i></i>${esc(sideName(x))}</button>`; }).join("")
        + `<button class="pill" data-addside title="A thing beside her that the camera turns to look at: a painting, the city, the stage"><i style="display:none"></i>+ Sidelook</button>`
        + (c.side ? `<span class="sep"></span><div class="seg">${PARTS3.map(([pt, n], i) => { const st = status(c, `side.${c.stop.id}.${c.side.id}.${pt}`); return (i === 1 ? `<span class="segcap">Long:</span>` : "") + `<button class="${c.part === pt ? "on" : ""}" data-spart="${pt}" title="${pt === "quick" ? "One clip: she glances at it and the camera comes back to her" : "Part of the long look: look away, hold on it as long as needed, look back"}"><i class="dot ${st === "done" ? "ok" : st === "busy" ? "busy" : ""}" style="display:inline-block;margin-right:6px"></i>${n}</button>`; }).join("")}</div><button class="icon" data-rmside title="Remove this sidelook">${I.trash}</button>` : "") + `</div>`;
    }
    if (["state", "idle", "react"].includes(c.layer)) {
      const keysOf = q => c.layer === "state" ? (q === "warm" ? [c.stop.key] : [stateKey(c.stop.id, q, "into"), stateKey(c.stop.id, q, "back")]) : c.layer === "idle" ? [`idle.${c.stop.id}.${q}`] : REACTS.map(([r]) => `react.${c.stop.id}.${q}.${r}`);
      const dot = sts => sts.some(x => x === "busy") ? "busy" : sts.every(x => x === "done") ? "done" : sts.some(x => x === "done" || x === "old") ? "old" : sts.some(x => x === "bad") ? "bad" : "";
      h += `<div class="states">` + POSES.map(q => { const st = dot(keysOf(q).map(k => status(c, k)));
        return `<button class="pill ${q === c.pose ? "on" : ""} ${st}" data-pose="${q}" ${c.layer === "state" && q === "warm" ? 'title="Warm is the still of the stop itself: the other looks are made from it"' : ""}><i></i>${CAP(q)}</button>`; }).join("");
      const seg = (items, cur, attr) => `<span class="sep"></span><div class="seg">${items.map(([id, n, k]) => { const st = status(c, k); return `<button class="${cur === id ? "on" : ""}" data-${attr}="${id}"><i class="dot ${st === "done" ? "ok" : st === "busy" ? "busy" : ""}" style="display:inline-block;margin-right:6px"></i>${n}</button>`; }).join("")}</div>`;
      if (c.layer === "state" && c.pose !== "warm") h += seg([["into", `${CAP(INTO[c.pose])} → ${c.pose}`, stateKey(c.stop.id, c.pose, "into")], ["back", `${CAP(c.pose)} → ${INTO[c.pose]}`, stateKey(c.stop.id, c.pose, "back")]], c.sdir, "sdir");
      if (c.layer === "react") h += seg(REACTS.map(([r, n]) => [r, n, `react.${c.stop.id}.${c.pose}.${r}`]), c.rdir, "rdir");
      h += `</div>`;
    }
  }
  if (a.dataset.h !== h) { a.innerHTML = h; a.dataset.h = h; }
}
function drawStage(c) {
  const st = $("#stage"), busy = myJobs(c).length > 0; st.classList.toggle("busy", busy);
  const put = (k, html) => { if (STAGE !== k) { st.innerHTML = html; STAGE = k; return true; } return false; };
  const empty = (t, s) => `<div class="empty"><h2>${t}</h2>${s}</div>`;
  if (c.kind === "pairs" && c.layer === "side" && !c.side) return put("noside", empty("No sidelook at this stop", "Add one above: a thing beside her the camera turns to look at, holds on, and comes back from. A stop can have none or several."));
  if (c.kind === "pairs" && c.layer === "state" && c.pose === "warm") { const t = pickOf(c.stop.it); return put("warm" + (t ? t.file : ""), t ? `<div class="frame"><img src="/lf/pairs/${c.o.id}/${t.file}"></div>` : empty("No still yet", "Make the walk here first: its last frame is her warm still.")); }
  const ev = c.kind === "places" && S.mode[vkey(c)] === "end";
  if (ev) {
    if (!c.it.end) return put("noend", empty("No end frame yet", "Stop the clip on a frame and press “Use this frame as the end”, or upload a picture of your own."));
    if (put("end|" + c.it.end, `<div class="rfbox" id="rfbox" title="Drag to move, scroll to zoom"><img src="/lf/places/${c.o.id}/${c.it.end}" draggable="false" alt=""></div>`)) initRF();
    return;
  }
  const t = viewed(c);
  if (!t) return put("blank" + vkey(c) + busy, busy ? empty("Making the first one…", "") : c.clip ? empty("No clip yet", "Press Generate to use the usual direction, or write your own below first.") : empty("Nothing to look at yet", "Write a few words below, or roll the dice for an idea, then press Generate."));
  if (c.kind === "pairs" && !c.clip && t.clip) { if (put("dc" + t.clip, `<div class="frame"><video id="vid" src="/lf/pairs/${c.o.id}/${t.clip}" autoplay muted playsinline></video></div>`)) initRuler(); return; }
  if (c.kind === "places" && isVid(t)) { if (put("rf|" + src(c, t), `<div class="rfbox" id="rfbox" title="Drag to move, scroll to zoom"><video id="vid" src="${src(c, t)}" muted playsinline preload="auto"></video></div>`)) { initRF(); initRuler(t); } return; }
  if (isVid(t)) { if (put(src(c, t), `<div class="frame"><video id="vid" src="${src(c, t)}" autoplay muted playsinline></video></div>`)) initRuler(); return; }
  put(src(c, t), `<div class="frame"><img src="${src(c, t)}" alt=""></div>`);
}
const endHow = c => { const f = c.it.end_from || {}, n = takes(c.it).findIndex(t => t.id === f.take) + 1; return f.kind === "upload" ? "your picture" : f.kind === "take" ? `from take ${n || "?"} at ${(+f.at || 0).toFixed(2)} s` : f.kind === "fix" ? (f.what ? "changed with words" : "sharpened") : "reframed"; };
function drawUnder(c) {
  const u = $("#under"); if (!c.it) { u.innerHTML = ""; u.dataset.k = ""; return; }
  const T = takes(c.it), v = viewed(c), jobs = myJobs(c), making = jobs.find(j => j.state === "making"), ev = c.kind === "places" && S.mode[vkey(c)] === "end";
  let cap = v ? `<b>Take ${T.indexOf(v) + 1}</b> of ${T.length}${v.id === c.it.pick ? ' · <span class="chosen">chosen</span>' : ""}` : "";
  if (v && v.id === c.it.pick && c.kind !== "girls" && (c.old || []).includes(c.key)) cap += ` · <span class="oldcap">out of date</span>`;
  if (ev) cap = c.it.end ? `<b>End frame</b> · ${endHow(c)}` : "";
  if (jobs.length) cap = (making ? `<b>Making…</b> ${Math.round(making.secs)} s` : "<b>Waiting for the card</b>") + (jobs.length > 1 ? ` · ${jobs.length - 1} more in line` : "");
  if (c.it.error && !jobs.length) cap += ` · <span class="err" title="${esc(c.it.error)}">failed</span>`;
  let a = "";
  if (ev && c.it.end) a = `<button class="accent" data-endcrop title="Cut the end frame to the framing you dragged and zoomed to">Apply framing</button>` + (S.edit === "end" ? `<input id="editwhat" placeholder="What should change? camera closer, more intimate…"><button class="soft" data-endfixgo>Make it</button>` : `<button class="soft" data-endfix title="The image model draws the end frame again in full sharpness">Sharpen</button><button class="icon" data-edit="end" title="Change the end frame with words">${I.pen}</button>`) + `<button class="icon" data-endclear title="Remove the end frame">${I.trash}</button><button class="soft" data-endup>Upload</button>`;
  else if (ev) a = `<button class="soft" data-endup>Upload a picture</button>`;
  else if (c.kind === "places" && v && isVid(v)) a = `<button class="accent" data-endfrom="${v.id}" title="The clip ends here: the rest is cut off, and this frame (framed as you dragged it) becomes the end frame of the stop, where the next stop's clip starts">Cut to here</button>`;
  if (c.kind === "pairs" && !c.clip && !c.still && v) a += `<button class="soft" data-redofrom title="Make this stop and every stop after it again">Redo the stops from here</button>`;
  if (v && !ev && (isVid(v) || v.clip) && !(c.kind === "pairs" && c.clip)) a += `<button class="soft ${v.rate ? "on" : ""}" data-retime title="Play this clip faster for good: the file is re-timed, the original is kept, 1x puts it back">${v.rate ? "Speed " + v.rate + "x" : "Speed"}</button>`;
  if (v && !ev) a += `<button class="icon" data-zoom title="Full screen (F)">${I.full}</button>`;
  const k = cap + "|" + a; if (u.dataset.k === k) return; u.dataset.k = k;
  u.innerHTML = `<div class="cap">${cap}</div><div class="acts">${a}</div>`;
}
function drawTakes(c) {
  const el = $("#tcol"); if (!c.it) { el.innerHTML = ""; el.dataset.h = ""; return; }
  const T = takes(c.it), v = viewed(c), jobs = myJobs(c), ev = c.kind === "places" && S.mode[vkey(c)] === "end";
  el.classList.toggle("sq", !!c.sq); el.classList.toggle("pt", !!c.pt);
  const h = `<div class="cap">${T.length ? `${T.length} take${T.length > 1 ? "s" : ""}` : "no takes yet"}</div>` + jobs.map(() => `<span class="tk ghost"></span>`).join("")
    + [...T].reverse().map(t => `<div class="tk ${!ev && v && t.id === v.id ? "view" : ""} ${t.id === c.it.pick ? "pick" : ""}" data-take="${t.id}" style="background-image:url('${thumb(c, t)}')"><span class="no">${T.indexOf(t) + 1}</span><button class="x" data-hide="${t.id}" title="Hide this take">×</button>${t.id === c.it.pick ? '<span class="ck">chosen</span>' : `<button class="use" data-use="${t.id}" title="Use this take">Use</button>`}</div>`).join("");
  if (el.dataset.h !== h) { el.innerHTML = h; el.dataset.h = h; }
}

// ---- the prompt box. A location stop has three tabs: the look (per location), the action (per stop), the end framing (when no end frame)
let DOCK = null, PARTS = {};
function boxText(c) {
  if (c.kind === "places") return S.ptab === "look" ? (c.o.look || "") : S.ptab === "about" ? (c.o.about || "") : S.ptab === "ending" ? (c.o.ending || "") : (c.it.prompt || "");
  if (c.kind === "girls") return c.fit || c.photo ? (c.it.prompt || "") : (c.o.look || "");
  return c.it.prompt || "";
}
function boxHint(c) {
  if (c.kind === "places") return S.ptab === "look" ? esc(PARTS.look || "The usual film look, the same for every stop of this location") : S.ptab === "about" ? "What this place is and looks like, in a few sentences; it goes into every clip of this location (a small private art gallery: white walls, parquet floor, paintings in a row, a bronze statue on a plinth, warm spotlights)" : S.ptab === "ending" ? esc(PARTS.ending || "How the last second is framed, when the stop has no end frame") : "What happens in this clip, in plain words: where she goes, what she does, how it ends";
  if (c.kind === "girls") return c.fit ? "What she wears in this outfit" : c.photo ? "The photo: where she is, what she does and wears, her expression; roll the dice for one from who she is" : "Her face, hair and build (her clothes are made under outfits), or add a reference photo and leave this empty";
  if (!c.clip) return c.stop.key === "first" ? "Anything extra about her arrival (optional)" : "Anything extra about this stop (optional)";
  if (c.layer === "side") return esc({ quick: `A quick look: the camera turns from her to ${c.side.what} and comes back to her, in one clip  (the usual direction: write here to add to it)`, away: `The camera turns from her to ${c.side.what}, which fills the frame at the end  (the usual direction: write here to add to it)`, hold: `The frame holds on ${c.side.what} with the smallest natural movement, and ends as it began  (write here to add to it)`, back: `The camera turns back from ${c.side.what} to her  (write here to add to it)` }[c.part]);
  return esc(CAP(L.direct[c.layer === "lose" ? "lose" : c.layer === "state" ? "state" : c.layer] && (c.layer === "state" ? L.direct.state[c.pose] : L.direct[c.layer]) || "")) + "  (the usual direction: write here to change it)";
}
// ---- beats: the action as timed moments. Each line of the action text is one beat, "2s: she turns"; the server turns that into H3's
// "At 00:02.000," form (user, 2026-12-15: he wanted a place to set when each moment starts)
const BEAT = /^\s*(?:at\s+)?(\d+(?:[.,]\d+)?)\s*(?:s|sec|seconds)?\s*(?:-|–|—|to)?\s*(?:\d+(?:[.,]\d+)?\s*(?:s|sec|seconds)?)?\s*[:\-–—]\s*(.*)$/i;
const parseBeats = text => (text || "").split(/\r?\n/).filter(l => l.trim()).map(l => { const m = l.match(BEAT); return m ? { t: m[1].replace(",", "."), x: m[2] } : { t: "", x: l.trim() }; });
const joinBeats = rows => rows.map(r => (r.t !== "" ? `${r.t}s: ` : "") + r.x).join("\n");
function beatsHtml(text, secs) {
  const rows = parseBeats(text);
  return `<div class="beats">${rows.map((r, i) => `<div class="beat"><input type="number" class="bt" min="0" max="${secs}" step="0.5" value="${esc(r.t)}" placeholder="–" title="When this moment starts, in seconds from the start of the clip; empty leaves it to the model"><span class="bs">s</span><input type="text" class="bx" value="${esc(r.x)}" placeholder="What happens"><button data-rmbeat="${i}" title="Remove this beat">&times;</button></div>`).join("")}<button class="soft addbeat" data-addbeat>+ Beat</button></div>`;
}
function beatsToText() { const ta = $("#prompt"); if (!ta) return; ta.value = joinBeats([...document.querySelectorAll(".beat")].map(b => ({ t: b.querySelector(".bt").value, x: b.querySelector(".bx").value }))); }
function drawBox(c, force) {
  const d = $("#box"); d.hidden = !c.it; if (!c.it) { DOCK = null; return; }
  const want = vkey(c) + "|" + (c.kind === "places" ? S.ptab + (S.beats && S.ptab === "action" ? "+b" : "") : "");
  if (DOCK !== want || force) {
    const same = DOCK === want; DOCK = want;
    let tabs = "", ctl1 = "", ctl2 = "", ctl3 = "";
    if (c.kind === "places") {
      tabs = `<div class="ptabs"><button class="${S.ptab === "look" ? "on" : ""}" data-ptab="look" title="The look of every clip of this location">The look</button><button class="${S.ptab === "about" ? "on" : ""}" data-ptab="about" title="What this place is and looks like: used in every clip of this location">The place</button><button class="${S.ptab === "action" ? "on" : ""}" data-ptab="action">The action</button><button class="${S.ptab === "ending" ? "on" : ""} ${c.it.end ? "off" : ""}" data-ptab="ending" title="${c.it.end ? "Not used: this stop has an end frame, the clip ends on it" : "How the last second is framed"}">The end frame</button></div>`;
      ctl1 = `<button class="icon" data-dice title="A random idea">${I.dice}</button><button class="icon ${S.beats && S.ptab === "action" ? "on" : ""}" data-beats title="Beats: the action as a list of timed moments (when each one starts, in seconds)">${I.clock}</button><button class="icon" data-fix title="Have the writer write the action out in full, timed to the clip. Your words stay editable">${I.wand}</button><button class="icon" data-more title="More">${I.more}</button><div class="pills">${PLEN.map(v => `<button class="${(c.it.secs || 5) === v ? "on" : ""}" data-secs="${v}">${v} s</button>`).join("")}</div><div class="pills"><button class="${c.it.best ? "" : "on"}" data-best="0" title="The quick model: a 7-second clip in about 20 seconds">Fast</button><button class="${c.it.best ? "on" : ""}" data-best="1" title="The full model: sharper, about five times slower">Best</button></div>`;
      ctl2 = `<span class="cap">${c.prev ? `starts on the end frame of ${esc(c.prev.name)}` : "the first stop: starts from nothing"}</span>`;
      const pg = (name, lab, opts, cur, off) => `<span class="pg ${off ? "off" : ""}"><span class="cap">${lab}</span><div class="pills">${opts.map(([v, n, t]) => `<button class="${cur === v ? "on" : ""}" data-${name}="${v}" title="${t || ""}">${n}</button>`).join("")}</div></span>`;
      const first = !c.prev, shot = c.it.shot || (first ? "medium" : "waist");
      ctl3 = pg("shot", "Ends", [["close", "Close", "Shoulders up, her face large"], ["medium", "Medium", "A couple of steps away, hips up"], ["waist", "Waist", "Waist up"], ["wide", "Wide", "Several steps away, full length"]], shot, !!c.it.end)
           + pg("side", "Side", [["left", "Left", "She stands on the left third"], ["any", "Any", "Left or right, the model's choice"], ["right", "Right", "She stands on the right third"]], c.it.side || "any", !!c.it.end)
           + pg("pace", "Pace", [["calm", "Calm", "Unhurried, soft gestures"], ["natural", "Natural", "Real-time, as in life"], ["quick", "Quick", "Brisk, one beat after the other"]], c.it.pace || "natural", false);
    } else if (c.kind === "girls") {
      const cardName = c.cards.find(x => x.key === c.key); tabs = `<div class="ptabs"><button class="on" title="This box belongs to the card chosen in the strip above">${c.fit ? "Outfit" : c.photo ? "Photo" : "Her look"} · ${esc(cardName ? cardName.name : "")}</button></div>`;
      ctl1 = `<button class="icon" data-dice title="${c.photo ? "An idea from who she is" : "A random idea"}">${I.dice}</button><button class="icon" data-more title="More">${I.more}</button>` + (c.fit || c.photo ? "" : `<button class="soft" data-upload="ref" title="The character sheet is then made from this photo of her">Reference photo</button>`);
      ctl2 = `` + (!c.fit && !c.photo && c.o.ref ? `<span class="ref"><img src="/lf/girls/${c.o.id}/${c.o.ref}?${L.rev}">made from this photo<button class="fdice" data-noref title="Stop using this photo">&times;</button></span>` : "");
    } else {
      const lab = c.still ? "Her still here" : !c.clip ? (c.stop.key === "first" ? "Her arrival" : "The walk here") : c.layer === "side" ? { away: "Looking away", hold: "Holding on it", back: "Looking back" }[c.part] : c.layer === "idle" ? `Waiting, ${c.pose}` : c.layer === "state" ? (c.sdir === "back" ? `Back from ${c.pose} to ${INTO[c.pose]}` : `${CAP(INTO[c.pose])} turning ${c.pose}`) : c.layer === "react" ? `${CAP(c.rdir)}, while ${c.pose}` : c.layer === "lose" ? "Leaving, from cold" : "The win";
      tabs = `<div class="ptabs"><button class="on">${lab}</button></div>`;
      ctl1 = (c.still ? "" : `<button class="icon" data-dice title="A random idea">${I.dice}</button>`) + `<button class="icon" data-more title="More">${I.more}</button>`;
      ctl2 = ``;
    }
    const beatsOn = c.kind === "places" && S.ptab === "action" && S.beats, cur = $("#prompt");
    const txt = cur && same ? cur.value : boxText(c);              // a forced redraw of the same box keeps the words being edited
    d.innerHTML = `${tabs}<div class="pbody ${beatsOn ? "withbeats" : ""}">${beatsOn ? beatsHtml(txt, c.it.secs || 5) : ""}<textarea id="prompt" spellcheck="false" ${beatsOn ? "hidden" : ""} class="${c.kind === "places" && S.ptab !== "action" ? "dimmed" : ""}" placeholder="${boxHint(c)}">${esc(boxText(c))}</textarea></div>
      <div class="ctls"><div class="ctl">${ctl2}<button class="soft" data-make="${c.photo ? 4 : 3}">${c.photo ? 4 : 3} takes</button><button class="primary" data-make="1">Generate</button></div><div class="ctl">${ctl1}</div></div>${ctl3 ? `<div class="pgs">${ctl3}</div>` : ""}`;
  }
  const ta = $("#prompt");                                   // the writer may have changed the words on the server
  if (ta && document.activeElement !== ta && !saveT && !WRITING && ta.value !== boxText(c)) { ta.value = boxText(c); if (ta.hidden && !d.contains(document.activeElement)) drawBox(c, true); }
  if (MSG) { toast(MSG); MSG = ""; }
}
function drawSide(c, force) {
  const el = $("#side"), k = "side/" + c.o.id + "/" + L.rev; if (el.dataset.k === k && !force) return; el.dataset.k = k;
  const p = c.o.person || {};
  const f = (k, lab, area) => `<div class="f"><label>${lab}<button type="button" class="fdice" data-dicef="${k}" title="A random ${lab.toLowerCase()}">${I.dice}</button></label>${area ? `<textarea data-p="${k}" rows="2" spellcheck="false">${esc(p[k])}</textarea>` : `<input type="text" data-p="${k}" value="${esc(p[k])}">`}</div>`;
  const dates = c.dates.map(d => { const pl = L.places.find(x => x.id === d.place), n = Object.keys(d.clips || {}).filter(k => (d.clips[k].takes || []).some(t => !t.dropped)).length;
    return `<button class="daterow" data-gosec="pairs" data-goid="${d.id}"><span class="th" style="background-image:url('${thumbOf("pairs", d)}')"></span><span><b>${esc(pl ? pl.name : d.place)}</b><small>${n} clips</small></span></button>`; }).join("");
  el.innerHTML = `<h3>Her dates</h3><div class="dates">${dates || `<div class="hint">No date yet. Under Dates, put her at a location.</div>`}</div>
    <h3>Who she is<button type="button" class="fdice" data-dicep title="Fill every field with a random idea">${I.dice}</button></h3>${PERSON.map(([k, lab, area]) => f(k, lab, area)).join("")}
    <h3>Her voice</h3><div class="voices">${VOICES.map(v => `<div class="voice ${v === c.o.voice ? "on" : ""}" data-voice="${v}"><button type="button" data-play="${v}">${I.play}</button>${esc(v.split("_")[0])}</div>`).join("")}</div>`;
}

// ---- the frame ruler: a tick per frame, a stronger one per second, the gold needle on the frame
let RUL = null;
function initRuler(t) {
  const v = $("#vid"), r = $("#ruler"); if (!v) { r.innerHTML = ""; RUL = null; return; }
  const zoom = $("#rfbox") ? `<div class="zoom"><span>Zoom</span><input type="range" id="rfz" min="1" max="3" step="0.01" value="1"><button class="soft" data-rfreset style="padding:4px 10px;font-size:12px">Reset</button></div>` : "";
  r.innerHTML = `<div class="ruler"><button class="fb" data-fr="first" title="First frame (Home)">${I.first}</button><button class="fb" data-fr="play" title="Play or pause (space)">${I.play}</button><button class="fb" data-fr="-1" title="One frame back (,)">${I.prev}</button><button class="fb" data-fr="1" title="One frame on (.)">${I.next}</button><button class="fb" data-fr="last" title="Last frame (End)">${I.last}</button><button class="fb loop ${S.loop === false ? "" : "on"}" data-loop title="Loop: play again from the start when it ends, or stop on the last frame">${I.loop}</button><button class="fb rate ${S.rate > 1 ? "on" : ""}" data-rate title="Playback speed: the file stays as made, only the player runs faster">${S.rate || 1}x</button><div class="track" id="track"><canvas></canvas></div><span class="t" id="ft"></span>${zoom}</div>`;
  RUL = { v, cv: $("#track canvas"), t: $("#ft") }; v.loop = S.loop !== false; v.playbackRate = S.rate || 1;
  const toLast = t && t.at != null, auto = S.autoplay; S.autoplay = false;
  v.addEventListener("loadedmetadata", () => { if (auto) { v.currentTime = 0; v.play(); } else if ($("#rfbox")) v.currentTime = toLast ? t.at : Math.max(0, v.duration - 1 / FPS); drawRuler(); });
  v.addEventListener("timeupdate", drawRuler); v.addEventListener("seeked", drawRuler); v.addEventListener("play", drawRuler); v.addEventListener("pause", drawRuler);
  let d = false; const seek = e => { const b = RUL.cv.getBoundingClientRect(), x = Math.max(0, Math.min(1, (e.clientX - b.left) / b.width)); v.pause(); v.currentTime = x * (v.duration || 0); };
  $("#track").addEventListener("pointerdown", e => { d = true; $("#track").setPointerCapture(e.pointerId); seek(e); });
  $("#track").addEventListener("pointermove", e => { if (d) seek(e); }); $("#track").addEventListener("pointerup", () => d = false);
  new ResizeObserver(drawRuler).observe($("#track"));
  drawRuler();
}
function drawRuler() {
  if (!RUL || !RUL.cv.isConnected) return; const { v, cv } = RUL, dpr = devicePixelRatio || 1, W = cv.clientWidth, H = cv.clientHeight; if (!W) return;
  cv.width = W * dpr; cv.height = H * dpr; const g = cv.getContext("2d"); g.scale(dpr, dpr); g.clearRect(0, 0, W, H);
  const n = Math.max(1, Math.round((v.duration || 0) * FPS)), f = Math.min(n - 1, Math.round(v.currentTime * FPS)), step = W / n;
  for (let i = 0; i <= n; i++) { const x = i * step, sec = i % FPS === 0; g.fillStyle = sec ? "rgba(255,255,255,.45)" : "rgba(255,255,255,.14)"; if (step > 1.5 || sec) g.fillRect(Math.round(x), sec ? 8 : 12, 1, sec ? 14 : 7); }
  const x = (f + .5) * step; g.fillStyle = "#dcbd8e"; g.fillRect(Math.round(x) - 1, 2, 2, H - 4); g.shadowColor = "#dcbd8e"; g.shadowBlur = 6; g.fillRect(Math.round(x) - 1, 2, 2, H - 4);
  RUL.t.textContent = `${f + 1} / ${n} · ${v.currentTime.toFixed(2)} s`;
  const pb = $("[data-fr=play]"); if (pb) pb.innerHTML = v.paused ? I.play : I.pause;
  if (!v.paused) requestAnimationFrame(drawRuler);
}
function stepFrame(k) {
  const v = RUL && RUL.v; if (!v) return; const n = Math.round(v.duration * FPS);
  if (k === "play") { if (!v.paused) return v.pause(); if (v.currentTime > v.duration - 1.5 / FPS) v.currentTime = 0; return v.play(); }
  v.pause();
  const f = k === "first" ? 0 : k === "last" ? n - 1 : Math.max(0, Math.min(n - 1, Math.round(v.currentTime * FPS) + +k));
  v.currentTime = (f + .5) / FPS;
}
// reframing: drag and zoom the picture; the framing can be cut into the end frame
function applyRF() { const m = $("#rfbox > *"); if (!m) return; const h = .5 / RF.z; RF.x = Math.min(1 - h, Math.max(h, RF.x)); RF.y = Math.min(1 - h, Math.max(h, RF.y)); m.style.transform = `scale(${RF.z}) translate(${(0.5 - RF.x) * 100}%, ${(0.5 - RF.y) * 100}%)`; const z = $("#rfz"); if (z) z.value = RF.z; }
const cropRF = () => RF.z > 1.005 ? { x: RF.x - .5 / RF.z, y: RF.y - .5 / RF.z, w: 1 / RF.z, h: 1 / RF.z } : null;
function initRF() {
  RF = { z: 1, x: .5, y: .5 }; const box = $("#rfbox"); let d = null;
  box.addEventListener("pointerdown", e => { d = { x: e.clientX, y: e.clientY }; box.setPointerCapture(e.pointerId); box.classList.add("drag"); });
  box.addEventListener("pointermove", e => { if (!d) return; RF.x -= (e.clientX - d.x) / (box.clientWidth * RF.z); RF.y -= (e.clientY - d.y) / (box.clientHeight * RF.z); d = { x: e.clientX, y: e.clientY }; applyRF(); });
  const up = () => { d = null; box.classList.remove("drag"); }; box.addEventListener("pointerup", up); box.addEventListener("pointercancel", up);
  box.addEventListener("wheel", e => { e.preventDefault(); RF.z = Math.min(3, Math.max(1, RF.z * (e.deltaY < 0 ? 1.06 : 1 / 1.06))); applyRF(); }, { passive: false });
  applyRF();
}

// ---- the date played through: her arrival, then stop by stop; at a stop the idle loop runs until he moves on
let PD = null;
function playDate(o) {
  const P = [{ id: "first", name: o.first_name || "Start", it: o.first }, ...o.spots.filter(s => !s.removed && s.loc).map(s => ({ id: s.id, name: s.name, it: s }))], f = n => `/lf/pairs/${o.id}/${n}`;
  const stops = P.map(p => { const st = pickOf(p.it), idle = pickOf(clipOf(o, `idle.${p.id}.warm`)), c3 = (x, pt) => { const t = pickOf(clipOf(o, `side.${p.id}.${x.id}.${pt}`)); return t && f(t.file); };
    return { name: p.name, pic: st && f(st.file), idle: idle && f(idle.file), way: st && st.clip && f(st.clip), sides: sidesOf(o, p.id).map(x => ({ name: sideName(x), quick: c3(x, "quick"), away: c3(x, "away"), hold: c3(x, "hold"), back: c3(x, "back") })).filter(x => x.away || x.quick) }; });
  if (!stops.some(s => s.pic)) { MSG = "Generate the stops first."; return draw(); }
  PD = { stops, i: 0 }; $("#pd").hidden = false; pdGo(0, true);
}
function pdGo(i, walk) {
  const s = PD.stops[i], v = $("#pd video"), im = $("#pd img"); PD.i = i;
  const hold = () => { if (s.idle) { im.hidden = true; v.hidden = false; v.loop = true; v.src = s.idle; v.play(); } else { v.pause(); v.hidden = true; im.hidden = false; im.src = s.pic || ""; } PD.moving = false; pdBar(); };
  const next = () => PD && PD.chain && i < PD.stops.length - 1 ? pdGo(i + 1, true) : hold();
  if (walk && s.way) { PD.moving = true; im.hidden = true; v.hidden = false; v.loop = false; v.src = s.way; v.onended = next; v.play(); pdBar(); } else if (PD.chain && i < PD.stops.length - 1) { im.hidden = true; v.hidden = true; im.hidden = false; im.src = s.pic || ""; pdBar(); setTimeout(() => { if (PD && PD.i === i) pdGo(i + 1, true); }, 1500); } else hold();
}
function pdBar() {
  const n = PD.stops.length, i = PD.i;
  $("#pd .pdbar").innerHTML = `<button data-pdgo="${i - 1}" ${i ? "" : "disabled"}>← Back</button>` + PD.stops.map((s, k) => `<button class="${k === i ? "on" : ""}" data-pdjump="${k}">${esc(s.name)}</button>`).join("")
    + `<button data-pdgo="${i + 1}" ${i < n - 1 ? "" : "disabled"}>Next →</button>` + (PD.side ? `<button data-pdback>↩ Back to her</button>` : (PD.stops[i].sides || []).map((x, k) => `<button data-pdside="${k}">👁 ${esc(x.name)}</button>`).join(""))
    + `<span>${PD.moving ? "on the way" : PD.side ? "looking at " + esc(PD.side.name) : PD.stops[i].idle ? "idle loop" : "no idle loop yet: picture"}</span><button data-pdclose>Close</button>`;
}
document.addEventListener("click", ev => {
  const b = ev.target.closest("#pd button"); if (!b || !PD) return; ev.stopPropagation();
  if ("pdclose" in b.dataset) { $("#pd").hidden = true; $("#pd video").pause(); PD = null; return; }
  if (b.dataset.pdjump) { PD.side = null; return pdGo(+b.dataset.pdjump, false); }
  const v = $("#pd video");
  if (b.dataset.pdside) { const x = PD.stops[PD.i].sides[+b.dataset.pdside]; PD.moving = true; v.hidden = false; $("#pd img").hidden = true; v.loop = false;
    if (!x.away && x.quick) { v.src = x.quick; v.onended = () => pdGo(PD.i, false); v.play(); return pdBar(); }      // the quick look: one clip, there and back
    PD.side = x; v.src = x.away;
    v.onended = () => { PD.moving = false; if (x.hold) { v.loop = true; v.src = x.hold; v.play(); } pdBar(); }; v.play(); return pdBar(); }
  if ("pdback" in b.dataset) { const x = PD.side; PD.side = null; if (!x.back) return pdGo(PD.i, false); PD.moving = true; v.loop = false; v.src = x.back; v.onended = () => pdGo(PD.i, false); v.play(); return pdBar(); }
  if (b.dataset.pdgo) { const k = +b.dataset.pdgo; PD.side = null; return pdGo(k, k > PD.i); }
}, true);

function draw(force) { if (!L) return; const c = ctx(); drawTop(); drawHead(c); drawStrip(c); drawBody(c, force); }

// ---- popovers: switch woman / location / date, the card, more
function pop(anchor, html, right) {
  const p = $("#pop"); p.innerHTML = html; p.hidden = false;
  const r = anchor.getBoundingClientRect(), w = p.offsetWidth, hgt = p.offsetHeight;
  let x = right ? r.right - w : r.left, y = r.bottom + 10;
  if (y + hgt > innerHeight - 12) y = r.top - hgt - 10;
  p.style.left = Math.max(12, Math.min(x, innerWidth - w - 12)) + "px"; p.style.top = Math.max(12, y) + "px";
  const i = $("input", p); if (i) i.focus();
}
const closePop = () => { S.del = S.ren = null; $("#pop").hidden = true; };
const SEL = { girls: "girl", places: "place", pairs: "pair" };
function switcher(c, adding) {
  let h = c.list.map(o => S.del === o.id
    ? `<div class="row ask"><span>Delete ${esc(o.name)}?</span><button class="soft" data-delno>Keep</button><button class="danger" data-delyes="${o.id}">Delete</button></div>${S.delErr ? `<div class="hint err">${esc(S.delErr)}</div>` : ""}`
    : S.ren === o.id ? `<div class="row ask"><input type="text" id="rn" value="${esc(o.name)}"><button class="primary" data-renyes="${o.id}">Save</button></div>`
    : `<div class="row"><button class="item ${c.o && o.id === c.o.id ? "on" : ""}" data-sel="${o.id}"><span class="th ${c.kind === "girls" ? "sq" : ""}" style="background-image:url('${thumbOf(c.kind, o)}')"></span>${esc(o.name)}</button>${c.kind === "pairs" ? "" : `<button class="del" data-ren="${o.id}" title="Rename">${I.pen}</button>`}<button class="del bin" data-del="${o.id}" title="Delete this ${NOUN[c.kind]}">${I.trash}</button></div>`).join("");
  if (c.list.length) h += "<hr>";
  if (!adding) h += `<button class="item plain" data-new>${I.plus} New ${c.kind === "pairs" ? "date: a woman at a location" : NOUN[c.kind]}</button>`;
  else if (c.kind !== "pairs") h += `<div class="form"><input type="text" id="nn" placeholder="${c.kind === "girls" ? "Her name" : "Name of the location"}"><button class="primary" data-create>Create</button></div>`;
  else if (!L.girls.length || !L.places.length) h += `<div class="hint">A date needs a woman and a location first.</div>`;
  else h += `<div class="form"><select id="ng">${L.girls.map(g => `<option value="${g.id}">${esc(g.name)}</option>`).join("")}</select><select id="np">${L.places.map(p => `<option value="${p.id}">${esc(p.name)}</option>`).join("")}</select><button class="primary" data-create>Create</button></div>`;
  pop($("#title"), h);
}
function fitMenu(c) {
  const g = c.g, fits = g ? (g.outfits || []).filter(x => !x.removed) : [];
  const pic = x => { const it = x.id ? x : g.sheet, t = pickOf(it); return t ? `<img src="/lf/girls/${g.id}/${t.file}" alt="">` : `<span class="none">No sheet yet</span>`; };
  pop($("[data-fitmenu]"), `<div class="fits">${[{ id: "" }, ...fits].map(x => `<button class="fit ${(c.o.outfit || "") === x.id ? "on" : ""}" data-setfit="${x.id}">${pic(x)}<b>${esc(x.id ? fitName(x) : (fits.find(f => f.pick) ? "Default: her first outfit" : "As on her character sheet"))}</b></button>`).join("")}</div>`, true);
}
function moreMenu(c) {
  let h = `<button class="item plain" data-full>${I.text} See the full prompt</button>`;
  if (!c.clip) h += `<button class="item plain" data-upload="${c.key}">${I.photo} Use my own picture as a take</button>`;
  if (c.kind === "places") h += `<button class="item plain" data-redo title="Three new takes of this clip that start on the same first frame and end on the same last frame, so the stops after it stay as they are">${I.wand} Redo, keeping its first and last frame</button>`;
  if (c.kind === "girls" && !c.fit) h += c.o.ref ? `<button class="item plain" data-noref>${I.trash} Stop using my reference photo</button>` : `<button class="item plain" data-upload="ref">${I.photo} Start from a reference photo</button>`;
  if (c.kind === "girls" && c.fit) h += `<hr><button class="item plain" data-rmoutfit>${I.trash} Remove this outfit</button>`;
  if (c.kind === "girls" && c.photo) h += `<hr><button class="item plain" data-rmphoto>${I.trash} Remove this photo</button>`;
  pop($("[data-more]"), h);
}

// ---- doing
let saveT = null, WRITING = false;
async function writing(btn, fn) {
  if (WRITING) return; WRITING = true; MSG = ""; btn.classList.add("busy"); const ta = $("#prompt"); ta.readOnly = true;
  try { await fn(ta); } catch (e) { toast(e.message); } finally { WRITING = false; btn.classList.remove("busy"); ta.readOnly = false; }
  await refresh();
}
async function savePrompt() {
  clearTimeout(saveT); saveT = null;
  const ta = $("#prompt"); if (!ta || !DOCK) return;
  const [kind, id, keyTab] = DOCK.split("/"), [key, tabRaw] = keyTab.split("|"), tab = (tabRaw || "").replace("+b", "");   // "+b": the beats editor is up
  if (kind === "places" && tab === "look") return api("/api2/set", { kind, id, look: ta.value });
  if (kind === "places" && tab === "ending") return api("/api2/set", { kind, id, ending: ta.value });
  if (kind === "places" && tab === "about") return api("/api2/set", { kind, id, about: ta.value });
  if (kind === "girls" && key === "sheet") return api("/api2/set", { kind, id, look: ta.value });
  await api("/api2/set", { kind, id, key, prompt: ta.value });
}
const set = (c, body) => api("/api2/set", { kind: c.kind, id: c.o.id, ...body });
async function loadParts(c) { if (c.kind !== "places" || !c.o) return; try { PARTS = await api(`/api2/parts?id=${c.o.id}&key=${encodeURIComponent(c.key)}`); } catch { PARTS = {}; } }
async function refresh(force) { try { L = await api("/api2/lib"); } catch { await new Promise(r => setTimeout(r, 300)); L = await api("/api2/lib"); } REV = L.rev; const c = ctx(); if (c.kind === "places" && c.o && PARTS.key !== vkey(c)) { await loadParts(c); PARTS.key = vkey(c); } draw(force); }
async function act(fn) { MSG = ""; try { await fn(); await refresh(); } catch (e) { toast(e.message); draw(); } }
let TT = null;
function toast(m) { let t = $("#toast"); if (!t) { t = document.createElement("div"); t.id = "toast"; document.body.append(t); } t.textContent = m; t.classList.add("show"); clearTimeout(TT); TT = setTimeout(() => t.classList.remove("show"), 7000); }
const go = () => { MSG = ""; keep(); closePop(); PARTS = {}; refresh(true); };
function pickFile(fn) { const f = document.createElement("input"); f.type = "file"; f.accept = "image/*"; f.onchange = () => { const x = f.files[0]; if (!x) return; const r = new FileReader(); r.onload = () => fn(r.result); r.readAsDataURL(x); }; f.click(); }

document.addEventListener("click", ev => {
  const inPop = ev.target.closest("#pop");
  const b = ev.target.closest("button,[data-voice],[data-card],[data-addcard],.frame img,.frame video,[data-take]");
  if (!b) { if (!inPop) closePop(); return; }
  const c = ctx(), D = b.dataset;
  if (b.id === "title") { ev.stopPropagation(); return $("#pop").hidden ? switcher(c) : closePop(); }
  if (b.id === "card") return pop(b, Object.entries(CARD.cards || {}).map(([k, v]) => `<button class="item plain ${k === CARD.name ? "on" : ""}" data-usecard="${k}">${esc(v)}</button>`).join("")
    + (CARD.gate ? `<hr>${CARD.ok ? `<button class="item plain" data-stopcard>Stop my card${CARD.cost ? ` (${CARD.cost}/h, up ${Math.round((CARD.up || 0) / 60)} min)` : ""}</button>` : `<button class="item plain" data-startcard>Start my card</button>`}` : ""), true);
  if ("more" in D) return moreMenu(c);
  if ("fitmenu" in D) return fitMenu(c);
  if ("retime" in D) { const v = viewed(c); return pop(b, `<div class="fits">${[1, 1.1, 1.2, 1.25, 1.5].map(r => `<button class="fit ${(v.rate || 1) === r ? "on" : ""}" data-retimeto="${r}"><b>${r === 1 ? "As made (1x)" : r + "x faster"}</b></button>`).join("")}</div>`, true); }
  if (D.retimeto) { const v = viewed(c); return act(() => api("/api2/retime", { kind: c.kind, id: c.o.id, key: c.key, take: v.id, rate: +D.retimeto })); }
  if ("new" in D) return switcher(c, true);
  if (D.del) { S.del = D.del; S.ren = null; S.delErr = ""; return switcher(c); }
  if (D.ren) { S.ren = D.ren; S.del = null; return switcher(c); }
  if (D.renyes) { const v = ($("#rn") || {}).value || ""; if (!v.trim()) return; return api("/api2/set", { kind: c.kind, id: D.renyes, name: v }).then(() => { closePop(); refresh(true); }); }
  if ("delno" in D) { S.del = null; return switcher(c); }
  if (D.delyes) return api("/api2/delete", { kind: c.kind, id: D.delyes }).then(() => { S.del = null; closePop(); refresh(true); }, e => { S.delErr = e.message; switcher(c); });
  if ("setfit" in D) { closePop(); return act(() => set(c, { outfit: D.setfit })); }
  if (!inPop) closePop();
  if (b.matches(".frame img,.frame video") || "zoom" in D) return openZoom();
  if (D.sec) { savePrompt(); S.sec = D.sec; return go(); }
  if (D.gosec) { savePrompt(); S.sec = D.gosec; S[SEL[D.gosec]] = D.goid; return go(); }
  if (D.sel) { savePrompt(); S[SEL[c.kind]] = D.sel; S.lstop = S.dstop = S.gsel = null; return go(); }
  if (D.hide) return act(() => { delete S.view[vkey(c)]; return set(c, { key: c.key, drop: D.hide }); });
  if (D.use) return act(() => set(c, { key: c.key, pick: D.use }));
  if (D.card !== undefined && !b.closest(".tools")) {
    const card = c.cards.find(x => x.key === D.card); if (!card || card.key === c.key) return; savePrompt();
    if (c.kind === "girls") S.gsel = card.key === "sheet" ? "sheet" : card.key.startsWith("photo:") ? card.key : card.key.slice(7); else if (c.kind === "places") S.lstop = card.id; else S.dstop = card.id;
    if (c.kind === "places") { S.mode[vkey({ ...c, key: card.key })] = "clip"; S.autoplay = true; }   // a stop plays its clip from the start, as under Dates (user, 2026-12-15)
    S.edit = null; return go();
  }
  if ("addcard" in D) return act(async () => { await savePrompt();
    if (c.kind === "girls" && D.addcard === "photo") { await set(c, { add_photo: `Photo ${(c.o.photos || []).length + 1}` }); const o = (await api("/api2/lib")).girls.find(g => g.id === c.o.id); S.gsel = "photo:" + o.photos[o.photos.length - 1].id; }
    else if (c.kind === "girls") { await set(c, { add_outfit: `Outfit ${(c.o.outfits || []).length + 1}` }); const o = (await api("/api2/lib")).girls.find(g => g.id === c.o.id); S.gsel = o.outfits[o.outfits.length - 1].id; }
    else { await set(c, { add_spot: `Stop ${c.cards.length + 1}` }); const o = (await api("/api2/lib")).places.find(p => p.id === c.o.id); S.lstop = o.spots[o.spots.length - 1].id; S.renaming = "spot:" + S.lstop; }
    keep(); });
  if (D.layer) { savePrompt(); S.layer = D.layer; return go(); }
  if (D.side) { savePrompt(); S.side = D.side; return go(); }
  if (D.spart) { savePrompt(); S.spart = D.spart; return go(); }
  if ("beats" in D) { savePrompt(); S.beats = !S.beats; if (S.beats) S.ptab = "action"; return go(); }
  if ("addbeat" in D) { const ta = $("#prompt"), rows = parseBeats(ta.value), last = rows.length ? +rows[rows.length - 1].t || 0 : -2; rows.push({ t: String(Math.min(c.it.secs || 5, last + 2)), x: "" }); ta.value = joinBeats(rows); savePrompt(); drawBox(c, true); const xs = document.querySelectorAll(".beat .bx"); if (xs.length) xs[xs.length - 1].focus(); return; }
  if (D.rmbeat != null) { const ta = $("#prompt"), rows = parseBeats(ta.value); rows.splice(+D.rmbeat, 1); ta.value = joinBeats(rows); savePrompt(); return drawBox(c, true); }
  if (D.sdir) { savePrompt(); S.sdir = D.sdir; return go(); }
  if (D.rdir) { savePrompt(); S.rdir = D.rdir; return go(); }
  if ("redo" in D) { closePop(); return act(async () => { await savePrompt(); await api("/api2/redo", { id: c.o.id, key: c.key, n: 3 }); S.mode[vkey(c)] = "clip"; toast("Three takes on the way, pinned to this stop's first and last frame"); }); }
  if ("photos5" in D) return act(async () => { await savePrompt(); await api("/api2/photos", { id: c.o.id, n: 5 }); toast("Five photos on the way: the cards fill in as the writer and the card finish"); });
  if ("rmphoto" in D) { if (!confirm(`Delete ${c.cards.find(x => x.key === c.key)?.name || "this photo"}? Its pictures stay on disk but leave the page.`)) return; return act(async () => { await set(c, { key: c.key, removed: true }); S.gsel = "sheet"; keep(); }); }
  if ("addside" in D) { ev.stopPropagation(); return pop(b, `<div class="form"><div class="hint">What does she look at here?</div><input type="text" id="sidewhat" placeholder="a painting on the wall, the city below, the band on stage"><button class="primary" data-sidego>Add</button></div>`); }
  if ("sidego" in D) { const what = ($("#sidewhat") || {}).value || ""; if (!what.trim()) return; closePop();
    return act(async () => { await set(c, { add_side: { place: c.stop.id, what: what.trim() } }); const o = (await api("/api2/lib")).pairs.find(x => x.id === c.o.id); const L2 = sidesOf(o, c.stop.id); S.side = L2[L2.length - 1].id; S.spart = "quick"; keep(); }); }
  if ("rmside" in D) { if (!confirm(`Remove the sidelook "${c.side.what}"?`)) return; return act(async () => { await set(c, { rm_side: { place: c.stop.id, id: c.side.id } }); S.side = null; }); }
  if (D.pose) { savePrompt(); S.pose = D.pose; return go(); }
  if (D.mode) { S.mode[vkey(c)] = D.mode; S.edit = null; return draw(); }
  if (D.ptab) { savePrompt(); S.ptab = D.ptab; return go(); }
  if (D.secs) return act(async () => { await savePrompt(); await set(c, { key: c.key, secs: +D.secs }); DOCK = null; });
  if (D.best) return act(async () => { await savePrompt(); await set(c, { key: c.key, best: D.best === "1" }); DOCK = null; });
  if (D.shot || D.side || D.pace) return act(async () => { await savePrompt(); await set(c, { key: c.key, ...(D.shot ? { shot: D.shot } : D.side ? { side: D.side === "any" ? "" : D.side } : { pace: D.pace }) }); DOCK = null; });
  if (D.rename) { closePop(); S.renaming = D.rename; return draw(); }
  if ("move" in D) return act(async () => { await savePrompt(); await set(c, { key: c.key, move: +D.move }); if (c.key === "plate" && +D.move === 1 && c.cards[1]) S.lstop = c.cards[1].id; else if (c.i === 1 && +D.move === -1) S.lstop = "plate"; keep(); });
  if (D.rmcard) { if (!confirm(`Remove the stop "${c.cards[c.i].name}"?`)) return; return act(async () => { await set(c, { key: c.key, removed: true }); S.lstop = "plate"; keep(); }); }
  if ("rmoutfit" in D) return act(async () => { await set(c, { key: c.key, removed: true }); S.gsel = "sheet"; keep(); });
  if ("allstop" in D) return act(async () => {
    await savePrompt(); let no = 0, first = "";
    for (const k of wantedAt(c, c.stop, c.last)) { if (["done", "busy"].includes(status(c, k))) continue;
      try { if (isStop(k)) await api("/api2/makeall", { id: c.o.id, from: k }); else await api("/api2/make", { kind: "pairs", id: c.o.id, key: k, n: 1 }); } catch (e) { no++; first = first || e.message; } }
    if (no) setTimeout(() => { MSG = `${no} could not start yet: ${first}. Run this again when the others are done.`; draw(); }, 50);
  });
  if ("redofrom" in D) return act(async () => { const r = await api("/api2/makeall", { id: c.o.id, from: c.stop.key }); if (r.skipped && r.skipped.length) MSG = r.skipped[0]; });
  if ("playdate" in D) return playDate(c.o);
  if ("playchain" in D) { const stops = c.cards.map(card => { const t = pickOf(card.it); return { name: card.name, way: t && isVid(t) ? `/lf/places/${c.o.id}/${t.file}` : null, pic: card.it.end ? `/lf/places/${c.o.id}/${card.it.end}` : t ? thumb(c, t) : null }; });
    if (!stops.some(x => x.way || x.pic)) return toast("No clips chosen yet."); PD = { stops, i: 0, chain: true }; $("#pd").hidden = false; return pdGo(0, true); }
  if ("closesheet" in D) return $("#sheet").hidden = true;
  if (D.usecard) return api("/api/card", { use: D.usecard, look: 1 }).then(() => { CARD.name = D.usecard; closePop(); loadCard(); });
  if ("stopcard" in D) { if (!confirm("Stop your card? Running jobs are lost; starting it again takes a few minutes.")) return; closePop(); return api("/api/card", { stop: 1 }).then(loadCard); }
  if ("startcard" in D) { closePop(); toast("Starting your card: a few minutes."); return api("/api/card", {}).then(loadCard); }
  if ("create" in D) return act(async () => {
    const o = await api("/api2/new", c.kind === "pairs" ? { kind: "pairs", girl: $("#ng").value, place: $("#np").value } : { kind: c.kind, name: $("#nn").value });
    S[SEL[c.kind]] = o.id; S.lstop = S.dstop = S.gsel = null; keep(); closePop();
  });
  if ("full" in D) { closePop(); return savePrompt().then(() => api(`/api2/prompt?kind=${c.kind}&id=${c.o.id}&key=${encodeURIComponent(c.key)}`)).then(r => { $("#sheet pre").textContent = r.built || "Not ready yet: " + r.missing + "."; $("#sheet").hidden = false; }); }
  const pk = () => ({ id: c.o.id, key: c.key });
  if (D.fr) return stepFrame(D.fr);
  if ("rate" in D) { S.rate = { 1: 1.1, 1.1: 1.2, 1.2: 1 }[S.rate] || 1.1; keep(); const v = $("#vid"); if (v) v.playbackRate = S.rate; b.textContent = S.rate + "x"; b.classList.toggle("on", S.rate > 1); return; }
  if ("loop" in D) { S.loop = S.loop === false; keep(); const v = $("#vid"); if (v) v.loop = S.loop; b.classList.toggle("on", S.loop); return; }
  if ("rfreset" in D) { RF = { z: 1, x: .5, y: .5 }; return applyRF(); }
  if (D.endfrom) { const vd = $("#vid"); if (!vd) return; vd.pause(); const at = vd.currentTime, crop = cropRF();
    return act(async () => { await api("/api2/end", { ...pk(), take: D.endfrom, at, crop }); S.mode[vkey(c)] = "end"; }); }
  if ("endup" in D) return pickFile(data => act(async () => { await api("/api2/end", { ...pk(), data }); S.mode[vkey(c)] = "end"; }));
  if ("endcrop" in D) { const crop = cropRF(); if (!crop) { MSG = "Drag the picture or use Zoom first, then apply the framing."; return draw(); } return act(() => api("/api2/end", { ...pk(), crop })); }
  if ("endclear" in D) return act(async () => { await api("/api2/end", { ...pk(), clear: true }); S.mode[vkey(c)] = "clip"; });
  if ("endfix" in D) return act(() => api("/api2/end", { ...pk(), fix: "" }));
  if ("endfixgo" in D) { const what = $("#editwhat").value.trim(); if (!what) return $("#editwhat").focus(); S.edit = null; return act(() => api("/api2/end", { ...pk(), fix: what })); }
  if (D.edit) { S.edit = D.edit; draw(); const i = $("#editwhat"); if (i) i.focus(); return; }
  if (D.take) { S.view[vkey(c)] = D.take; S.autoplay = true; if (c.kind === "places") S.mode[vkey(c)] = "clip"; const t = takes(c.it).find(t => t.id === D.take), ta = $("#prompt");
    if (t && typeof t.text === "string" && ta && S.ptab === "action" && ta.value !== t.text) { ta.value = t.text; savePrompt(); } return draw(); }
  if (D.use) return act(() => set(c, { key: c.key, pick: D.use }));
  if (D.upload) { closePop(); const f = $("#file"); f.dataset.key = D.upload; f.value = ""; return f.click(); }
  if ("noref" in D) { closePop(); return act(() => set(c, { no_ref: true })); }
  if ("fix" in D) return writing(b, async ta => { await savePrompt(); ta.value = (await api("/api2/fix", { id: c.o.id, key: c.key })).prompt; });
  if ("dice" in D) {
    const local = () => c.kind === "girls" ? (c.fit ? RANDOM.outfit() : c.photo ? RANDOM.photo() : RANDOM.girls()) : c.kind === "places" ? (S.ptab === "action" ? RANDOM.action() : "") : c.clip ? (c.layer === "state" ? (c.sdir === "back" ? RANDOM.change() : RANDOM.state(c.pose)) : c.layer === "react" ? RANDOM.react(c.rdir) : c.layer === "side" ? RANDOM.side(c) : RANDOM[c.layer]()) : "";
    if (c.kind === "pairs" || (c.kind === "places" && S.ptab !== "action")) { const w = local(); if (!w) return; $("#prompt").value = w; return savePrompt(); }
    return writing(b, async ta => { try { ta.value = (await api("/api2/idea", { kind: c.kind, id: c.o.id, key: c.key })).idea; } catch { ta.value = local(); } await savePrompt(); });
  }
  if (D.make) return act(async () => { await savePrompt(); await set(c, { key: c.key, clear_error: true }); delete S.view[vkey(c)]; if (c.kind === "places") S.mode[vkey(c)] = "clip"; S.follow = { k: vkey(c), n: takes(c.it).length }; await api("/api2/make", { kind: c.kind, id: c.o.id, key: c.key, n: +D.make }); });
  if ("dicef" in D) return act(() => set(c, { person: { [D.dicef]: RANDOM.person()[D.dicef] } }));
  if ("dicep" in D) return act(() => set(c, { person: RANDOM.person() }));
  if (D.play) { const a = new Audio("/api/voice_sample?voice=" + encodeURIComponent(D.play)); if (window.AUD) window.AUD.pause(); window.AUD = a; a.play().catch(() => {}); }
  if (D.voice || D.play) return act(() => set(c, { voice: D.voice || D.play }));
});
document.addEventListener("dblclick", ev => { const n = ev.target.closest(".card .name"); if (n && S.sec === "places") { S.renaming = n.closest(".card").dataset.card; draw(); } });
function endRename(t, saveIt) {
  const key = S.renaming; if (!key) return; S.renaming = null; const c = ctx();
  if (saveIt && t.value.trim()) act(() => api("/api2/set", { kind: c.kind, id: c.o.id, key, spot_name: t.value })); else draw();
}
document.addEventListener("focusout", ev => { if (ev.target.id === "rename") endRename(ev.target, true); });
document.addEventListener("input", ev => {
  const t = ev.target, c = ctx();
  if (t.id === "prompt") { clearTimeout(saveT); saveT = setTimeout(savePrompt, 600); }
  if (t.closest && t.closest(".beat")) { beatsToText(); clearTimeout(saveT); saveT = setTimeout(savePrompt, 600); }
  if (t.id === "rfz") { RF.z = +t.value; applyRF(); }
  if (t.dataset.p) { clearTimeout(t._t); t._t = setTimeout(() => set(c, { person: { [t.dataset.p]: t.value } }), 500); }
});
document.addEventListener("change", ev => {
  const t = ev.target, c = ctx();
  if (t.id === "file" && t.files[0]) return act(() => api(`/api2/upload?kind=${c.kind}&id=${c.o.id}&key=${encodeURIComponent(t.dataset.key)}`, t.files[0]));
});
// reorder the stops of a location by dragging a card onto another
let DRAG = null;
document.addEventListener("dragstart", ev => { const k = ev.target.closest && ev.target.closest("[data-card]"); if (!k || S.sec !== "places") return; DRAG = k.dataset.card; k.classList.add("drag"); ev.dataTransfer.effectAllowed = "move"; });
document.addEventListener("dragover", ev => { const k = ev.target.closest && ev.target.closest("[data-card]"); if (!k || !DRAG) return; ev.preventDefault(); $$(".card.over").forEach(x => x.classList.remove("over")); k.classList.add("over"); });
document.addEventListener("dragend", () => { $$(".card.drag,.card.over").forEach(x => x.classList.remove("drag", "over")); DRAG = null; });
document.addEventListener("drop", ev => {
  const k = ev.target.closest && ev.target.closest("[data-card]"); if (!k || !DRAG) return; ev.preventDefault(); const c = ctx(), from = c.cards.findIndex(x => x.key === DRAG), to = c.cards.findIndex(x => x.key === k.dataset.card); DRAG = null;
  if (from < 0 || to < 0 || from === to) return;
  act(async () => { const dir = to > from ? 1 : -1; for (let i = from; i !== to; i += dir) await set(c, { key: c.cards[from].key, move: dir }); S.lstop = c.cards[from].id; keep(); });    // one step at a time, as the server moves
});

// ---- full screen and keys
function openZoom() {
  const c = ctx(), t = c.o && c.it && viewed(c); if (!t) return;
  const z = $("#zoom"), zi = $("#zoom img"), zv = $("#zoom video"), file = c.kind === "pairs" && !c.clip && t.clip ? `/lf/pairs/${c.o.id}/${t.clip}` : src(c, t, true), vid = file.endsWith(".mp4");
  z.hidden = false; zi.hidden = vid; zv.hidden = !vid;
  if (vid) { zv.src = file; zv.play(); $(".zinfo").textContent = `Take ${takes(c.it).indexOf(t) + 1} of ${takes(c.it).length}  ·  space: play or pause  ·  , and . one frame  ·  ← → other takes  ·  Esc`; return; }
  zi.src = file; $(".zinfo").textContent = `Take ${takes(c.it).indexOf(t) + 1} of ${takes(c.it).length}  ·  ← → other takes  ·  Esc`;
}
const shut = () => { $("#zoom").hidden = true; $("#zoom video").pause(); };
$("#zoom").addEventListener("click", ev => { if (ev.target.tagName !== "VIDEO") shut(); });
document.addEventListener("keydown", ev => {
  const t = ev.target;
  if (t.id === "rename") { if (ev.key === "Enter") t.blur(); if (ev.key === "Escape") endRename(t, false); return; }
  if (t.id === "nn" && ev.key === "Enter") return $("[data-create]").click();
  if (t.id === "sidewhat" && ev.key === "Enter") return $("[data-sidego]").click();
  if (t.id === "rn" && ev.key === "Enter") return $("[data-renyes]").click();
  if (t.id === "editwhat" && ev.key === "Enter") return $("[data-endfixgo]").click();
  if (t.id === "editwhat" && ev.key === "Escape") { S.edit = null; return draw(); }
  if (t.id === "prompt" && ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) return $('[data-make="1"]').click();
  if (ev.key === "Escape") { closePop(); $("#sheet").hidden = true; shut(); return; }
  const zv = $("#zoom video");
  if (!$("#zoom").hidden && !zv.hidden) {
    if (ev.key === " ") { ev.preventDefault(); return zv.paused ? zv.play() : zv.pause(); }
    if (ev.key === "," || ev.key === ".") { zv.pause(); zv.currentTime = Math.max(0, zv.currentTime + (ev.key === "," ? -1 : 1) / FPS); return; }
  }
  if (t.matches("input,textarea,select")) return;
  if (RUL && $("#vid")) {
    if (ev.key === " ") { ev.preventDefault(); return stepFrame("play"); }
    if (ev.key === ",") return stepFrame(-1); if (ev.key === ".") return stepFrame(1);
    if (ev.key === "Home") return stepFrame("first"); if (ev.key === "End") return stepFrame("last");
  }
  const c = ctx();
  if ((ev.key === "ArrowLeft" || ev.key === "ArrowRight") && c.o && c.it) {
    const T = takes(c.it), v = viewed(c); if (!v) return;
    const n = T[(T.indexOf(v) + (ev.key === "ArrowLeft" ? -1 : 1) + T.length) % T.length]; S.view[vkey(c)] = n.id; draw(); if (!$("#zoom").hidden) openZoom();
  }
  if (ev.key === "f" && $("#zoom").hidden) openZoom();
});

// ---- staying current
async function loadCard() { try { const s = await api("/api/card"); CARD.ok = s.ok && !s.error; CARD.gate = !!s.gate; CARD.cost = s.cost_per_hr ? "$" + s.cost_per_hr : ""; CARD.up = s.uptime_s; } catch { CARD.ok = false; } if (L) drawTop(); }
async function tick() {
  try {
    const r = await api("/api2/rev"); const had = JOBS.length; JOBS = r.jobs; CARD.name = r.card; CARD.cards = r.cards;
    if (r.rev !== REV) await refresh(); else if (had || JOBS.length) { const c = ctx(); if (c.o) { drawStrip(c); drawAbove(c); drawStage(c); drawUnder(c); drawTakes(c); } }
  } catch { /* the server is restarting */ }
  setTimeout(tick, 1000);
}
(async () => {
  VOICES = await api("/api/voices").catch(() => []);
  const r = await api("/api2/rev"); CARD.name = r.card; CARD.cards = r.cards; JOBS = r.jobs;
  await refresh(true); loadCard(); api("/api/card", { look: 1 }).then(loadCard).catch(() => {}); tick();   // look only: a gate card is started by the first job or the menu
})();
