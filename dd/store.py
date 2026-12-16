"""store.py: one date = one folder under data\\dates\\<id>\\ with date.json and files\\. Only the server writes date.json.
Nothing is deleted: a take that is dropped keeps its file and is only marked."""
import json, os, re, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]                 # director\
PROJECT = ROOT.parent                                      # the folder above (D:\Projects\DatingSim here; anything elsewhere)
VOICES = ROOT / "voices"                                   # ZONOS speaker codes (copied from cloud\zonos_voices\English)


def dotenv():
    """director\.env first, then game\.env of the big project if it is there: KEY=value lines into the environment, never printed.
    Keys: ANTHROPIC_API_KEY (the writer), GATE_URL and GATE_TOKEN (card type gate), DATA_DIR (where the shared data folder is)."""
    for f in (ROOT / ".env", PROJECT / "game" / ".env"):
        if not f.is_file(): continue
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1); os.environ.setdefault(k.strip(), v.split(" #")[0].strip().strip('"'))


dotenv()
CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
DATA = Path(os.environ.get("DATA_DIR") or (ROOT / CFG.get("data_dir", "data"))).resolve()
LOCK = threading.RLock()
REV = {"n": 1}                                             # bumped on every change; the page polls it

POSES = ["cold", "neutral", "warm", "flirty"]

DEFAULT_POSES = {
    "cold": {"still": "Now she is cool and reserved: her chin a little raised, her shoulders squared and drawn back, her weight on her back foot, "
                      "a cool, unimpressed look with her lips pressed lightly together",
             "video": "a cool, reserved, unimpressed look, her chin a little raised", "tone": "cool, slightly reserved"},
    "neutral": {"still": "She is calm and polite: upright and relaxed, a neutral, calm, attentive look, lips closed",
                "video": "a calm, level, attentive look", "tone": "polite, relaxed, friendly"},
    "warm": {"still": "Now she is warm and open: a wide, warm, open smile lighting up her face and her eyes, her head tilted a little to one side, "
                      "her weight shifted toward the camera, her shoulders relaxed",
             "video": "a wide warm smile, her head tilted a little, relaxed and open", "tone": "warm, open, friendly"},
    "flirty": {"still": "Now she is playful and flirtatious: a slow teasing half smile with her lips closed, her chin lowered a little and her eyes "
                        "looking up into the lens, one shoulder turned slightly toward the camera, her weight on one hip",
               "video": "a playful, teasing half smile, her chin lowered a little, her eyes looking up into the lens", "tone": "playful, flirtatious"},
}


def bump():
    REV["n"] += 1


def slug(s):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:40] or "date"


def folder(did):
    if not re.fullmatch(r"[a-z0-9_]+", did): raise ValueError("bad date id")
    return DATA / "dates" / did


def dates():
    out = []
    for f in sorted((DATA / "dates").glob("*/date.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8")); out.append({"id": d["id"], "title": d["title"], "made": d.get("made")})
        except (OSError, ValueError, KeyError): pass
    return out


def load(did):
    with LOCK:
        return json.loads((folder(did) / "date.json").read_text(encoding="utf-8"))


def save(d):
    with LOCK:
        f = folder(d["id"]) / "date.json"; f.parent.mkdir(parents=True, exist_ok=True)
        t = f.with_suffix(".tmp"); t.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8"); os.replace(t, f)
        bump()


def new(title):
    did = slug(title); n = 2
    while folder(did).exists(): did = f"{slug(title)}_{n}"; n += 1
    d = {"id": did, "title": title, "made": time.strftime("%Y-%m-%d %H:%M"),
         "woman": {"name": "", "look": "", "short": ""},
         "place": {"name": "", "look": "", "short": "", "sound": "Quiet room tone.", "seated": False},
         "poses": json.loads(json.dumps(DEFAULT_POSES)),
         "stops": [{"id": "s1", "name": "Start", "look": "", "short": "", "framing": "", "posture": "", "posture_video": "", "first": None,
                    "move": {"kind": "start", "how": ""}}],
         "tree": None, "voice": CFG.get("voice", "Savannah_en-American_F_1"),
         "engines": dict(CFG.get("engine_defaults", {})), "slots": {}}
    save(d); return d


def slot(d, sid):
    return d["slots"].setdefault(sid, {"takes": [], "pick": None, "prompt": None, "note": "", "engine": None})


def take_path(did, rel):
    p = (folder(did) / "files" / rel).resolve()
    if folder(did).resolve() not in p.parents: raise ValueError("bad path")
    return p


def picked(d, sid):
    s = d["slots"].get(sid)
    if not s or not s.get("pick"): return None
    return next((t for t in s["takes"] if t["id"] == s["pick"] and t.get("file")), None)
