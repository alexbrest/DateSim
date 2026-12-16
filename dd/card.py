"""card.py: the card the tool renders on. One interface, three cards:
  Mock   no card at all: placeholder pictures / clips made here with PIL + ffmpeg, so the whole flow can be tried for free
  Tela   a RunPod card with the tela engine (rnd\\tela): pictures by `tela render` over ssh, clips by `tela serve` (one server per
         engine, reached through ssh port forwards), her voice by ZONOS on the card
  Gate   the same card through the gate (gate/SPEC.md): no key on this PC; the gate starts the user's own pod, an agent on it does the rest
Every call returns bytes: image -> png (1216x512), video -> mp4, voice -> wav (44.1 kHz mono). The address file is read, never printed."""
import base64, http.client, io, json, math, os, socket, subprocess, tarfile, threading, time, urllib.error, urllib.request, wave
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from . import store

W, H, FPS, SR = 1216, 512, 24, 44100
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def wav_bytes(x, sr=SR):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return b.getvalue()


def wav_read(b):
    with wave.open(io.BytesIO(b)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
        if w.getnchannels() > 1: x = x.reshape(-1, w.getnchannels()).mean(1)
        return x, w.getframerate()


def resample(x, a, b):
    if a == b: return x
    n = int(round(len(x) * b / a))
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


def ffmpeg(args, data=None):
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-y"] + args, input=data, capture_output=True, creationflags=NOWIN)
    if r.returncode: raise RuntimeError("ffmpeg: " + r.stderr.decode(errors="replace")[-300:])
    return r.stdout


def with_sound(mp4, wav, tmp):
    """the clip with our own voice file as its sound track (picture untouched)"""
    v, a, o = tmp / "v.mp4", tmp / "a.wav", tmp / "o.mp4"
    v.write_bytes(mp4); a.write_bytes(wav)
    ffmpeg(["-i", str(v), "-i", str(a), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(o)])
    return o.read_bytes()


class Mock:
    """placeholder pieces: a tinted card per piece with its name on it; a clip fades from its first to its last picture"""
    name = "mock"

    def __init__(self, cfg): self.cfg = cfg

    def status(self):
        return {"ok": True, "label": self.cfg.get("label", "Stand-in"), "engines": {"all": {"ok": True, "label": "placeholder"}}}

    def connect(self): return self.status()

    def start(self, engine): return "nothing to start"

    def _font(self, n):
        try: return ImageFont.truetype("segoeui.ttf", n)
        except OSError: return ImageFont.load_default()

    def image(self, job):
        """an empty frame with a picture icon in the middle: plainly not a real picture"""
        im = Image.new("RGB", (W, H), (21, 21, 23)); dr = ImageDraw.Draw(im); c = (74, 74, 80); x, y = W // 2, H // 2
        dr.rounded_rectangle((x - 62, y - 46, x + 62, y + 46), 12, outline=c, width=4)
        dr.ellipse((x - 40, y - 26, x - 18, y - 4), outline=c, width=4)
        dr.line([(x - 50, y + 32), (x - 14, y - 2), (x + 8, y + 18), (x + 24, y + 4), (x + 50, y + 30)], fill=c, width=4, joint="curve")
        b = io.BytesIO(); im.save(b, "PNG"); time.sleep(0.4)
        return b.getvalue(), {"engine": "placeholder"}

    def voice(self, job):
        secs = max(1.0, len(job["text"]) * 0.062); t = np.arange(int(secs * SR)) / SR
        x = 0.08 * np.sin(2 * math.pi * 196 * t) * (0.5 + 0.5 * np.sin(2 * math.pi * 3.1 * t)) ** 2
        time.sleep(0.2)
        return wav_bytes(x.astype(np.float32)), {"engine": "placeholder", "secs": round(secs, 2)}

    def video(self, job, tmp):
        n = job["frames"]; T = n / FPS
        a, b = job.get("first") or job.get("last"), job.get("last") or job.get("first")
        fa, fb = tmp / "a.png", tmp / "b.png"
        for f, src, tag in ((fa, a, "start"), (fb, b, "end")):
            im = Image.open(io.BytesIO(src)).convert("RGB").resize((W, H))
            im.save(f)
        o = tmp / "o.mp4"; d = max(0.3, min(1.5, T / 3))
        args = ["-loop", "1", "-t", f"{T:.3f}", "-i", str(fa), "-loop", "1", "-t", f"{T:.3f}", "-i", str(fb)]
        fc = f"[0][1]xfade=transition=fade:duration={d:.2f}:offset={(T - d) / 2:.2f},fps={FPS},format=yuv420p[v]"
        if job.get("audio"):
            (tmp / "a.wav").write_bytes(job["audio"]); args += ["-i", str(tmp / "a.wav")]
        args += ["-filter_complex", fc, "-map", "[v]"] + (["-map", "2:a", "-c:a", "aac"] if job.get("audio") else [])
        ffmpeg(args + ["-frames:v", str(n), "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24", "-movflags", "+faststart", str(o)])
        return o.read_bytes(), {"engine": "placeholder"}


class Tela:
    name = "tela"

    def __init__(self, cfg):
        self.cfg, self.proc, self.ports, self.lock, self.err = cfg, None, {}, threading.Lock(), None
        self.scripts = store.ROOT / "pod"

    # ---- connection
    def addr(self):
        p = store.PROJECT / self.cfg["addr_file"]
        if not p.is_file(): raise RuntimeError("no card address file: the card is not up")
        a = p.read_text().split()
        return a[0], a[1]

    def ssh(self):
        ip, port = self.addr()
        return ["ssh", "-i", str(Path.home() / ".ssh" / "datingsim_runpod"), "-o", "StrictHostKeyChecking=accept-new", "-o", "BatchMode=yes",
                "-o", "LogLevel=ERROR", "-o", "ConnectTimeout=15", "-o", "ServerAliveInterval=20", "-p", port, f"root@{ip}"]

    def run(self, cmd, data=None, timeout=900):
        r = subprocess.run(self.ssh() + [cmd], input=data, capture_output=True, timeout=timeout, creationflags=NOWIN)
        if r.returncode: raise RuntimeError(self.clean(r.stderr.decode(errors="replace")[-400:] or f"card command failed ({r.returncode})"))
        return r.stdout

    def clean(self, s):
        try: return s.replace(self.addr()[0], "<card>")
        except RuntimeError: return s

    def connect(self):
        """one ssh process forwarding a local port to each engine's server; the pod scripts are copied to /root/dd"""
        with self.lock:
            if self.proc and self.proc.poll() is None: return self.status()
            self.ports = {}
            fw = []
            for k, e in self.cfg["engines"].items():
                if not e.get("port"): continue
                with socket.socket() as s: s.bind(("127.0.0.1", 0)); self.ports[k] = s.getsockname()[1]
                fw += ["-L", f"{self.ports[k]}:127.0.0.1:{e['port']}"]
            try:
                b = io.BytesIO()
                with tarfile.open(fileobj=b, mode="w") as t:
                    for f in self.scripts.glob("*"): t.add(f, arcname=f.name)
                self.run("mkdir -p /root/dd && tar xf - -C /root/dd && sed -i 's/\\r$//' /root/dd/*.sh && chmod +x /root/dd/*.sh", b.getvalue(), 60)
                c = self.ssh(); self.proc = subprocess.Popen(c[:-1] + ["-N"] + fw + [c[-1]], stdin=subprocess.DEVNULL, creationflags=NOWIN)
                self.err = None
            except (RuntimeError, subprocess.TimeoutExpired, OSError) as e:
                self.err = self.clean(str(e))[:200]
        time.sleep(1.0)
        return self.status()

    def http(self, engine, method, path, body=None, timeout=1800, raw=False):
        if engine not in self.ports: self.connect()
        c = http.client.HTTPConnection("127.0.0.1", self.ports[engine], timeout=timeout)
        try:
            c.request(method, path, body=None if body is None else json.dumps(body), headers={"Content-Type": "application/json"})
            r = c.getresponse(); b = r.read()
            if r.status >= 400: raise RuntimeError(f"{engine} {r.status}: {b[:200].decode(errors='replace')}")
            return b if raw else json.loads(b or b"{}")
        finally:
            c.close()

    def status(self):
        up = bool(self.proc and self.proc.poll() is None); E = {}
        for k, e in self.cfg["engines"].items():
            ok = None
            if e.get("port") and up:
                try:
                    if e["kind"] == "voice":
                        with socket.create_connection(("127.0.0.1", self.ports[k]), 2) as s:
                            s.sendall(b"GET / HTTP/1.0\r\n\r\n"); ok = bool(s.recv(16))
                    else:
                        ok = bool(self.http(k, "GET", "/health", timeout=3).get("ready", True))
                except (OSError, RuntimeError, ValueError, http.client.HTTPException): ok = False
            elif not e.get("port"): ok = up
            E[k] = {"ok": bool(ok), "label": e.get("label", k), "can_start": bool(e.get("start"))}
        return {"ok": up, "label": self.cfg.get("label", "card"), "engines": E, "error": self.err}

    def start(self, engine):
        e = self.cfg["engines"][engine]
        if not e.get("start"): return "nothing to start"
        self.connect()
        return self.run(f"bash /root/dd/{e['start']}", timeout=900).decode(errors="replace")[-300:]

    # ---- pieces
    def image(self, job):
        """a still from the image server on the card (tela serve keeps the text model loaded: about 11 s a picture; `tela render` reloads it
        for every picture and takes about 50 s, so it is only the fallback for a card set up without the server)"""
        e = self.cfg["engines"][job["engine"]]
        size = "3584x1792" if job.get("sub") == "sheet" else "1280x1600" if job.get("sub") == "photo" else e.get("size", "3040x1280"); t0 = time.time()
        if e.get("port"):
            body = {"prompt": job["prompt"], "size": size, "seed": job["seed"], "response_format": "b64_json",
                    "refs": ["data:image/png;base64," + base64.b64encode(r).decode() for r in job.get("refs") or []]}
            try: j = self.http(job["engine"], "POST", "/v1/images/generations", body, timeout=600)
            except (OSError, http.client.HTTPException):              # the server is not running yet: start it once, then ask again
                self.start(job["engine"]); j = self.http(job["engine"], "POST", "/v1/images/generations", body, timeout=600)
            png = base64.b64decode(j["data"][0]["b64_json"])
        else: png = self.render(job, e, size)
        im = Image.open(io.BytesIO(png)).convert("RGB")
        if job.get("sub") not in ("sheet", "photo"): im = im.resize((W, H), Image.Resampling.LANCZOS)
        o = io.BytesIO(); im.save(o, "PNG")
        info = {"engine": job["engine"], "card_s": round(time.time() - t0, 1)}
        if job.get("sub") not in ("sheet", "photo"): info["big_bytes"] = png          # the card's full-size original, for the big view only
        return o.getvalue(), info

    def render(self, job, e, size):
        b = io.BytesIO()
        with tarfile.open(fileobj=b, mode="w") as t:
            def put(name, data):
                i = tarfile.TarInfo(name); i.size = len(data); t.addfile(i, io.BytesIO(data))
            put("prompt.txt", job["prompt"].encode("utf-8"))
            for i, r in enumerate(job.get("refs") or []): put(f"ref{i + 1}.png", r)
        refs = " ".join(f"--ref $D/ref{i + 1}.png" for i in range(len(job.get("refs") or [])))
        cmd = (f"D=/root/dd/img/$$; mkdir -p $D && tar xf - -C $D && export PATH=/root/rt/bin:$PATH LD_LIBRARY_PATH=/root/rt/lib NO_COLOR=1 TELA_OVERWRITE=1 && "
               f"{self.cfg['tela']} render --checkpoint minimax_h3_image_pruned_int8_convrot.safetensors --quant dit=int8 --lora none "
               f"--image-vae {self.cfg['models']}/vae/{e.get('vae', 'minimax')}_h3_image_vae_fp16.safetensors {refs} --size {size} --seed {job['seed']} "
               f"--prompt @$D/prompt.txt --preview off -o $D/out.png > $D/log 2>&1 && cat $D/out.png || (tail -c 300 $D/log >&2; exit 1)")
        return self.run(cmd, b.getvalue(), 600)

    def voice(self, job):
        codes = store.VOICES / f"{job['voice']}.codes.npy"
        body = {"text": job["text"], "speaker_reference_codes": np.load(codes).tolist(), "speaker_mode": "reference", "language": "en_us", "stream": True,
                "seed": job["seed"]}
        b = self.http(job["engine"], "POST", "/v2/generate", body, timeout=120, raw=True)
        x = np.frombuffer(b[:len(b) // 4 * 4], "<f4").copy()
        on = np.flatnonzero(np.abs(x) > 0.01)
        if len(on): x = x[max(0, on[0] - int(0.05 * SR)): on[-1] + int(0.1 * SR)]
        x = x * min(4.0, 0.9 / max(1e-6, float(np.abs(x).max())))
        x = np.concatenate([np.zeros(int(0.12 * SR), np.float32), x.astype(np.float32), np.zeros(int(0.3 * SR), np.float32)])
        return wav_bytes(x), {"engine": job["engine"], "secs": round(len(x) / SR, 2)}

    def video(self, job, tmp):
        e = self.cfg["engines"][job["engine"]]; n = job["frames"]
        du = lambda b, m: f"data:{m};base64," + base64.b64encode(b).decode()
        if job.get("audio"):
            x, sr = wav_read(job["audio"]); x = resample(x, sr, 48000)
        else:
            x = np.zeros(0, np.float32)
        full = np.zeros(int(round(n / FPS * 48000)), np.float32); m = min(len(full), len(x)); full[:m] = x[:m]
        body = {"prompt": job["prompt"], "size": f"{W}x{H}", "frames": n, "seed": job["seed"], "refs": [du(wav_bytes(full, 48000), "audio/wav")],
                "audio": "forced", "crf": 14, "pix_fmt": "yuv420p", **(e.get("params") or {})}
        if job.get("first"): body["first_frame"] = du(job["first"], "image/png")
        if job.get("last"): body["last_frame"] = du(job["last"], "image/png")
        t0 = time.time(); j = self.http(job["engine"], "POST", "/v1/videos", body)
        while True:
            s = self.http(job["engine"], "GET", f"/v1/videos/{j['id']}")
            if s.get("status") in ("completed", "failed", "error", "cancelled"): break
            job["progress"] = s.get("progress"); time.sleep(0.25)
        if s.get("status") != "completed": raise RuntimeError(str(s.get("error") or s.get("status"))[:200])
        mp4 = self.http(job["engine"], "GET", f"/v1/videos/{j['id']}/content", raw=True)
        try: self.http(job["engine"], "DELETE", f"/v1/videos/{j['id']}")
        except (RuntimeError, OSError, ValueError): pass
        if job.get("audio"): mp4 = with_sound(mp4, wav_bytes(resample(full, 48000, SR)), tmp)
        return mp4, {"engine": job["engine"], "card_s": s.get("elapsed_s") or round(time.time() - t0, 1)}


def _remake(self, job):
    """Viggle Remake swap (user, 2026-12-14): the guide clip rendered again with the people of the pictures in it. job: guide (mp4 bytes), pics
    [(png bytes, frame to pin it on | None)], frames, prompt, seed. One `tela render` on the card; the model is loaded for each clip."""
    import tarfile
    d = f"/root/rm/{int(time.time() * 1000)}"; b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w") as tf:
        def put(name, data): ti = tarfile.TarInfo(name); ti.size = len(data); tf.addfile(ti, io.BytesIO(data))
        put("g.mp4", job["guide"]); put("p.txt", job["prompt"].encode("utf-8"))
        for i, (png, pin) in enumerate(job["pics"]): put(f"r{i}.png", png)
    self.run(f"mkdir -p {d} && tar -xf - -C {d}", b.getvalue())
    pins = ",".join("none" if pin is None else str(int(pin)) for _, pin in job["pics"]); t0 = time.time()
    out = self.run("export PATH=/root/rt/bin:$PATH LD_LIBRARY_PATH=/root/rt/lib NO_COLOR=1 TELA_OVERWRITE=1; cd " + d + " && /workspace/tela/inst/v6/bin/tela render "
                   "--preset viggle-remake --checkpoint viggle-remake-swap-int4.safetensors --quant dit=w4a8 --ref g.mp4 "
                   + " ".join(f"--ref r{i}.png" for i in range(len(job["pics"]))) + (f" --pins {pins}" if any(pin is not None for _, pin in job["pics"]) else "") + f" --size {W}x{H} --frames {int(job['frames'])} "
                   f"--seed {int(job['seed']) % 2**31} --preview off --prompt @p.txt -o o.mp4 > log.txt 2>&1; [ -s o.mp4 ] || {{ tail -c 300 log.txt >&2; exit 1; }}", timeout=1800)
    mp4 = self.run(f"cat {d}/o.mp4"); self.run(f"rm -rf {d}")
    return mp4, {"engine": "remake", "card_s": round(time.time() - t0, 1)}


Tela.remake = _remake


def _faces(self, ref, pngs):
    """likeness of each png to `ref` (ArcFace on the card, pod/fid.py): floats in order, None where no face; [] when the scorer is not there"""
    import tarfile
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w") as tf:
        def put(name, data): ti = tarfile.TarInfo(name); ti.size = len(data); tf.addfile(ti, io.BytesIO(data))
        put("ref.png", ref)
        for i, png in enumerate(pngs): put(f"c_{i}.png", png)
    try:
        out = self.run("bash /root/dd/fid.sh >/dev/null 2>&1; D=/root/dd/fid/$$; mkdir -p $D && tar xf - -C $D && /workspace/fid/bin/python /root/dd/fid.py $D 2>/dev/null; rm -rf $D",
                       b.getvalue(), timeout=600)
        return json.loads(out.decode().strip().splitlines()[-1])
    except Exception: return []


Tela.faces = _faces


class Gate(Tela):
    """the same card reached without any key: the gate (gate/SPEC.md) starts and stops the user's own pod and hands back the address and
    token of the agent on it; everything Tela did over ssh goes to the agent over plain HTTPS/HTTP. Env GATE_URL, GATE_TOKEN (director\\.env)."""
    name = "gate"

    def __init__(self, cfg):
        super().__init__(cfg)
        self.url = os.environ.get("GATE_URL", "").rstrip("/"); self.token = os.environ.get("GATE_TOKEN", "")
        self.pod = {}                                             # the gate's last status: state, addr, token, cost_per_hr, uptime_s
        self.last_connect = 0

    def gate(self, method, path, body=None, timeout=30):
        if not self.url or not self.token: raise RuntimeError("no GATE_URL / GATE_TOKEN in director\\.env")
        req = urllib.request.Request(self.url + path, data=None if body is None else json.dumps(body).encode(), method=method,
                                     headers={"Authorization": "Bearer " + self.token, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r: return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e: raise RuntimeError(f"gate {e.code}: {e.read()[:200].decode(errors='replace')}")
        except (urllib.error.URLError, OSError) as e: raise RuntimeError(f"gate: {e}")

    def agent(self, method, path, body=None, timeout=1800, raw=False, ctype="application/json"):
        """one request to the agent on the pod; body: bytes as they are, or an object as JSON"""
        if not self.pod.get("addr"): self.connect()
        if not self.pod.get("addr"): raise RuntimeError(self.err or "the card is not up")
        data = body if body is None or isinstance(body, (bytes, bytearray)) else json.dumps(body).encode()
        ip, port = self.pod["addr"].split(":")
        c = http.client.HTTPConnection(ip, int(port), timeout=timeout)
        try:
            c.request(method, path, body=data, headers={"Authorization": "Bearer " + self.pod["token"], "Content-Type": ctype})
            r = c.getresponse(); b = r.read()
            if r.status >= 400: raise RuntimeError(f"card {r.status}: {b[:300].decode(errors='replace')}")
            return b if raw else json.loads(b or b"{}")
        finally: c.close()

    def connect(self, wait=True):
        """ask the gate for the pod (made if there is none), wait for its agent, then hand it the pod scripts. wait=False only looks."""
        with self.lock:
            try:
                s = self.gate("POST", "/card/start") if wait else self.gate("GET", "/card/status")
                t0 = time.time()
                while wait and s.get("state") != "ready" and time.time() - t0 < 900:
                    time.sleep(5); s = self.gate("GET", "/card/status")
                self.pod = s; self.err = None if s.get("state") == "ready" else f"card {s.get('state', 'unknown')}"
                if s.get("state") == "ready" and not self.pod.get("scripts"):
                    b = io.BytesIO()
                    with tarfile.open(fileobj=b, mode="w") as tf:
                        for f in self.scripts.glob("*"): tf.add(f, arcname=f.name)
                    self.agent("POST", "/scripts", b.getvalue(), 120, ctype="application/x-tar"); self.pod["scripts"] = True
            except (RuntimeError, OSError, ValueError) as e:
                self.err = str(e)[:200]
        return self.status()

    def http(self, engine, method, path, body=None, timeout=1800, raw=False):
        return self.agent(method, f"/e/{self.cfg['engines'][engine]['port']}{path}", body, timeout, raw)

    def status(self):
        if not self.pod or self.pod.get("state") != "ready":
            try: self.pod = {**self.gate("GET", "/card/status"), "scripts": self.pod.get("scripts")}
            except RuntimeError as e: self.err = str(e)[:200]
        up = self.pod.get("state") == "ready"
        E = {}
        for k, e in self.cfg["engines"].items():
            ok = False
            if up and e.get("port"):
                try:
                    if e["kind"] == "voice": ok = bool(self.agent("GET", f"/e/{e['port']}/", timeout=5, raw=True) is not None)
                    else: ok = bool(self.http(k, "GET", "/health", timeout=5).get("ready", True))
                except (RuntimeError, OSError, ValueError): ok = False
            E[k] = {"ok": ok, "label": e.get("label", k), "can_start": bool(e.get("start"))}
        return {"ok": up, "label": self.cfg.get("label", "card"), "engines": E, "error": self.err, "gate": True, "state": self.pod.get("state"),
                "cost_per_hr": self.pod.get("cost_per_hr"), "uptime_s": self.pod.get("uptime_s")}

    def start(self, engine):
        e = self.cfg["engines"][engine]
        if not e.get("start"): return "nothing to start"
        return self.agent("POST", f"/start/{engine}", {"cmd": e["start"]}, timeout=900).get("out", "")

    def stop(self):
        r = self.gate("POST", "/card/stop", {}); self.pod = {}; self.err = "card stopped"
        return r

    def run(self, cmd, data=None, timeout=900): raise RuntimeError("no shell through the gate")

    def render(self, job, e, size):
        b = io.BytesIO()
        with tarfile.open(fileobj=b, mode="w") as t:
            def put(name, data):
                i = tarfile.TarInfo(name); i.size = len(data); t.addfile(i, io.BytesIO(data))
            put("prompt.txt", job["prompt"].encode("utf-8"))
            for i, r in enumerate(job.get("refs") or []): put(f"ref{i + 1}.png", r)
        return self.agent("POST", f"/render?size={size}&seed={job['seed']}&vae={e.get('vae', 'minimax')}", b.getvalue(), 600, raw=True, ctype="application/x-tar")

    def remake(self, job):
        b = io.BytesIO()
        with tarfile.open(fileobj=b, mode="w") as tf:
            def put(name, data): ti = tarfile.TarInfo(name); ti.size = len(data); tf.addfile(ti, io.BytesIO(data))
            put("g.mp4", job["guide"]); put("p.txt", job["prompt"].encode("utf-8"))
            for i, (png, pin) in enumerate(job["pics"]): put(f"r{i}.png", png)
        pins = ",".join("none" if pin is None else str(int(pin)) for _, pin in job["pics"]); t0 = time.time()
        mp4 = self.agent("POST", f"/remake?frames={int(job['frames'])}&seed={int(job['seed']) % 2**31}&pins={pins}", b.getvalue(), 1800, raw=True, ctype="application/x-tar")
        return mp4, {"engine": "remake", "card_s": round(time.time() - t0, 1)}

    def faces(self, ref, pngs):
        b = io.BytesIO()
        with tarfile.open(fileobj=b, mode="w") as tf:
            def put(name, data): ti = tarfile.TarInfo(name); ti.size = len(data); tf.addfile(ti, io.BytesIO(data))
            put("ref.png", ref)
            for i, png in enumerate(pngs): put(f"c_{i}.png", png)
        try: return json.loads(self.agent("POST", "/faces", b.getvalue(), 600, raw=True, ctype="application/x-tar").decode().strip().splitlines()[-1])
        except Exception: return []


CARDS = {}


def get(name=None):
    name = name or store.CFG["card"]
    if name not in CARDS:
        c = store.CFG["cards"][name]; CARDS[name] = {"mock": Mock, "gate": Gate}.get(c["type"], Tela)(c)
    return CARDS[name]
