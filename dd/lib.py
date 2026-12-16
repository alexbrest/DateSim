"""lib.py: the new flow's library. Three kinds of things, each a folder under data\\lib\\<kind>\\<id>\\ with one json and its pictures:
  girls    a woman: her look, her personality, her voice, her character sheet (an item)
  places   a location with nobody in it: its look and its picture (an item)
  pairs    one woman in one location: the first still (an item) and the further places / moments (spots, each an item)
An item is {prompt, takes, pick}: the text the user writes, every picture made for it, and the one he chose.
Nothing is deleted: a dropped take or a removed spot is only marked. One worker renders, one picture at a time, on the chosen card."""
import sys, base64, hashlib, io, json, random, re, shutil, subprocess, tempfile, threading, time
from pathlib import Path
from PIL import Image, ImageFilter
from . import store, card, jobs, prompts, writer

LIB = store.DATA / "lib"
KINDS = {"girls": "sheet", "places": "plate", "pairs": "first"}
W, H = 1216, 512
QUEUE, WAKE, NOW = [], threading.Event(), {"job": None}
WARM = store.DEFAULT_POSES["warm"]["video"]


def item(prompt=""): return {"prompt": prompt, "takes": [], "pick": None}


def folder(kind, oid):
    if kind not in KINDS or not re.fullmatch(r"[a-z0-9_]+", oid): raise ValueError("bad id")
    return LIB / kind / oid


FORMAT = 1                      # the it.json layout. Bump it and add a step to MIGRATE when the layout changes: another Director that
MIGRATE = {}                    # pulls the code later must still open the dates made before. MIGRATE[n] turns a format n-1 object into n.
_SEEN = {}                      # (kind, id) -> mtime of the it.json a load() read, for the re-read before a save (shared data folder)


def migrate(o):
    v = o.get("v", 0)
    while v < FORMAT:
        v += 1
        if v in MIGRATE: MIGRATE[v](o)
    o["v"] = FORMAT
    return o


def merge_takes(o, d):
    """o is about to be written over d, which someone else saved since o was read: keep every take d has that o lacks (another
    Director's worker added them), o's picks and words win. Walks both in step: dicts by key, lists of {id} items by id."""
    if isinstance(o, dict) and isinstance(d, dict):
        for k, v in d.items():
            if k == "takes" and isinstance(v, list) and isinstance(o.get(k), list):
                have = {t.get("id") for t in o[k]}; o[k].extend(t for t in v if t.get("id") not in have)
            elif k in o: merge_takes(o[k], v)
            elif k.startswith("still.") or k.startswith("spot:") or isinstance(v, dict) and "takes" in v: o[k] = v     # a thing only d has
    elif isinstance(o, list) and isinstance(d, list) and all(isinstance(x, dict) and "id" in x for x in o + d):
        by = {x["id"]: x for x in o}
        for x in d:
            if x["id"] in by: merge_takes(by[x["id"]], x)
            else: o.append(x)


def load(kind, oid):
    f = folder(kind, oid) / "it.json"
    o = migrate(json.loads(f.read_text(encoding="utf-8"))); _SEEN[(kind, oid)] = f.stat().st_mtime_ns
    if kind == "places": o.setdefault("spots", [])
    if kind == "pairs" and (folder("places", o.get("place", "")) / "it.json").is_file(): sync(o, load("places", o["place"]))
    return o


def sync(o, p):
    """the places of a date are the places of its location (user, 2026-12-13): each one gets its own item in the date, under the same id"""
    for ps in p.get("spots", []):
        s = next((x for x in o["spots"] if x["id"] == ps["id"]), None)
        if not s: s = {"id": ps["id"], "name": ps["name"], **item("")}; o["spots"].append(s)
        s["name"] = ps["name"]; s["removed"] = bool(ps.get("removed")); s["loc"] = True
    o["first_name"] = (p.get("plate") or {}).get("name") or "Start"
    order = {ps["id"]: i for i, ps in enumerate(p.get("spots", []))}     # the date follows the order of its location's places
    o["spots"].sort(key=lambda s: (0, order[s["id"]]) if s["id"] in order and s.get("loc") else (1, 0))


def save(kind, o):
    f = folder(kind, o["id"]); f.mkdir(parents=True, exist_ok=True); it = f / "it.json"
    seen = _SEEN.get((kind, o["id"]))
    if seen and it.is_file() and it.stat().st_mtime_ns != seen:                     # changed under us (the other PC, through the shared folder)
        try: merge_takes(o, json.loads(it.read_text(encoding="utf-8")))
        except ValueError: pass
    o["v"] = FORMAT
    tmp = f / "it.json.tmp"; tmp.write_text(json.dumps(o, ensure_ascii=False, indent=1), encoding="utf-8"); tmp.replace(it); _SEEN[(kind, o["id"])] = it.stat().st_mtime_ns; store.bump()      # whole or not at all: the page reads while we write


def everything():
    out = {}
    for k in KINDS:
        d = LIB / k
        out[k] = sorted((json.loads((p / "it.json").read_text(encoding="utf-8")) for p in d.iterdir() if (p / "it.json").is_file()),
                        key=lambda o: o.get("made", "")) if d.is_dir() else []
    for p in out.get("places", []): p.setdefault("spots", [])
    for d in out.get("pairs", []):
        pl = next((p for p in out.get("places", []) if p["id"] == d.get("place")), None)
        if pl: sync(d, pl)
    return out


def new(kind, B):
    name = (B.get("name") or "").strip()
    if kind == "pairs":
        g, p = load("girls", B["girl"]), load("places", B["place"]); name = f"{g['name']} at {p['name']}"
        if B.get("outfit") and not any(x["id"] == B["outfit"] for x in g.get("outfits", [])): raise ValueError("no such outfit")
    if not name: raise ValueError("it needs a name")
    oid = store.slug(name); n = 2
    while folder(kind, oid).exists(): oid = f"{store.slug(name)}_{n}"; n += 1
    o = {"id": oid, "name": name, "made": time.strftime("%Y-%m-%d %H:%M:%S")}
    if kind == "girls": o.update(look="", person={}, voice=store.CFG.get("voice"), ref=None, sheet=item())
    elif kind == "places": o.update(plate={"name": "Entrance", **item()}, spots=[])
    else: o.update(girl=B["girl"], place=B["place"], outfit=B.get("outfit") or None, first=item(), spots=[])
    save(kind, o); return o


def remove(kind, oid):
    """delete a woman, a location or a date from the library. Its folder is moved to data\\lib\\_trash (nothing is erased)."""
    with store.LOCK:
        o = load(kind, oid)
        if kind != "pairs":
            used = [p["name"] for p in everything()["pairs"] if p.get("girl" if kind == "girls" else "place") == oid]
            if used: raise ValueError(f"{o['name']} is used by the date {used[0]}{' and others' if len(used) > 1 else ''}: delete that date first")
        t = LIB / "_trash"; t.mkdir(exist_ok=True)
        shutil.move(str(folder(kind, oid)), str(t / f"{kind}_{oid}_{time.strftime('%Y%m%d_%H%M%S')}")); store.bump()


def find(o, kind, key):
    """the item `key` of object o: sheet | plate | first | spot:<id>, or a clip of a pair (state.* idle.* change.* walk.* win lose.*)"""
    if is_clip(key) or is_still(key):
        if kind != "pairs": raise ValueError("no such piece")
        return o.setdefault("clips", {}).setdefault(canon(key), item())
    if key.startswith("spot:"):
        for s in o.get("spots", []):
            if s["id"] == key[5:]: return s
        raise ValueError("no such place")
    if key.startswith("outfit:") and kind == "girls":
        for s in o.get("outfits", []):
            if s["id"] == key[7:]: return s
        raise ValueError("no such outfit")
    if key.startswith("photo:") and kind == "girls":
        for s in o.get("photos", []):
            if s["id"] == key[6:]: return s
        raise ValueError("no such photo")
    if key != KINDS[kind]: raise ValueError("no such piece")
    return o[key]


def bare(look):
    """her look without what she wears (an outfit sheet dresses her anew)"""
    return re.split(r",?\s+(?:wearing|dressed in)\s", look, 1)[0].rstrip(" .,") + "."


def url(kind, oid, name): return f"/lf/{kind}/{oid}/{name}"


def picked(kind, o, key):
    it = find(o, kind, key)
    t = next((t for t in it["takes"] if t["id"] == it["pick"]), None)
    if t and t.get("engine") == "placeholder" and jobs.STATE["card"] != "mock":      # an empty frame is no reference for a real picture
        raise ValueError(f"the chosen picture of {o.get('name', 'this')} is a stand-in: make or choose a real one first")
    if kind == "places" and it.get("end"): return folder(kind, o["id"]) / it["end"]      # a stop of a location is its end frame
    return (folder(kind, o["id"]) / (t.get("frame") or t["file"])) if t else None      # else the last frame of its chosen clip


# ---- clips of a pair. Keys: state.<place>.<pose>  idle.<place>.<pose>  change.<place>.<a>_<b>  react.<place>.<pose>.like|dislike
#      walk.<place>.<pose>  win  lose.<place>  side.<place>.<k>.away|hold|back.  <place> is "first" or a spot id.
#      The moods sit in a row, cold - neutral - warm - flirty, and a change only goes between neighbours, both ways (user, 2026-12-15).
#      The warm look of a place is its still; the other looks are the last frame of their state clip: neutral and flirty are made from warm,
#      cold from neutral. The three changes back (neutral->warm, flirty->warm, cold->neutral) are change clips between the two pictures.
#      Each look has its own idle loop and a like and a dislike reaction (short, back to the look at the end). She leaves from cold only.
FRAMES = {"state": 73, "idle": 124, "change": 56, "walk": 124, "win": 124, "lose": 124, "arrive": 124, "side": 72, "react": 48}
ROW = ["cold", "neutral", "warm", "flirty"]
INTO = {"neutral": "warm", "flirty": "warm", "cold": "neutral"}          # the look a state clip starts from
BACK = {q: f"change.{{}}.{q}_{a}" for q, a in INTO.items()}              # the change back, per place
REACT = {"like": "a small pleased reaction to what he just said: her eyes brighten and the corners of her lips lift for a moment, a tiny nod",
         "dislike": "a small displeased reaction to what he just said: her eyes narrow a touch and her lips press together for a moment, a tiny shake of the head"}
SIDE = {"away": 72, "hold": 124, "back": 72, "quick": 100}      # a sidelook (user, 2026-12-15): the camera leaves her for a thing beside her, holds on it, comes back;
                                                                # "quick" (user, same night) is the look and the look back in one 4 s clip, pinned on her still at both ends
POSE = {k: v["video"] for k, v in store.DEFAULT_POSES.items()}
DIRECT = {
    "state": {"cold": "her calm look cools, she straightens up and draws back a little, her chin lifts and her look turns cool and unimpressed",
              "neutral": "her smile settles and her face relaxes into a calm, attentive look",
              "flirty": "she lowers her chin a little, turns one shoulder toward the camera and her smile becomes a slow teasing half smile"},
    "idle": prompts.DEFAULT_NOTE["idle"], "change": "her pose and expression change",
    "walk": "she turns and walks on, and the camera follows her", "win": prompts.DEFAULT_NOTE["win"], "lose": prompts.DEFAULT_NOTE["loss"],
    "react": REACT,
}


WALK = {5: 124, 7: 172, 10: 244}      # the walk to the next place can be longer (user, 2026-12-14): seconds -> frames


def nframes(it, key):
    p = canon(key).split("."); sub = p[0]
    if sub == "side": return SIDE.get(p[3], 72)
    return WALK.get(it.get("secs"), FRAMES[sub]) if sub == "walk" else FRAMES[sub]


