"""The gate (Cloud Run service datingsim-gate): holds the RunPod key and the ssh key and does only control, one pod per
user: start, stop and status. On a pod it starts the agent (agent.py) over ssh; the Director then talks to the agent.
Design in SPEC.md. Nothing secret is printed or logged.

  env: RUNPOD_GRAPH_API, RUNPOD_SSH_KEY (private key text), GATE_USERS (JSON {"<token>": {"name", "pod"}}), IDLE_MIN (30),
       PORT (8080), GCP_PROJECT (on Cloud Run: the three secrets are read from Secret Manager when not in the env), GATE_URL (optional; else taken from the request's Host), GATE_ENV_FILE (a .env-style file with the keys
       above, for a local test)
  python gate.py
"""
import hmac, json, os, secrets, subprocess, threading, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
if os.environ.get("GATE_ENV_FILE"):
    for l in Path(os.environ["GATE_ENV_FILE"]).read_text(encoding="utf-8").splitlines():
        if "=" in l and not l.lstrip().startswith("#"):
            k, v = l.split("=", 1); os.environ.setdefault(k.strip(), v.strip().strip('"'))

DC_VOLUME, IMAGE = "tela", "runpod/pytorch:2.8.0-py3.11-cuda12.8.1-cudnn-devel-ubuntu22.04"
GPU, MAX_COST, AGENT_PORT = "NVIDIA RTX PRO 6000 Blackwell Server Edition", 3.20, 8800


def secret(name):
    """the latest version of a Secret Manager secret, as the service's own account (never printed)"""
    import base64
    md = urllib.request.Request("http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token",
                                headers={"Metadata-Flavor": "Google"})
    t = json.loads(urllib.request.urlopen(md, timeout=5).read())["access_token"]
    r = urllib.request.Request(f"https://secretmanager.googleapis.com/v1/projects/{os.environ['GCP_PROJECT']}/secrets/{name}/versions/latest:access",
                               headers={"Authorization": f"Bearer {t}"})
    return base64.b64decode(json.loads(urllib.request.urlopen(r, timeout=10).read())["payload"]["data"]).decode("utf-8")


if os.environ.get("GCP_PROJECT"):                           # Cloud Run: the secrets straight from Secret Manager (unless set as env)
    for env, name in (("RUNPOD_GRAPH_API", "ds-runpod-key"), ("RUNPOD_SSH_KEY", "ds-ssh-key"), ("GATE_USERS", "ds-gate-users")):
        if not os.environ.get(env):
            try: os.environ[env] = secret(name).strip()
            except Exception as e: print(f"secret {name}: not read ({type(e).__name__})", flush=True)
USERS = json.loads(os.environ.get("GATE_USERS") or "{}")
IDLE_MIN = int(os.environ.get("IDLE_MIN") or 30)
KEY = Path.home() / ".ssh" / "ds_gate_key"
TOK = {}                                                       # pod id -> pod token (memory; re-read from the pod after a cold start)
BOOTED, LOCK, USER_LOCK = {}, threading.Lock(), {}
PUB = ""


def setup():
    """the ssh key from the environment -> ~/.ssh/ds_gate_key (0600); its public half for new pods"""
    global PUB
    KEY.parent.mkdir(mode=0o700, exist_ok=True)
    k = os.environ.get("RUNPOD_SSH_KEY", "").strip()
    if k:
        KEY.write_text(k.replace("\r\n", "\n") + "\n"); KEY.chmod(0o600)
        r = subprocess.run(["ssh-keygen", "-y", "-f", str(KEY)], capture_output=True, text=True)
        PUB = r.stdout.strip() if r.returncode == 0 else ""
    print("gate up:", len(USERS), "users, ssh key", "ready" if PUB else "MISSING", flush=True)


def log(*a):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


# ---- RunPod
def gql(query, variables=None):
    req = urllib.request.Request("https://api.runpod.io/graphql", json.dumps({"query": query, "variables": variables or {}}).encode(),
                                 {"Content-Type": "application/json", "Authorization": "Bearer " + os.environ.get("RUNPOD_GRAPH_API", ""),
                                  "User-Agent": "python-client"})
    try:
        r = json.loads(urllib.request.urlopen(req, timeout=30).read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"RunPod http {e.code}")
    if "errors" in r: raise RuntimeError("RunPod: " + json.dumps(r["errors"])[:300])
    return r["data"]


def me():
    return gql("query { myself { networkVolumes { id name dataCenterId } pods { id name desiredStatus costPerHr "
               "runtime { uptimeInSeconds ports { ip isIpPublic privatePort publicPort } } } } }")["myself"]


def pods():
    return me()["pods"]


def pod_by(name=None, pid=None):
    return next((p for p in me()["pods"] if p["name"] == name or p["id"] == pid), None)


