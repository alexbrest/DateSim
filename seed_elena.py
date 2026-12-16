"""seed_elena.py: a starter date so the tool can be tried at once: the Elena gallery script (rnd\\scripted_hd), its six stops, the
wording that worked in rnd\\scene_change, and today's test stills as first takes (table, centerpiece, red canvas).
  python director\\seed_elena.py        makes director\\data\\dates\\elena_gallery (does nothing if it is already there)"""
import json, shutil, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dd import store, plan, jobs      # noqa: E402

P = store.PROJECT
STAND = "She stands upright on the gallery floor, holding a glass of white wine by its stem in one hand at chest height, her own hand relaxed and natural"
STAND_V = "holding a glass of white wine at chest height in her right hand"
CLOSE = ("A tight close-up framed from the chest up, the camera close to her: her head, from the top of her hair to her chin, fills nearly half of the frame "
         "height, exactly as large as the woman's head in <Picture 1>, her shoulders reaching the bottom edge of the frame")
STOPS = [
    ("s1", "Table by the entrance", None, "start", "", "She sits at a small white table near the entrance of the gallery",
     "sitting at a small white table near the entrance", "A close medium shot across the table, framed from the chest up",
     "She sits upright with her forearms folded on the table in front of her", "her forearms folded on the table"),
    ("s2", "Drinks table", "node_03", "walk", "she gets up and walks on, deeper into the gallery, toward a long table with rows of wine glasses",
     "Behind her stands a long table with a white cloth and rows of wine glasses and bottles, soft and out of focus",
     "standing in front of a long table with rows of wine glasses", CLOSE, STAND, STAND_V),
    ("s3", "Centerpiece sculpture", "node_04", "walk", "she turns and walks on across the gallery toward a tall metal sculpture standing free in the room",
     "The artwork beside her is the centerpiece of the show: a tall abstract metal sculpture of slender, twisting dark bronze and brushed steel forms, rising "
     "from a low white plinth that stands free in the room, soft and out of focus behind one of her shoulders",
     "standing beside a tall twisting dark metal sculpture on a low white plinth", CLOSE, STAND, STAND_V),
    ("s4", "Red canvas", "node_08", "walk", "she turns and walks on across the gallery toward a very large red canvas hanging in the far corner",
     "The artwork behind her is one very large abstract canvas, almost entirely deep red with a few darker red brush sweeps, hanging on the pale wall in a "
     "corner of the room, its red glowing warm in the golden light, soft and out of focus behind one of her shoulders",
     "standing close in front of a very large deep red canvas", CLOSE, STAND, STAND_V),
    ("s5", "Charcoal sketch", "node_10", "walk", "she turns and walks on along the wall toward a doorframe where a tiny framed sketch hangs",
     "Beside her, by a white doorframe, hangs a tiny charcoal sketch in a thin black frame, small on the wide pale wall",
     "standing by a white doorframe next to a tiny framed charcoal sketch", CLOSE, STAND, STAND_V),
    ("s6", "Bench by the window", "node_12", "walk", "she walks on to a low bench under a tall window at the end of the room and sits down on it",
     "She sits on a low wooden bench under a tall window; behind her the evening street lights glow soft and out of focus through the glass",
     "sitting on a low bench under a tall window with the evening street behind her", CLOSE,
     "She sits on the bench, turned to the camera, holding her glass of white wine on her knee", "holding her glass of white wine on her knee"),
]


def put(d, sid, src, engine):
    src = P / src
    if not src.is_file(): print("  (missing, skipped)", src); return
    if sid not in plan.build(d)["slots"]: return
    s = store.slot(d, sid); tid = f"t{len(s['takes']) + 1}"; rel = f"{sid.replace('/', '__')}/{tid}{src.suffix}"
    f = store.take_path(d["id"], rel); f.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(src, f)
    deps = {x: d["slots"][x]["pick"] for x in plan.dep_ids(plan.build(d)["slots"][sid]) if d["slots"].get(x, {}).get("pick")}
    s["takes"].append({"id": tid, "file": rel, "engine": engine, "deps": deps, "made": time.strftime("%Y-%m-%d %H:%M")}); s["pick"] = tid


def main():
    if store.folder("elena_gallery").exists(): return print("elena_gallery is already there")
    d = store.new("Elena gallery"); assert d["id"] == "elena_gallery"
    d["title"] = "Elena, opening night at the gallery"
    d["woman"] = {"name": "Elena (Isa)", "look": "a young woman with warm tan skin, thick dark eyebrows, brown eyes, rosy cheeks and pink lips, long straight blonde hair "
                  "with a dark parting falling past her shoulders, wearing her white linen shirt with an open collar, a thin gold chain around her neck and small "
                  "pearl studs in her ears", "short": "the young woman with long blonde hair with a dark parting, tan skin and thick dark brows, in a white linen "
                  "shirt with a thin gold chain and pearl studs"}
    d["place"] = {"name": "Art gallery, opening night", "seated": False, "sound": "Quiet gallery room tone",
                  "look": "a modern art gallery opening in the evening, pale smooth walls, a dark polished concrete floor with soft reflections, warm golden-hour "
                          "side light falling in from one side, muted teal-grey shadows and warm golden highlights, a cinematic colour grade and a dim evening "
                          "exposure, far behind a glowing bright doorway with a few blurred guests standing and chatting",
                  "short": "an art gallery opening at golden hour: pale walls, a dark polished concrete floor, warm low sunlight from the side, a few guests "
                           "chatting far behind in a bright doorway"}
    d["stops"] = [{"id": i, "name": n, "first": first, "move": {"kind": kind, "how": how}, "look": look, "short": short, "framing": fr, "posture": po, "posture_video": pv}
                  for i, n, first, kind, how, look, short, fr, po, pv in STOPS]
    shutil.copyfile(P / "rnd/scripted_hd/tree/elena_gallery_linear.json", store.folder(d["id"]) / "tree.json")
    d["tree"] = {"format": "linear"}
    put(d, "cast", "cloud/scene/poses_isa/neutral.png", "live date still")
    put(d, "sheet", "rnd/charsheet/isa.png", "earlier sheet")
    jobs.adopt(d)
    for p in ("cold", "warm", "flirty"): put(d, f"still/s1/{p}", f"cloud/scene/poses_isa/{p}.png", "live date still")
    put(d, "still/s3/neutral", "rnd/scene_change/out/A_C2v2_s1_1216.png", "test still (H3 Image, ComfyUI)")
    put(d, "still/s4/neutral", "rnd/scene_change/out/B_C2v2_s1_1216.png", "test still (H3 Image, ComfyUI)")
    store.save(d)
    V = plan.view(d); n = {}
    for s in V["slots"]: n[s["stage"]] = n.get(s["stage"], 0) + 1
    print("made elena_gallery:", n, "poses at stops", V["poses_at"])


if __name__ == "__main__":
    main()