def side_of(o, pid, sid):
    for x in (o.get("sides") or {}).get(pid, []):
        if x["id"] == sid and not x.get("removed"): return x
    raise ValueError("no such sidelook")


def is_clip(key): return key.split(".")[0] in FRAMES
# her still at a stop as a step of its own (user, 2026-12-15: the pinned still was only seen after the whole remake): still.first | still.<spot id>
def is_still(key): return key.startswith("still.")
def still_key(stop): return "still." + ("first" if stop == "first" else stop[5:])
def still_stop(key): return "first" if key[6:] == "first" else "spot:" + key[6:]


def canon(key):
    """a change into a look from the look it is made from IS that look's state clip (warm_neutral, warm_flirty, neutral_cold); and she leaves
    from cold only, so lose.<place>.<anything> is lose.<place>"""
    p = key.split(".")
    if p[0] == "change" and len(p) > 2 and "_" in p[2]:
        a, b = p[2].split("_", 1)
        if INTO.get(b) == a: return f"state.{p[1]}.{b}"
    if p[0] == "lose" and len(p) > 2: return f"lose.{p[1]}"
    return key


def places(o):
    return [{"id": "first", "name": o.get("first_name") or "Start"}] + [{"id": s["id"], "name": s["name"]} for s in sorted(o.get("spots", []), key=lambda s: not s.get("loc")) if not s.get("removed")]   # the location's places first, in its order, then the date's own older ones


def still(o, pid, pose):
    """the picture of a place in a pose"""
    name = next((p["name"] for p in places(o) if p["id"] == pid), None)
    if name is None: raise ValueError("no such place")
    if pose == "warm":
        f = picked("pairs", o, "first" if pid == "first" else "spot:" + pid)
        if not f: raise ValueError(f"choose the still of {name} first")
        return f
    it = find(o, "pairs", f"state.{pid}.{pose}"); t = next((t for t in it["takes"] if t["id"] == it["pick"]), None)
    if not t: raise ValueError(f"make the {pose} state of {name} first")
    return folder("pairs", o["id"]) / t["last"]


def build_clip(o, key):
    """(prompt, {first, last} as paths, frames)"""
    key = canon(key); p = key.split("."); sub = p[0]
    g, pl = load("girls", o["girl"]), load("places", o["place"]); P = places(o)
    it = find(o, "pairs", key); note = prompts.low(it["prompt"].strip()); n = nframes(it, key); T = n / prompts.FPS
    who = prompts.low(g.get("look") or "the woman of <Picture 1>")
    where = prompts.low(pl["name"])
    live = "Live-action, photorealistic, natural skin texture. "
    static = f"A static locked-off tripod shot at {where}. "
    hand = f"One continuous handheld shot at {where}. The camera is the eyes of the man on a date with her. "
    locked = " The camera stays locked off on the tripod for the whole shot: framing, focus and exposure stay fixed. One continuous shot."
    silent = " Her lips stay softly closed, she is silent."
    end = "\n\noverall_soundscape: Quiet room tone.\n\nnon_diegetic_music: N/A"
    if sub == "win":
        pid = P[-1]["id"]; first = still(o, pid, "flirty")
        return (prompts.head([0]) + live + hand + f"At the start {who} is facing the camera with {POSE['flirty']}, exactly as in <Picture 1>. "
                + prompts.dot(prompts.cap(note or DIRECT["win"])) + " " + prompts.SAME + silent + " One continuous shot." + end), {"first": first, "last": None}, n
    pid = p[1]
    if sub == "lose":
        pose = "cold"                                               # she leaves from cold only (user, 2026-12-15)
        first = still(o, pid, pose)
        return (prompts.head([0]) + live + hand + f"At the start {who} is facing the camera with {POSE[pose]}, exactly as in <Picture 1>. "
                + prompts.dot(prompts.cap(note or DIRECT["lose"])) + " " + prompts.SAME + silent + " One continuous shot." + end), {"first": first, "last": None}, n
    if sub == "react":
        pose, how = p[2], p[3]; f = still(o, pid, pose)
        return (prompts.head([0, T]) + live + static + f"{prompts.cap(who)} is facing the camera with {POSE[pose]}, exactly as in <Picture 1>. "
                f"{prompts.cap(note or REACT[how])}, and then her face settles back: at the end of the shot she is back exactly as in the first frame, "
                "the same look, the same pose. She stays in the same place, at the same size in the frame." + silent + locked + end), {"first": f, "last": f}, n
    if sub == "state":
        pose = p[2]; frm = INTO.get(pose, "warm"); first = still(o, pid, frm)
        return (prompts.head([0]) + live + static + f"At the start {who} is facing the camera with {POSE[frm]}, exactly as in <Picture 1>. Then, in one "
                f"smooth, natural movement, {note or DIRECT['state'][pose]}: she ends with {POSE[pose]}, her face square to the lens, and holds it, perfectly "
                "still, until the end of the shot. She stays in the same place, at the same size in the frame." + silent + locked + end), {"first": first, "last": None}, n
    if sub == "side":
        sd = side_of(o, pid, p[2]); what = prompts.low(sd["what"].strip().rstrip(".")); part = p[3]; warm = still(o, pid, "warm")
        if part == "quick":
            return (prompts.head([0, T]) + live + hand + f"At the start {who} is facing the camera with {POSE['warm']}, exactly as in <Picture 1>. "
                    + (prompts.dot(prompts.cap(note)) + " " if note else "") + f"The camera turns away from her, in one smooth handheld move, to glance at {what} beside them: "
                    f"At 00:01.500, {what} fills the frame, in sharp focus, and she is out of the frame; the camera rests on it for a moment. At 00:02.500, the camera turns "
                    f"back to her in one smooth handheld move: at the end of the shot {who} is facing the camera with {POSE['warm']}, exactly as in <Picture 2>, the same framing as at the start. "
                    + prompts.SAME + silent + " One continuous shot." + end), {"first": warm, "last": warm}, n
        if part == "away":
            return (prompts.head([0]) + live + hand + f"At the start {who} is facing the camera with {POSE['warm']}, exactly as in <Picture 1>. "
                    + (prompts.dot(prompts.cap(note)) + " " if note else "") + f"The camera turns away from her, in one smooth handheld move, to look at {what} beside them, "
                    f"and settles on it: at the end of the shot {what} fills the frame, in sharp focus, and she is out of the frame. " + prompts.SAME + silent + " One continuous shot." + end), {"first": warm, "last": None}, n
        aw = find(o, "pairs", f"side.{pid}.{p[2]}.away"); t = next((t for t in aw["takes"] if t["id"] == aw["pick"]), None)
        if not t: raise ValueError("make the look away first: the hold and the look back start on its last frame")
        thing = folder("pairs", o["id"]) / t["last"]
        if part == "hold":
            return (prompts.head([0, T]) + live + static.replace("tripod shot", "handheld shot, held almost still,") + f"The frame shows {what}, exactly as in <Picture 1>, and holds on it. "
                    + (prompts.dot(prompts.cap(note)) + " " if note else "Only the smallest natural movement: a slow breath of the handheld camera, light shifting a little. ")
                    + "At the end of the shot the frame is back exactly as in the first frame. Nobody enters the frame." + end), {"first": thing, "last": thing}, n
        return (prompts.head([0, T]) + live + hand + f"At the start the frame shows {what}, exactly as in <Picture 1>. " + (prompts.dot(prompts.cap(note)) + " " if note else "")
                + f"The camera turns back, in one smooth handheld move, to her: at the end of the shot {who} is facing the camera with {POSE['warm']}, exactly as in <Picture 2>. "
                + prompts.SAME + silent + " One continuous shot." + end), {"first": thing, "last": warm}, n
    if sub == "idle":
        pose = p[2]; f = still(o, pid, pose)
        return (prompts.head([0, T]) + live + static + f"{prompts.cap(who)} is facing the camera with {POSE[pose]}. For the whole shot she stays as she is and "
                f"waits: {note or DIRECT['idle']}." + silent + " At the end of the shot she is back exactly as in the first frame." + locked + end), {"first": f, "last": f}, n
    if sub == "change":
        a, b = p[2].split("_")
        if a not in ROW or b not in ROW or abs(ROW.index(a) - ROW.index(b)) != 1: raise ValueError("a change goes between neighbouring looks only: cold - neutral - warm - flirty")
        fa, fb = still(o, pid, a), still(o, pid, b)
        return (prompts.head([0, T]) + live + static + f"{prompts.cap(who)} is facing the camera with {POSE[a]}, exactly as in <Picture 1>. In one smooth, "
                f"natural movement {note or DIRECT['change']}: she ends with {POSE[b]}, exactly as in <Picture 2>, and holds it until the end of the shot. "
                "She stays in the same place." + silent + locked + end), {"first": fa, "last": fb}, n
    pose = p[2]; i = next(i for i, x in enumerate(P) if x["id"] == pid)
    if i + 1 >= len(P): raise ValueError("this is the last place: there is nowhere to walk on to")
    nxt = P[i + 1]; fa, fb = still(o, pid, pose), still(o, nxt["id"], pose); t1, t2 = max(1, round(T * 0.15)), round(T * 0.72)
    return (prompts.head([0, T]) + live + hand + f"At the start {who} is facing the camera with {POSE[pose]}, exactly as in <Picture 1>. She moves first and "
            f"the camera follows her. 0 to {t1} second{'s' if t1 > 1 else ''}: she gives a small nod toward the way ahead, her eyes on the lens. {t1} to {t2} "
            f"seconds: {note or DIRECT['walk']}; the camera walks with her, handheld, a step behind and beside her, keeping her in the frame as the room "
            f"glides past, the background moving steadily across the frame like in a real tracking shot. {t2} to {round(T)} seconds: she stops, turns to face "
            f"the camera and looks straight into the lens, with {POSE[pose]}, exactly as in <Picture 2>. " + prompts.SAME + silent + " One continuous shot."
            + end), {"first": fa, "last": fb}, n


# ---- prompts
def date_fit(o, g):
    """the outfit a date is made in: the chosen one, else the first real outfit that has a sheet (user, 2026-12-15), else None: her character sheet"""
    fits = [x for x in g.get("outfits", []) if not x.get("removed")]
    fit = next((x for x in fits if x["id"] == o.get("outfit")), None)
    return fit or next((x for x in fits if picked("girls", g, "outfit:" + x["id"])), None)


PHOTO = ("A photo from the dating-app profile of the woman in <Picture 1>, which is her character sheet: she is exactly that woman, with her face, "
         "eyes, skin, hair, body shape and build taken from it.{look} The photo: {text} It looks like a real photo taken on a phone by her or a "
         "friend, as people post on dating apps: a candid, natural moment, natural light, real unretouched skin, a little depth of field, portrait "
         "format. She is the only person in the frame, seen straight from the camera; her face is clearly seen and in focus.")


