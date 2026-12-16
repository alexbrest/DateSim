"""jobs.py: the render queue. One worker: the card renders one piece at a time. A finished job becomes a take of its slot; the first
good take of a slot is picked at once (the user can pick another later). Nothing is overwritten: every take keeps its own file."""
import shutil, tempfile, threading, time, traceback
from pathlib import Path
from . import store, plan, prompts, card

Q, LOCK, WAKE = [], threading.RLock(), threading.Event()
STATE = {"card": store.CFG["card"], "n": 0, "paused": False}
EXT = {"image": "png", "video": "mp4", "talk": "mp4", "voice": "wav"}
ENGINE_KIND = {"image": "image", "voice": "voice", "video": "video", "talk": "video"}


def public():
    with LOCK:
        return [{k: j.get(k) for k in ("id", "date", "slot", "label", "status", "error", "progress", "t0", "secs", "kind")} for j in Q[-200:]]


def add(did, slots, n=1, seed=None):
    d = store.load(did); P = plan.build(d)["slots"]; out = []
    with LOCK:
        for sid in slots:
            sd = P.get(sid)
            if not sd: continue
            for i in range(n):
                STATE["n"] += 1
                used = len(d["slots"].get(sid, {}).get("takes", [])) + sum(1 for j in Q if j["slot"] == sid and j["date"] == did and j["status"] in ("queued", "running"))
                j = {"id": f"j{STATE['n']}", "date": did, "slot": sid, "label": label(d, sd), "status": "queued", "seed": seed if seed is not None and n == 1 else used + 1,
                     "kind": sd["kind"], "t0": None, "secs": None}
                Q.append(j); out.append(j["id"])
    store.bump(); WAKE.set()
    return out


def label(d, sd):
    st = next((s["name"] for s in d["stops"] if s["id"] == sd.get("stop")), "")
    what = {"cast": "Cast picture", "sheet": "Character sheet", "still": f"Still, {sd.get('pose')}", "idle": f"Idle, {sd.get('pose')}",
            "change": f"Pose change {sd.get('pose')} to {sd.get('to')}", "react": f"Reaction {sd.get('mood')} ({sd.get('pose')})",
            "walk": f"Move {sd.get('label')} ({sd.get('pose')})", "voice": "Voice: " + sd.get("label", "")[:40], "line": f"Line ({sd.get('pose')}): " + sd.get("label", "")[:40]}
    t = what.get(sd["sub"], sd.get("label", sd["sub"]))
    return f"{st}: {t}" if st and sd["sub"] not in ("cast", "sheet", "walk") else t


def cancel(jid=None):
    with LOCK:
        for j in Q:
            if j["status"] == "queued" and (jid is None or j["id"] == jid): j["status"] = "cancelled"
    store.bump()


def dep_bytes(d, sid):
    t = store.picked(d, sid)
    if not t: raise RuntimeError(f"needs {sid} first")
    return store.take_path(d["id"], t["file"]).read_bytes(), t["id"]


