"""Date Director: one page to direct a whole date, from the choice of the woman and the place to the endings.
  python director\\server.py [--port 8820] [--card mock|tela]        http://127.0.0.1:8820
Serves only director\\web and the dates' own files (director\\data). The rest of the project is never served.
Data: director\\data\\dates\\<id>\\date.json + files\\ (every take keeps its file; nothing is deleted from here)."""
import json, mimetypes, re, shutil, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dd import store, plan, prompts, card, jobs, lib  # noqa: E402

WEB = store.ROOT / "web"


def date_view(did):
    d = store.load(did); P = plan.view(d)
    for sd in P["slots"]:
        sd["takes"] = [{k: v for k, v in t.items() if k != "prompt"} for t in sd["takes"]]
        if sd["sub"] in ("idle", "walk", "intro", "win", "goodbye", "loss", "react", "change"): sd["note_default"] = prompts.default_note(sd)
    return {"date": {k: v for k, v in d.items() if k != "slots"}, "plan": P, "rev": store.REV["n"]}


def set_tree(did, raw):
    d = store.load(did)
    if "scenes" in raw and "npcs" in raw:
        t = {"format": "conversetree", "scene": next(iter(raw["scenes"])), "npc": next(iter(raw["npcs"]))}
    elif "nodes" in raw and "endings" in raw:
        t = {"format": "linear"}
    else:
        raise ValueError("not a script this tool knows: it needs either scenes + npcs (ConverseTree) or nodes + endings (one affection number)")
    f = store.folder(did) / "tree.json"; f.write_text(json.dumps(raw, ensure_ascii=False, indent=1), encoding="utf-8")
    old = d.get("tree"); d["tree"] = t
    try:
        plan.build(d)
    except Exception as e:
        d["tree"] = old; raise ValueError(f"the script does not load: {e}")
    if not d["title"] or d["title"].startswith("New date"): d["title"] = raw.get("title") or d["title"]
    store.save(d)


