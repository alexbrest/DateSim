"""plan.py: the date's script + stops -> every piece that has to exist (a "slot"), what each one is made from, and how far it is.
The tree rules (score -> pose, the walk over every reachable turn) are the scripted run's own: dd\\story.py and dd\\import_tree.py
(copies of rnd\\scripted_hd\\pipe) are imported read-only, so what this tool renders and what the scripted player plays cannot drift apart.

A slot: {id, stage, kind image|video|voice|talk, sub, stop, pose, label, deps {first, last, refs[], audio}, frames, text ...}
  cast                      the picked picture of her in the place (stop 1, neutral)
  sheet                     her character sheet
  still/<stop>/<pose>       her still per stop and pose (neutral is the hub every other piece of the stop hangs on)
  idle/<stop>/<pose>        loop, first = last = the still
  change/<stop>/<a>_<b>     pose change inside a stop
  react/<stop>/<pose>/<mood>  silent reaction
  walk/<a>_<b>/<pose>       the move between two stops, same pose at both ends
  voice/<key>, line/<key>   her spoken line and its talking clip
  intro, end/..             the opening and the endings"""
import json, re, sys
from pathlib import Path
from collections import deque
from . import store

sys.path.insert(0, str(Path(__file__).resolve().parent))   # story.py and import_tree.py live here (copied from rnd\scripted_hd\pipe, 2026-12-16)
import story                      # noqa: E402  (read only)
import import_tree as it          # noqa: E402  (read only)

FPS = 24
FRAMES = {"idle": 124, "change": 73, "react": 56, "walk": 175, "time": 73, "intro": 124, "end": 175}
MAX_CH = 135


