"use strict";
// Date Director page. One object S holds what the server sent; every board is drawn from it. The server is the only writer.
const $ = (q, el = document) => el.querySelector(q), $$ = (q, el = document) => [...el.querySelectorAll(q)];
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const STAGES = [["cast", "Cast"], ["script", "Script"], ["stills", "Stills"], ["motion", "Motion"], ["lines", "Lines"], ["endings", "Endings"], ["play", "Play"]];
const POSES = ["cold", "neutral", "warm", "flirty"];
const S = { dates: [], id: localStorage.ddDate || null, date: null, plan: null, by: {}, rev: 0, stage: localStorage.ddStage || "cast", sel: null, view: {},
            jobs: [], card: null, cardName: "", cards: {}, paused: false, openStop: null, voices: [], dirty: false };

async function api(path, body, raw) {
  const r = await fetch(path, body === undefined ? {} : { method: "POST", body: raw ? body : JSON.stringify(body) });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) { toast(j.error || "That did not work"); throw new Error(j.error || r.status); }
  return j;
}
let toastT; function toast(t) { const e = $("#toast"); e.textContent = t; e.classList.add("on"); clearTimeout(toastT); toastT = setTimeout(() => e.classList.remove("on"), 3800); }
const furl = t => t && t.file ? `/f/${S.id}/${t.file}` : null;
const slot = id => S.by[id];
const pick = sd => sd && sd.takes.find(t => t.id === sd.pick && t.file);
const stopName = id => (S.date.stops.find(s => s.id === id) || {}).name || "";
const jobOf = id => S.jobs.find(j => j.date === S.id && j.slot === id && (j.status === "running" || j.status === "queued"));
const state = sd => { const j = jobOf(sd.id); return j ? j.status : sd.status; };
const STATE_WORD = { done: "", stale: "made from an older picture", failed: "failed", running: "rendering", queued: "in line", empty: "not made", blocked: "waiting" };

// ---------- loading
async function loadDates() { S.dates = await api("/api/dates"); if (!S.dates.find(d => d.id === S.id)) S.id = S.dates[0] ? S.dates[0].id : null; }
async function loadDate() {
  if (!S.id) { S.date = null; return draw(); }
  const v = await api(`/api/date/${S.id}`);
  S.date = v.date; S.plan = v.plan; S.rev = v.rev; S.by = {}; for (const s of v.plan.slots) S.by[s.id] = s;
  localStorage.ddDate = S.id; draw();
}
async function tick() {
  try {
    const st = await api("/api/state"); const busy = JSON.stringify(st.jobs) !== JSON.stringify(S.jobs);
    S.jobs = st.jobs; S.cardName = st.card; S.cards = st.cards; S.paused = st.paused;
    if (st.rev !== S.rev && S.id) await loadDate(); else if (busy) draw();
    drawTop();
  } catch (e) { /* server away: keep the page as it is */ }
  setTimeout(tick, 1000);
}
async function loadCard() { try { S.card = await api("/api/card"); } catch (e) { S.card = null; } drawTop(); }

// ---------- top bar
function counts(stage) {
  const xs = S.plan ? S.plan.slots.filter(s => s.stage === stage) : []; return [xs.filter(s => s.status === "done").length, xs.length];
}
function drawTop() {
  $("#dateName").textContent = S.date ? S.date.title : "Choose a date";
  $("#stages").innerHTML = STAGES.map(([k, n]) => {
    let sub = "", bar = "", full = false;
    if (S.plan && k !== "play" && k !== "script") { const [a, b] = counts(k); sub = `${a} / ${b}`; full = b > 0 && a === b; bar = `<span class="bar"><i style="width:${b ? 100 * a / b : 0}%"></i></span>`; }
    if (S.plan && k === "script") sub = S.plan.rows.length ? `${S.date.stops.length} stops` : "no script";
    if (k === "play") sub = "try it";
    return `<button class="stage ${S.stage === k ? "on" : ""} ${full ? "full" : ""}" data-stage="${k}"><b>${n}</b><small>${sub}</small>${bar}</button>`;
  }).join("");
  const live = S.jobs.filter(j => j.status === "running" || j.status === "queued");
  $("#queueBtn").classList.toggle("busy", live.length > 0 && !S.paused);
  $("#queueTxt").textContent = S.paused ? `Paused (${live.length})` : live.length ? `${live.length} rendering` : "Idle";
  const c = S.card, eng = c ? Object.values(c.engines) : [];
  $("#cardBtn .dot").className = "dot " + (!c ? "" : !c.ok ? "bad" : eng.every(e => e.ok) ? "ok" : "warn");
  $("#cardTxt").textContent = S.cards[S.cardName] || "Card";
  if ($("#queuePop").classList.contains("open")) drawQueue();
}
function drawQueue() {
  const live = S.jobs.filter(j => j.status === "running" || j.status === "queued"), old = S.jobs.filter(j => j.status === "done" || j.status === "failed").slice(-8).reverse();
  $("#queuePop").innerHTML = `<div class="row" style="padding:4px 6px"><button class="btn small" data-act="pause">${S.paused ? "Resume" : "Pause"}</button>
    <button class="btn small" data-act="cancelall" ${live.some(j => j.status === "queued") ? "" : "disabled"}>Clear the line</button></div>` +
    (live.length ? "<h4>Now</h4>" + live.map(j => `<div class="item"><i class="st ${j.status}"></i><span class="t">${esc(j.label)}</span><small>${j.status === "running" ? (j.progress != null ? Math.round(j.progress) + "%" : "rendering") : "in line"}</small></div>`).join("") : "<h4>Nothing rendering</h4>") +
    (old.length ? "<h4>Just finished</h4>" + old.map(j => `<button class="item" data-go="${esc(j.slot)}"><i class="st ${j.status}"></i><span class="t" title="${esc(j.error || "")}">${esc(j.label)}</span><small>${j.status === "failed" ? "failed" : j.secs + " s"}</small></button>`).join("") : "");
}
function drawCardPop() {
  const c = S.card;
  $("#cardPop").innerHTML = "<h4>Render on</h4>" + Object.entries(S.cards).map(([k, n]) => `<button class="item ${k === S.cardName ? "on" : ""}" data-card="${k}"><span class="t">${esc(n)}</span></button>`).join("") +
    (c ? "<h4>Engines</h4>" + Object.entries(c.engines).map(([k, e]) => `<div class="item"><i class="dot ${e.ok ? "ok" : "bad"}"></i><span class="t">${esc(e.label)}</span>${!e.ok && e.can_start ? `<button class="btn small" data-start="${k}">Start</button>` : `<small>${e.ok ? "ready" : "off"}</small>`}</div>`).join("") : "") +
    (c && c.error ? `<div class="warnbox bad">${esc(c.error)}</div>` : "") + `<div style="padding:6px"><button class="btn small" data-act="connect">Connect again</button></div>`;
}
function drawDatePop() {
  $("#datePop").innerHTML = "<h4>Dates</h4>" + S.dates.map(d => `<button class="item ${d.id === S.id ? "on" : ""}" data-date="${d.id}"><span class="t">${esc(d.title)}</span><small>${esc(d.made || "")}</small></button>`).join("") +
    `<div style="padding:6px"><button class="btn small go" data-act="newdate">New date</button></div>`;
}