def build(kind, o, key):
    """(prompt, refs as paths, the sub the card needs). Raises ValueError with what is missing."""
    if is_clip(key):
        if kind != "pairs": raise ValueError("no such piece")
        return build_clip(o, key)[:2] + ("clip",)
    it = find(o, kind, key); text = prompts.dot(prompts.cap(it["prompt"].strip())) if it["prompt"].strip() else ""
    if kind == "girls":
        look = prompts.dot(prompts.low(o.get("look") or "").strip()) if (o.get("look") or "").strip() else ""
        if key.startswith("outfit:"):                      # another outfit: her own chosen sheet is the reference, only the clothes are new
            sheet = picked("girls", o, "sheet")
            if not sheet: raise ValueError("choose her character sheet first: an outfit is made from it")
            if not text: raise ValueError("describe the outfit first")
            return (prompts.SHEET + " She is exactly the woman of <Picture 1>, which is her own character sheet: take her face, eyes, skin, hair, body "
                    f"shape, build and proportions from it{': ' + bare(look) if look else '.'} She is dressed anew: in every panel she wears "
                    f"{prompts.low(text)}"), [sheet], "sheet"
        if key.startswith("photo:"):                       # a dating-profile photo: her sheet is the reference, the idea says the rest
            sheet = picked("girls", o, "sheet")
            if not sheet: raise ValueError("choose her character sheet first: her photos are made from it")
            if not text: raise ValueError("say what the photo shows first, or roll the dice")
            return (PHOTO.format(look=(" " + bare(look)) if look else "", text=prompts.low(text))), [sheet], "photo"
        ref = folder(kind, o["id"]) / o["ref"] if o.get("ref") else None
        look = bare(look) if look else ""                    # her own sheet is in underwear; clothes belong to her outfits
        if ref: return (prompts.SHEET + (f" She is: {look}" if look else "") + " " + prompts.UNDER + (f" {text}" if text else "")), [ref], "sheet"
        if not look: raise ValueError("describe her look first, or give a reference photo")
        return (prompts.SHEET.replace("of the woman in <Picture 1>", f"of one woman: {look[:-1]}") + " " + prompts.UNDER
                + (f" {text}" if text else "")), [], "sheet"
    if kind == "places":
        if not text: raise ValueError("describe this place first" if key.startswith("spot:") else "describe the location first")
        # the location picture is the date's own frame with her seat still empty, so the first still only has to seat her in it (user, 2026-12-13)
        prev = before(o, key); first = picked("places", o, prev) if prev else None
        if prev and not first: raise ValueError(f"make {find(o, 'places', prev).get('name') or 'the stop before'} first: this clip starts on its end frame")
        P = parts(o, key); words = timed(it["prompt"]) if full(it["prompt"]) else " ".join(x for x in (P["look"], P["about"], P["plan"], P["action"], P["ending"]) if x)      # a prompt the writer wrote out carries the look itself
        return " ".join(words.split()), {"first": first, "last": (folder("places", o["id"]) / it["end"]) if it.get("end") else None}, "pclip"
    g, p = load("girls", o["girl"]), load("places", o["place"])
    look = prompts.dot(prompts.low(g.get("look") or "the woman of the character sheet"))
    fit = date_fit(o, g)                                   # every stop is made in the outfit chosen for the date (user, 2026-12-14)
    if is_still(key):                                      # her still at a stop: the stand-in's frame, her sheet (and its face crop, added by the job)
        sk = still_stop(key); sheet = picked("girls", g, "outfit:" + fit["id"]) if fit else picked("girls", g, "sheet")
        if not sheet: raise ValueError(f"choose a {'sheet for the outfit ' + fit['name'] if fit else 'character sheet for ' + g['name']} first")
        if sk != "first" and not find(o, "pairs", sk).get("loc"): raise ValueError("this stop is not one of the location's stops")
        frame = picked("places", p, "plate" if sk == "first" else sk)
        if not frame: raise ValueError("the stand-in's frame of this stop is missing: make the location's stop first")
        return face3((fit or {}).get("prompt") or "her outfit of the character sheet", pose_words(frame)), [frame, sheet], "hstill"
    if fit:                                                # this date is in another outfit: its sheet, and its words in place of her usual clothes
        sheet = picked("girls", g, "outfit:" + fit["id"]); look = prompts.dot(bare(look)[:-1] + ", wearing " + prompts.low(fit["prompt"].strip()).rstrip("."))
        if not sheet: raise ValueError(f"choose a sheet for the outfit {fit['name']} first")
    else: sheet = picked("girls", g, "sheet")
    if not sheet: raise ValueError(f"choose a character sheet for {g['name']} first")
    if key == "first":
        plate = picked("places", p, "plate")
        if not plate: raise ValueError(f"choose a picture for {p['name']} first")
        return FIRST + (f" {text}" if text else ""), [plate, sheet], "still"
    if it.get("loc"):                                      # a stop of the location: its own chosen frame, with her in the stand-in's place
        ps = next(x for x in p["spots"] if x["id"] == it["id"]); frame = picked("places", p, "spot:" + ps["id"])
        if not frame: raise ValueError(f"choose a picture for {ps['name']} in the location {p['name']} first")
        return FIRST + (f" {text}" if text else ""), [frame, sheet], "still"
    first = picked("pairs", o, "first")
    if not first: raise ValueError("choose the picture of the first stop before adding a moment of your own")
    if not text: raise ValueError("describe this place or moment first")
    return ("A new photograph of the same evening as <Picture 1>: the same woman in the same outfit, the same place or one that belongs to it, the same "
            "cinematic colour grade and exposure. <Picture 1> shows her and the look of the date; <Picture 2> is her character sheet and shows exactly "
            f"who she is{'' if fit else ', her face, hair and build'}: {look} What is new in this photograph: {text} {prompts.SQUARE} with {WARM}, lips closed. She is as large in the frame as in "
            "<Picture 1>, framed from the chest up, the camera at the eye level of a person opposite her. She is in sharp focus, the place behind her "
            "softly blurred with a shallow depth of field. Her clothes, shoes and jewellery are exactly those she wears in <Picture 1>, every piece the "
            "same in cut, fabric and colour. Photorealistic, natural skin texture."), [first, sheet], "still"


# ---- a location is made one clip at a time (user, 2026-12-14): he writes a few broad words per stop, the clip of a stop starts on the frame he
# chose for the stop before, and he picks the frame that is the stop. The fixed look is the wording of the 4 December composition lab, which
# he found better than writer.FRAME (rnd\\scene_change\\hookah, chain, chain2): broad, an attractive flirty stand-in, three depth layers.
LOOK = ("A scene from a romantic feature film: an intimate, flirtatious evening date. The camera is her date's own eyes, handheld at eye level, and she is the "
        "only person in the frame. She is a naturally beautiful, attractive young Caucasian woman with fair skin and light brown hair, with a flirty expression: a slow teasing smile, her head tilted, her "
        "posture playful and open. The shot is built in three clear depth layers: in the foreground, soft out-of-focus things of the place close to the lens; "
        "in the mid-ground, in sharp focus, her; in the background, deep and at several distances, the place softly blurred. Lighting motivated by the "
        "practical lamps and signs of the place, a warm rim light separating her from the background. Shot on 35mm motion-picture film with a cinema camera, "
        "shallow depth of field with the focus on her eyes, soft bokeh, fine film grain, a rich warm grade. Real photographic realism: real unretouched skin, "
        "real hair with flyaway strands, real fabric texture. ")
PACE = {"calm": "Everything moves at an unhurried, easy pace: her gestures slow and soft, the camera turning gently, with quiet moments between the beats.",
        "natural": "Everything moves at its natural real-time pace, as in life: her gestures and steps quick and light, the camera turning at normal speed, "
                   "and the action fills the clip from the first second to the last.",
        "quick": "Everything moves briskly, at a lively fast pace: her gestures and steps quick and energetic, the camera turning at fast speed, one beat "
                 "right after the other, with the action filling every second of the clip."}
# Shot sizes in H3's own vocabulary, each with where the bottom edge of the frame falls (user, 2026-12-15: the old one-clause wording was
# not followed; the research says name the framing concretely and tie it to a time)
SHOT = {"close": "in a close-up: the bottom edge of the frame at her shoulders, her face large, filling most of the height of the frame",
        "medium": "in a medium shot: the bottom edge of the frame at her hips, her head near the top of the frame, a couple of steps from the lens",
        "waist": "in a medium close shot: the bottom edge of the frame at her waist, her head near the top of the frame, her whole upper body and both "
                 "arms in the frame, her face about a third of the height of the frame, a step and a half from the lens",
        "wide": "in a wide shot: she is seen full length from her head to her feet with room above and below, small in the frame, her face a tenth of "
                "the height of the frame, several steps from the lens"}
SIDE = {"left": "placed off centre on the left third of the wide frame, with the open two thirds of the frame on her right side",
        "right": "placed off centre on the right third of the wide frame, with the open two thirds of the frame on her left side",
        None: "placed off centre, on the left third or the right third of the wide frame, with the open two thirds of the frame on her other side"}
# said once more before the action, so the model plans the shot for it (the end beat alone drifted closer: waist came out at the chest, 2026-12-15)
SHOT_SHORT = {"close": "a close-up, the bottom edge of the frame at her shoulders",
              "medium": "a medium shot, the bottom edge of the frame at her hips",
              "waist": "a medium close shot, the bottom edge of the frame at her waist, her face about a third of the frame height",
              "wide": "a wide shot, her full length small in the frame"}


def plan_words(it, first):
    """OFF (2026-12-15): said up front, the end framing took over the whole clip and the wide opening the user wrote was lost (chain_test t47-t48)"""
    return ""
    if it.get("end"): return ""
    shot = SHOT_SHORT.get(it.get("shot")) or SHOT_SHORT["medium" if first else "waist"]
    return f"The shot ends in {shot}, and the camera comes to a stop there."


def ending_words(it, first, secs=None):
    """the default end framing of a stop from its own picks: shot size (medium for the first stop, waist up after), side, (user, 2026-12-15).
    With the clip length it is a timed beat one second before the end (timestamps land within 0.1 s; a bare 'at the end' drifts)"""
    shot = SHOT.get(it.get("shot")) or SHOT["medium" if first else "waist"]
    at = f"At {int(max(1, secs - 1)) // 60:02d}:{max(1, secs - 1) % 60:06.3f}, " if secs else "At the end of the shot "
    return (f"{at}she has turned to face the camera and the camera settles on its final framing: she is {shot}, her face and both shoulders "
            f"square to the lens, her eyes on the lens, {SIDE.get(it.get('side'))} showing the place running back into the distance. "
            f"The camera then holds completely still on this framing, at this distance, until the end of the shot.")


ENDING = ending_words({}, False)
ENDING_FIRST = ending_words({}, True)      # the first stop is the start of the date: they are not close yet, so she ends further away


def timed(text):
    """his beats with times -> H3's timestamp form (measured on the web, 2026-12-15: 'At 00:02.000, ...' lands within 0.1 s; ranges and
    'early in the clip' drift 0.3-1.2 s). A beat starts a line or a sentence with its time: '2s: she turns', '0:04.5 - she stops', 'at 7 s she
    looks up'. A beat at 0 is left without a time (H3's guide: no timestamp on the first shot)."""
    def one(m):
        t = next(g for g in m.groups()[1:] if g).replace(",", ".")
        mm, ss = t.split(":") if ":" in t else ("0", t)
        sec = int(mm) * 60 + float(ss)
        if sec <= 0: return m.group(1)
        return f"{m.group(1)}At {int(sec // 60):02d}:{sec % 60:06.3f}, "
    T = r"\d{1,2}:\d{1,2}(?:[.,]\d+)?|\d+(?:[.,]\d+)?"
    U = r"\s*(?:seconds|sec|s)?\b"
    rng = rf"({T}){U}\s*(?:-|–|—|to)\s*(?:{T}){U}"                           # "0 - 1s", "1s to 2s": the beat starts at the first time
    text = re.sub(rf"(?im)^\s*(?:{rng}|(?:{T}){U})\s*[:\-–—]?\s*$\n?", "", text or "")      # a beat with a time and no words (an empty row) is dropped
    # a line that ends with a time or a range: "door opens 0 - 1s" -> "0 - 1s: door opens"
    text = re.sub(rf"(?im)^(\s*)(.+?)[,;\s]+(?:at\s+|from\s+)?((?:{rng})|(?:{T}){U})\s*[.;]?\s*$", r"\1\3: \2", text or "")
    return re.sub(rf"(?im)(^|[.!?]\s+|\n\s*)(?:at\s+(?:{rng}|({T}){U})\s*[,:\-–—]?\s*|(?:{rng}|({T}){U})\s*(?::|-|–|—)\s*)", one, text)


