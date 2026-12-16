"""prompts.py: the words each piece is rendered with, built from the date's own fields (woman, place, stops, poses) and the slot.
Wording rules kept from the tests (rnd\\scene_change, FINDINGS): positive wording only; she acts first, then the camera follows;
her look is named in every prompt; her face square to the lens in every still; lips closed when she is silent.
A slot's own prompt (edited on the page) replaces the built one; a slot's note is the direction for its action."""
import re
from . import store

FPS = 24
REACT = {"neutral": "she gives one slow, calm blink and keeps listening.",
         "happy": "the corners of her lips lift into a small gentle smile, her eyes open and bright.",
         "amused": "one corner of her lips lifts into a tiny dry smirk.",
         "laughing": "her smile widens softly in amusement and stays wide for a moment, her eyes open and sparkling.",
         "flirty": "she gives a slow, playful blink and the smallest teasing smile.",
         "touched": "her gaze softens and a faint tender smile appears.",
         "surprised": "her eyebrows lift a little and her eyes open slightly wider.",
         "confused": "one eyebrow lifts a little and she tilts her head slightly.",
         "bored": "her gaze drifts slowly to the side and rests there for a moment, then her eyes return to the lens.",
         "annoyed": "her gaze goes up and aside for a moment with a calm, unimpressed face, then her eyes return to the lens.",
         "cringe": "her gaze slips aside for a moment as she presses her lips together lightly, then her eyes return to the lens.",
         "sad": "her gaze drops for a moment and her face grows quiet, then her eyes return to the lens.",
         "angry": "her eyes narrow slightly into a steady, direct look."}
TONE = {"happy": "bright, pleased", "amused": "dry, amused", "laughing": "delighted, laughing", "flirty": "playful, flirtatious", "touched": "soft, touched",
        "surprised": "surprised, curious", "confused": "puzzled, doubtful", "bored": "flat, bored", "annoyed": "cool, annoyed", "cringe": "awkward, embarrassed",
        "sad": "quiet, sad", "angry": "sharp, angry"}
DEFAULT_NOTE = {
    "idle": "she breathes calmly, blinks naturally, her shoulders rise and fall softly, with small natural movements of her head and hands; once, for a "
            "moment, her eyes wander to the side and come back to the lens",
    "walk": "she turns and walks on across the room, in the same direction as before",
    "time": "a waiter's arm with a tray passes close in front of the lens and covers the frame for a moment; when it clears, time has passed",
    "intro": "He walks in and looks around the room; she notices him, her face lights up in recognition and she gives a small wave as he comes up to her",
    "win": "She steps close with a slow smile, takes his hand and leads him toward the door, glancing back over her shoulder into the lens; the camera "
           "follows her out into the night",
    "goodbye": "She smiles warmly, lifts her hand in a small soft wave, turns and walks away across the room, looking back once over her shoulder with a smile; "
               "the camera stays where it is and watches her go",
    "loss": "Her face cools; she looks away, gives one short shake of her head, turns and walks away across the room; the camera stays where it is and "
            "watches her leave",
}
# the layout the user chose on 2026-12-12 (rnd\\scene_change\\sheet_test): four large faces, three full-length views, one face close-up
SHEET = ("Character reference sheet of the woman in <Picture 1>. One wide character sheet on a plain light grey studio background, soft even studio "
         "lighting, laid out in two rows of four equal panels, each panel a different view. TOP ROW, four large head-and-shoulders portraits: facing "
         "the camera with her lips closed and a calm neutral expression; facing the camera with a wide open smile that shows her teeth; three-quarter "
         "view from her left; exact side profile facing right. BOTTOM ROW, first three panels, full-length views of her standing, each showing all of "
         "her from the top of her head down to her shoes on the studio floor: facing the camera; exact side profile facing right; seen from behind. "
         "BOTTOM ROW, last panel: an extreme close-up of her face from the front, filling the panel from her eyebrows down to her chin, showing her "
         "eyes, nose and lips. The same woman with the same face, hair, body and outfit in every panel. Photorealistic, natural skin texture, sharp "
         "focus, high detail.")
# her own sheet shows her figure (user, 2026-12-12): plain underwear; what she wears on a date is an outfit sheet made from this one
UNDER = ("In every panel she wears only plain, simple underwear, a bra and small matching briefs, and she is barefoot, so that her figure and build are "
         "clearly seen.")
WHOLE = "TOP ROW, full body,"          # kept for lib.py: the layout itself now says head to shoes, so nothing is swapped in
SQUARE = "Her face is square to the lens, looking straight into the camera"
SAME = "She stays the same woman the whole time, with the same face, hair and clothes."


def dot(s):
    s = (s or "").strip()
    return s if not s or re.search(r"[.!?]$", s) else s + "."