// ---------- pieces of the boards
function thumb(sd) {
  const t = pick(sd);
  if (sd.kind === "image") return furl(t);
  const d = sd.deps || {}; return furl(pick(slot(d.first || d.last)));
}
function tile(sd, label, extra = "") {
  if (!sd) return `<div class="tile none"><div class="shot"></div><div class="cap"><span class="t">${label || ""}</span></div></div>`;
  const st = state(sd), th = thumb(sd), n = sd.takes.length, vid = sd.kind !== "image" && pick(sd);
  return `<button class="tile ${st} ${S.sel === sd.id ? "sel" : ""}" data-slot="${esc(sd.id)}" ${vid ? `data-vid="${furl(pick(sd))}"` : ""}>
    <div class="shot" ${th ? `style="background-image:url('${th}')"` : ""}>${th && (sd.kind === "image" || vid) ? "" : `<span>${sd.status === "blocked" ? "waiting for its still" : st === "running" ? "rendering" : st === "queued" ? "in line" : "not made"}</span>`}
      ${extra}${n > 1 ? `<span class="takes-n">${n} takes</span>` : ""}</div>
    <div class="cap"><i class="st ${st}" title="${STATE_WORD[st] || ""}"></i><span class="t">${label}</span></div></button>`;
}
const poseTag = p => `<span class="pose ${p}">${p}</span>`;
function headBar(title, text, stage, more = "") {
  const xs = S.plan.slots.filter(s => s.stage === stage), ready = xs.filter(s => ["empty", "failed", "stale"].includes(s.status) && !jobOf(s.id)), wait = xs.filter(s => s.status === "blocked").length;
  return `<div class="head"><div><h1>${title}</h1><p>${text}</p></div><div class="grow"></div>${more}
    ${stage ? `<button class="btn go" data-act="batch" data-stage="${stage}" ${ready.length ? "" : "disabled"}>Render ${ready.length} ready${wait ? `, ${wait} waiting` : ""}</button>` : ""}</div>`;
}
const field = (path, label, val, rows = 0, hint = "") => `<label class="f"><span>${label}${hint ? ` <em>${hint}</em>` : ""}</span>${rows ? `<textarea rows="${rows}" data-f="${path}">${esc(val)}</textarea>` : `<input type="text" data-f="${path}" value="${esc(val)}">`}</label>`;