def sentences(text):
    """one beat per line -> one sentence each: a line without an end mark gets a full stop, so the beats do not run together"""
    L = [l.strip() for l in (text or "").split("\n") if l.strip()]
    return " ".join(l if l[-1] in ".!?" else l + "." for l in L)


def about_words(d):
    """the location's own description, `about` (user, 2026-12-15: without it an art gallery came out on the street), as one sentence of the prompt"""
    d = (d or "").strip()
    return ("The place: " + prompts.dot(d)) if d else ""


def parts(o, key):
    """the three parts of a stop's clip prompt: the look of the location, the action of the stop, the end framing (empty when the stop has an end frame)"""
    it = find(o, "places", key)
    return {"look": ((o.get("look") or "").strip() or LOOK.strip()) + " " + PACE.get(it.get("pace") or "natural", PACE["natural"]),
            "about": about_words(o.get("about")), "plan": plan_words(it, key == "plate"), "action": sentences(timed((it.get("prompt") or "").strip())),
            "ending": "" if it.get("end") else ((o.get("ending") or "").strip() or ending_words(it, key == "plate", it.get("secs") or 5))}
PLEN = {3: 72, 5: 120, 7: 168, 10: 240}      # seconds -> frames of a location clip


def before(o, key):
    """the key of the stop before this one in the row, or None for the first"""
    keys = ["plate"] + ["spot:" + s["id"] for s in o.get("spots", []) if not s.get("removed")]
    i = keys.index(key) if key in keys else 0
    return keys[i - 1] if i > 0 else None


def psig(o, key):
    it = find(o, "places", key); t = next((t for t in it["takes"] if t["id"] == it["pick"]), None)
    return it["end"] if it.get("end") else f"{t.get('frame') or t['file']}@{t.get('at')}" if t else None


_SIGH = {}


def sig_same(p, a, b):
    """two signatures of a stop's end picture name the same picture: the same name, or files with the same content (user, 2026-12-15: a redo copies
    the chosen frame to an end-frame file under a new name, and the stop after it read as out of date though the picture had not changed)"""
    if a == b: return True
    if not a or not b: return False
    f = folder("places", p["id"])
    def h(sig):
        fl = f / sig.split("@")[0]
        if not fl.is_file(): return sig
        k = (str(fl), fl.stat().st_mtime_ns)
        if k not in _SIGH: _SIGH[k] = hashlib.sha1(fl.read_bytes()).hexdigest()
        return _SIGH[k]
    return h(a) == h(b)


def pstale(o):
    """stops whose chosen clip continued from a frame that is no longer the one chosen for the stop before"""
    out = []
    for key in ["spot:" + s["id"] for s in o.get("spots", []) if not s.get("removed")]:
        it = find(o, "places", key); t = next((t for t in it["takes"] if t["id"] == it["pick"]), None); prev = before(o, key)
        if t and t.get("from") and prev and not sig_same(o, psig(o, prev), t["from"]): out.append(key)
    return out


# ---- rendering
# Stills follow MiniMax's own guide for H3 Image (MiniMax-H3-Image, skills\\h3-image-prompt-writing; user, 2026-12-13): flowing prose that opens
# with what the picture is, layout before details, style through visible things; with pictures given, one paragraph: what each <Subject N> is in
# which <Picture N>, then "The target image...", one relationship per subject ("is fully preserved", "is replaced"), then what is new.
# Nothing here fixes a pose, a seat, furniture or lamps: where they are and what she does comes from the location's own words.
# PLATE = a location frame with a stand-in woman (fair-skinned Caucasian, user 2026-12-15: a plain stand-in bleeds less into the dates). FIRST / SPOT = the date's woman in the stand-in's place.
# The shot, lens and lighting wording is the user's own first-still prompt (2026-12-13): he wants that film look in every frame.
PLATE = ("A cinematic film still, a single frame from a romantic feature film: an intimate medium close-up, an eye-level POV shot in which the camera itself is the eyes "
         "of her date, captured handheld on a 40mm prime lens at f/1.8 for a shallow depth of field. {where} One woman is with the "
         "viewer in this place, exactly where and how that description puts the two of them: standing or sitting as it says, at the thing it names, "
         "which is seen right beside her. She is a stand-in in a plain grey top. She is close, about an arm's length away, on one of the power points "
         "of the wide frame and large in it, facing the viewer as on a date, her whole body turned to them with her chest, both shoulders and her face square to the camera, looking directly down the barrel of the lens with a calm face. The place runs "
         "back in layered depth beside and behind her and melts into warm, creamy bokeh. It is lit with low-key, motivated practical lighting, all of "
         "it from the place's own lamps, signs and windows: the nearest soft source is a flattering loop key light on her face with bright catchlights "
         "in her eyes, the lights behind her cast a delicate rim light along her hair and shoulders, and there is gentle halation around the "
         "highlights. Rich cinematic colour, fine film grain. She is the one and only person in the picture, and "
         "between the lens and her there is only open air.")
EDIT = ("The whole photograph <Picture 1>, the woman with her face, hair, clothes and pose, the place around her, the framing and the light, is "
        "<Subject 1>. The target image is the same photograph, taken a little later the same evening from the same spot. <Subject 1> is fully "
        "preserved, with these changes: {what} The rest of the image is unchanged.")
FIRST = ("The woman in <Picture 1> is <Subject 1>. Everything else in <Picture 1>, the place around her with its furniture, lights, colours and "
         "framing, is <Subject 2>. The woman shown on the character sheet <Picture 2> is <Subject 3>. The target image is the same photograph as "
         "<Picture 1> with another woman in it. <Subject 2> is fully preserved. <Subject 1> is replaced: in her exact spot, with her pose, her size in "
         "the frame and her distance from the viewer, is <Subject 3>, with her own face, eyes, skin, hair and build and wearing her own outfit from "
         "<Picture 2>. She looks straight at the viewer, her eyes natural and clear, with a warm, happy smile. She is photographed in this place and in its light: the light on her face, hair, skin and clothes is exactly the light that was on <Subject 1>, "
         "with the same direction, brightness, shadows and colour cast, and the same glow along the edges of her hair and shoulders. Her skin and her "
         "clothes take on the colours of the place around her, with the same softness, grain and depth of field as the rest of the photograph. The rest of the image is unchanged.")
SPOT = ("The woman in <Picture 1> is <Subject 1>. Everything else in <Picture 1>, the place around her with its furniture, lights, colours and "
        "framing, is <Subject 2>. The woman in <Picture 2>, a photograph from earlier the same evening, is <Subject 3>; <Picture 3> is her character "
        "sheet and shows the same woman. The target image is the same photograph as <Picture 1> with another woman in it. <Subject 2> is fully "
        "preserved. <Subject 1> is replaced: in her exact spot, with her pose, her size in the frame and her distance from the viewer, is "
        "<Subject 3>, with her own face, eyes, skin, hair and build, wearing exactly the outfit she wears in <Picture 2>. She looks straight at the "
        "viewer with a warm, relaxed smile, her lips closed. She is photographed in this place and in its light: the light on her face, hair, skin and clothes is exactly the light that was on <Subject 1>, "
         "with the same direction, brightness, shadows and colour cast, and the same glow along the edges of her hair and shoulders. Her skin and her "
         "clothes take on the colours of the place around her, with the same softness, grain and depth of field as the rest of the photograph, with bright points of "
        "light in her eyes. The rest of the image is unchanged.")


VIEWS = [   # one shot per take of a first still, in turn: the lab's close layouts (studio2\\gen\\layouts_explore.py), all from her date's seat
    "a medium close-up from her date's place right opposite her, the camera at her eye level, a fifty-millimetre lens; she is on the left third with open look room on camera right, framed from mid-chest up, her eyes on the upper third",
    "a close-up as she leans far toward the camera, her face large and slightly below centre, her forearms in the bottom of the frame, a thirty-five-millimetre lens close to her",
    "a medium close-up from her date's place with a long lens, she is centre-right, framed from the chest up, and behind her the whole background is a wall of large round bokeh circles from the many small lights of the place",
    "an intimate, slightly off-level handheld-feeling close-up from her date's place, a thirty-five-millimetre lens close to her, the frame a little loose, her face on the right third, the edge of a glass blurred in the left foreground",
    "a centred medium close-up from her date's place, the camera at her eye level and straight on, a forty-millimetre lens; she is framed from the chest up in the middle, the place behind her balanced left and right and running deep",
    "a tight close-up from her date's place, an eighty-five-millimetre lens at her eye level: her face and shoulders fill the frame, slightly right of centre, the background a wash of bokeh",
]


def loose(png, w=160):
    """the location picture as a small reference: at full size the model keeps its exact view and stands her on it; small, it more often
    builds a new shot of the same place (rnd\\scene_change\\still_comp, 2026-12-12: 1 of 2 seeds)"""
    im = Image.open(io.BytesIO(png)).convert("RGB"); b = io.BytesIO(); im.resize((w, max(1, round(w * im.height / im.width)))).filter(ImageFilter.GaussianBlur(4)).save(b, "PNG")
    return b.getvalue()


# A location box holds either a loose idea or a finished prompt. The wand (and Generate, when the box holds an idea) has Claude write the
# finished prompt from the idea (dd\\writer.py) and puts it in the box, where it can be edited. Told apart by length alone, so a long
# prompt of his own is sent as he wrote it and no flag can go stale.
def full(text): return len((text or "").split()) >= 90


def fix(oid, key):
    o = load("places", oid); it = find(o, "places", key); words = it["prompt"].strip()
    if not words: raise ValueError("write an idea first: a few plain words are enough")
    prev = before(o, key); src = picked("places", o, prev) if prev else None
    if prev and not src: raise ValueError(f"make {find(o, 'places', prev).get('name') or 'the stop before'} first: this clip starts on its end frame")
    end = (folder("places", oid) / it["end"]) if it.get("end") else None
    text = writer.clip(it.get("idea") if full(words) and it.get("idea") else words, it.get("secs") or 5, src.read_bytes() if src else None, end.read_bytes() if end else None,
                       about=(o.get("about") or "").strip())
    with store.LOCK:
        o = load("places", oid); it = find(o, "places", key)
        if not full(words): it["idea"] = words            # his own words, kept beside the written prompt
        it["prompt"] = text; save("places", o)
    store.bump(); return text


PERSON = [("age", "Age"), ("job", "Work"), ("city", "Lives in"), ("vibe", "Personality"), ("bio", "Her bio on the app"), ("likes", "Likes"), ("dislikes", "Dislikes"),
          ("looking", "Looking for"), ("fun", "A fun fact"), ("date", "Her ideal first date"), ("talks", "How she talks")]     # who she is, in the order shown (user, 2026-12-15: all the dating-app info)


def person_text(g):
    """who she is, as lines, for the writer"""
    P = g.get("person") or {}
    return "\n".join(f"{lab}: {str(P[k]).strip()}" for k, lab in PERSON if str(P.get(k) or "").strip()) + (f"\nHer look: {g['look'].strip()}" if (g.get("look") or "").strip() else "")


def idea(kind, oid, key):
    o = load(kind, oid)
    if kind == "places" and key == "plate": return writer.idea("plate", have=[p["name"] for p in everything()["places"]])
    if kind == "places": return writer.idea("spot", o["plate"].get("idea") or o["plate"]["prompt"][:600], [x["name"] for x in o["spots"] if not x.get("removed")])
    if kind == "girls" and key == "sheet": return writer.idea("girls")
    if kind == "girls" and key.startswith("outfit:"): return writer.idea("outfit", have=[x["prompt"] for x in o.get("outfits", [])])
    if kind == "girls" and key.startswith("photo:"): return writer.idea("photo", context=person_text(o), have=[x["prompt"] for x in o.get("photos", []) if not x.get("removed")])
    raise ValueError("no writer for this box")