def low(s):
    s = (s or "").strip().rstrip(".")
    return s[:1].lower() + s[1:] if s else s


def cap(s):
    s = (s or "").strip()
    return s[:1].upper() + s[1:] if s else s


def head(pins):
    """tela's keyframe header: pins = [seconds, ...] in picture order"""
    refs = "; ".join(f"at {t:.2f} seconds into the target video, <Picture {i + 1}> (from [Shot 1]) is fully referenced" for i, t in enumerate(pins))
    return f"For the target video, {refs}.\n\nintegrated_multimodal_description: [Shot 1] " if pins else "integrated_multimodal_description: [Shot 1] "


def tail(d, voice=False):
    room = low(d["place"].get("sound") or "Quiet room tone")
    return f"\n\noverall_soundscape: {'Her voice, close and clear, over ' + room if voice else cap(room)}.\n\nnon_diegetic_music: N/A"


def stop_of(d, sid):
    return next(s for s in d["stops"] if s["id"] == sid)


def she(d, st, pose):
    """'the young woman with ... is beside the sculpture, facing the camera, holding ..., with a calm look'"""
    w, P = d["woman"], d["poses"][pose]
    bits = [low(w.get("short") or w.get("look") or "the woman"), "is " + low(st["short"]) if st.get("short") else "", "facing the camera",
            low(st.get("posture_video") or ""), "with " + low(P["video"])]
    return ", ".join(b for b in bits if b).replace(", is ", " is ", 1)


def image(d, sd):
    w, pl = d["woman"], d["place"]; sub = sd["sub"]
    if sub == "sheet": return SHEET
    st = stop_of(d, sd["stop"]); pose = sd.get("pose", "neutral"); P = d["poses"][pose]
    stand = dot(st.get("posture") or ("She sits at the table, her hands resting on it" if pl.get("seated") else "She stands upright, relaxed"))
    if sub == "cast":
        return (f"A cinematic photograph, wide frame. {dot(cap(pl.get('look')))} {dot(cap(st.get('look')))} {dot(cap(st.get('framing')))} "
                f"In the frame: {dot(low(w.get('look')))} {stand} {SQUARE} with {low(P['video'])}, lips closed. The camera is at the eye level of a person "
                f"{'sitting' if pl.get('seated') else 'standing'} opposite her. She is in sharp focus, the room behind her softly blurred with a shallow "
                "depth of field. Photorealistic, natural skin texture.").replace("  ", " ")
    if pose != "neutral":
        return ("The same photograph as <Picture 1>, with only the woman's pose and expression changed: the same static camera position, the same framing "
                "and lens, the same shallow depth of field with the same soft, blurred background, the same light and the same cinematic colour grade. "
                f"The place stays exactly as in <Picture 1>{': ' + low(st['look']) if st.get('look') else ''}. She is the same woman as in <Picture 1>, "
                f"exactly the woman of <Picture 2>: {dot(low(w.get('look')))} She is in exactly the same place, at exactly the same size in the frame and "
                f"the same distance to the camera as in <Picture 1>. {dot(cap(P['still']))} {SQUARE}. She is in sharp focus, the room behind her softly "
                "blurred, the same exposure and brightness as <Picture 1>.")
    return (f"A new photograph taken in the same place as <Picture 1>, at the same hour, at another spot of the room. <Picture 1> shows the place's look, "
            f"light and colour grade and the woman's look; <Picture 2> is her character sheet and shows exactly who she is. {dot(cap(st.get('look')))} "
            f"{dot(cap(st.get('framing')))} The place: {dot(low(pl.get('look')))} The light is the light of <Picture 1>, with the same cinematic colour grade "
            f"and the same exposure. She is exactly the woman of <Picture 2>, with her face, skin, eyes, eyebrows, hair and build, as she looks in "
            f"<Picture 1>: {dot(low(w.get('look')))} {stand} {SQUARE} with {low(P['video'])}, lips closed. The camera is at the eye level of a person "
            f"{'sitting' if pl.get('seated') else 'standing'} opposite her. She is in sharp focus, the room behind her softly blurred with a shallow depth "
            "of field, with the same light, the same exposure and the same colour balance as <Picture 1>.").replace("  ", " ")