// ---------- boards
function boardCast() {
  const d = S.date, c = slot("cast"), sh = slot("sheet");
  const takes = c.takes.map(t => `<button class="tile ${c.pick === t.id ? "sel" : ""}" data-slot="cast" data-take="${t.id}"><div class="shot" style="background-image:url('${furl(t)}')"></div>
      <div class="cap"><i class="st ${c.pick === t.id ? "done" : ""}"></i><span class="t">${c.pick === t.id ? "Chosen" : "Candidate"} ${t.id.slice(1)}</span><span class="badge">${esc(t.engine || "")}</span></div></button>`).join("");
  const grid = x => x.takes.map(t => `<button class="tile ${x.pick === t.id ? "sel" : ""}" data-slot="${x.id}" data-take="${t.id}" data-big="1"><div class="shot ${x.id === "sheet" ? "sheetshot" : ""}" style="background-image:url('${furl(t)}')"></div>
      <div class="cap"><i class="st ${x.pick === t.id ? "done" : ""}"></i><span class="t">${x.pick === t.id ? "In use" : "Take"} ${t.id.slice(1)}</span><span class="badge">${esc(t.engine || "")}</span></div></button>`).join("") +
      [...Array(S.jobs.filter(j => j.slot === x.id && j.date === S.id && ["queued", "running"].includes(j.status)).length)].map(() => `<div class="tile running"><div class="shot"><span>rendering</span></div><div class="cap"><i class="st running"></i><span class="t">New take</span></div></div>`).join("");
  const voices = `<div class="voices">${S.voices.map(v => `<div class="vrow ${v === d.voice ? "on" : ""}"><button class="vplay" data-sample="${esc(v)}" title="Hear this voice">▶</button><button class="vname" data-voice="${esc(v)}">${esc(v.replace(/_F_\d+$/, "").replace(/_/g, " · "))}</button>${v === d.voice ? '<span class="badge">her voice</span>' : ""}</div>`).join("")}</div>`;
  return headBar("Cast", "Who she is and where the date happens. Pick one picture of her in the place: every other picture of the date is made from it.", null) +
    `<div class="cols"><div>
      <div class="card"><h3>Her</h3>${field("woman.name", "Name", d.woman.name)}${field("woman.look", "Her look, for pictures", d.woman.look, 4, "skin, face, hair, clothes, jewellery")}
        ${field("woman.short", "Her look, short, for clips", d.woman.short, 2, "starts with “the …”")}
        <label class="f"><span>Voice <em>press ▶ to hear one, click a name to choose it</em></span></label>${voices}</div>
      <div class="card"><h3>The place</h3>${field("place.name", "Name", d.place.name)}${field("place.look", "The place, for pictures", d.place.look, 4, "room, light, colours, what is far behind")}
        ${field("place.short", "The place, short, for clips", d.place.short, 2)}${field("place.sound", "Room sound", d.place.sound)}
        <label class="f"><span>They mostly</span><span class="seg"><button data-seat="0" class="${d.place.seated ? "" : "on"}">walk around</button><button data-seat="1" class="${d.place.seated ? "on" : ""}">stay seated</button></span></label></div>
    </div><div>
      <div class="row"><h2 style="margin:0">Her, in the place</h2><span class="fit"><button class="btn small" data-act="upload" data-slot="cast">Use my own picture</button>
        <button class="btn small go" data-act="render" data-slot="cast" data-n="4">Make 4 candidates</button></span></div>
      <div class="tiles big" style="margin-top:12px">${grid(c) || `<div class="note">No picture yet. Describe her and the place, then make candidates, or bring your own picture.</div>`}
</div>
      <div class="row" style="margin-top:26px"><div><h2 style="margin:0">Character sheet</h2><div class="note">Her from every side. It keeps her the same woman in each new picture. Make takes until one is right, then put it in use.</div></div>
        <span class="fit"><button class="btn small" data-act="upload" data-slot="sheet">Use my own</button> <button class="btn small go" data-act="render" data-slot="sheet" data-n="1" ${pick(c) ? "" : "disabled"}>Make ${sh.takes.length ? "another" : "a sheet"}</button> <button class="btn small" data-act="render" data-slot="sheet" data-n="3" ${pick(c) ? "" : "disabled"}>3 takes</button></span></div>
      <div class="tiles big" style="margin-top:12px">${grid(sh) || `<div class="note">No sheet yet${pick(c) ? "" : ": choose her picture first"}.</div>`}</div>
    </div></div>`;
}
function boardScript() {
  const d = S.date, rows = S.plan.rows, n = {}; for (const r of rows) n[r.stop] = (n[r.stop] || 0) + (r.say.length ? 1 : 0);
  const stops = d.stops.map((s, i) => `<div class="card stopcard ${S.openStop === s.id ? "open" : ""}" data-stop="${s.id}"><header data-openstop="${s.id}"><span class="n">${i + 1}</span><h3>${esc(s.name) || "Stop"}</h3><span class="sum">${n[s.id] || 0} lines</span></header>
    <div class="body">${field(`stops.${i}.name`, "Name", s.name)}
      ${i ? `<label class="f"><span>How they get here</span><span class="seg"><button data-move="${i}:walk" class="${s.move.kind !== "time" ? "on" : ""}">she walks him over</button><button data-move="${i}:time" class="${s.move.kind === "time" ? "on" : ""}">time passes</button></span></label>
        ${field(`stops.${i}.move.how`, s.move.kind === "time" ? "What marks the jump" : "The walk, in words", s.move.how, 2, "always onward, never back the way they came")}` : ""}
      ${field(`stops.${i}.look`, "What is around her, for pictures", s.look, 3)}${field(`stops.${i}.short`, "Where she is, short, for clips", s.short, 2, "“standing beside …”")}
      ${field(`stops.${i}.framing`, "Framing", s.framing, 2, "close works best: her face must stay square to the lens")}
      ${field(`stops.${i}.posture`, "Her posture, for pictures", s.posture, 2)}${field(`stops.${i}.posture_video`, "Her posture, short, for clips", s.posture_video)}
      ${i ? `<div style="margin-top:12px"><button class="btn small quiet" data-act="delstop" data-i="${i}">Remove this stop</button></div>` : ""}</div></div>`).join("");
  let cur = null, ix = Object.fromEntries(d.stops.map((s, i) => [s.id, i]));
  const list = rows.map(r => {
    let h = "";
    if (r.stop !== cur) { cur = r.stop; h = `<div class="stopmark"><span class="n">${ix[cur] + 1}</span>${esc(stopName(cur))}<small>${ix[cur] ? (d.stops[ix[cur]].move.kind === "time" ? "after a jump in time" : "after a walk") : "the date starts here"}</small>${ix[cur] ? `<button class="btn small quiet" data-act="delstop" data-i="${ix[cur]}">Remove this stop</button>` : ""}</div>`; }
    if (!r.say.length && !r.choices.length) return h;
    return h + `<div class="srow"><button class="g" title="A new stop starts at this line" data-newstop="${esc(r.node)}">+</button><div><div class="say">${r.say.map(esc).join(" ") || "<span class='note'>(she waits)</span>"}${r.end ? ` <span class="badge">${r.end === "success" ? "win" : r.end === "fail" ? "loss" : "warm goodbye"}</span>` : ""}</div>
      ${r.choices.map((c, i) => `<div class="ch"><b>${"ABC"[i] || i + 1}</b>${esc(c.text)}${c.effects ? ` <span class="badge">${Object.values(c.effects).map(v => (v > 0 ? "+" : "") + v).join(" ")}</span>` : c.tone ? ` <span class="badge">${esc(c.tone)}</span>` : ""}</div>`).join("")}</div></div>`;
  }).join("");
  return headBar("Script", "Her lines and his choices, and where in the place each part happens. A stop is a place at a time; the move to it is a walk or a jump in time. Point at a line and press + to start a new stop there.", null,
    `<button class="btn" data-act="tree">${rows.length ? "Replace the script" : "Bring in a script"}</button>`) +
    `<div class="script"><div><h2 style="margin-top:0">Stops</h2>${stops}</div><div><h2 style="margin-top:0">${esc(S.plan.title || "Script")}</h2>
      ${rows.length ? list : `<div class="note">No script yet. Bring in a tree file (ConverseTree export, or the one-number format the Elena date uses).</div>`}</div></div>`;
}
function boardStills() {
  const d = S.date; let h = `<div class="matrix"><div></div>${POSES.map(p => `<div class="colh pose ${p}">${p}</div>`).join("")}`;
  d.stops.forEach((s, i) => {
    if (i) h += `<div class="movesep">${s.move.kind === "time" ? "time passes" : "she walks him on"}</div>`;
    h += `<div class="stopname">${i + 1}. ${esc(s.name)}<small>${(S.plan.poses_at[s.id] || []).length} poses used here</small></div>` + POSES.map(p => tile(slot(`still/${s.id}/${p}`), p === "neutral" ? "neutral, made first" : p)).join("");
  });
  return headBar("Stills", "One still of her per stop and pose. The neutral one comes first at each stop and sets the composition; the other poses are made from it. Only the poses the script can reach are asked for.", "stills") + h + "</div>";
}
function boardMotion() {
  const d = S.date; let h = "";
  d.stops.forEach((s, i) => {
    const of = sub => S.plan.slots.filter(x => x.sub === sub && x.stop === s.id);
    if (i) { const w = of("walk"); h += `<div class="movebar"><div class="lbl">${s.move.kind === "time" ? "Time passes" : "She walks him on"}: one clip per pose she can be in, same pose at both ends</div><div class="tiles">${w.map(x => tile(x, poseTag(x.pose))).join("") || '<span class="note">No lines lead here yet.</span>'}</div></div>`; }
    const idle = of("idle"), ch = of("change"), re = of("react");
    h += `<div class="stopblock"><header><span class="n">${i + 1}</span><h3>${esc(s.name)}</h3></header>
      <h2>Idle loops</h2><div class="tiles">${idle.map(x => tile(x, poseTag(x.pose))).join("")}</div>
      ${ch.length ? `<h2>Pose changes</h2><div class="tiles">${ch.map(x => tile(x, `${poseTag(x.pose)} to ${poseTag(x.to)}`)).join("")}</div>` : ""}
      ${re.length ? `<h2>Reactions</h2><div class="tiles">${re.map(x => tile(x, `${esc(x.mood)} <span class="note">in</span> ${poseTag(x.pose)}`)).join("")}</div>` : ""}</div>`;
  });
  return headBar("Motion", "Everything silent: the loop she waits in, her changes of pose, her reactions to his choices, and the moves between stops. Every clip starts and ends on a still, so they join without a cut.", "motion") + h;
}
function boardLines() {
  const d = S.date; let h = "";
  d.stops.forEach((s, i) => {
    const vs = S.plan.slots.filter(x => x.sub === "voice" && x.stop === s.id);
    if (!vs.length) return;
    h += `<div class="stopblock"><header><span class="n">${i + 1}</span><h3>${esc(s.name)}</h3><span class="note">${vs.length} lines</span></header>` + vs.map(v => {
      const clips = S.plan.slots.filter(x => x.sub === "line" && x.deps.audio === v.id);
      const chip = (x, lab) => `<button class="chip ${state(x)} ${S.sel === x.id ? "sel" : ""}" data-slot="${esc(x.id)}"><i class="st ${state(x)}"></i>${lab}</button>`;
      return `<div class="lrow"><div class="txt">${esc(v.text)}</div><div class="chips">${chip(v, "voice")}${clips.map(x => chip(x, poseTag(x.pose))).join("")}</div></div>`;
    }).join("") + "</div>";
  });
  return headBar("Lines", "Her voice for each line, then one talking clip for each pose she can say it in. Make and hear the voices first; the clips wait for them.", "lines") +
    (h || `<div class="note">No script yet: bring one in on the Script page.</div>`);
}
function boardEndings() {
  const xs = S.plan.slots.filter(s => s.stage === "endings"), g = sub => xs.filter(s => s.sub === sub);
  const sec = (t, note, a) => a.length ? `<h2>${t}</h2><p class="note" style="margin:-4px 0 10px">${note}</p><div class="tiles big">${a.map(x => tile(x, `${esc(stopName(x.stop))}, ${poseTag(x.pose)}`)).join("")}</div>` : "";
  return headBar("Endings", "How the date opens and the ways it can close. Each ending starts on the still she is in when it happens.", "endings") +
    sec("Intro", "He arrives; the clip ends on her first still.", g("intro")) + sec("Win", "The night goes on. This is the opening shot; the full montage is cut in the endings tool.", g("win")) +
    sec("Warm goodbye", "A good evening that ends at the door.", g("goodbye")) + sec("Loss", "She ends the night. One per stop where she can turn cold.", g("loss"));
}