def add(kind, oid, key, n=1, pick=False, remake=False):
    o = load(kind, oid); build(kind, o, key)                    # fails here, with the reason, if something is missing
    out = []
    for _ in range(max(1, min(4, n))):
        j = {"id": f"l{int(time.time() * 1000) % 10**9}{random.randrange(1000)}", "kind": kind, "oid": oid, "key": key, "seed": random.randrange(1, 2**31),
             "state": "waiting", "t0": None, "pick": pick, "remake": remake}
        QUEUE.append(j); out.append(j["id"])
    WAKE.set(); store.bump(); return out


# ---- a date has no first still of its own: it is the stops of its location, each with her in the outfit chosen for the date (user, 2026-12-14)
def origin(o, key):
    """what the chosen take of a date's piece is made from, as one word: the location's frame for a still, the first frame for a clip"""
    if is_clip(key): return build_clip(o, key)[1]["first"].name
    if is_still(key): sk = still_stop(key); return psig(load("places", o["place"]), "plate" if sk == "first" else sk)
    it = find(o, "pairs", key)
    if key != "first" and not it.get("loc"): return None
    return psig(load("places", o["place"]), "plate" if key == "first" else key)


def page():
    E = everything()
    for d in E["pairs"]: d["stale"] = stale(d)
    for d in E["places"]: d["stale"] = pstale(d)
    return E


def stops(o): return ["first"] + ["spot:" + s["id"] for s in o.get("spots", []) if s.get("loc") and not s.get("removed")]


def stale(o):
    """the chosen stills and clips of a date that no longer fit: another outfit is chosen now, or what they were made from has changed"""
    out = []
    for key in stops(o) + list(o.get("clips") or {}):
        try:
            it = find(o, "pairs", key); t = next((t for t in it["takes"] if t["id"] == it["pick"]), None)
            if not t: continue
            if not is_clip(key) and "outfit" in t and (t["outfit"] or None) != (o.get("outfit") or None): out.append(key); continue
            if t.get("still_of") and find(o, "pairs", still_key(key)).get("pick") != t["still_of"]: out.append(key); continue      # another still of her is chosen now
            og = origin(o, key)
            if t.get("from") and og is not None and not (og == t["from"] or (not is_clip(key) and sig_same(load("places", o["place"]), og, t["from"]))): out.append(key)
        except Exception: pass
    return out


def add_all(oid, start=None):
    """every stop that has no picture or whose picture is out of date, and (the clips are a chain) every stop after the first of those; all of
    them when none is. With `start`: that stop and every stop after it."""
    o = load("pairs", oid); keys = stops(o); old = set(stale(o)); busy = {j["key"] for j in QUEUE + ([NOW["job"]] if NOW["job"] else []) if j["oid"] == oid}
    bad = [i for i, k in enumerate(keys) if k in old or not find(o, "pairs", k)["pick"]]
    need = keys[keys.index(start):] if start in keys else keys[bad[0]:] if bad else keys
    made, skipped = [], []
    for k in need:
        if k in busy: continue
        try:
            made += add("pairs", oid, k, 1, pick=True, remake=bool(guide(o, k)))      # a stop with a clip in the location: that clip is rendered again with her in it
        except ValueError as e: skipped.append(str(e))
    return {"jobs": made, "skipped": skipped}


# ---- the stops of a date as clips (user, 2026-12-14): a still of her made by the image model looks pasted into the frame, so the location's clip
# of the stop is rendered again with her in it (card.remake). Her still is only the picture pinned on the clip's last frame; the stop's picture
# is the last frame of the remade clip, and the next stop's clip starts pinned on that same frame.
def guide(o, key):
    """the location clip that ends on this stop's picture, or None"""
    p = load("places", o["place"]); pk = "plate" if key == "first" else key
    if key != "first" and not find(o, "pairs", key).get("loc"): return None
    it = find(p, "places", pk); t = next((t for t in it["takes"] if t["id"] == it["pick"]), None)
    if not t or not t["file"].endswith(".mp4") or jobs.STATE["card"] == "mock": return None
    if it.get("end") and t.get("to") != it["end"]: return None      # its end frame was changed after the clip: the clip does not end on it
    if not it.get("end") and t.get("frame") not in (None, t.get("last")): return None
    return folder("places", p["id"]) / t["file"]


def walk_key(o, key):
    """where the remade clip of a stop lives in the date: the walk from the stop before, or the arrival for the first stop"""
    K = stops(o); i = K.index(key)
    return "arrive" if i == 0 else f"walk.{'first' if K[i - 1] == 'first' else K[i - 1][5:]}.warm"


STILLS = 4            # tries of her own still at a stop; the best by face score is pinned (user, 2026-12-15)
FACE3 = (FIRST.replace("The woman shown on the character sheet <Picture 2> is <Subject 3>.",
                       "The woman shown on the character sheet <Picture 2> is <Subject 3>; <Picture 3> is a close portrait of her face and shows the same woman.")
              .replace("with her own face, eyes, skin, hair and build and wearing",
                       "with exactly the face, eyes, brows, nose, lips, skin and hair of <Picture 3> and the build of <Picture 2>, wearing"))


_POSE = {}


def pose_words(frame):
    """the stand-in's placement and pose in this frame, from the writer, once per frame file"""
    k = (str(frame), frame.stat().st_mtime_ns)
    if k not in _POSE:
        try: _POSE[k] = writer.pose(frame.read_bytes())
        except Exception as e: print(f"pose words failed: {e}", file=sys.stderr, flush=True); return ""
    return _POSE[k]


def face3(outfit, pose=""):
    """the still prompt, measured 2026-12-15 night (rnd\h3_research\fix\nowords_sheet.jpg): <Picture 2> is her full-length front panel, not the eight-up
    sheet (the sheet pulled the framing back to a medium shot and lost the clothes), the stand-in's pose is said in words (she did not stand as in the
    clip), and the outfit is NOT said in words (a "neon skirt" in the words painted the top neon); the panel alone holds the clothes. `outfit` is kept
    in the signature for the callers."""
    return FACE3.replace("The woman shown on the character sheet <Picture 2> is <Subject 3>", "The woman shown full length in <Picture 2>, a photo of her on a plain background, is <Subject 3>") \
                .replace("the build of <Picture 2>", "the build and the clothes of <Picture 2>") \
                .replace("in her exact spot, with her pose, her size in the frame and her distance from the viewer, is <Subject 3>",
                         "in her exact spot, with her pose, her size in the frame and her distance from the viewer, is <Subject 3>"
                         + (f". The placement and pose of <Subject 1>, which <Subject 3> takes over exactly: {pose} <Subject 3> is placed and posed just so" if pose else "")) \
                .replace("wearing her own outfit from <Picture 2>.",
                         "wearing exactly the clothes she wears in <Picture 2>, each piece in the same cut, colour and fabric, nothing else; only the part of them above "
                         "the bottom edge of the frame is seen. Her framing, size and distance stay those of <Subject 1>.")


