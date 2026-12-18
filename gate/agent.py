"""The agent on the pod (port 8800): checks the pod token and does the work the Director used to do over ssh: proxy to
the engines, start an engine, remake, face scoring, fallback render, receive the pod scripts. Started by the gate;
reads /root/dd/token and /root/dd/gate.json. Stops its own pod through the gate after idle_min without a request.
python3 stdlib only. Design in SPEC.md."""
import hmac, io, json, os, shutil, subprocess, tarfile, threading, time, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DD = os.environ.get("AGENT_DIR", "/root/dd")              # (another folder only for a local test)
TOKEN = open(f"{DD}/token").read().strip()
GATE = json.load(open(f"{DD}/gate.json"))
PORTS = {8765, 8766, 8767, 1919}
TELA, MODELS = "/workspace/tela/inst/v6/bin/tela", "/workspace/tela/models"
ENV = "export PATH=/root/rt/bin:$PATH LD_LIBRARY_PATH=/root/rt/lib NO_COLOR=1 TELA_OVERWRITE=1; "
LAST, BUSY, LK = [time.time()], [0], threading.Lock()


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def untar(data, d):
    os.makedirs(d, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        try: t.extractall(d, filter="data")
        except TypeError: t.extractall(d)                    # (a python without the filter)


def sh(cmd, timeout=900):
    return subprocess.run(["bash", "-c", cmd], capture_output=True, timeout=timeout)


def fresh(base):
    d = f"{base}/{int(time.time() * 1000)}"; os.makedirs(d, exist_ok=True); return d


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def send(self, code, body, ctype="application/json"):
        if not isinstance(body, bytes): body = (body if isinstance(body, str) else json.dumps(body)).encode()
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)

    def handle_one_request(self):
        try: super().handle_one_request()
        except (BrokenPipeError, ConnectionResetError): self.close_connection = True

    def route(self):
        u = urllib.parse.urlsplit(self.path); q = dict(urllib.parse.parse_qsl(u.query)); path = u.path
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if path == "/health" and self.command == "GET":
            return self.send(200, {"ok": True, "idle_s": int(time.time() - LAST[0])})
        a = self.headers.get("Authorization", "")
        if not hmac.compare_digest(a[7:].strip() if a.startswith("Bearer ") else "", TOKEN):
            return self.send(401, {"error": "unauthorized"})
        probe = self.command == "GET" and (path.endswith("/health") or path.rstrip("/").count("/") == 2)   # the Director's status checks are no work
        with LK: BUSY[0] += 1; LAST[0] = LAST[0] if probe else time.time()
        try: self.work(path, q, body)
        except Exception as e:
            log("error", path, type(e).__name__, str(e)[:200]); self.send(500, str(e)[:300], "text/plain")
        finally:
            with LK: BUSY[0] -= 1; LAST[0] = LAST[0] if probe else time.time()

    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = route

    def work(self, path, q, body):
        p = path.strip("/").split("/", 2)
        if p[0] == "e" and len(p) >= 2:
            return self.proxy(int(p[1]) if p[1].isdigit() else 0, "/" + (p[2] if len(p) > 2 else ""), body)
        if self.command != "POST": return self.send(404, {"error": "no such route"})
        if path == "/scripts":
            untar(body, DD); sh(f"sed -i 's/\\r$//' {DD}/*.sh; chmod +x {DD}/*.sh", 60); return self.send(200, {})
        if p[0] == "start" and len(p) == 2:
            r = sh(f"bash {DD}/{json.loads(body or b'{}')['cmd']}", 900)
            return self.send(200, {"out": (r.stdout + r.stderr).decode(errors="replace")[-300:]})
        if path == "/remake": return self.remake(q, body)
        if path == "/faces": return self.faces(body)
        if path == "/render": return self.render(q, body)
        self.send(404, {"error": "no such route"})

    def proxy(self, port, rest, body):
        if port not in PORTS: return self.send(403, {"error": "port not allowed"})
        q = urllib.parse.urlsplit(self.path).query
        req = urllib.request.Request(f"http://127.0.0.1:{port}{rest}" + ("?" + q if q else ""), data=body if body or self.command in ("POST", "PUT", "PATCH") else None,
                                     method=self.command, headers={"Content-Type": self.headers.get("Content-Type") or "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=1800) as r: code, b, ct = r.status, r.read(), r.headers.get("Content-Type")
        except urllib.error.HTTPError as e: code, b, ct = e.code, e.read(), e.headers.get("Content-Type")
        except OSError as e: return self.send(502, {"error": f"engine on {port} not answering: {e}"[:300]})
        self.send(code, b, ct or "application/octet-stream")

    def remake(self, q, body):
        """the Viggle Remake swap, exactly the command of dd/card.py _remake"""
        d = fresh("/root/rm")
        try:
            untar(body, d)
            n = len([f for f in os.listdir(d) if f.startswith("r") and f.endswith(".png")])
            pins = q.get("pins", "")
            cmd = (ENV + f"cd {d} && {TELA} render --preset viggle-remake --checkpoint viggle-remake-swap-int4.safetensors --quant dit=w4a8 --ref g.mp4 "
                   + " ".join(f"--ref r{i}.png" for i in range(n)) + (f" --pins {pins}" if any(x != "none" for x in pins.split(",") if x) else "")
                   + f" --size {q.get('size', '1216x512')} --frames {int(q['frames'])} --seed {int(q.get('seed', 0)) % 2**31} --preview off --prompt @p.txt -o o.mp4 > log.txt 2>&1")
            sh(cmd, 1800)
            o = f"{d}/o.mp4"
            if os.path.isfile(o) and os.path.getsize(o): return self.send(200, open(o, "rb").read(), "video/mp4")
            self.send(500, open(f"{d}/log.txt", "rb").read()[-300:] if os.path.isfile(f"{d}/log.txt") else b"no log", "text/plain")
        finally: shutil.rmtree(d, ignore_errors=True)

    def faces(self, body):
        """ArcFace likeness of c_N.png to ref.png (pod fid.py): its last stdout line; [] on any failure"""
        d = fresh(f"{DD}/fid")
        try:
            untar(body, d)
            r = sh(f"bash {DD}/fid.sh >/dev/null 2>&1; /workspace/fid/bin/python {DD}/fid.py {d} 2>/dev/null", 600)
            line = r.stdout.decode().strip().splitlines()[-1]; json.loads(line)
            self.send(200, line)
        except Exception: self.send(200, "[]")
        finally: shutil.rmtree(d, ignore_errors=True)

    def render(self, q, body):
        """the fallback still of dd/card.py Tela.render (tela render, model loaded for each picture)"""
        d = fresh(f"{DD}/img")
        try:
            untar(body, d)
            refs = " ".join(f"--ref {d}/{f}" for f in sorted((f for f in os.listdir(d) if f.startswith("ref") and f.endswith(".png")), key=lambda f: int(f[3:-4])))
            sh(ENV + f"{TELA} render --checkpoint minimax_h3_image_pruned_int8_convrot.safetensors --quant dit=int8 --lora none "
               f"--image-vae {MODELS}/vae/{q.get('vae', 'minimax')}_h3_image_vae_fp16.safetensors {refs} --size {q.get('size', '3040x1280')} --seed {int(q.get('seed', 0))} "
               f"--prompt @{d}/prompt.txt --preview off -o {d}/out.png > {d}/log 2>&1", 600)
            if os.path.isfile(f"{d}/out.png"): return self.send(200, open(f"{d}/out.png", "rb").read(), "image/png")
            self.send(500, open(f"{d}/log", "rb").read()[-300:] if os.path.isfile(f"{d}/log") else b"no log", "text/plain")
        finally: shutil.rmtree(d, ignore_errors=True)

    def log_message(self, *a): pass


def idle():
    """after idle_min without an authorized request (and none in flight): ask the gate to stop this pod"""
    while True:
        time.sleep(60)
        if BUSY[0] or time.time() - LAST[0] < GATE.get("idle_min", 30) * 60: continue
        log("idle", int(time.time() - LAST[0]), "s: asking the gate to stop the pod")
        try:
            req = urllib.request.Request(GATE["url"].rstrip("/") + "/card/stop", data=b"{}", method="POST",
                                         headers={"Authorization": "Bearer " + TOKEN, "X-Pod": GATE.get("pod") or os.environ.get("RUNPOD_POD_ID", ""),
                                                  "Content-Type": "application/json"})
            log("gate:", urllib.request.urlopen(req, timeout=60).status)
        except Exception as e: log("stop failed:", type(e).__name__, str(e)[:200])


if __name__ == "__main__":
    threading.Thread(target=idle, daemon=True).start()
    log("agent on 8800")
    ThreadingHTTPServer(("", 8800), H).serve_forever()