// ---------- inspector
function inspector() {
  const el = $("#inspector"), sd = slot(S.sel);
  if (!sd || S.stage === "script" || S.stage === "play") { el.hidden = true; return; }
  el.hidden = false;
  const st = state(sd), last = sd.takes[sd.takes.length - 1], vt = (S.view[sd.id] === "new" ? last : sd.takes.find(t => t.id === S.view[sd.id])) || pick(sd) || last, u = furl(vt);
  const title = { cast: "Her, in the place", sheet: "Character sheet", still: `Still: ${stopName(sd.stop)}, ${sd.pose}`, idle: `Idle loop: ${stopName(sd.stop)}, ${sd.pose}`,
    change: `Pose change: ${sd.pose} to ${sd.to}, ${stopName(sd.stop)}`, react: `Reaction: ${sd.mood}, ${sd.pose}, ${stopName(sd.stop)}`, walk: `Move: ${sd.label}, ${sd.pose}`,
    voice: "Her voice", line: `Talking clip, ${sd.pose}`, intro: "Intro", win: "Win", goodbye: "Warm goodbye", loss: `Loss at ${stopName(sd.stop)}` }[sd.sub] || sd.label;
  const prev = !u ? `<div class="preview"><span>${st === "running" ? "rendering…" : st === "queued" ? "in line" : sd.status === "blocked" ? "waiting for the pictures it is made from" : "not made yet"}</span></div>`
    : sd.kind === "image" ? `<div class="preview ${sd.sub === "sheet" ? "sheet" : ""}"><img src="${u}"><button class="bigbtn" data-act="big">Big view</button></div>`
    : sd.kind === "voice" ? `<div class="preview audio"><audio controls src="${u}"></audio></div>` : `<div class="preview"><video src="${u}" controls loop autoplay ${sd.kind === "talk" ? "" : "muted"} playsinline></video><button class="bigbtn" data-act="big">Big view</button></div>`;
  const th = t => sd.kind === "image" ? furl(t) : thumb(sd);
  const strip = sd.takes.length > 1 ? `<div class="strip">${sd.takes.map(t => `<button class="tk ${vt && vt.id === t.id ? "view" : ""} ${sd.pick === t.id ? "pick" : ""}" data-viewtake="${t.id}"><div class="shot" ${th(t) ? `style="background-image:url('${th(t)}')"` : ""}></div><b>${t.id.slice(1)}</b></button>`).join("")}</div>` : "";
  const deps = sd.deps || {}, from = [["first", "starts on"], ["last", "ends on"], ["audio", "her voice"]].filter(([k]) => deps[k]).map(([k, n]) => [deps[k], n]).concat((deps.refs || []).map((r, i) => [r, i ? "who she is" : "made from"]));
  const uniq = from.filter(([id], i) => from.findIndex(x => x[0] === id) === i);
  const hasNote = "note_default" in sd, engines = S.card ? Object.entries(S.card.engines) : [];
  el.innerHTML = `<div class="ihead"><h3>${esc(title)}</h3><button class="x" data-act="close" title="Close">×</button></div>
    ${sd.text ? `<p style="margin:0 0 10px">“${esc(sd.text)}”</p>` : ""}${prev}
    ${vt ? `<div class="meta">Take ${vt.id.slice(1)}${vt.engine ? " · " + esc(vt.engine) : ""}${vt.secs ? " · " + vt.secs + " s" : ""}${vt.seed != null ? " · seed " + vt.seed : ""}${vt.made ? " · " + esc(vt.made) : ""}</div>` : ""}
    ${strip}
    ${sd.status === "stale" ? `<div class="warnbox">A picture this was made from has changed since. Retake it so it joins cleanly.</div>` : ""}
    ${sd.error && st !== "running" && st !== "queued" ? `<div class="warnbox bad">The last render failed: ${esc(sd.error)}</div>` : ""}
    <div class="acts">${vt && vt.id !== sd.pick ? `<button class="btn go" data-act="use" data-take="${vt.id}">Use this take</button>` : ""}
      <button class="btn ${vt && vt.id !== sd.pick ? "" : "go"}" data-act="render" data-slot="${esc(sd.id)}" data-n="1" ${sd.status === "blocked" ? "disabled" : ""}>${sd.takes.length ? "Retake" : "Render"}</button>
      <button class="btn" data-act="render" data-slot="${esc(sd.id)}" data-n="3" ${sd.status === "blocked" ? "disabled" : ""}>3 takes</button>
      ${sd.kind === "image" ? `<button class="btn quiet" data-act="upload" data-slot="${esc(sd.id)}">My own picture</button>` : ""}
      ${vt && sd.takes.length > 1 ? `<button class="btn quiet" data-act="drop" data-take="${vt.id}">Hide take</button>` : ""}</div>
    ${hasNote ? `<label class="f"><span>Direction <em>what happens in this clip; empty = the usual</em></span><textarea rows="3" data-note placeholder="${esc(sd.note_default)}">${esc(sd.note)}</textarea></label>` : ""}
    ${uniq.length ? `<h2>Made from</h2><div class="from">${uniq.map(([id, n]) => { const x = slot(id), t = x && (x.kind === "image" ? furl(pick(x)) : null); return `<button data-slot="${esc(id)}" data-jump="1"><div class="shot" ${t ? `style="background-image:url('${t}')"` : ""}>${t ? "" : x && x.kind === "voice" ? "voice" : "missing"}</div><small>${n}</small></button>`; }).join("")}</div>` : ""}
    <details id="more"><summary>Prompt and engine</summary>
      ${sd.kind !== "image" && sd.kind !== "voice" || sd.kind === "image" ? `<label class="f"><span>Engine</span><select data-engine>${engines.filter(([k, e]) => true).map(([k, e]) => `<option value="${k}" ${k === sd.engine ? "selected" : ""}>${esc(e.label)}</option>`).join("")}</select></label>` : ""}
      ${sd.frames ? `<label class="f"><span>Length</span><select data-frames>${[56, 73, 90, 124, 175, 226].map(n => `<option value="${n}" ${n === sd.frames ? "selected" : ""}>${(n / 24).toFixed(1)} s</option>`).join("")}</select></label>` : ""}
      ${sd.kind !== "voice" ? `<textarea data-prompt spellcheck="false" placeholder="loading…"></textarea><div class="row" style="margin-top:8px"><span class="note" id="pnote"></span><button class="btn small fit" data-act="psave">Keep my wording</button><button class="btn small quiet fit" data-act="preset">Back to the built one</button></div>` : ""}
    </details>`;
  if (S.moreOpen) { $("#more").open = true; loadPrompt(sd); }
  $("#more").addEventListener("toggle", e => { S.moreOpen = e.target.open; if (S.moreOpen) loadPrompt(sd); });
}
async function loadPrompt(sd) {
  const ta = $("[data-prompt]"); if (!ta) return;
  const p = await api(`/api/prompt?date=${S.id}&slot=${encodeURIComponent(sd.id)}`);
  if (S.sel !== sd.id || document.activeElement === ta) return;
  ta.value = p.own || p.built; ta.dataset.built = p.built; $("#pnote").textContent = p.own ? "Your own wording is in use." : "Built from the date's descriptions.";
}