def body_crop(sheet):
    """her full-length front view, the bottom-left panel of a sheet, at full size: holds her clothes far better than the eight-up sheet scaled down"""
    im = Image.open(sheet).convert("RGB"); W, H = im.size; b = io.BytesIO(); im.crop((0, H // 2, W // 4, H)).save(b, "PNG"); return b.getvalue()


def face_crop(sheet):
    """her front face, the top-left panel of a sheet, at full size: a far better likeness reference than the eight-up sheet scaled down"""
    im = Image.open(sheet).convert("RGB"); W, H = im.size; b = io.BytesIO(); im.crop((0, 0, W // 4, H // 2)).save(b, "PNG"); return b.getvalue()


def her_still(C, o, g, p, key, sheet, seed, label, outfit="her outfit of the character sheet"):
    """her own still at the stop, in the stand-in's place, pose and light: STILLS tries from the image engine with her sheet and face crop,
    the best by face score. Returns (png, score, scores). Measured 2026-12-15 (rnd\\h3_research\\fix): stills 0.52-0.59 to her sheet; the remake
    with the best pinned on its last frame ends at 0.63, where the sheet alone ended at 0.21 and the swap kept the stand-in's face."""
    frame = picked("places", p, "plate" if key == "first" else key)
    if not frame: raise ValueError("the stand-in's frame of this stop is missing")
    face = face_crop(sheet); body = body_crop(sheet); tries = []
    for n in range(STILLS):
        png, _ = C.image({"prompt": face3(outfit, pose_words(frame)), "refs": [frame.read_bytes(), body, face], "seed": (seed + n) % 2**31, "engine": "image", "sub": "still", "label": label})
        tries.append(png)
    sc = C.faces(face, tries) if hasattr(C, "faces") else []
    sc = [x if isinstance(x, (int, float)) else None for x in sc] + [None] * (STILLS - len(sc))
    best = max(range(STILLS), key=lambda n: -1 if sc[n] is None else sc[n])
    return tries[best], sc[best], sc


def still_job(C, j, o, prompt, refs):
    """one try of her still at a stop, as a take of still.<stop> with its face score; the best-scoring take is chosen"""
    key = j["key"]; frame, sheet = refs; face = face_crop(sheet)
    png, _ = C.image({"prompt": prompt, "refs": [frame.read_bytes(), body_crop(sheet), face], "seed": j["seed"], "engine": "image", "sub": "still", "label": f"{o['name']}: {key}"})
    sc = C.faces(face, [png]) if hasattr(C, "faces") else []
    score = sc[0] if sc and isinstance(sc[0], (int, float)) else None
    with store.LOCK:
        o = load("pairs", j["oid"]); it = find(o, "pairs", key)
        t = add_take("pairs", o, key, png, {"seed": j["seed"], "secs": round(time.time() - j["t0"], 1), "card": C.name, "prompt": prompt, "text": "", "engine": "image", "still_score": score})
        try: t["from"] = origin(o, key)
        except Exception: pass
        cur = next((x for x in it["takes"] if x["id"] == it["pick"]), None)
        if not cur or (score is not None and (cur.get("still_score") is None or score > cur["still_score"])): it["pick"] = t["id"]
        save("pairs", o)


def chosen_still(o, key):
    """the chosen take of her still at this stop, or None"""
    it = find(o, "pairs", still_key(key)); t = next((x for x in it["takes"] if x["id"] == it["pick"]), None)
    return (folder("pairs", o["id"]) / t["file"], t.get("still_score"), t.get("still_scores") or [t.get("still_score")]) if t and (folder("pairs", o["id"]) / t["file"]).is_file() else None


MOVE = (" In the target video she moves exactly as the woman in <Video 1> moves, every step, turn, lean and tilt of the head with the same timing, and "
        "the shot ends on whatever pose <Video 1> ends on; no picture shows how the shot ends.")


def remake(C, j, o, key, words):
    # Recipe E, measured 2026-12-15 night (rnd\h3_research\pin2\sheet.jpg, user's pick): no frame pinned; three identity pictures, her face crop, her
    # full-length panel and her chosen still at this stop (made in the place, so lit by it), and the writer told she moves exactly as the stand-in
    # does to the end. The pinned still (A) froze her pose and flattened the light at the end; without the still (C) the face fell to 0.57.
    # End-of-clip face scores on one seed: A 0.69, B still+sheet 0.67, C 0.57, D 0.66, E 0.68, and E the best at 3 s (0.64) and 4.5 s (0.73).
    import subprocess
    g = load("girls", o["girl"]); p = load("places", o["place"]); gv = guide(o, key); K = stops(o); i = K.index(key)
    n = int(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-count_frames", "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(gv)],
                           capture_output=True, text=True, creationflags=card.NOWIN).stdout.strip() or 0)
    if n < 9: raise ValueError("the location clip of this stop could not be read")
    pics, desc = [], []
    if i:                                                      # it starts on the picture the stop before ended on
        prev = picked("pairs", o, K[i - 1])
        if not prev: raise ValueError("make the stop before first: this clip starts on its picture")
        pics.append((prev.read_bytes(), 0)); desc.append("a frame of the target video from [Shot 1], the first frame, frame 0 at 00:00.000: she is as the shot begins")
    sheet = next(r for r in build("pairs", o, "first")[1][1:])
    pics.append((face_crop(sheet), None)); desc.append("a close portrait of her face, for her identity only")
    pics.append((body_crop(sheet), None)); desc.append("a full-length photo of her on a plain background, for her build and clothes only")
    outfit = (date_fit(o, g) or {}).get("prompt") or "her outfit of the character sheet"
    cs = chosen_still(o, key)                                   # the still chosen under "Her still" when there is one; else made here and kept as takes of it
    if cs: still, score, scores = cs[0].read_bytes(), cs[1], cs[2]
    else:
        still, score, scores = her_still(C, o, g, p, key, sheet, j["seed"], f"{g.get('name', 'her')}: still at {key}", outfit)
        with store.LOCK:
            o2 = load("pairs", j["oid"]); it2 = find(o2, "pairs", still_key(key))
            t2 = add_take("pairs", o2, still_key(key), still, {"seed": j["seed"], "card": C.name, "engine": "image", "still_score": score, "text": ""}); it2["pick"] = t2["id"]
            try: t2["from"] = origin(o2, still_key(key))
            except Exception: pass
            save("pairs", o2)
    pics.append((still, None)); desc.append("a photograph of her in this very place and its light, from earlier the same evening, for her identity, clothes and how the light falls on her; no frame of the target video")
    with tempfile.TemporaryDirectory() as td:
        td = Path(td); card.ffmpeg(["-sseof", "-0.2", "-i", str(gv), "-update", "1", str(td / "g.png")])
        pr = writer.remake((find(p, "places", "plate" if key == "first" else key).get("prompt") or "she moves through the place and stops, facing the camera") + MOVE,
                           g.get("name") or "the woman", g.get("look") or "the woman of the character sheet", outfit, n, desc, (td / "g.png").read_bytes())
        mp4, info = C.remake({"guide": gv.read_bytes(), "pics": pics, "frames": n, "prompt": pr, "seed": j["seed"]})
        (td / "c.mp4").write_bytes(mp4); card.ffmpeg(["-sseof", "-0.06", "-i", str(td / "c.mp4"), "-update", "1", str(td / "last.png")]); last = (td / "last.png").read_bytes()
    base = {"seed": j["seed"], "secs": round(time.time() - j["t0"], 1), "card": C.name}
    with store.LOCK:
        o = load("pairs", j["oid"]); it = find(o, "pairs", key)
        t = add_take("pairs", o, key, last, {**base, "prompt": pr, "text": words, "engine": "remake", "still_score": score, "still_scores": scores, "still_of": find(o, "pairs", still_key(key)).get("pick")}); it["pick"] = t["id"]
        (folder("pairs", o["id"]) / (t["file"][:-4] + "_still.png")).write_bytes(still); t["still"] = t["file"][:-4] + "_still.png"
        wk = walk_key(o, key); wit = find(o, "pairs", wk); wt = add_take("pairs", o, wk, mp4, {**base, "prompt": pr, "text": "", "engine": "remake", "of": gv.name}, None, last)
        wit["pick"] = wt["id"]; t["clip"] = wt["file"]; save("pairs", o)


# A take he likes, changed with words (user, 2026-12-13): the take is the only reference and the new picture is one more take beside it.
RETAKE = ("The whole photograph <Picture 1>, the woman with her face, hair and clothes, the place around her with its things, and the light, is "
          "<Subject 1>. The target image is the same moment in the same place, photographed again with this change: {what} <Subject 1> is "
          "preserved in everything the change leaves alone: the same woman, the same place and things on the same sides of the frame, the same "
          "light and film look. Her eyes look directly into the lens.")


def edit(kind, oid, key, take, what):
    o = load(kind, oid); it = find(o, kind, key); t = next((x for x in it["takes"] if x["id"] == take), None)
    if kind != "places" or is_clip(key): raise ValueError("only the pictures of a location can be edited with words for now")
    if not t or not (folder(kind, oid) / (t.get("frame") or t["file"])).exists(): raise ValueError("this take is not there any more")
    if not (what or "").strip(): raise ValueError("say what should change: a few plain words are enough")
    j = {"id": f"l{int(time.time() * 1000) % 10**9}{random.randrange(1000)}", "kind": kind, "oid": oid, "key": key, "seed": random.randrange(1, 2**31),
         "state": "waiting", "t0": None, "edit": {"take": take, "file": t.get("frame") or t["file"], "what": what.strip()[:400], "text": t.get("text", "")}}
    QUEUE.append(j); WAKE.set(); store.bump(); return [j["id"]]


def retime(kind, oid, key, take, rate):
    """play a finished clip faster: the file is re-timed with ffmpeg (24 fps kept, sound stretched with it) and the take points at the new file;
    the original stays beside it, every retime starts from it, and rate 1 puts it back (user, 2026-12-15: nice to have when a clip still reads slow)"""
    o = load(kind, oid); it = find(o, kind, key); t = next((x for x in it["takes"] if x["id"] == take), None)
    if not t: raise ValueError("this take is not there any more")
    f = folder(kind, oid); fld = "clip" if t.get("clip") else "file"; src = t.get("orig") or t[fld]   # a date stop keeps its clip beside the still
    if not src.endswith(".mp4") or not (f / src).exists(): raise ValueError("only a clip can be re-timed")
    rate = float(rate)
    if rate <= 1.001:
        if t.get("orig"):
            (f / t[fld]).unlink(missing_ok=True); t[fld] = t.pop("orig"); t.pop("rate", None); save(kind, o)
        return
    if not 1 < rate <= 2: raise ValueError("a speed between 1 and 2 times")
    out = f"{Path(src).stem}_x{int(round(rate * 100))}.mp4"
    has_audio = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(f / src)],
                               capture_output=True, text=True, creationflags=card.NOWIN).stdout.strip() != ""
    fc = f"[0:v]setpts=PTS/{rate:.4f},fps=24[v]" + (f";[0:a]atempo={rate:.4f}[a]" if has_audio else "")
    card.ffmpeg(["-i", str(f / src), "-filter_complex", fc, "-map", "[v]"] + (["-map", "[a]", "-c:a", "aac"] if has_audio else [])
                + ["-c:v", "libx264", "-preset", "fast", "-crf", "18", "-movflags", "+faststart", str(f / out)])
    if t.get("orig") and t[fld] != out: (f / t[fld]).unlink(missing_ok=True)
    t["orig"] = src; t[fld] = out; t["rate"] = rate; save(kind, o)


# A location or one of its places is made as a short clip from words alone and he chooses the frame (user, 2026-12-14: the video model
# composes and poses far better than the image model from the same prompt). The chosen frame is the place's picture everywhere else.
PLACE_FRAMES = 72


# A location is one row of stops that can all be reordered (user, 2026-12-14). The first stop is kept as `plate` (the date's "first"),
# the others as `spots`. When a stop moves into or out of the first position, the two stops change slots: everything but the slot id,
# here and in every date of this location (its stills and its clips of the two stops), so each picture stays with its stop.
KEEP = ("id", "loc", "removed")


def swap_first(o, s):
    a, b = o["plate"], s; a.setdefault("name", "Start")
    A = {k: v for k, v in a.items() if k not in KEEP}; Bv = {k: v for k, v in b.items() if k not in KEEP}
    for d, new in ((a, Bv), (b, A)):
        for k in [k for k in d if k not in KEEP]: del d[k]
        d.update(new)
    ren = {"plate": s["id"], s["id"]: "plate"}
    for x in [o["plate"]] + o["spots"]:
        if x.get("from") in ren: x["from"] = ren[x["from"]]
    for d in sorted(p for p in (LIB / "pairs").iterdir() if (p / "it.json").is_file()) if (LIB / "pairs").is_dir() else []:
        pr = json.loads((d / "it.json").read_text(encoding="utf-8"))
        if pr.get("place") != o["id"]: continue
        ps = next((x for x in pr.get("spots", []) if x["id"] == s["id"]), None)
        if not ps: ps = {"id": s["id"], "name": s["name"], "loc": True, **item("")}; pr.setdefault("spots", []).append(ps)
        fa = {k: v for k, v in pr["first"].items() if k not in KEEP + ("name",)}; fb = {k: v for k, v in ps.items() if k not in KEEP + ("name",)}
        for dd_, new in ((pr["first"], fb), (ps, fa)):
            for k in [k for k in dd_ if k not in KEEP + ("name",)]: del dd_[k]
            dd_.update(new)
        C = {}
        for k, v in (pr.get("clips") or {}).items():
            q = k.split(".")
            if len(q) > 1 and q[1] in ("first", s["id"]): q[1] = s["id"] if q[1] == "first" else "first"
            C[".".join(q)] = v
        if pr.get("clips") is not None: pr["clips"] = C
        (d / "it.json").write_text(json.dumps(pr, ensure_ascii=False, indent=1), encoding="utf-8")


# ---- the end frame of a stop (user, 2026-12-14): a picture he supplies, or a frame of one of the stop's clips, either one reframed by
# dragging. It is the stop's picture everywhere, the last frame of the stop's next clips and the first frame of the stop after it.
SHARP = ("The whole photograph <Picture 1>, the woman with her face, hair, clothes and pose, the place around her, the framing and the light, is "
         "<Subject 1>. The target image is the same photograph in full sharpness and detail. <Subject 1> is fully preserved: the same woman in the "
         "same pose and spot, the same place and things on the same sides of the frame, the same framing, light and colours, now with crisp focus on "
         "her, fine natural skin, hair and fabric texture and clean detail in the place. The rest of the image is unchanged.")