def ports(p):
    return {x["privatePort"]: (x["ip"], x["publicPort"]) for x in ((p.get("runtime") or {}).get("ports") or []) if x["isIpPublic"]}


def create(name):
    vol = next((v for v in me()["networkVolumes"] if v["name"] == DC_VOLUME), None)
    if not vol: raise RuntimeError("no network volume " + DC_VOLUME)
    if not PUB: raise RuntimeError("no ssh key")
    p = gql("mutation($i: PodFindAndDeployOnDemandInput) { podFindAndDeployOnDemand(input: $i) { id costPerHr } }",
            {"i": {"cloudType": "SECURE", "gpuCount": 1, "gpuTypeId": GPU, "name": name, "imageName": IMAGE,
                   "dataCenterId": vol["dataCenterId"], "containerDiskInGb": 150, "networkVolumeId": vol["id"],
                   "volumeMountPath": "/workspace", "startSsh": True, "ports": f"22/tcp,{AGENT_PORT}/tcp",
                   "env": [{"key": "PUBLIC_KEY", "value": PUB}]}})["podFindAndDeployOnDemand"]
    if not p: raise RuntimeError("no card free")
    if p["costPerHr"] > MAX_COST:
        terminate(p["id"]); raise RuntimeError(f"card above max cost ({p['costPerHr']}/h), deleted again")
    return p


def terminate(pid):
    gql("mutation($i: PodTerminateInput!) { podTerminate(input: $i) }", {"i": {"podId": pid}})


# ---- the pod over ssh
def ssh(p, cmd, data=None, timeout=60):
    ip, port = ports(p)[22]
    r = subprocess.run(["ssh", "-i", str(KEY), "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "BatchMode=yes",
                        "-o", "LogLevel=ERROR", "-o", "ConnectTimeout=10", "-p", str(port), f"root@{ip}", cmd],
                       input=data, capture_output=True, timeout=timeout)
    if r.returncode: raise RuntimeError(f"ssh failed ({r.returncode})")
    return r.stdout


def healthy(addr):
    try: return urllib.request.urlopen(f"http://{addr}/health", timeout=3).status == 200
    except Exception: return False


def pod_token(p):
    if p["id"] not in TOK and 22 in ports(p):
        try:
            t = ssh(p, "cat /root/dd/token 2>/dev/null", timeout=20).decode().strip()
            if t: TOK[p["id"]] = t
        except (RuntimeError, subprocess.TimeoutExpired, OSError): pass
    return TOK.get(p["id"])


def boot(p, gate_url):
    """agent.py, a fresh token and gate.json onto the pod, then the agent started; once per pod per gate instance"""
    import io, tarfile
    with LOCK:
        if time.time() - BOOTED.get(p["id"], 0) < 90: return                  # one boot at a time; tried again after 90 s without a healthy agent
        BOOTED[p["id"]] = time.time()
    tok = secrets.token_hex(16)
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w") as t:
        for name, data in (("agent.py", (HERE / "agent.py").read_bytes()), ("token", tok.encode()),
                           ("gate.json", json.dumps({"url": gate_url, "token": tok, "idle_min": IDLE_MIN, "pod": p["id"]}).encode())):
            i = tarfile.TarInfo(name); i.size = len(data); i.mode = 0o600; t.addfile(i, io.BytesIO(data))
    try:
        ssh(p, "mkdir -p /root/dd/log && tar xf - -C /root/dd && chmod 600 /root/dd/token /root/dd/gate.json", b.getvalue(), 60)
        # the start is its own call: a trailing & would put the whole && chain in the background, and tar would read nothing
        ssh(p, "pkill -f '^python3 /root/dd/agent.py'; setsid nohup python3 /root/dd/agent.py > /root/dd/log/agent.log 2>&1 < /dev/null & sleep 1; echo started", None, 30)
        TOK[p["id"]] = tok
        log("-", p["name"], p["id"], "agent booted")
    except (RuntimeError, subprocess.TimeoutExpired, OSError) as e:
        BOOTED.pop(p["id"], None); log("-", p["name"], p["id"], "agent boot failed:", type(e).__name__)