// ---------- play
const P = { on: false, token: 0, miss: 0 };
function boardPlay() {
  if (!S.plan.walk) return headBar("Play", "Bring in a script first.", null);
  return headBar("Play", "The date as it stands, with the takes in use. A piece that is not made yet shows as its still with a note, so the flow can be tried at any point.", null,
    `<button class="btn go" data-act="playstart">${P.on ? "Start again" : "Start the date"}</button>`) +
    `<div class="stagewrap"><div class="screen" id="screen"><div class="pic" id="ppic"></div><video id="pvid" playsinline></video><video id="pidle" playsinline loop muted></video>
      <div class="hud"><span id="pwhere"></span><span id="pmeter"></span><span class="miss" id="pmiss"></span></div><div class="sub" id="psub"></div><div class="choices" id="pch"></div></div></div>`;
}
function playClip(id, text) {
  const sd = slot(id), t = pick(sd), my = P.token, v = $("#pvid"), idle = $("#pidle");
  $("#psub").textContent = text || "";
  return new Promise(res => {
    const done = () => { if (v) { v.onended = v.onerror = null; } res(); };
    if (!v || my !== P.token) return res();
    if (!t) {
      if (id) { P.miss++; $("#pmiss").textContent = `${P.miss} missing so far · now: ${sd ? sd.sub : id}`; }
      idle.classList.remove("on"); v.classList.remove("on"); return setTimeout(done, text ? Math.min(6000, 900 + text.length * 45) : 900);
    }
    v.src = furl(t); v.muted = false; v.onended = done; v.onerror = done;
    v.onplaying = () => { v.classList.add("on"); idle.classList.remove("on"); };
    v.play().catch(done);
  });
}
function showStill(stop, pose) {
  const u = furl(pick(slot(`still/${stop}/${pose}`))); $("#ppic").style.backgroundImage = u ? `url('${u}')` : "none";
  $("#pwhere").textContent = `${stopName(stop)} · ${pose}`;
}
function showIdle(stop, pose) {
  const t = pick(slot(`idle/${stop}/${pose}`)), idle = $("#pidle"), v = $("#pvid"); showStill(stop, pose);
  if (t) { idle.src = furl(t); idle.onplaying = () => { idle.classList.add("on"); v.classList.remove("on"); }; idle.play().catch(() => {}); } else { v.classList.remove("on"); idle.classList.remove("on"); }
}
async function playDate() {
  const W = S.plan.walk, my = ++P.token; P.on = true; P.miss = 0; draw();
  let tid = Object.values(W.entry)[0], T = W.turns[tid], stop = T.stop0, pose = T.pose;
  const alive = () => my === P.token && S.stage === "play";
  showStill(stop, pose); await playClip("intro"); if (!alive()) return;
  for (;;) {
    T = W.turns[tid]; $("#pch").innerHTML = "";
    $("#pmeter").textContent = Object.entries(T.meters).map(([k, v]) => `${k} ${v}`).join(" · ");
    for (const s of T.steps) {
      if (!s.line) continue;
      if (s.stop !== stop) { await playClip(`walk/${stop}_${s.stop}/${pose}`); if (!alive()) return; stop = s.stop; showStill(stop, pose); }
      for (const mv of s.move) { const [a, b] = mv.split(">"); await playClip(`change/${stop}/${a}_${b}`); if (!alive()) return; pose = b; showStill(stop, pose); }
      pose = s.pose; showStill(stop, pose);
      for (const k of s.keys) { await playClip(`line/${k}`, slot(`line/${k}`) ? slot(`line/${k}`).text : ""); if (!alive()) return; }
    }
    $("#psub").textContent = "";
    if (T.end) {
      const name = { success: "win", neutral: "goodbye", fail: "loss" }[T.end] || T.end;
      await playClip(`end/${name}/${stop}/${pose}`); if (!alive()) return;
      $("#screen").insertAdjacentHTML("beforeend", `<div class="endcard">${esc(T.outcome || name)}</div>`); P.on = false; return;
    }
    showIdle(stop, pose);
    const c = await new Promise(res => {
      $("#pch").innerHTML = T.choices.map((c, i) => `<button data-i="${i}">${esc(c.text)}</button>`).join("");
      $("#pch").onclick = e => { const b = e.target.closest("button"); if (b) res(T.choices[+b.dataset.i]); };
    });
    if (!alive()) return; $("#pch").innerHTML = "";
    if (c.move.length) { for (const mv of c.move) { const [a, b] = mv.split(">"); await playClip(`change/${stop}/${a}_${b}`); if (!alive()) return; pose = b; showStill(stop, pose); } }
    else { await playClip(`react/${stop}/${c.pose}/${c.reaction}`); if (!alive()) return; }
    tid = c.next;
  }
}