def _fit(im, crop):
    """the part of the picture inside crop (x, y, w, h as fractions), cut to the wide format around its middle and scaled to the clip size"""
    W0, H0 = im.size
    if crop:
        x, y, w, h = (max(0.0, min(1.0, float(crop[k]))) for k in ("x", "y", "w", "h"))
        im = im.crop((round(x * W0), round(y * H0), max(round(x * W0) + 8, round(min(1.0, x + w) * W0)), max(round(y * H0) + 8, round(min(1.0, y + h) * H0)))); W0, H0 = im.size
    ar = card.W / card.H
    if W0 / H0 > ar: w2 = round(H0 * ar); im = im.crop(((W0 - w2) // 2, 0, (W0 - w2) // 2 + w2, H0))
    else: h2 = round(W0 / ar); im = im.crop((0, (H0 - h2) // 2, W0, (H0 - h2) // 2 + h2))
    return im.resize((card.W, card.H), Image.Resampling.LANCZOS)


def _endname(f, stem, tag="end"):
    n = 1
    while (f / f"{stem}_{tag}{n}.png").exists(): n += 1
    return f"{stem}_{tag}{n}.png"


def set_end(oid, key, data=None, take=None, at=None, crop=None, clear=False):
    with store.LOCK:
        o = load("places", oid); it = find(o, "places", key); f = folder("places", oid); stem = canon(key).replace(":", "_")
        if clear: it.pop("end", None); it.pop("end_from", None); save("places", o); return None
        if data:                                               # a picture of his own
            im = Image.open(io.BytesIO(base64.b64decode(data.split(",", 1)[-1]))).convert("RGB"); src = _endname(f, stem, "endsrc")
            im.save(f / src); meta = {"kind": "upload", "src": src}
        elif take:                                             # a frame of one of the stop's clips, or one of its older stills
            t = next((x for x in it["takes"] if x["id"] == take), None)
            if not t: raise ValueError("this take is not there any more")
            if t["file"].endswith(".mp4"):
                with tempfile.TemporaryDirectory() as td:
                    card.ffmpeg(["-i", str(f / t["file"]), "-ss", f"{max(0.0, float(at or 0)):.3f}", "-frames:v", "1", "-update", "1", str(Path(td) / "f.png")])
                    if not (Path(td) / "f.png").exists(): card.ffmpeg(["-sseof", "-0.1", "-i", str(f / t["file"]), "-update", "1", str(Path(td) / "f.png")])
                    im = Image.open(Path(td) / "f.png").convert("RGB"); im.load()
            else: im = Image.open(f / t["file"]).convert("RGB")
            meta = {"kind": "take", "take": take, "at": round(float(at or 0), 3)}; it["pick"] = take
            if t["file"].endswith(".mp4"): cut_clip(f, t, float(at or 0))      # "Cut to here" (user, 2026-12-15): the rest of the clip goes
        else:                                                  # the end frame he has, framed anew: from his own picture when there is one
            if not it.get("end"): raise ValueError("this stop has no end frame yet")
            im = Image.open(f / it["end"]).convert("RGB"); meta = {"kind": "reframe", "of": it["end"]}
        name = _endname(f, stem); _fit(im, crop).save(f / name)
        it["end"] = name; it["end_from"] = {**meta, **({"crop": crop} if crop else {})}; save("places", o)
    store.bump(); return name


def redo_ends(oid, key, n=3):
    """new takes of a stop that keep its first and last frame (user, 2026-12-15: a defect noticed after later stops were made). The first frame is
    the stop before's end already; the last becomes the stop's end frame when it has none yet: the chosen take's chosen frame, as it is."""
    with store.LOCK:
        o = load("places", oid); it = find(o, "places", key); f = folder("places", oid)
        if not it.get("end"):
            t = next((x for x in it["takes"] if x["id"] == it.get("pick")), None)
            if not t: raise ValueError("choose a take first: its chosen frame is kept as the end of the new takes")
            src = t.get("frame") or t.get("last") or (t["file"] if not t["file"].endswith(".mp4") else None)
            if not src or not (f / src).is_file(): raise ValueError("the chosen frame of this take is missing")
            name = _endname(f, canon(key).replace(":", "_")); shutil.copy(f / src, f / name)
            it["end"] = name; it["end_from"] = {"kind": "take", "take": t["id"], "at": t.get("at") or 0}; save("places", o)
    store.bump(); return add("places", oid, key, n)


def cut_clip(f, t, at):
    """the clip ends on the frame at `at`: a trimmed copy becomes the take's file, the whole clip is kept beside it as `full`"""
    full = t.get("full") or t["file"]; src = f / full
    if not src.is_file(): return
    out = full[:-4] + "_cut.mp4"
    card.ffmpeg(["-i", str(src), "-t", f"{max(1 / 24, at + 0.5 / 24):.3f}", "-c:v", "libx264", "-crf", "16", "-preset", "fast", "-pix_fmt", "yuv420p", "-an", str(f / out)])
    if not (f / out).is_file(): return
    t["full"] = full; t["file"] = out; t["frame"] = None; t["at"] = None
    last = f / (out[:-4] + "_last.png"); card.ffmpeg(["-sseof", "-0.05", "-i", str(f / out), "-update", "1", str(last)])
    if last.is_file(): t["last"] = last.name


def end_fix(oid, key, what=""):
    """the end frame drawn again by the image model: sharpened, or changed with his words"""
    o = load("places", oid); it = find(o, "places", key)
    if not it.get("end"): raise ValueError("this stop has no end frame yet")
    j = {"id": f"l{int(time.time() * 1000) % 10**9}{random.randrange(1000)}", "kind": "places", "oid": oid, "key": key, "seed": random.randrange(1, 2**31),
         "state": "waiting", "t0": None, "endfix": {"what": (what or "").strip()[:400], "file": it["end"]}}
    QUEUE.append(j); WAKE.set(); store.bump(); return [j["id"]]


def frame(kind, oid, key, take, at):
    with store.LOCK:
        o = load(kind, oid); it = find(o, kind, key); t = next((x for x in it["takes"] if x["id"] == take), None); f = folder(kind, oid)
        if kind != "places" or not t or not t["file"].endswith(".mp4"): raise ValueError("a frame can only be chosen from a clip of a location")
        at = max(0.0, min(float(at), 30.0)); out = t["file"][:-4] + "_frame.png"
        card.ffmpeg(["-i", str(f / t["file"]), "-ss", f"{at:.3f}", "-frames:v", "1", "-update", "1", str(f / out)])
        t["frame"] = out; t["at"] = round(at, 3); it["pick"] = take; save(kind, o)
    store.bump(); return t["at"]


def public():
    return [{k: j[k] for k in ("id", "kind", "oid", "key", "state")} | {"secs": round(time.time() - j["t0"], 1) if j["t0"] else 0}
            for j in ([NOW["job"]] if NOW["job"] else []) + QUEUE]


def add_take(kind, o, key, png, info, big=None, last=None):
    """a picture, or (with `last`, its last frame as png) a clip"""
    it = find(o, kind, key); ext = "mp4" if last else "png"; f = folder(kind, o["id"]); f.mkdir(parents=True, exist_ok=True); n = len(it["takes"]) + 1
    stem = canon(key).replace(":", "_").replace(".", "_")
    while any(x["id"] == f"t{n}" for x in it["takes"]) or (f / f"{stem}_t{n}.png").exists() or (f / f"{stem}_t{n}.mp4").exists(): n += 1
    tid = f"t{n}"; base = f"{stem}_{tid}"; (f / f"{base}.{ext}").write_bytes(png)
    t = {"id": tid, "file": f"{base}.{ext}", "made": time.strftime("%Y-%m-%d %H:%M"), **info}
    if kind == "pairs":
        if not is_clip(key): t["outfit"] = o.get("outfit")
        try: t["from"] = origin(o, key)                          # what it was made from, to tell later that it is out of date
        except Exception: pass
    if last: (f / f"{base}_last.png").write_bytes(last); t["last"] = f"{base}_last.png"
    if kind == "places" and t.get("from") is None: t.pop("from", None)
    if last and kind == "places": t["frame"] = t["last"]         # a location clip stands for one frame of it: the last one until he chooses another
    if big: (f / f"{base}_big.png").write_bytes(big); t["big"] = f"{base}_big.png"
    it["takes"].append(t)
    if not it["pick"]: it["pick"] = tid
    it.pop("error", None); return t


def work():
    while True:
        WAKE.wait(); WAKE.clear()
        while QUEUE:
            j = QUEUE.pop(0); NOW["job"] = j; j["state"] = "making"; j["t0"] = time.time(); store.bump()
            try:
                o = load(j["kind"], j["oid"])
                if j.get("endfix"):                              # the end frame of a stop, drawn again by the image model
                    E = j["endfix"]; what = E["what"]
                    if what:
                        try: what = writer.change(what)
                        except Exception as e: print("writer:", str(e)[:200], flush=True); what = prompts.dot(what)
                    C = card.get(jobs.STATE["card"]); f = folder("places", j["oid"])
                    png, info = C.image({"prompt": RETAKE.format(what=what) if what else SHARP, "refs": [(f / E["file"]).read_bytes()], "seed": j["seed"],
                                         "engine": "image", "sub": "still", "label": f"{o['name']}: {j['key']} end frame"})
                    with store.LOCK:
                        o = load("places", j["oid"]); it = find(o, "places", j["key"]); name = _endname(f, canon(j["key"]).replace(":", "_"))
                        (f / name).write_bytes(png); it["end"] = name; it["end_from"] = {"kind": "fix", "of": E["file"], "what": E["what"]}; save("places", o)
                    NOW["job"] = None; store.bump(); continue
                if j.get("edit"):                                # a take changed with words: the writer turns the words into what is seen
                    E = j["edit"]
                    try: what = writer.change(E["what"])
                    except Exception as e: print("writer:", str(e)[:200], flush=True); what = prompts.dot(E["what"])
                    C = card.get(jobs.STATE["card"])
                    png, info = C.image({"prompt": RETAKE.format(what=what), "refs": [(folder(j["kind"], j["oid"]) / E["file"]).read_bytes()], "seed": j["seed"],
                                         "engine": "image", "sub": "still", "label": f"{o['name']}: {j['key']} edit"})
                    big = info.pop("big_bytes", None)
                    with store.LOCK:
                        o = load(j["kind"], j["oid"])
                        add_take(j["kind"], o, j["key"], png, {"seed": j["seed"], "secs": round(time.time() - j["t0"], 1), "card": C.name, "prompt": RETAKE.format(what=what),
                                                              "text": E["text"], "edit_of": E["take"], "edit": E["what"], "engine": info.get("engine")}, big)
                        save(j["kind"], o)
                    NOW["job"] = None; store.bump(); continue
                pit = find(o, "places", j["key"]) if j["kind"] == "places" else None
                # the box is sent as it stands: the prompt is rewritten only when he presses the wand (user, 2026-12-14)
                prompt, refs, sub = build(j["kind"], o, j["key"])
                # the words in the prompt field when this take was made, so choosing the take can bring them back
                words = (o.get("look") or "") if j["kind"] == "girls" and j["key"] == "sheet" else find(o, j["kind"], j["key"]).get("prompt", "")
                C = card.get(jobs.STATE["card"]); big = last = None
                if j["kind"] == "pairs" and is_still(j["key"]): still_job(C, j, o, prompt, refs); NOW["job"] = None; store.bump(); continue
                if j.get("remake") and j["kind"] == "pairs" and guide(o, j["key"]):      # a stop of a date: the location's clip, rendered again with her
                    remake(C, j, o, j["key"], words); NOW["job"] = None; store.bump(); continue
                if sub == "clip":
                    with tempfile.TemporaryDirectory() as td:
                        td = Path(td); n = nframes(find(o, j["kind"], j["key"]), j["key"])
                        png, info = C.video({"prompt": prompt, "frames": n, "seed": j["seed"], "first": refs["first"].read_bytes(),
                                             "last": refs["last"].read_bytes() if refs["last"] else None, "audio": None,
                                             "engine": store.CFG["engine_defaults"]["video"], "label": f"{o['name']}: {j['key']}"}, td)
                        (td / "clip.mp4").write_bytes(png)
                        card.ffmpeg(["-sseof", "-1", "-i", str(td / "clip.mp4"), "-update", "1", str(td / "last.png")]); last = (td / "last.png").read_bytes()
                elif sub == "pclip" and jobs.STATE["card"] != "mock":      # a clip of a location stop: from the end frame of the stop before, to its own end frame when it has one
                    with tempfile.TemporaryDirectory() as td:
                        td = Path(td); pit = find(o, "places", j["key"]); chain = before(o, j["key"])
                        if chain: j["from"] = psig(o, chain)
                        if refs["last"]: j["to"] = refs["last"].name
                        if pit.get("best"): C.start("h3")          # the full model is started when first asked for; a running one is left alone
                        png, info = C.video({"prompt": prompt, "frames": PLEN.get(pit.get("secs"), PLEN[5] if chain else PLACE_FRAMES), "seed": j["seed"], "audio": None,
                                             **({"first": refs["first"].read_bytes()} if refs["first"] else {}), **({"last": refs["last"].read_bytes()} if refs["last"] else {}),
                                             "engine": "h3" if pit.get("best") else store.CFG["engine_defaults"]["video"], "label": f"{o['name']}: {j['key']}"}, td)
                        (td / "clip.mp4").write_bytes(png)
                        card.ffmpeg(["-sseof", "-0.2", "-i", str(td / "clip.mp4"), "-update", "1", str(td / "last.png")]); last = (td / "last.png").read_bytes()
                else:
                    if sub == "pclip": refs, sub = [], "still"        # stand-in pictures: an empty frame
                    rb = [r.read_bytes() for r in refs]
                    png, info = C.image({"prompt": prompt, "refs": rb, "seed": j["seed"], "engine": "image", "sub": sub,
                                         "label": f"{o['name']}: {j['key']}"})
                    big = info.pop("big_bytes", None)

                with store.LOCK:
                    o = load(j["kind"], j["oid"])
                    if j.get("pick"): find(o, j["kind"], j["key"])["pick"] = None      # made for the whole date: the new one is the chosen one
                    add_take(j["kind"], o, j["key"], png, {"seed": j["seed"], "secs": round(time.time() - j["t0"], 1), "card": C.name, "prompt": prompt, "text": words,
                                                          "engine": info.get("engine"), **({"from": j["from"]} if j.get("from") else {}), **({"to": j["to"]} if j.get("to") else {})}, big, last)
                    save(j["kind"], o)
            except Exception as e:
                print(f"job failed {j['kind']}/{j['oid']}/{j['key']}: {type(e).__name__}: {str(e)[:400]}", file=sys.stderr, flush=True)
                with store.LOCK:
                    try:
                        o = load(j["kind"], j["oid"]); find(o, j["kind"], j["key"])["error"] = str(e)[:240]; save(j["kind"], o)
                    except (OSError, ValueError): pass
            NOW["job"] = None; store.bump()


threading.Thread(target=work, daemon=True).start()


def upload(kind, oid, key, raw):
    """the user's own picture: as a take, or (key 'ref') as the photo a character sheet is made from"""
    if is_clip(key): raise ValueError("a clip cannot be replaced by a picture")
    im = Image.open(io.BytesIO(raw)).convert("RGB"); b = io.BytesIO()
    with store.LOCK:
        o = load(kind, oid)
        if key == "ref":
            if kind != "girls": raise ValueError("only a woman has a reference photo")
            im.thumbnail((2048, 2048)); n = sum(1 for _ in folder(kind, oid).glob("ref*.png")) + 1
            im.save(folder(kind, oid) / f"ref{n}.png", "PNG"); o["ref"] = f"ref{n}.png"
        else:
            big = None
            if key != "sheet":
                w, h = im.size; tw = min(w, int(h * W / H)); th = int(tw * H / W)
                im = im.crop(((w - tw) // 2, (h - th) // 2, (w - tw) // 2 + tw, (h - th) // 2 + th))
                if tw > W * 1.3:
                    bb = io.BytesIO(); im.save(bb, "PNG"); big = bb.getvalue()
                im = im.resize((W, H), Image.Resampling.LANCZOS)
            im.save(b, "PNG"); t = add_take(kind, o, key, b.getvalue(), {"engine": "your picture"}, big); find(o, kind, key)["pick"] = t["id"]
        save(kind, o)


def random_photos(oid, n=5):
    """five profile photos in one go (user, 2026-12-15): a new photo card each, an idea from who she is, one render queued. The ideas take a few
    seconds each, so they are written in a thread and the page sees the cards fill in"""
    def run():
        for _ in range(n):
            try:
                with store.LOCK: o = load("girls", oid); k = len(o.get("photos") or []) + 1
                change("girls", oid, {"add_photo": f"Photo {k}"})
                with store.LOCK: pid = load("girls", oid)["photos"][-1]["id"]
                words = idea("girls", oid, f"photo:{pid}")
                change("girls", oid, {"key": f"photo:{pid}", "prompt": words})
                add("girls", oid, f"photo:{pid}", 1)
            except Exception as e: print(f"random photo failed: {str(e)[:200]}", file=sys.stderr, flush=True)
    threading.Thread(target=run, daemon=True).start(); return {"ok": True, "n": n}


def change(kind, oid, B):
    with store.LOCK:
        o = load(kind, oid)
        for k in ("name", "look", "voice", "ending", "about"):
            if k in B and (k == "name" or (kind == "girls" and k not in ("ending", "about")) or (kind == "places" and k in ("look", "ending", "about"))): o[k] = B[k]
        if "name" in B:
            o["name"] = B["name"].strip()[:80]
            if not o["name"]: raise ValueError("it needs a name")
            if kind != "pairs":                                  # dates are named after their woman and location: keep them in step
                save(kind, o)
                for d in everything()["pairs"]:
                    if d.get("girl" if kind == "girls" else "place") == oid:
                        d["name"] = f"{load('girls', d['girl'])['name']} at {load('places', d['place'])['name']}"; save("pairs", d)
        if "person" in B and kind == "girls": o["person"] = {**o.get("person", {}), **B["person"]}
        if B.get("no_ref") and kind == "girls": o["ref"] = None
        if B.get("add_spot") and kind in ("pairs", "places"):      # a location's places are "l<n>", a date's own (older) ones "s<n>"
            n = 1; pre = "l" if kind == "places" else "s"
            while any(s["id"] == f"{pre}{n}" for s in o["spots"]): n += 1
            o["spots"].append({"id": f"{pre}{n}", "name": B["add_spot"].strip()[:60] or f"Place {n}", **item(B.get("prompt", ""))})
            if kind == "places": o["spots"][-1]["from"] = "prev"       # a new stop goes on from the one before
        if B.get("add_outfit") and kind == "girls":
            L = o.setdefault("outfits", []); n = 1
            while any(x["id"] == f"o{n}" for x in L): n += 1
            L.append({"id": f"o{n}", "name": B["add_outfit"].strip()[:60] or f"Outfit {n}", **item(B.get("prompt", ""))})
        if B.get("add_photo") and kind == "girls":
            L = o.setdefault("photos", []); n = 1
            while any(x["id"] == f"p{n}" for x in L): n += 1
            L.append({"id": f"p{n}", "name": B["add_photo"].strip()[:60] or f"Photo {n}", **item(B.get("prompt", ""))})
        if "outfit" in B and kind == "pairs": o["outfit"] = B["outfit"] or None
        if B.get("add_side") and kind == "pairs":                  # a sidelook of a stop: what she looks at
            A = B["add_side"]; L = o.setdefault("sides", {}).setdefault(A["place"], []); n = 1
            while any(x["id"] == f"k{n}" for x in L): n += 1
            what = (A.get("what") or "").strip()[:200]
            if not what: raise ValueError("say what she looks at")
            L.append({"id": f"k{n}", "what": what})
        if B.get("rm_side") and kind == "pairs":
            side_of(o, B["rm_side"]["place"], B["rm_side"]["id"])["removed"] = True
        if "key" in B:
            it = find(o, kind, B["key"])
            if "prompt" in B: it["prompt"] = B["prompt"]
            if "secs" in B and kind == "pairs" and canon(B["key"]).startswith("walk."): it["secs"] = int(B["secs"]) if int(B["secs"] or 0) in WALK else None
            if kind == "places" and "side" in B: it["side"] = B["side"] if B["side"] in ("left", "right") else None       # None: left to chance
            if kind == "places" and "shot" in B: it["shot"] = B["shot"] if B["shot"] in SHOT else None                  # None: medium first, waist up after
            if kind == "places" and "pace" in B: it["pace"] = B["pace"] if B["pace"] in PACE else None                  # None: natural
            if kind == "places" and "pose" in B: it["pose"] = B["pose"] if B["pose"] in writer.POSES else None            # None: as the idea says
            if "best" in B and kind == "places": it["best"] = str(B["best"]) in ("1", "true", "True")
            if "secs" in B and kind == "places": it["secs"] = int(B["secs"]) if int(B["secs"] or 0) in PLEN else None
            if "from" in B and kind == "places":
                ok = (B["from"] in ("plate", "prev") and it is not o["plate"]) or any(x["id"] == B["from"] and x is not it for x in o["spots"])
                it["from"] = B["from"] if ok else None
            if "spot_name" in B: it["name"] = B["spot_name"].strip()[:60] or it["name"]
            if "removed" in B and kind == "places" and it is o["plate"]:      # the first stop goes: the next one takes its slot
                live = [x for x in o["spots"] if not x.get("removed")]
                if not live: raise ValueError("a location needs at least one stop")
                if B["removed"]: swap_first(o, live[0]); live[0]["removed"] = True
            elif "removed" in B: it["removed"] = bool(B["removed"])
            if B.get("move") in (-1, 1) and kind == "places" and B["key"] == "plate":
                live = [x for x in o["spots"] if not x.get("removed")]
                if B["move"] == 1 and live: swap_first(o, live[0])
            elif B.get("move") in (-1, 1) and B["key"].startswith("spot:"):      # one step left or right among the stops that show
                L = o["spots"]; live = [x for x in L if not x.get("removed")]; i = live.index(it); j = i + B["move"]
                if j == -1 and kind == "places": swap_first(o, it)
                elif 0 <= j < len(live): a, b = L.index(it), L.index(live[j]); L[a], L[b] = L[b], L[a]
            if "pick" in B and any(t["id"] == B["pick"] for t in it["takes"]): it["pick"] = B["pick"]
            if "drop" in B:
                for t in it["takes"]:
                    if t["id"] == B["drop"]: t["dropped"] = True
                if it["pick"] == B["drop"]: it["pick"] = next((t["id"] for t in reversed(it["takes"]) if not t.get("dropped")), None)
            if B.get("clear_error"): it.pop("error", None)
        save(kind, o)


# ---- a first library, made once from what the earlier tests left: Isa, the gallery, and their stills
def seed():
    if LIB.is_dir(): return
    LIB.mkdir(parents=True)
    try:
        d = store.load("elena_gallery")
    except (OSError, ValueError):
        return
    src = store.folder("elena_gallery") / "files"

    def bring(kind, o, key, sid, only=None):
        for t in d["slots"].get(sid, {}).get("takes", []):
            if t.get("dropped") or not t.get("file") or not (src / t["file"]).is_file() or (only and t["id"] not in only): continue
            big = (src / t["big"]).read_bytes() if t.get("big") and (src / t["big"]).is_file() else None
            add_take(kind, o, key, (src / t["file"]).read_bytes(), {"engine": t.get("engine") or "earlier test", "seed": t.get("seed")}, big)

    g = {"id": "isa", "name": "Isa", "made": "2026-12-12 00:00:01", "look": d["woman"]["look"], "voice": d.get("voice"), "ref": None, "sheet": item(),
         "person": {"age": "27", "job": "Curator at a small contemporary gallery", "vibe": "Warm but hard to impress; dry humour, listens closely, "
                    "notices when someone is pretending", "likes": "Honest opinions, old film cameras, late walks, red wine",
                    "dislikes": "Name-dropping, people who look at their phone while she talks", "talks": "Calm and precise, teases lightly, short sentences"}}
    bring("girls", g, "sheet", "sheet"); save("girls", g)
    p = {"id": "gallery", "name": "Art gallery, opening night", "made": "2026-12-12 00:00:02",
         "plate": item("A modern art gallery at an evening opening: pale smooth walls, a dark polished concrete floor with soft reflections, warm golden-hour "
                       "light falling in from one side, muted teal-grey shadows and warm golden highlights; far behind, a glowing bright doorway with a few "
                       "blurred guests standing and chatting")}
    save("places", p)
    pr = {"id": "isa_gallery", "name": "Isa at Art gallery, opening night", "made": "2026-12-12 00:00:03", "girl": "isa", "place": "gallery",
          "first": item("She sits at a small white table near the entrance of the gallery, upright, her forearms folded on the table in front of her"), "spots": []}
    bring("pairs", pr, "first", "cast")
    for sid, name in (("s2", "Drinks table"), ("s3", "Centerpiece sculpture"), ("s4", "Red canvas")):
        st = next(s for s in d["stops"] if s["id"] == sid)
        pr["spots"].append({"id": sid, "name": name, **item(f"{st['look']}. {st['posture']}")})
        for pose in ("warm", "neutral"): bring("pairs", pr, f"spot:{sid}", f"still/{sid}/{pose}")
    save("pairs", pr)