def video(d, sd, frames):
    w, pl = d["woman"], d["place"]; sub = sd["sub"]; T = frames / FPS
    st = stop_of(d, sd["stop"]); pose = sd.get("pose", "neutral"); P = d["poses"][pose]
    note = (d["slots"].get(sd["id"], {}).get("note") or "").strip()
    live = "Live-action, photorealistic, natural skin texture. "
    static = f"A static locked-off tripod shot at {low(pl.get('short') or pl.get('name') or 'the place')}. "
    hand = f"One continuous handheld shot at {low(pl.get('short') or pl.get('name') or 'the place')}. The camera is the eyes of the man on a date with her. "
    locked = " The camera stays locked off on the tripod for the whole shot: framing, focus and exposure stay fixed. One continuous shot."
    silent = " Her lips stay softly closed, she is silent."
    if sub == "idle":
        body = (static + cap(she(d, st, pose)) + f". For the whole shot she stays as she is and waits: {low(note or DEFAULT_NOTE['idle'])}." + silent +
                " At the end of the shot she is back exactly as in the first frame." + locked)
        return head([0, T]) + live + body + tail(d)
    if sub == "react":
        body = (static + cap(she(d, st, pose)) + f", exactly as in <Picture 1>. Then, silently: {dot(low(note or REACT.get(sd['mood'], REACT['neutral'])))} "
                "It is a slight, natural change, her forehead smooth and her features relaxed and pretty. She stays where she is, her shoulders and arms "
                "resting where they are, her face turned to the camera. After that she returns smoothly to the pose and expression of <Picture 1>, and at "
                "the end of the shot she is exactly as in <Picture 2>." + silent + locked)
        return head([0, T]) + live + body + tail(d)
    if sub == "change":
        B = d["poses"][sd["to"]]
        body = (static + cap(she(d, st, pose)) + f", exactly as in <Picture 1>. In one smooth, natural movement {low(note) or 'her pose and expression change'}"
                f": she ends with {low(B['video'])}, exactly as in <Picture 2>, and holds it until the end of the shot. She stays in the same place." + silent + locked)
        return head([0, T]) + live + body + tail(d)
    if sub == "line":
        tone = TONE.get(sd.get("mood")) or P.get("tone") or "relaxed"
        body = (static + cap(she(d, st, pose)) + f", exactly as in <Picture 1>. She keeps her eyes on the lens and talks to the man opposite her in a {tone} "
                "way, her lips and jaw moving clearly with her words. She keeps the pose and the expression she has in <Picture 1> for the whole shot, with "
                "only small natural life: she blinks naturally and her head moves only a little. At the end of the shot she is exactly as in <Picture 2>, "
                "in the same pose, expression and framing she started in." + locked)
        return head([0, T]) + live + body + tail(d, voice=True)
    if sub == "walk":
        a = stop_of(d, sd["frm"]); t1, t2 = max(1, round(T * 0.15)), round(T * 0.72)
        if sd.get("move") == "time":
            body = (static + "At the start " + she(d, a, pose) + f". Then {dot(low(note or st['move'].get('how') or DEFAULT_NOTE['time']))} At the end "
                    + she(d, st, pose) + ", exactly as in <Picture 2>. " + SAME + silent + " One continuous shot.")
        else:
            body = (hand + "At the start " + she(d, a, pose) + ". She moves first and the camera follows her. "
                    f"0 to {t1} second{'s' if t1 > 1 else ''}: she gives a small nod toward the way ahead, her eyes on the lens. "
                    f"{t1} to {t2} seconds: {low(note or st['move'].get('how') or DEFAULT_NOTE['walk'])}; the camera walks with her, handheld, a step behind and "
                    "beside her, keeping her in the frame as the room glides past, the background moving steadily across the frame like in a real tracking shot. "
                    f"{t2} to {round(T)} seconds: she stops, turns to face the camera and looks straight into the lens; now " + she(d, st, pose) + ". " + SAME + silent +
                    " One continuous shot.")
        return head([0, T]) + live + body + tail(d)
    if sub == "intro":
        body = (hand.replace("on a date with her", "arriving for a date with her") + dot(cap(note or DEFAULT_NOTE["intro"])) + " At the end of the shot " +
                she(d, st, pose) + ", exactly as in <Picture 1>, her eyes on the lens." + silent + " One continuous shot.")
        return head([T]) + live + body + tail(d)
    body = (hand + "At the start " + she(d, st, pose) + ", exactly as in <Picture 1>. " + dot(cap(note or DEFAULT_NOTE.get(sub, DEFAULT_NOTE["loss"]))) + " " + SAME +
            silent + " One continuous shot.")
    return head([0]) + live + body + tail(d)


def build(d, sd, frames=None):
    own = d["slots"].get(sd["id"], {}).get("prompt")
    if own: return own
    if sd["kind"] == "image": return image(d, sd)
    if sd["kind"] == "voice": return sd["text"]
    return video(d, sd, frames or sd.get("frames") or 124)


def default_note(sd):
    if sd["sub"] == "react": return REACT.get(sd.get("mood"), "")
    if sd["sub"] == "walk": return DEFAULT_NOTE["time" if sd.get("move") == "time" else "walk"]
    return DEFAULT_NOTE.get(sd["sub"], "")
