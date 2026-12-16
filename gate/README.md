# The gate

A Director reaches its card without holding any key: the gate (Cloud Run `datingsim-gate`) keeps the RunPod key and
the ssh key and only starts, stops and reports one pod per user; the agent (`agent.py`, started on the pod by the gate)
does the work. Design: `SPEC.md`.

## Deploy

    python director\gate\deploy.py            secrets, account rights, build and deploy (safe to run again)
    python director\gate\deploy.py --code     only build and deploy the code

The address is printed and written to `url.txt`. Secrets: `ds-runpod-key` (from `game\.env`), `ds-gate-users`
(from `users.local.json`), `ds-ssh-key` (exists already, made by `cloud_app\deploy.py`).

## Add a user

Edit `users.local.json` (`{"<token>": {"name": "...", "pod": "ds-dir-..."}}`; a new token:
`python -c "import secrets; print(secrets.token_hex(16))"`), then `python director\gate\deploy.py --users`.
Give the user the gate address and the token (`GATE_URL=`, `GATE_TOKEN=` in their `director\.env`).
The file is not in git (`.gitignore`).

## Routes (all with `Authorization: Bearer <user token>`, 401 otherwise)

- `GET /` - "datingsim gate"
- `POST /card/start` - makes the user's pod (RTX PRO 6000, volume `tela`, ports 22 and 8800) if there is none; returns the status
- `GET /card/status` - `state` none / starting / ready / stopping, the agent's `addr` and the pod `token` once ready,
  `cost_per_hr`, `uptime_s`, `name`. Boots the agent on the pod over ssh when ssh is up and the agent is not answering.
- `POST /card/stop` - deletes the user's pod. The agent also calls it itself (pod token + `X-Pod: <pod id>`) after `IDLE_MIN` idle minutes.

The agent (port 8800, pod token): `/health`, `/scripts`, `/start/<engine>`, `/e/<port>/<path>` (engine proxy),
`/remake`, `/faces`, `/render` - see SPEC.md.

## Local test

    set GATE_ENV_FILE=<file with RUNPOD_GRAPH_API=, GATE_USERS=, PORT=>
    python director\gate\gate.py

`GET /card/status` for a user whose pod does not exist is safe (state "none"); `/card/start` really rents a card.