// ---------- big viewer: one take at full size; arrows step through the takes, comma and full stop step one frame
function viewer() {
  const el = $("#viewer"), sd = S.big && slot(S.big);
  if (!sd || !sd.takes.length) { el.hidden = true; el.innerHTML = ""; S.bigKey = null; return; }
  const vt = sd.takes.find(t => t.id === S.view[sd.id]) || (S.view[sd.id] === "new" ? sd.takes[sd.takes.length - 1] : pick(sd)) || sd.takes[sd.takes.length - 1];
  const key = JSON.stringify([sd.id, vt.id, sd.pick, sd.takes.length, jobOf(sd.id) ? 1 : 0]);
  if (key === S.bigKey) return; S.bigKey = key; el.hidden = false;
  const u = furl(vt), th = t => sd.kind === "image" ? furl(t) : thumb(sd);
  const name = sd.sub === "sheet" ? "Character sheet" : sd.sub === "cast" ? "Her, in the place" : `${stopName(sd.stop)} · ${sd.sub}${sd.pose ? " · " + sd.pose : ""}${sd.to ? " to " + sd.to : ""}${sd.mood ? " · " + sd.mood : ""}`;
  el.innerHTML = `<div class="vtop"><b>${esc(name)}</b><span class="note">Take ${vt.id.slice(1)} of ${sd.takes.length}${vt.engine ? " · " + esc(vt.engine) : ""}${vt.seed != null ? " · seed " + vt.seed : ""}${sd.pick === vt.id ? " · in use" : ""}${sd.kind === "image" && sd.sub !== "sheet" ? (vt.big ? " · full size 3040 x 1280" : " · 1216 x 512, enlarged") : ""}</span>
      <span class="grow"></span><span class="note">${sd.kind === "image" ? "← → takes · Esc closes" : "← → takes · , . one frame · space plays · Esc closes"}</span><button class="x" data-act="bigclose">×</button></div>
    <div class="vmain">${sd.kind === "image" ? `<img src="${vt.big ? `/f/${S.id}/${vt.big}` : u}">` : sd.kind === "voice" ? `<audio controls autoplay src="${u}"></audio>` : `<video id="bigvid" src="${u}" controls loop autoplay ${sd.kind === "talk" ? "" : "muted"} playsinline></video>`}</div>
    <div class="vbot"><div class="strip">${sd.takes.map(t => `<button class="tk ${vt.id === t.id ? "view" : ""} ${sd.pick === t.id ? "pick" : ""}" data-viewtake="${t.id}" data-in="${esc(sd.id)}"><div class="shot" ${th(t) ? `style="background-image:url('${th(t)}')"` : ""}></div><b>${t.id.slice(1)}</b></button>`).join("")}</div>
      <span class="grow"></span>${jobOf(sd.id) ? '<span class="note">rendering a new take…</span>' : ""}
      ${vt.id !== sd.pick ? `<button class="btn go" data-act="use" data-slot="${esc(sd.id)}" data-take="${vt.id}">Use this take</button>` : ""}
      <button class="btn" data-act="render" data-slot="${esc(sd.id)}" data-n="1" ${sd.status === "blocked" ? "disabled" : ""}>Retake</button></div>`;
}
document.addEventListener("keydown", e => {
  if (!S.big || /INPUT|TEXTAREA|SELECT/.test(e.target.tagName)) return;
  const sd = slot(S.big), v = $("#bigvid");
  if (e.key === "Escape") { S.big = null; return viewer(); }
  if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
    const cur = $("#viewer .tk.view"), all = $$("#viewer .tk"), i = all.indexOf(cur) + (e.key === "ArrowRight" ? 1 : -1);
    if (all[i]) { S.view[sd.id] = all[i].dataset.viewtake; S.inspKey = null; draw(); } e.preventDefault();
  }
  if (v && (e.key === "," || e.key === ".")) { v.pause(); v.currentTime = Math.max(0, v.currentTime + (e.key === "." ? 1 : -1) / 24); }
  if (v && e.key === " ") { v.paused ? v.play() : v.pause(); e.preventDefault(); }
});