def status(user, gate_url):
    p = pod_by(name=user["pod"])
    s = {"state": "none", "addr": None, "token": None, "cost_per_hr": None, "uptime_s": None, "name": user["pod"]}
    if not p: return s
    rt, pp = p.get("runtime") or {}, ports(p)
    s.update(cost_per_hr=p["costPerHr"], uptime_s=rt.get("uptimeInSeconds"), state="starting")
    if p["desiredStatus"] != "RUNNING": s["state"] = "stopping"; return s
    if AGENT_PORT not in pp: return s
    addr = "%s:%s" % pp[AGENT_PORT]; s["addr"] = addr
    if healthy(addr):
        s["token"] = pod_token(p)
        if s["token"]: s["state"] = "ready"
        elif 22 in pp: BOOTED.pop(p["id"], None); boot(p, gate_url)       # an agent without a token we can read: start it again
    elif 22 in pp:
        boot(p, gate_url)
        if p["id"] in TOK:
            for _ in range(5):
                time.sleep(0.5)
                if healthy(addr): s.update(state="ready", token=TOK[p["id"]]); break
    return s


# ---- HTTP
class H(BaseHTTPRequestHandler):
    def send(self, code, obj, ctype="application/json"):
        b = obj.encode() if isinstance(obj, str) else json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)

    def bearer(self):
        a = self.headers.get("Authorization", "")
        return a[7:].strip() if a.startswith("Bearer ") else ""

    def user(self):
        t = self.bearer()
        return next((u for k, u in USERS.items() if t and hmac.compare_digest(k, t)), None)

    def gate_url(self):
        return os.environ.get("GATE_URL") or ("https://" if self.headers.get("X-Forwarded-Proto", "http") == "https" or ".run.app" in
                                              (self.headers.get("Host") or "") else "http://") + (self.headers.get("Host") or "")

    def do_GET(self):
        if self.path == "/": return self.send(200, "datingsim gate\n", "text/plain")
        if self.path != "/card/status": return self.send(404, {"error": "no such route"})
        u = self.user()
        if not u: return self.send(401, {"error": "unauthorized"})
        try: self.send(200, status(u, self.gate_url()))
        except Exception as e: self.send(502, {"error": str(e)[:300]})

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        try:
            if self.path == "/card/start": return self.start()
            if self.path == "/card/stop": return self.stop()
            if self.path == "/tick": return self.tick()
            self.send(404, {"error": "no such route"})
        except Exception as e: self.send(502, {"error": str(e)[:300]})

    def tick(self):
        """stop every user pod whose agent reports idle longer than IDLE_MIN (plus 5 min of grace): the safety net when the agent's own
        stop request does not get through. Called by Cloud Scheduler every 10 minutes; needs no token, it can only stop idle pods."""
        out = []
        for q in pods():
            if not any(x["pod"] == q["name"] for x in USERS.values()) or q["desiredStatus"] != "RUNNING": continue
            pp = ports(q)
            if AGENT_PORT not in pp: continue
            try:
                h = json.loads(urllib.request.urlopen("http://%s:%s/health" % pp[AGENT_PORT], timeout=5).read())
                if h.get("idle_s", 0) > (IDLE_MIN + 5) * 60:
                    terminate(q["id"]); TOK.pop(q["id"], None); BOOTED.pop(q["id"], None); out.append(q["name"])
                    log("tick", q["name"], q["id"], "stop (idle %d s)" % h["idle_s"])
            except Exception as e: log("tick", q["name"], q["id"], "no health:", type(e).__name__)
        self.send(200, {"stopped": out})

    def start(self):
        u = self.user()
        if not u: return self.send(401, {"error": "unauthorized"})
        with USER_LOCK.setdefault(u["pod"], threading.Lock()):
            if not pod_by(name=u["pod"]):
                p = create(u["pod"]); log(u["name"], p["id"], "start", f"${p['costPerHr']}/h")
        self.send(200, status(u, self.gate_url()))

    def stop(self):
        u, pid = self.user(), self.headers.get("X-Pod")
        if u: p = pod_by(name=u["pod"]); who = u["name"]
        else:                                              # a pod token: the pod named by X-Pod, else any user's pod whose token matches
            cands = [q for q in [pod_by(pid=pid)] if q] if pid else [q for q in pods() if any(x["pod"] == q["name"] for x in USERS.values())]
            p = next((q for q in cands if (pod_token(q) or "") and hmac.compare_digest(pod_token(q), self.bearer())), None)
            if not p: log("-", pid or "?", "-", "stop refused: no pod with that token"); return self.send(401, {"error": "unauthorized"})
            who = next((x["name"] for x in USERS.values() if x["pod"] == p["name"]), p["name"]) + " (idle)"
        if p:
            terminate(p["id"]); TOK.pop(p["id"], None); BOOTED.pop(p["id"], None)
            up = (p.get("runtime") or {}).get("uptimeInSeconds") or 0
            log(who, p["id"], "stop", f"up {up} s", f"cost ${p['costPerHr'] * up / 3600:.2f}")
        self.send(200, {"stopped": True})

    def log_message(self, *a): pass


if __name__ == "__main__":
    setup()
    ThreadingHTTPServer(("", int(os.environ.get("PORT") or 8080)), H).serve_forever()
