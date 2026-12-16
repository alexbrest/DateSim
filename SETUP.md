# Setting up the Date Director on your PC

What you get: the whole Director, running on your machine, making pictures and clips on your own GPU card (rented on Alex's RunPod
account through a gate; you never see a key), with the dates, girls and locations in a shared Google Drive folder, so you both see
what the other made.

## 1. Install
- Python 3.11 or newer (python.org, tick "Add to PATH"), ffmpeg (on PATH; `winget install ffmpeg`), git.
- `pip install pillow numpy anthropic`
- Clone this repo: `git clone <the repo url> director`. Later, `git pull` gets Alex's changes.

## 2. Keys and paths: `director\.env`
Copy `.env.example` to `.env` and fill in:
- `ANTHROPIC_API_KEY` — your own Anthropic key (console.anthropic.com). The Director writes prompts and ideas with Claude; a date costs cents.
- `GATE_URL`, `GATE_TOKEN` — given to you by Alex. The token is yours alone: it starts and stops *your* card and nothing else.
- `DATA_DIR` — the shared data folder (next step).

## 3. The shared data folder (Google Drive)
- Accept the shared folder `DatingSim\data` in Google Drive. In the Drive app choose **Mirror files** (not Stream) for it, so the
  clips are on your disk and play without stalls. Let it sync fully once (several GB).
- Put its path in `.env` as `DATA_DIR`, for example `DATA_DIR=G:\My Drive\DatingSim\data`.
- Rule of thumb: edit your own dates; look at the other's. If you both save the same date in the same minute, Drive keeps a
  "conflicted copy" and one of you loses a pick. The Director keeps the takes of both when it notices, but not the picks.

## 4. Run
    python server.py
Open http://127.0.0.1:8820. Top right, pick the card **My card (RTX PRO 6000 through the gate)**. The card starts by itself when you
queue the first job (a few minutes, the status shows "starting"), or from the card menu, "Start my card". It stops itself after 30 idle
minutes, or from the menu, "Stop my card". Every running hour costs Alex money: stop it when you are done for the day.

## 5. Your own automations (plugins)
Everything the page does goes through plain HTTP routes of `server.py` (`/api2/...`). Write scripts beside the Director in `plugins\`
(yours are not in the repo unless you add them); `plugins\finish_date.py` is a worked example that finishes whole dates unattended.
Your Claude agent can read `server.py`, `dd\lib.py` and `README.md` to learn the routes and the key names (`idle.<stop>.<pose>`,
`state.<stop>.<pose>`, `change.<stop>.<a>_<b>`, `react.<stop>.<pose>.<like|dislike>`, `side.<stop>.<id>.<part>`, `lose.<stop>`, `win`,
`arrive`, `walk.<prev>.warm`). Do not change the Director's own files: a `git pull` would then conflict.