// ---------- drawing
function draw() {
  drawTop(); viewer();
  const b = $("#board");
  if (!S.date) { b.innerHTML = `<div class="emptystate"><h1>Direct a date</h1><p>From the choice of the woman and the place, through every stop, to the endings.</p><button class="btn go" data-act="newdate">New date</button></div>`; $("#inspector").hidden = true; return; }
  const a = document.activeElement;
  if (a && b.contains(a) && /INPUT|TEXTAREA|SELECT/.test(a.tagName)) { S.dirty = true; } else if (!(S.stage === "play" && P.on && $("#screen"))) {
    const y = b.scrollTop;
    b.innerHTML = { cast: boardCast, script: boardScript, stills: boardStills, motion: boardMotion, lines: boardLines, endings: boardEndings, play: boardPlay }[S.stage]();
    b.scrollTop = y; S.dirty = false;
  }
  const i = $("#inspector"), ia = document.activeElement;
  if (!(ia && i.contains(ia) && /INPUT|TEXTAREA|SELECT/.test(ia.tagName))) {
    const key = JSON.stringify([S.sel, slot(S.sel), S.view[S.sel], jobOf(S.sel || "") || 0, S.stage, S.card && Object.keys(S.card.engines)]);
    if (key !== S.inspKey) { S.inspKey = key; inspector(); }
  }
}
function select(id, take) { S.sel = id; if (take) S.view[id] = take; S.inspKey = null; draw(); }
function setPath(o, path, v) { const ks = path.split("."); for (const k of ks.slice(0, -1)) o = o[k]; o[ks[ks.length - 1]] = v; }

