"""import_tree.py (steps 1 + 2): every scene of config.json -> data/<scene>/manifest.json. Runs on this PC in a second, no card.
  python import_tree.py            two tree formats: "conversetree" (the user's tool) and "linear" (one affection number, a fixed
                                   row of questions); linear() rewrites the second into the first one's nodes, so all the rest is shared
manifest: nodes (one row per node of the scene), replies (one row per line x pose it can be said in, keyed by a hash of text +
voice + pose + mood), reactions (pose x mood that can be reached), walk (every reachable turn, for the page).
A re-export: put the new file in config.json "export", run this again, then the later steps; only new keys are rendered."""
import hashlib, json, re
from pathlib import Path
import story

H = Path(__file__).resolve().parent
PAUSE_S = 0.35                                    # silence between two of her utterances (two chat bubbles -> one spoken line)
MAX_CH = 135                                      # a longer line becomes two clips
MAX_S = 8.12                                      # so does one whose voice (once made) is longer: above 8.0 s the card ran out of memory (replies.py trims the tail of 8.0-8.12)


def spoken(u):
    """a chat-style utterance -> what the voice reads: capitals, a full stop, 'ok' and decades written out"""
    s = re.sub(r"^\.\.\.\s*", "", u.strip()).replace("\u2014", ", ")
    s = re.sub(r"\bok\b", "okay", s, flags=re.I)
    tens = {"2": "twenties", "3": "thirties", "4": "forties", "5": "fifties", "6": "sixties", "7": "seventies", "8": "eighties", "9": "nineties"}
    s = re.sub(r"\b19([2-9])0s\b", lambda m: "nineteen-" + tens[m.group(1)], s)
    s = re.sub(r"\bHA\b", "Ha", s); s = re.sub(r"\bi\b(?!\.e)", "I", s); s = re.sub(r"\b(theo|mia|sunday|saturday)\b", lambda m: m.group(1).capitalize(), s)
    s = re.sub(r"[:,]$", "", s)
    if not re.search(r"[.!?]$", s.rstrip("'\"")): s += "."
    return re.sub(r"(^|[.!?]\s+)(['\"]?)([a-z])", lambda m: m.group(1) + m.group(2) + m.group(3).upper(), s)


def sha(*a):
    return hashlib.sha1("|".join(a).encode()).hexdigest()[:12]


def conversetree(d, c):
    sc, npc = d["scenes"][c["scene"]], d["npcs"][c["npc"]]
    return {"title": sc["title"], "start": sc["start"], "nodes": sc["nodes"], "tones": npc["tone_reactions"],
            "rules": {"meters": ["interest", "trust"], "range": [0, 10], "bands": [5, 10, 15], "flirty_needs": {"interest": 8}}}


def linear(d, c):
    """intro line -> node (prompt + 3 choices) -> the choice's reaction_text -> next node ... -> ending by affection"""
    REACT = lambda v: "laughing" if v >= 10 else "happy" if v > 0 else "neutral" if v == 0 else "annoyed" if v > -10 else "sad"
    TALK = lambda v: "happy" if v > 0 else "annoyed" if -10 < v < 0 else "sad" if v < 0 else None
    END = {"great_date": ("success", "flirty"), "warm_neutral": ("neutral", "happy"), "cold_ending": ("fail", None)}
    N = {}
    for n in d["nodes"]:
        if n["type"] == "line": N[n["id"]] = {"npc": n["text"], "next": n["next_node_id"]}; continue
        N[n["id"]] = {"npc": n["prompt"], "choices": [{"text": o["text"], "effects": {"affection": o["affection_delta"]}, "reaction": REACT(o["affection_delta"]),
                                                       "next": o["id"]} for o in n["choices"]]}
        for o in n["choices"]: N[o["id"]] = {"npc": o["reaction_text"], "mood": TALK(o["affection_delta"]), "next": n["next_node_id"]}
    es = sorted(d["endings"], key=lambda e: -e["min_affection"])
    N["ending_check"] = {"branch": [{"if": f"affection >= {e['min_affection']}", "next": e["id"]} for e in es[:-1]] + [{"next": es[-1]["id"]}]}
    for e in es: N[e["id"]] = {"npc": e["text"], "mood": END[e["outcome"]][1], "end": END[e["outcome"]][0], "outcome": e["outcome"].replace("_", " ").capitalize() + "."}
    r = d["affection_range"]
    return {"title": f"{d['title']} ({d['character']})", "start": d["start_node_id"], "nodes": N, "tones": {},
            "rules": {"meters": ["affection"], "range": [r["min"], r["max"]], "bands": [0, 40, 85]}}


