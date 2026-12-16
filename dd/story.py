"""story.py: shared rules of the scripted run: conditions, effects, score -> pose, and the walk over every reachable state.
Used by import_tree.py (which states / clips exist) and, through play.json, by the page: the page never computes a score itself,
so what is rendered and what is played cannot drift apart."""
import re
from collections import deque

ORDER = ["cold", "neutral", "warm", "flirty"]
TONE_REACTION = {t: "happy" for t in ("funny", "curious", "sincere", "confident", "flirty")} | {t: "annoyed" for t in ("needy", "pushy", "cold")}


def pose_of(m, rules):
    """score = the sum of her meters -> pose by rules["bands"] = [neutral from, warm from, flirty from]; no hold rule (to tune after a
    play). rules["flirty_needs"]: {meter: least value} on top, else she stays warm"""
    s, (n, w, f) = sum(m.values()), rules["bands"]
    if s < n: return "cold"
    if s < w: return "neutral"
    return "flirty" if s >= f and all(m[k] >= v for k, v in rules.get("flirty_needs", {}).items()) else "warm"


def cond(expr, m, flags):
    """a ConverseTree condition: 'interest >= 6 and trust >= 3', 'flag', 'not flag', 'a or b', parentheses"""
    if not expr: return True
    out = []
    for t in re.findall(r">=|<=|==|!=|[<>()]|\d+|[A-Za-z_]\w*|\S", str(expr)):
        if t in (">=", "<=", "==", "!=", "<", ">", "(", ")", "and", "or", "not") or t.isdigit(): out.append(t)
        elif t in m: out.append(str(m[t]))
        elif re.fullmatch(r"[A-Za-z_]\w*", t): out.append(str(t in flags))
        else: raise ValueError(f"condition not understood: {expr!r}")
    return bool(eval(" ".join(out), {"__builtins__": {}}))


def reaction_of(c):
    return c.get("reaction") or TONE_REACTION[c["tone"]]


def aslist(x):
    return [] if x is None else list(x) if isinstance(x, (list, tuple)) else [x]


def change(m, eff, rules):
    lo, hi = rules["range"]
    return {k: max(lo, min(hi, v + (eff or {}).get(k, 0))) for k, v in m.items()}


def flagged(flags, o):
    return (flags | frozenset(aslist(o.get("set")))) - frozenset(aslist(o.get("unset")))


def band_path(a, b):
    """the moves between neighbouring poses from a to b: warm -> cold = ["warm>neutral", "neutral>cold"]; none if a == b"""
    i, j = ORDER.index(a), ORDER.index(b); ps = ORDER[i:j + 1] if i <= j else ORDER[j:i + 1][::-1]
    return [f"{p}>{q}" for p, q in zip(ps, ps[1:])]


def walk(nodes, start, reactions, starts, rules):
    """every turn that can be reached from the start states.
    A turn = everything from a choice (or the scene's start) to the next choices or the end. starts: {name: {<meter>: value, flags}}
    -> {"entry": {name: turn id}, "turns": {id: turn}}. turn: {pose, steps, meters, flags, choices | end, outcome}
    choice: move = the silent transitions its new score asks for, played INSTEAD of the reaction clip; empty = the reaction plays
    step: {node, narration, line, mood, pose, move, meters}: pose = the one pose she says the line in; move = transitions to play before
    the line (only when the node itself changes the score)"""
    ids, turns, entry, todo = {}, {}, {}, deque()

    def turn_id(node, m, flags, pose):
        k = (node, tuple(m.items()), flags, pose)
        if k not in ids: ids[k] = f"t{len(ids)}"; todo.append(k)
        return ids[k]

    for name, s in starts.items():
        m = {k: s[k] for k in rules["meters"]}
        entry[name] = turn_id(start, m, frozenset(s.get("flags", [])), pose_of(m, rules))
    while todo:
        k = todo.popleft(); node, mt, flags, pose = k
        m, cur, steps, seen = dict(mt), pose, [], set()
        T = {"pose": pose, "steps": steps}
        while True:
            if node in seen: raise ValueError(f"loop without a choice at {node}")
            seen.add(node); n = nodes[node]
            m, flags = change(m, n.get("effects"), rules), flagged(flags, n)
            st = {"node": node, "narration": n.get("narration"), "line": None, "mood": n.get("mood"), "meters": dict(m)}
            if aslist(n.get("npc")):
                new = pose_of(m, rules); st.update(line=node, pose=new, move=band_path(cur, new)); cur = new
            if st["line"] or st["narration"]: steps.append(st)
            if n.get("end"):
                T.update(end=n["end"], outcome=n.get("outcome")); break
            if n.get("choices"):
                T["choices"] = []
                for j, c in enumerate(n["choices"]):
                    if not cond(c.get("if"), m, flags): continue
                    eff = c["effects"] if "effects" in c else reactions.get(c.get("tone"), {})
                    m2, f2 = change(m, eff, rules), flagged(flags, c); new = pose_of(m2, rules)
                    T["choices"].append({"letter": chr(65 + j), "text": c["text"], "tone": c.get("tone"), "delta": {q: m2[q] - m[q] for q in m},
                                         "reaction": reaction_of(c), "pose": cur, "move": band_path(cur, new), "next": turn_id(c["next"], m2, f2, new)})
                break
            node = n["next"] if n.get("next") else next(b["next"] for b in n["branch"] if cond(b.get("if"), m, flags))
        T.update(end_pose=cur, meters=m, flags=sorted(flags)); turns[ids[k]] = T
    return {"entry": entry, "turns": turns}


if __name__ == "__main__":                                    # the rules' own check
    R = {"bands": [5, 10, 15], "flirty_needs": {"interest": 8}, "range": [0, 10]}
    assert [pose_of(dict(interest=i, trust=t), R) for i, t in ((2, 2), (3, 2), (7, 10), (8, 7))] == ["cold", "neutral", "warm", "flirty"]
    assert [pose_of({"affection": v}, {"bands": [0, 40, 85]}) for v in (-5, 0, 40, 85)] == ORDER
    assert cond("she_confided and trust >= 4", {"interest": 1, "trust": 4}, {"she_confided"}) and not cond("not a or b", {"interest": 0, "trust": 0}, {"a"})
    assert band_path("warm", "cold") == ["warm>neutral", "neutral>cold"] and band_path("neutral", "neutral") == []
    print("ok")