// ---------- events
document.addEventListener("click", async e => {
  const t = e.target, pb = t.closest("[data-pop]");
  if (pb) { const p = $("#" + pb.dataset.pop), was = p.classList.contains("open"); $$(".pop").forEach(x => x.classList.remove("open")); if (!was) { p.classList.add("open"); const r = pb.getBoundingClientRect(); if (!p.classList.contains("right")) p.style.left = r.left + "px"; ({ datePop: drawDatePop, queuePop: drawQueue, cardPop: () => { drawCardPop(); loadCard().then(drawCardPop); } })[pb.dataset.pop](); } return; }
  if (!t.closest(".pop")) $$(".pop").forEach(x => x.classList.remove("open"));
  const q = s => t.closest(s);
  let el;
  if ((el = q("[data-stage]")) && el.classList.contains("stage")) { S.stage = localStorage.ddStage = el.dataset.stage; P.token++; P.on = false; S.inspKey = null; $("#board").scrollTop = 0; return draw(); }
  if (el = q("[data-date]")) { S.id = el.dataset.date; S.sel = null; $$(".pop").forEach(x => x.classList.remove("open")); return loadDate(); }
  if (el = q("[data-card]")) { await api("/api/card", { use: el.dataset.card }); await loadCard(); return drawCardPop(); }
  if (el = q("[data-start]")) { el.disabled = true; el.textContent = "Starting…"; try { await api("/api/card", { start: el.dataset.start }); } catch (x) { } await loadCard(); return drawCardPop(); }
  if (el = q("[data-go]")) { const sd = slot(el.dataset.go); if (sd) { S.stage = sd.stage; select(sd.id); } return; }
  if (el = q("[data-viewtake]")) { if (el.dataset.in) { S.view[el.dataset.in] = el.dataset.viewtake; S.inspKey = null; return draw(); } return select(S.sel, el.dataset.viewtake); }
  if (el = q("[data-sample]")) {
    const a = S.audio || (S.audio = new Audio()), v = el.dataset.sample;
    if (S.playing === v && !a.paused) { a.pause(); el.textContent = "▶"; return; }
    $$(".vplay").forEach(b => b.textContent = "▶"); el.textContent = "…"; S.playing = v;
    const r = await fetch(`/api/voice_sample?voice=${encodeURIComponent(v)}`);
    if (!r.ok) { el.textContent = "▶"; return toast((await r.json().catch(() => ({}))).error || "No sample"); }
    if (S.playing !== v) return;
    a.src = URL.createObjectURL(await r.blob()); a.onended = () => { $$(".vplay").forEach(b => b.textContent = "▶"); }; a.play(); el.textContent = "■"; return;
  }
  if (el = q("[data-voice]")) { S.date.voice = el.dataset.voice; await api(`/api/date/${S.id}/meta`, { voice: el.dataset.voice }); return draw(); }
  if (el = q("[data-seat]")) { await api(`/api/date/${S.id}/meta`, { place: { seated: el.dataset.seat === "1" } }); return; }
  if (el = q("[data-move]")) { const [i, k] = el.dataset.move.split(":"); S.date.stops[i].move.kind = k; return api(`/api/date/${S.id}/meta`, { stops: S.date.stops }); }
  if (el = q("[data-openstop]")) { S.openStop = S.openStop === el.dataset.openstop ? null : el.dataset.openstop; return draw(); }
  if (el = q("[data-newstop]")) {
    const row = S.plan.rows.find(r => r.node === el.dataset.newstop), stops = S.date.stops, i = stops.findIndex(s => s.id === row.stop);
    if (stops.some(s => s.first === row.node)) return toast("A stop already starts at this line");
    const prev = stops[i]; const ns = { id: "", name: "New stop", first: row.node, move: { kind: S.date.place.seated ? "time" : "walk", how: "" }, look: "", short: "", framing: prev.framing, posture: prev.posture, posture_video: prev.posture_video };
    const ord = S.plan.rows.map(r => r.node), pos = s => s.first ? ord.indexOf(s.first) : -1;
    stops.push(ns); stops.sort((a, b) => pos(a) - pos(b));
    await api(`/api/date/${S.id}/meta`, { stops }); await loadDate(); S.openStop = S.date.stops.find(s => s.first === row.node).id; return draw();
  }
  if (el = q("[data-slot]")) { if (el.dataset.act) { /* handled below */ } else { const sd = slot(el.dataset.slot); if (el.dataset.big) { select(el.dataset.slot, el.dataset.take); S.big = el.dataset.slot; return draw(); } if (el.dataset.jump && sd) S.stage = sd.stage === "cast" ? "cast" : sd.stage; return select(el.dataset.slot, el.dataset.take); } }
  if (!(el = q("[data-act]"))) return;
  const act = el.dataset.act, sid = el.dataset.slot || S.sel;
  if (act === "big") { S.big = S.sel; return draw(); }
  if (act === "bigclose") { S.big = null; return viewer(); }
  if (act === "close") { S.sel = null; S.inspKey = null; return draw(); }
  if (act === "newdate") { const title = prompt("Name of the new date"); if (!title) return; const d = await api("/api/dates", { title }); await loadDates(); S.id = d.id; S.stage = "cast"; S.sel = null; $$(".pop").forEach(x => x.classList.remove("open")); return loadDate(); }
  if (act === "render") { await api(`/api/date/${S.id}/render`, { slots: [sid], n: +el.dataset.n || 1 }); S.view[sid] = "new"; return tickNow(); }
  if (act === "batch") {
    const xs = S.plan.slots.filter(s => s.stage === el.dataset.stage && ["empty", "failed", "stale"].includes(s.status) && !jobOf(s.id));
    if (xs.length > 40 && !confirm(`Render ${xs.length} pieces on ${S.cards[S.cardName]}?`)) return;
    await api(`/api/date/${S.id}/render`, { slots: xs.map(s => s.id), n: 1 }); return tickNow();
  }
  if (act === "use") { await api(`/api/date/${S.id}/slot`, { slot: sid, pick: el.dataset.take }); delete S.view[sid]; return; }
  if (act === "drop") { await api(`/api/date/${S.id}/slot`, { slot: sid, drop: el.dataset.take }); delete S.view[sid]; return; }
  if (act === "upload" || act === "tree") { const f = $("#filePick"); f.value = ""; f.accept = act === "tree" ? ".json" : "image/*"; f.dataset.what = act; f.dataset.slot = sid || ""; return f.click(); }
  if (act === "psave") { await api(`/api/date/${S.id}/slot`, { slot: sid, prompt: $("[data-prompt]").value }); $("#pnote").textContent = "Your own wording is in use."; return toast("Kept. The next take uses your wording."); }
  if (act === "preset") { await api(`/api/date/${S.id}/slot`, { slot: sid, prompt: "" }); return loadPrompt(slot(sid)); }
  if (act === "delstop") { const i = +el.dataset.i; if (!confirm(`Remove the stop “${S.date.stops[i].name}”? Its lines go back to the stop before it. Pictures already made for it stay on disk but are no longer used.`)) return; S.date.stops.splice(i, 1); return api(`/api/date/${S.id}/meta`, { stops: S.date.stops }); }
  if (act === "pause") return api("/api/jobs", { paused: !S.paused }).then(tickNow);
  if (act === "cancelall") return api("/api/jobs", { cancel: "all" }).then(tickNow);
  if (act === "connect") { await api("/api/card", {}); await loadCard(); return drawCardPop(); }
  if (act === "playstart") return playDate();
});
async function tickNow() { const st = await api("/api/state"); S.jobs = st.jobs; if (st.rev !== S.rev) await loadDate(); else draw(); }
document.addEventListener("dblclick", e => { const t = e.target.closest(".tile[data-slot], .chip[data-slot]"); if (t && pick(slot(t.dataset.slot))) { S.sel = t.dataset.slot; S.big = t.dataset.slot; S.inspKey = null; draw(); } });
document.addEventListener("change", async e => {
  const t = e.target;
  if (t.id === "filePick" && t.files[0]) {
    if (t.dataset.what === "tree") { let j; try { j = JSON.parse(await t.files[0].text()); } catch (x) { return toast("That file is not JSON"); } await api(`/api/date/${S.id}/tree`, j); toast("Script loaded"); return loadDate(); }
    await api(`/api/date/${S.id}/upload?slot=${encodeURIComponent(t.dataset.slot)}`, t.files[0], true); return loadDate();
  }
  if (t.dataset.f) {
    const path = t.dataset.f;
    if (path.startsWith("stops.")) { setPath(S.date, path, t.value); await api(`/api/date/${S.id}/meta`, { stops: S.date.stops }); }
    else if (path === "voice") await api(`/api/date/${S.id}/meta`, { voice: t.value });
    else { const [a, b] = path.split("."); await api(`/api/date/${S.id}/meta`, { [a]: { [b]: t.value } }); }
  }
  if ("note" in t.dataset) await api(`/api/date/${S.id}/slot`, { slot: S.sel, note: t.value });
  if ("engine" in t.dataset) await api(`/api/date/${S.id}/slot`, { slot: S.sel, engine: t.value });
  if ("frames" in t.dataset) await api(`/api/date/${S.id}/slot`, { slot: S.sel, frames: +t.value });
});
document.addEventListener("focusout", () => setTimeout(() => { if (S.dirty) draw(); }, 50));
// a clip tile plays while the pointer is on it
document.addEventListener("mouseover", e => {
  const t = e.target.closest(".tile[data-vid]"); if (!t || t.querySelector("video")) return;
  const v = document.createElement("video"); v.src = t.dataset.vid; v.muted = true; v.loop = true; v.playsInline = true; t.querySelector(".shot").prepend(v); v.play().catch(() => {});
  t.addEventListener("mouseleave", () => v.remove(), { once: true });
});

(async function () {
  await loadDates(); S.voices = await api("/api/voices").catch(() => []); await loadDate(); api("/api/card", {}).then(c => { S.card = c; drawTop(); }).catch(() => {}); setInterval(loadCard, 15000); tick();
})();