def patch(d, body):
    for k in ("woman", "place"):
        if k in body: d[k].update(body[k])
    if "poses" in body:
        for p, v in body["poses"].items(): d["poses"][p].update(v)
    for k in ("title", "voice"):
        if k in body: d[k] = body[k]
    if "engines" in body: d["engines"].update(body["engines"])
    if "stops" in body:
        ids = {s["id"] for s in d["stops"]}; n = 1
        for s in body["stops"]:
            if not s.get("id"):
                while f"s{n}" in ids: n += 1
                s["id"] = f"s{n}"; ids.add(s["id"])
            for k in ("name", "look", "short", "framing", "posture", "posture_video"): s.setdefault(k, "")
            s.setdefault("first", None); s.setdefault("move", {"kind": "walk", "how": ""})
        body["stops"][0]["first"] = None; body["stops"][0]["move"] = {"kind": "start", "how": ""}
        d["stops"] = body["stops"]


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a): pass

    def send(self, code, body, ctype="application/json", extra=None):
        b = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items(): self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD": self.wfile.write(b)

    def file(self, p, cache=False):
        if not p.is_file(): return self.send(404, {"error": "not found"})
        size = p.stat().st_size; ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        m = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
        a, b = 0, size - 1
        if m and (m.group(1) or m.group(2)):
            if m.group(1): a = int(m.group(1)); b = int(m.group(2)) if m.group(2) else b
            else: a = max(0, size - int(m.group(2)))
            b = min(b, size - 1)
            if a > b: return self.send(416, {"error": "range"})
            self.send_response(206); self.send_header("Content-Range", f"bytes {a}-{b}/{size}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith("text/") or ctype.endswith("javascript") else ""))
        self.send_header("Content-Length", str(b - a + 1)); self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "max-age=31536000, immutable" if cache else "no-store"); self.end_headers()
        with open(p, "rb") as f:
            f.seek(a); left = b - a + 1
            while left > 0:
                chunk = f.read(min(1 << 16, left))
                if not chunk: break
                try: self.wfile.write(chunk)
                except (ConnectionError, OSError): return
                left -= len(chunk)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def do_GET(self):
        u = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}; p = unquote(u.path)
        try:
            if p == "/api/state":
                jobs.progress()
                return self.send(200, {"rev": store.REV["n"], "jobs": jobs.public(), "card": jobs.STATE["card"], "paused": jobs.STATE["paused"],
                                       "cards": {k: v.get("label", k) for k, v in store.CFG["cards"].items()}})
            if p == "/api2/rev": return self.send(200, {"rev": store.REV["n"], "jobs": lib.public(), "card": jobs.STATE["card"],
                                                        "cards": {k: v.get("label", k) for k, v in store.CFG["cards"].items()}})
            if p == "/api2/lib": return self.send(200, {**lib.page(), "direct": lib.DIRECT, "poses": lib.POSE, "rev": store.REV["n"]})
            if p == "/api2/parts": return self.send(200, lib.parts(lib.load("places", q["id"]), q["key"]))
            if p == "/api2/prompt":
                try: return self.send(200, {"built": lib.build(q["kind"], lib.load(q["kind"], q["id"]), q["key"])[0]})
                except ValueError as e: return self.send(200, {"built": "", "missing": str(e)})
            m = re.fullmatch(r"/lf/(\w+)/([a-z0-9_]+)/([\w.]+)", p)
            if m: return self.file(lib.folder(m.group(1), m.group(2)) / m.group(3), cache=True)
            if p == "/api/card": return self.send(200, card.get(jobs.STATE["card"]).status())
            if p == "/api/dates": return self.send(200, store.dates())
            if p == "/api/voices":
                vd = store.VOICES
                return self.send(200, sorted(f.name[:-len(".codes.npy")] for f in vd.glob("*_F_*.codes.npy")) if vd.is_dir() else [])
            m = re.fullmatch(r"/api/date/([a-z0-9_]+)", p)
            if m: return self.send(200, date_view(m.group(1)))
            if p == "/api/voice_sample":                      # one fixed sentence per voice, made once on the card and kept
                v = q["voice"]
                if not re.fullmatch(r"[\w\-]+", v): raise ValueError("bad voice")
                f = store.DATA / "voice_samples" / f"{v}.wav"
                if not f.is_file():
                    C = card.get(jobs.STATE["card"])
                    try: data, _ = C.voice({"text": "There you are. I was starting to think you got lost on the way. Come on, let me show you around.", "voice": v, "seed": 1, "engine": "voice", "label": v})
                    except Exception as e: return self.send(503, {"error": f"the card's voice is not answering ({str(e)[:80]}): start ZONOS in the card menu"})
                    if C.name == "mock": return self.send(200, data, "audio/wav")
                    f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(data)
                return self.file(f)
            if p == "/api/prompt":
                d = store.load(q["date"]); sd = plan.build(d)["slots"][q["slot"]]
                built = prompts.build({**d, "slots": {**d["slots"], sd["id"]: {**d["slots"].get(sd["id"], {}), "prompt": None}}}, sd)
                return self.send(200, {"built": built, "own": d["slots"].get(sd["id"], {}).get("prompt")})
            m = re.fullmatch(r"/f/([a-z0-9_]+)/(.+)", p)
            if m: return self.file(store.take_path(m.group(1), m.group(2)), cache=True)
            rel = "v2/index.html" if p == "/" else "flow/index.html" if p == "/old" else p.lstrip("/")
            f = (WEB / rel).resolve()
            if WEB.resolve() not in f.parents: return self.send(404, {"error": "not found"})
            return self.file(f)
        except (KeyError, FileNotFoundError, ValueError) as e:
            return self.send(404, {"error": str(e)})

    do_HEAD = do_GET

    def do_POST(self):
        u = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}; p = u.path; raw = self.body()
        try:
            m = re.fullmatch(r"/api/date/([a-z0-9_]+)/upload", p)
            if m:                                             # a picture of the user's own as a take (cast picture, or any still)
                from PIL import Image
                import io
                with store.LOCK:
                    d = store.load(m.group(1)); sid = q["slot"]
                    if sid not in plan.build(d)["slots"]: raise ValueError("no such piece")
                    im = Image.open(io.BytesIO(raw)).convert("RGB")
                    if sid != "sheet":
                        w, h = im.size; tw = min(w, int(h * 1216 / 512)); th = int(tw * 512 / 1216)
                        im = im.crop(((w - tw) // 2, (h - th) // 2, (w - tw) // 2 + tw, (h - th) // 2 + th)).resize((1216, 512), Image.Resampling.LANCZOS)
                    s = store.slot(d, sid); tid = f"t{len(s['takes']) + 1}"; rel = f"{sid.replace('/', '__')}/{tid}.png"
                    f = store.take_path(d["id"], rel); f.parent.mkdir(parents=True, exist_ok=True); im.save(f, "PNG")
                    s["takes"].append({"id": tid, "file": rel, "engine": "your picture", "deps": {}, "made": time.strftime("%Y-%m-%d %H:%M")}); s["pick"] = tid
                    jobs.adopt(d); store.save(d)
                return self.send(200, {"ok": True})
            if p == "/api2/upload":
                lib.upload(q["kind"], q["id"], q["key"], raw); return self.send(200, {"ok": True})
            B = json.loads(raw or b"{}")
            if p == "/api2/new": return self.send(200, lib.new(B["kind"], B))
            if p == "/api2/delete": lib.remove(B["kind"], B["id"]); return self.send(200, {"ok": True})
            if p == "/api2/make":                                   # a stop of a date with a location clip: the clip is remade with her, not a still (user, 2026-12-15)
                rm = B["kind"] == "pairs" and B["key"] in lib.stops(lib.load("pairs", B["id"])) and bool(lib.guide(lib.load("pairs", B["id"]), B["key"]))
                return self.send(200, {"jobs": lib.add(B["kind"], B["id"], B["key"], int(B.get("n", 1)), pick=rm, remake=rm)})
            if p == "/api2/makeall": return self.send(200, lib.add_all(B["id"], B.get("from")))
            if p == "/api2/retime": lib.retime(B["kind"], B["id"], B["key"], B["take"], B.get("rate", 1)); return self.send(200, {"ok": True})
            if p == "/api2/edit": return self.send(200, {"jobs": lib.edit(B["kind"], B["id"], B["key"], B["take"], B.get("what", ""))})
            if p == "/api2/end":
                if "fix" in B: return self.send(200, {"jobs": lib.end_fix(B["id"], B["key"], B.get("fix") or "")})
                return self.send(200, {"end": lib.set_end(B["id"], B["key"], B.get("data"), B.get("take"), B.get("at"), B.get("crop"), bool(B.get("clear")))})
            if p == "/api2/frame": return self.send(200, {"at": lib.frame(B["kind"], B["id"], B["key"], B["take"], B.get("at", 0))})
            if p == "/api2/fix": return self.send(200, {"prompt": lib.fix(B["id"], B["key"])})
            if p == "/api2/idea": return self.send(200, {"idea": lib.idea(B["kind"], B["id"], B["key"])})
            if p == "/api2/redo": return self.send(200, {"jobs": lib.redo_ends(B["id"], B["key"], int(B.get("n", 3)))})
            if p == "/api2/photos": return self.send(200, lib.random_photos(B["id"], int(B.get("n", 5))))
            if p == "/api2/set": lib.change(B["kind"], B["id"], B); return self.send(200, {"ok": True})
            if p == "/api/dates": return self.send(200, store.new(B.get("title") or "New date"))
            if p == "/api/card":
                if B.get("use") in store.CFG["cards"]:
                    jobs.STATE["card"] = B["use"]; store.bump(); (store.DATA / "state.json").write_text(json.dumps({"card": B["use"]}))
                C = card.get(jobs.STATE["card"])
                if B.get("start"): return self.send(200, {"out": C.start(B["start"]), **C.status()})
                if B.get("stop"): return self.send(200, {**C.stop(), **C.status()}) if hasattr(C, "stop") else self.send(400, {"error": "this card is not stopped from here"})
                if B.get("look"): return self.send(200, C.connect(wait=False)) if hasattr(C, "pod") else self.send(200, C.status())
                return self.send(200, C.connect())
            if p == "/api/jobs":
                if "paused" in B: jobs.STATE["paused"] = bool(B["paused"]); jobs.WAKE.set(); store.bump()
                if B.get("cancel"): jobs.cancel(None if B["cancel"] == "all" else B["cancel"])
                return self.send(200, {"ok": True})
            m = re.fullmatch(r"/api/date/([a-z0-9_]+)/(\w+)", p)
            if not m: return self.send(404, {"error": "not found"})
            did, what = m.groups()
            if what == "tree": set_tree(did, B); return self.send(200, {"ok": True})
            if what == "render": return self.send(200, {"jobs": jobs.add(did, B["slots"], int(B.get("n", 1)), B.get("seed"))})
            with store.LOCK:
                d = store.load(did)
                if what == "meta": patch(d, B)
                elif what == "slot":
                    s = store.slot(d, B["slot"])
                    for k in ("note", "prompt", "engine", "frames"):
                        if k in B: s[k] = B[k] or None if k != "note" else (B[k] or "")
                    if "pick" in B and any(t["id"] == B["pick"] for t in s["takes"]): s["pick"] = B["pick"]; jobs.adopt(d)
                    if "drop" in B:
                        for t in s["takes"]:
                            if t["id"] == B["drop"]: t["dropped"] = True
                        if s["pick"] == B["drop"]: s["pick"] = next((t["id"] for t in reversed(s["takes"]) if not t.get("dropped") and t.get("file")), None)
                    if B.get("clear_error"): s.pop("last_error", None)
                else: return self.send(404, {"error": "not found"})
                store.save(d)
            return self.send(200, {"ok": True})
        except (KeyError, ValueError, FileNotFoundError, RuntimeError) as e:
            return self.send(400, {"error": str(e)})


def main():
    port = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else store.CFG["port"]
    (store.DATA / "dates").mkdir(parents=True, exist_ok=True); lib.seed()
    try: jobs.STATE["card"] = json.loads((store.DATA / "state.json").read_text())["card"]
    except (OSError, ValueError, KeyError): pass
    if "--card" in sys.argv: jobs.STATE["card"] = sys.argv[sys.argv.index("--card") + 1]
    if store.CFG["cards"].get(jobs.STATE["card"], {}).get("type") == "tela":       # reach the card at once, so the page does not open on "does not answer"
        threading.Thread(target=lambda: card.get(jobs.STATE["card"]).connect(), daemon=True).start()
    print(f"Date Director on http://127.0.0.1:{port}  (card: {jobs.STATE['card']})", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
