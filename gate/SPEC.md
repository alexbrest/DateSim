# The gate: how a Director reaches a card without holding any key

Three parts. The **gate** (Cloud Run, `gate/gate.py`) holds the RunPod key and the ssh key and does only control:
start, stop and status of one pod per user. The **agent** (`gate/agent.py`, started on the pod by the gate over
ssh) is a small HTTP server on the pod that checks a per-pod token and does the work the Director used to do over
ssh: proxy to the engines, start an engine, remake, face scoring, fallback render, receive the pod scripts. The
**Director** (`dd/card.py`, card type `gate`) asks the gate for its pod, then talks to the agent directly.

No ssh key, no RunPod key ever leaves the gate. A user token can only start/stop/see *its own* pod.

## Gate (Cloud Run service `datingsim-gate`, project footbots-a3069, europe-west1)

Env / secrets (Secret Manager, mounted as env): `RUNPOD_GRAPH_API` (secret `ds-runpod-key`), `RUNPOD_SSH_KEY`
(secret `ds-ssh-key`, exists already: the private key text), `GATE_USERS` (secret `ds-gate-users`: JSON
`{"<user token>": {"name": "alex", "pod": "ds-dir-alex"}, ...}`), `IDLE_MIN` (default 30).
Pod template = `cloud/tela.py up`: SECURE cloud, gpuTypeId "NVIDIA RTX PRO 6000 Blackwell Server Edition",
image runpod/pytorch:2.8.0-py3.11-cuda12.8.1-cudnn-devel-ubuntu22.04, containerDiskInGb 150, network volume
`tela` (dataCenterId from the volume), volumeMountPath /workspace, startSsh, ports "22/tcp,8800/tcp",
env PUBLIC_KEY = the public key matching RUNPOD_SSH_KEY (derive with `ssh-keygen -y -f`), max $3.20/h (delete again if above).

Routes, all `Authorization: Bearer <user token>` (401 otherwise), JSON answers:
- `POST /card/start` -> creates the user's pod if it does not exist (name from GATE_USERS). Returns status (below).
  Never blocks more than ~5 s: creation only; readiness is polled with /card/status.
- `GET /card/status` -> `{"state": "none|starting|ready|stopping", "addr": "ip:port" of the agent (tcp 8800 public
  mapping) or null, "token": per-pod token or null, "cost_per_hr": float|null, "uptime_s": int|null, "name": pod name}`.
  When the pod's ssh port is public and the agent does not answer yet, the gate boots it (once, with a lock):
  over ssh copy `agent.py` to /root/dd/agent.py, write a fresh random token to /root/dd/token (0600), write
  the gate's own URL and the pod token into /root/dd/gate.json `{"url": ..., "token": ..., "idle_min": N}`, then
  `setsid nohup python3 /root/dd/agent.py > /root/dd/log/agent.log 2>&1 &`. The token is kept in memory by the gate
  (and re-read from the pod with `cat /root/dd/token` after a cold start of the gate). `state` is `ready` only when
  `GET http://addr/health` answers 200.
- `POST /card/stop` -> podTerminate of the user's pod. Also accepted with the *pod token* (`Authorization: Bearer <pod token>`,
  header `X-Pod: <pod id>`): that is how the agent stops its own pod after idling. Returns `{"stopped": true}`.
- `GET /` -> a one-line text: "datingsim gate".
Log one line per start/stop to stdout: time, user name, pod id, action, uptime and cost on stop. Nothing secret.
Cloud Run: `--min-instances 0 --max-instances 1 --cpu 1 --memory 512Mi --allow-unauthenticated`, service account
`ds-guest-relay` (exists, may read secrets; grant it access to the two new secrets). Container: python:3.11-slim +
openssh-client, stdlib only (urllib for RunPod GraphQL, as `cloud/rp.py`).

## Agent (on the pod, `gate/agent.py`, python3 stdlib only, port 8800, `ThreadingHTTPServer`)

Every request except `/health` needs `Authorization: Bearer <pod token>` (401 otherwise). Big bodies are raw bytes.
- `GET /health` -> 200 `{"ok": true, "idle_s": seconds since the last authorized request}`
- `POST /scripts` body = tar of files -> extracted into /root/dd, `sed -i 's/\r$//' *.sh; chmod +x *.sh`. 200 `{}`.
- `POST /start/<engine>` body JSON `{"cmd": "serve_pih3.sh 4"}` -> runs `bash /root/dd/<cmd>` (timeout 900 s), 200 `{"out": last 300 chars}`.
- `ANY /e/<port>/<path...>` -> plain HTTP proxy to `127.0.0.1:<port>/<path>` with the same method, body and
  Content-Type; status, body and Content-Type are passed back as they are. Only ports 8765, 8766, 8767, 1919 are allowed (403 otherwise).
  Streaming is not needed; read the whole answer. Timeout 1800 s.
- `POST /remake?frames=N&seed=S&pins=none,12,none` body = tar with g.mp4, p.txt, r0.png.. -> runs exactly the
  command in `dd/card.py` `_remake` (tela render --preset viggle-remake ...; `--pins` only when a pin is not none)
  in a fresh /root/rm/<ms> folder, returns the mp4 bytes (200, video/mp4) or 500 with the log tail as text. Folder removed after.
- `POST /faces` body = tar with ref.png, c_0.png.. -> `bash /root/dd/fid.sh; /workspace/fid/bin/python /root/dd/fid.py <dir>`,
  returns the scorer's last stdout line (JSON list) as the body; `[]` on any failure.
- `POST /render?size=WxH&seed=S&vae=minimax` body = tar with prompt.txt, ref1.png.. -> the fallback `tela render` of
  `Tela.render` (only used when an image engine has no port); returns the png.
- Idle stop: a thread checks every 60 s; when `idle_min` (from gate.json) passed since the last authorized request and no
  request is in flight, `POST <gate url>/card/stop` with the pod token and `X-Pod: $RUNPOD_POD_ID` (env on every pod); log it.

## Director side (`dd/card.py` class `Gate`, config card type `gate`)

config.json: `"gate": {"type": "gate", "label": "my card (gate)", "engines": {same as tela}}`, URL and token from
`director/.env`: `GATE_URL=https://...`, `GATE_TOKEN=...`. connect(): `POST /card/start`, then poll `/card/status`
every 5 s until `ready` (up to 15 min; the page shows "starting"), then `POST /scripts` with `pod/*`. `http(engine...)`
-> `/e/<engine port>/<path>`. remake/faces/render -> the agent routes above. status() -> the gate status + each engine's
/health through the agent. `stop()` -> `POST /card/stop`; a "Stop the card" item in the page's card menu.

## Safety net (2026-12-18)
The first pod ran 47 hours: the agent's own stop request was refused with 401 because the gate had scaled to zero and a new
instance held no pod token in memory, and X-Pod was empty (ssh sessions on a pod do not carry RUNPOD_POD_ID). Now the gate writes
the pod id into gate.json, verifies a pod token by reading /root/dd/token over ssh for the named pod (or for every user's pod
when none is named), and `POST /tick` stops any user pod whose agent reports idle longer than IDLE_MIN + 5 min. Cloud Scheduler
job `datingsim-gate-tick` (europe-west1) calls /tick every 10 minutes.