def grid(secs):
    """the shortest clip on H3's frame grid (17n + 5) that holds secs"""
    n = max(1, -(-(int(round(secs * FPS)) - 5) // 17))
    return 17 * n + 5


def parse(d):
    t = d.get("tree")
    if not t: return None
    raw = json.loads((store.folder(d["id"]) / "tree.json").read_text(encoding="utf-8"))
    return it.linear(raw, t) if t["format"] == "linear" else it.conversetree(raw, t)


def starts(d, S):
    t = d["tree"]
    if t.get("starts"): return t["starts"]
    return {"fresh": {m: (0 if t["format"] == "linear" else 3) for m in S["rules"]["meters"]}}


def targets(n):
    out = [o["next"] for o in n.get("choices", [])] + [b["next"] for b in n.get("branch", []) or []]
    return ([n["next"]] if n.get("next") else []) + out


def order_and_stops(S, stops):
    """nodes in reading order (breadth first) and the stop each belongs to: a stop begins at its "first" node and holds every
    node after it until another stop begins"""
    anchor = {s["first"]: s["id"] for s in stops[1:] if s.get("first")}
    order, stop_of, q = [], {S["start"]: stops[0]["id"]}, deque([S["start"]])
    while q:
        k = q.popleft(); order.append(k)
        for t in targets(S["nodes"][k]):
            if t not in stop_of:
                stop_of[t] = anchor.get(t, stop_of[k]); q.append(t)
    return order, stop_of


def chunks(say):
    if sum(map(len, say)) <= MAX_CH: return [say]
    ss = say if len(say) > 1 else re.split(r"(?<=[.!?])\s+", say[0])
    if len(ss) < 2: return [say]
    i = min(range(1, len(ss)), key=lambda i: abs(sum(map(len, ss[:i])) - sum(map(len, ss[i:]))))
    return [ss[:i], ss[i:]] if len(say) > 1 else [[" ".join(ss[:i])], [" ".join(ss[i:])]]


def build(d):
    stops = d["stops"]; sid_first = stops[0]["id"]; ix = {s["id"]: i for i, s in enumerate(stops)}
    slots, poses_at, rows, walk = {}, {s["id"]: set() for s in stops}, [], None
    eng = d.get("engines", {})

    def add(sid, **k):
        if sid not in slots:
            k.setdefault("deps", {}); k.setdefault("engine", eng.get(k.get("sub") or k["kind"]) or eng.get(k["kind"]))
            slots[sid] = {"id": sid, **k}
        return slots[sid]

    add("cast", stage="cast", kind="image", sub="cast", label="Her, in the place", stop=sid_first, pose="neutral")
    add("sheet", stage="cast", kind="image", sub="sheet", label="Character sheet", deps={"refs": ["cast"]})
    poses_at[sid_first].add("neutral")
    S = parse(d)
    ends = []
    if S:
        walk = story.walk(S["nodes"], S["start"], S["tones"], starts(d, S), S["rules"])
        order, stop_of = order_and_stops(S, stops)
        for k in order:
            n = S["nodes"][k]
            rows.append({"node": k, "stop": stop_of[k], "say": [it.spoken(u) for u in story.aslist(n.get("npc"))], "mood": n.get("mood"),
                         "choices": [{"text": o["text"], "effects": o.get("effects"), "tone": o.get("tone")} for o in n.get("choices", [])],
                         "end": n.get("end"), "branch": bool(n.get("branch"))})
        voice = d.get("voice", "")
        entry_stop = {t: sid_first for t in walk["entry"].values()}
        todo, seen = deque(walk["entry"].values()), set(walk["entry"].values())
        while todo:
            tid = todo.popleft(); T = walk["turns"][tid]; cur_stop, cur = entry_stop[tid], T["pose"]; T["stop0"] = cur_stop
            for s in T["steps"]:
                if not s["line"]: continue
                st = stop_of[s["node"]]
                if st != cur_stop:
                    kind = stops[ix[st]]["move"].get("kind", "walk")
                    add(f"walk/{cur_stop}_{st}/{cur}", stage="motion", kind="video", sub="walk", stop=st, pose=cur, frm=cur_stop,
                        label=f"{stops[ix[cur_stop]]['name']} > {stops[ix[st]]['name']}", move=kind,
                        deps={"first": f"still/{cur_stop}/{cur}", "last": f"still/{st}/{cur}"}, frames=FRAMES["time" if kind == "time" else "walk"])
                    poses_at[cur_stop].add(cur); poses_at[st].add(cur); cur_stop = st
                for mv in s["move"]:
                    a, b = mv.split(">")
                    add(f"change/{st}/{a}_{b}", stage="motion", kind="video", sub="change", stop=st, pose=a, to=b, label=f"{a} > {b}",
                        deps={"first": f"still/{st}/{a}", "last": f"still/{st}/{b}"}, frames=FRAMES["change"])
                    poses_at[st] |= {a, b}
                cur = s["pose"]; poses_at[st].add(cur)
                n = S["nodes"][s["line"]]; say = [it.spoken(u) for u in story.aslist(n.get("npc"))]
                keys = []
                for i, part in enumerate(chunks(say)):
                    text = " ".join(part); vk = it.sha(text, voice); key = it.sha(text, voice, st, cur, n.get("mood") or "")
                    add(f"voice/{vk}", stage="lines", kind="voice", sub="voice", stop=st, node=s["line"], part=i, text=text, label=text)
                    add(f"line/{key}", stage="lines", kind="talk", sub="line", stop=st, pose=cur, node=s["line"], part=i, text=text,
                        mood=n.get("mood"), label=text, deps={"first": f"still/{st}/{cur}", "last": f"still/{st}/{cur}", "audio": f"voice/{vk}"})
                    keys.append(key)
                s["keys"], s["stop"] = keys, st
            T["stop"] = cur_stop
            if T.get("end"): ends.append((T["end"], cur_stop, cur))
            for o in T.get("choices", []):
                for mv in o["move"]:
                    a, b = mv.split(">")
                    add(f"change/{cur_stop}/{a}_{b}", stage="motion", kind="video", sub="change", stop=cur_stop, pose=a, to=b, label=f"{a} > {b}",
                        deps={"first": f"still/{cur_stop}/{a}", "last": f"still/{cur_stop}/{b}"}, frames=FRAMES["change"])
                    poses_at[cur_stop] |= {a, b}
                if not o["move"]:
                    add(f"react/{cur_stop}/{o['pose']}/{o['reaction']}", stage="motion", kind="video", sub="react", stop=cur_stop, pose=o["pose"],
                        mood=o["reaction"], label=o["reaction"], deps={"first": f"still/{cur_stop}/{o['pose']}", "last": f"still/{cur_stop}/{o['pose']}"},
                        frames=FRAMES["react"])
                if o["next"] not in seen:
                    seen.add(o["next"]); entry_stop[o["next"]] = cur_stop; todo.append(o["next"])

    # stills and idles for every pose she can be in at a stop; neutral is always made (the others are edits of it)
    for i, s in enumerate(stops):
        st = s["id"]
        for p in store.POSES:
            if p == "neutral":
                deps = {"refs": ["cast", "sheet"], "adopt": "cast"} if i == 0 else {"refs": [f"still/{stops[i - 1]['id']}/neutral", "sheet"]}
            elif p in poses_at[st]:
                deps = {"refs": [f"still/{st}/neutral", "sheet"]}
            else:
                continue
            add(f"still/{st}/{p}", stage="stills", kind="image", sub="still", stop=st, pose=p, label=p, deps=deps, hub=p == "neutral")
            if p in poses_at[st]:
                add(f"idle/{st}/{p}", stage="motion", kind="video", sub="idle", stop=st, pose=p, label=p,
                    deps={"first": f"still/{st}/{p}", "last": f"still/{st}/{p}"}, frames=FRAMES["idle"])
        if "cold" in poses_at[st] and S:
            add(f"end/loss/{st}/cold", stage="endings", kind="video", sub="loss", stop=st, pose="cold", label=f"Loss at {s['name']}",
                deps={"first": f"still/{st}/cold"}, frames=FRAMES["end"])
    add("intro", stage="endings", kind="video", sub="intro", stop=sid_first, pose="neutral", label="Intro",
        deps={"last": f"still/{sid_first}/neutral"}, frames=FRAMES["intro"])
    for kind, st, p in sorted(set(ends)):
        name = {"success": "win", "neutral": "goodbye", "fail": "loss"}.get(kind, kind)
        add(f"end/{name}/{st}/{p}", stage="endings", kind="video", sub=name, stop=st, pose=p,
            label={"win": "Win", "goodbye": "Warm goodbye", "loss": "Loss"}.get(name, name) + f" ({p})", deps={"first": f"still/{st}/{p}"}, frames=FRAMES["end"])
    return {"slots": slots, "rows": rows, "walk": walk, "poses_at": {k: [p for p in store.POSES if p in v] for k, v in poses_at.items()},
            "rules": S["rules"] if S else None, "title": S["title"] if S else None}


def dep_ids(sd):
    x = sd.get("deps", {})
    return [v for k in ("first", "last", "audio") if (v := x.get(k))] + list(x.get("refs", []))


def status(d, sd):
    """empty | blocked (something it is made from has no pick) | done | stale (made from a take that is no longer the pick) | failed"""
    s = d["slots"].get(sd["id"], {})
    t = store.picked(d, sd["id"])
    if t:
        for dep, tid in (t.get("deps") or {}).items():
            cur = d["slots"].get(dep, {}).get("pick")
            if cur and tid and cur != tid: return "stale"
        return "done"
    if any(not store.picked(d, x) for x in dep_ids(sd)): return "blocked"
    if s.get("last_error"): return "failed"
    return "empty"


def view(d):
    """what the page gets: the plan with each slot's state and takes"""
    P = build(d)
    for sid, sd in P["slots"].items():
        s = d["slots"].get(sid, {})
        sd.update(status=status(d, sd), pick=s.get("pick"), takes=[t for t in s.get("takes", []) if not t.get("dropped")],
                  note=s.get("note", ""), prompt_own=s.get("prompt"), error=s.get("last_error"), engine=s.get("engine") or sd.get("engine"), frames=s.get("frames") or sd.get("frames"))
    P["slots"] = list(P["slots"].values())
    return P