def chunks(say, voice):
    """a line too long for one clip -> two parts of about the same length, cut between two utterances or else two sentences"""
    f = H / "data" / "voice" / f"{sha(' / '.join(say), voice)}.json"
    if sum(map(len, say)) <= MAX_CH and not (f.exists() and json.loads(f.read_text(encoding="utf-8"))["secs"] > MAX_S): return [say]
    ss = say if len(say) > 1 else re.split(r"(?<=[.!?])\s+", say[0])
    if len(ss) < 2: return [say]
    i = min(range(1, len(ss)), key=lambda i: abs(sum(map(len, ss[:i])) - sum(map(len, ss[i:]))))
    return [ss[:i], ss[i:]] if len(say) > 1 else [[" ".join(ss[:i])], [" ".join(ss[i:])]]


def build(name, c, cfg):
    d = json.loads((H / c["export"]).read_text(encoding="utf-8"))
    S = {"conversetree": conversetree, "linear": linear}[c["format"]](d, c)
    w = story.walk(S["nodes"], S["start"], S["tones"], c["starts"], S["rules"])
    nodes = []
    for k, n in S["nodes"].items():
        us = story.aslist(n.get("npc"))
        nodes.append({"node": k, "utterances": us, "say": [spoken(u) for u in us], "mood": n.get("mood"), "narration": n.get("narration"),
                      "choices": [{**{q: o.get(q) for q in ("text", "tone", "effects", "next", "if")}, "reaction": story.reaction_of(o)} for o in n.get("choices", [])],
                      "next": n.get("next"), "branch": n.get("branch"), "end": n.get("end"), "outcome": n.get("outcome")})
    by = {n["node"]: n for n in nodes}
    replies, reactions, moves = {}, {}, set()
    for T in w["turns"].values():
        steps = []
        for s in T["steps"]:
            if not s["line"]: steps.append(s); continue
            n = by[s["line"]]
            moves |= set(s["move"])
            for i, say in enumerate(chunks(n["say"], cfg["voice"])):
                p = {**s, **({"narration": None, "move": []} if i else {})}
                text = " / ".join(say)
                p["key"] = k = sha(text, cfg["voice"], f"{p['pose']}>{p['pose']}", n["mood"] or "")
                replies[k] = {"key": k, "node": s["line"], "part": i, "say": say, "mood": n["mood"], "pose": p["pose"], "voice_key": sha(text, cfg["voice"])}
                steps.append(p)
        T["steps"] = steps
        for o in T.get("choices", []):
            moves |= set(o["move"])
            if o["move"]: o["react"] = None; continue                  # (the pose change is the reaction)
            o["react"] = r = f"{o['pose']}_{o['reaction']}"
            reactions[r] = {"key": r, "pose": o["pose"], "mood": o["reaction"]}
    M = {"scene": name, "title": S["title"], "export": c["export"], "voice": cfg["voice"], "engine": cfg["engine"], "pause_s": PAUSE_S, "rules": S["rules"],
         "starts": c["starts"], "nodes": nodes, "replies": sorted(replies.values(), key=lambda r: (r["node"], r["part"], r["pose"])),
         "reactions": sorted(reactions.values(), key=lambda r: r["key"]), "moves": sorted(moves), "walk": w}
    (H / "data" / name).mkdir(parents=True, exist_ok=True)
    (H / "data" / name / "manifest.json").write_text(json.dumps(M, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{name}: {len(nodes)} nodes, {sum(bool(n['say']) for n in nodes)} lines in the scene, {len({r['node'] for r in M['replies']})} reachable; "
          f"{len({r['voice_key'] for r in M['replies']})} voice lines, {len(M['replies'])} reply clips (line x pose), {len(M['reactions'])} reaction clips, "
          f"{len(w['turns'])} turns, pose changes {M['moves']}")
    for start, t0 in w["entry"].items():
        seen, todo, ends = {t0}, [t0], {}
        while todo:
            T = w["turns"][todo.pop()]
            if T.get("end"): ends[T["end"]] = ends.get(T["end"], 0) + 1
            for o in T.get("choices", []):
                if o["next"] not in seen: seen.add(o["next"]); todo.append(o["next"])
        print(f"  start {start}: {len(seen)} turns, ends {ends}")


def main():
    cfg = json.loads((H / "config.json").read_text(encoding="utf-8"))
    for name, c in cfg["scenes"].items(): build(name, c, cfg)


if __name__ == "__main__":
    main()
