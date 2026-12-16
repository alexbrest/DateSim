"""An example plugin: finish whole dates without clicking. For each date given, queue every clip each stop needs (what the page's
"Generate everything missing at this stop" does), in order, for every stop; wait for the queue; repeat until nothing more can be queued.
Talks to the running Director over HTTP, nothing else: that is how every automation beside the Director works.

    python plugins\finish_date.py mira_at_art_gallery hannah_at_art_gallery

Routes used (all JSON, see server.py): GET /api2/rev (queue), GET /api2/parts?kind=pairs&id=<date> (the date, its stops and clips),
POST /api2/makeall {id, from} (a stop and everything after it), POST /api2/make {kind, id, key, n} (one clip), POST /api2/set {kind, id, key, pick}."""
import json, time, sys, urllib.request
A = "http://127.0.0.1:8820"
def api(p, b=None):
    r = urllib.request.Request(A + p, data=json.dumps(b).encode() if b is not None else None, headers={"Content-Type": "application/json"}, method="POST" if b is not None else "GET")
    return json.loads(urllib.request.urlopen(r, timeout=120).read())
POSES = ["cold", "neutral", "warm", "flirty"]; INTO = {"neutral": "warm", "flirty": "warm", "cold": "neutral"}; PARTS = ["quick", "away", "hold", "back"]
def wanted(o, s, last):
    pid = s["id"]; sides = [x["id"] for x in (o.get("sides") or {}).get(pid, []) if not x.get("removed")]
    out = [s["key"], f"idle.{pid}.warm"] + [f"side.{pid}.{x}.{pt}" for x in sides for pt in PARTS]
    out += [f"state.{pid}.{q}" for q in ("neutral", "flirty", "cold")] + [f"change.{pid}.{q}_{INTO[q]}" for q in ("neutral", "flirty", "cold")]
    out += [f"idle.{pid}.{q}" for q in ("cold", "neutral")] + [f"idle.{pid}.flirty"] + [f"react.{pid}.{q}.{r}" for q in POSES for r in ("like", "dislike")] + [f"lose.{pid}"]
    if last: out.append("win")
    return out
def stops(o): return [{"id": "first", "key": "first", "it": o["first"]}] + [{"id": s["id"], "key": "spot:" + s["id"], "it": s} for s in o["spots"] if s.get("loc") and not s.get("removed")]
def walk_key(o, k):                                   # where a stop's remade clip lives: the arrival, or the walk from the stop before
    K = [s["key"] for s in stops(o)]; i = K.index(k)
    return "arrive" if i == 0 else f"walk.{'first' if K[i - 1] == 'first' else K[i - 1][5:]}.warm"
def state(o, k):
    it = o["first"] if k == "first" else next((s for s in o["spots"] if "spot:" + s["id"] == k), None) if k.startswith("spot:") else (o.get("clips") or {}).get(k)
    if not it: return "none"
    if not it.get("pick"): return "bad" if it.get("error") else "none"
    old = o.get("stale") or []
    if k in old or ((k == "first" or k.startswith("spot:")) and walk_key(o, k) in old): return "old"
    return "done"
def wait():
    while True:
        j = api("/api2/rev")["jobs"]
        if not j: return
        time.sleep(10)
def log(*a): print(time.strftime("%H:%M:%S"), *a, flush=True)
for oid in sys.argv[1:]:
    for rnd in range(12):
        wait(); L = api("/api2/lib"); o = next(x for x in L["pairs"] if x["id"] == oid); S = stops(o); queued = 0; fails = []; repick = set()
        for i, s in enumerate(S):
            for k in wanted(o, s, i == len(S) - 1):
                st = state(o, k)
                if st == "done": continue
                try:
                    if k == s["key"]: r = api("/api2/makeall", {"id": oid, "from": k}); queued += len(r.get("jobs", [])); fails += r.get("skipped", [])
                    else: api("/api2/make", {"kind": "pairs", "id": oid, "key": k, "n": 1}); queued += 1; repick.add(k) if st == "old" else None
                except Exception as e: fails.append(f"{k}: {str(e)[:120]}")
                if k == s["key"] and queued: break      # the stops after this one are queued by makeall; their clips wait for the next round
            else: continue
            break
        log(oid, "round", rnd, "queued", queued, "could not start", len(fails), fails[:3])
        if repick:                                     # a clip made again because it was out of date: its newest take is the chosen one
            wait(); L = api("/api2/lib"); o = next(x for x in L["pairs"] if x["id"] == oid)
            for k in repick:
                it = (o.get("clips") or {}).get(k)
                if it and it.get("takes"): api("/api2/set", {"kind": "pairs", "id": oid, "key": k, "pick": it["takes"][-1]["id"]})
        if not queued: break
    wait(); L = api("/api2/lib"); o = next(x for x in L["pairs"] if x["id"] == oid); S = stops(o)
    miss = [k for i, s in enumerate(S) for k in wanted(o, s, i == len(S) - 1) if state(o, k) != "done"]
    log(oid, "FINISHED; not done:", miss)