def run(j):
    d = store.load(j["date"]); P = plan.build(d)["slots"]; sd = P.get(j["slot"])
    if not sd: raise RuntimeError("this piece is no longer part of the date")
    s = d["slots"].get(sd["id"], {}); C = card.get(STATE["card"]); deps, used = sd.get("deps", {}), {}
    eng = s.get("engine") or sd.get("engine") or store.CFG["engine_defaults"].get(ENGINE_KIND[sd["kind"]])
    job = {"label": j["label"], "seed": j["seed"], "sub": sd["sub"], "engine": eng}

    def take(key):
        b, tid = dep_bytes(d, deps[key]); used[deps[key]] = tid; return b

    tmp = Path(tempfile.mkdtemp(prefix="dd_"))
    try:
        if sd["kind"] == "image":
            job["refs"] = []
            for r in deps.get("refs", []):
                b, tid = dep_bytes(d, r); used[r] = tid; job["refs"].append(b)
            job["prompt"] = prompts.build(d, sd)
            data, info = C.image(job)
        elif sd["kind"] == "voice":
            job.update(text=sd["text"], voice=d.get("voice")); job["prompt"] = sd["text"]
            data, info = C.voice(job)
        else:
            frames = s.get("frames") or sd.get("frames") or 124
            if deps.get("audio"):
                job["audio"] = take("audio"); x, sr = card.wav_read(job["audio"]); frames = plan.grid(len(x) / sr + 0.1)
            if deps.get("first"): job["first"] = take("first")
            if deps.get("last"): job["last"] = take("last")
            job["frames"] = frames; job["prompt"] = prompts.build(d, sd, frames); j["job"] = job
            data, info = C.video(job, tmp)
            info["frames"] = frames
    finally:
        j.pop("job", None)
        shutil.rmtree(tmp, ignore_errors=True)
    with store.LOCK:
        d = store.load(j["date"]); s = store.slot(d, sd["id"])
        s.pop("last_error", None)
        tid = f"t{len(s['takes']) + 1}"; rel = f"{sd['id'].replace('/', '__')}/{tid}.{EXT[sd['kind']]}"
        f = store.take_path(d["id"], rel); f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(data)
        big = info.pop("big_bytes", None)
        if big:
            info["big"] = rel[:-4] + "_big.png"; store.take_path(d["id"], info["big"]).write_bytes(big)
        s["takes"].append({"id": tid, "file": rel, "seed": j["seed"], "prompt": job["prompt"], "deps": used, "made": time.strftime("%Y-%m-%d %H:%M"),
                           "secs": round(time.time() - j["t0"], 1), "card": STATE["card"], **info})
        cur = store.picked(d, sd["id"])                 # a real render replaces a placeholder at once; otherwise the user picks
        if not cur or plan.status(d, {**sd}) == "stale" or (cur.get("card") == "mock" and STATE["card"] != "mock"): s["pick"] = tid
        adopt(d)
        store.save(d)


def adopt(d):
    """the cast picture IS the first stop's neutral still: when it has none yet, the picked cast picture is taken over as its first take"""
    c = store.picked(d, "cast"); sid = f"still/{d['stops'][0]['id']}/neutral"; s = store.slot(d, sid)
    if not c or any(t.get("from_cast") == c["id"] for t in s["takes"]): return
    if s["takes"] and not all(t.get("from_cast") for t in s["takes"]): return
    tid = f"t{len(s['takes']) + 1}"; rel = f"{sid.replace('/', '__')}/{tid}.png"
    f = store.take_path(d["id"], rel); f.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(store.take_path(d["id"], c["file"]), f)
    s["takes"].append({"id": tid, "file": rel, "from_cast": c["id"], "deps": {"cast": c["id"]}, "made": time.strftime("%Y-%m-%d %H:%M"), "engine": "cast picture"})
    s["pick"] = tid


def worker():
    while True:
        WAKE.wait(1.0); WAKE.clear()
        while True:
            with LOCK:
                j = None if STATE["paused"] else next((x for x in Q if x["status"] == "queued"), None)
                if j: j["status"], j["t0"] = "running", time.time()
            if not j: break
            store.bump()
            try:
                run(j); j["status"] = "done"
            except Exception as e:                       # a failed render must never stop the queue
                j["status"], j["error"] = "failed", str(e)[:300]
                if not isinstance(e, RuntimeError): traceback.print_exc()
                try:
                    with store.LOCK:
                        d = store.load(j["date"]); store.slot(d, j["slot"])["last_error"] = j["error"]; store.save(d)
                except Exception: pass
            j["secs"] = round(time.time() - j["t0"], 1); store.bump()


def progress():
    with LOCK:
        for j in Q:
            if j["status"] == "running" and j.get("job"): j["progress"] = j["job"].get("progress")


threading.Thread(target=worker, daemon=True).start()
