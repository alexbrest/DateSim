"""The words of a prompt box, written by Claude: `fix` turns a loose idea into a full H3 Image prompt for a location frame,
`idea` gives a fresh random idea for a box. The key comes from director\\.env (store.dotenv) and is never printed."""
import base64, json, os, random
from pathlib import Path
import anthropic

MODEL = "claude-opus-5-5"
_client = None


def client():
    global _client
    if _client is None:
        if not os.environ.get("ANTHROPIC_API_KEY"): raise ValueError("no ANTHROPIC_API_KEY: put it in director\\.env")
        # gzip only: the Brotli package on this machine (1.1.0) is too old for the SDK's HTTP library and breaks every reply
        _client = anthropic.Anthropic(timeout=60.0, default_headers={"Accept-Encoding": "gzip"})
    return _client


def ask(system, user, image=None):
    try:
        r = client().beta.messages.create(model=MODEL, max_tokens=4000, system=system, output_config={"effort": "low"},
                                          betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                                          messages=[{"role": "user", "content": user if not image else
                                              [x for label, im in (image if isinstance(image, list) else [("", image)]) for x in
                                               ([{"type": "text", "text": label}] if label else []) +
                                               [{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": base64.b64encode(im).decode()}}]]
                                              + [{"type": "text", "text": user}]}])
    except anthropic.AuthenticationError: raise ValueError("the writer's key was refused: check ANTHROPIC_API_KEY in director\\.env")
    except anthropic.RateLimitError: raise ValueError("the writer is busy: try again in a moment")
    except anthropic.APIStatusError as e: raise ValueError(f"the writer answered with an error ({e.status_code})")
    except anthropic.APIConnectionError: raise ValueError("the writer cannot be reached: check the internet connection")
    if r.stop_reason == "refusal": raise ValueError("the writer declined these words: change them and try again")
    text = " ".join(b.text for b in r.content if b.type == "text").strip()
    if not text: raise ValueError("the writer gave nothing back: try again")
    return text


# The frame of a place is built from fixed sentences that were tested one at a time (rnd\scene_change\compose, 2026-12-13): the
# sentence that says through which side the place runs back is what puts her on the other side; the near thing needs its own sentence;
# "eyes looking directly into the lens" holds her gaze. Claude only fills the slots, so every frame carries the same working wording.
FRAME = ("A cinematic film still from a romantic feature film, a handheld POV shot at {level}, the lens level with her brow line, {frame}. "
         "A woman, a stand-in in a plain grey top, {pose} on the {s} third of the frame, about an arm's length away. She is the one and only "
         "person in the picture. She faces the lens front-on, chest, both shoulders and face square to the camera, eyes looking directly into "
         "the lens with a calm face. {back} In the near plane, {near} sits close to the lens at the {o} edge of the frame, soft and out of "
         "focus. Beyond her, {line} runs back through the open {o} two thirds of the frame to {point} on the {o} third, melting into soft "
         "bokeh. {extra} {look}")
POSES = {"standing": "she stands upright", "sitting": "she sits, facing the viewer", "leaning": "she leans back against something of the place",
         "lying": "she lies on her side, propped on one elbow, and the viewer sits beside her at her height"}
FIX = """You fill the slots of a prompt for MiniMax H3 Image, a text-to-image model, for a dating game. The player sees the date through \
his own eyes. The picture is one frame of that date in one place: a wide cinematic film still with one woman, a stand-in in a plain \
grey top, placed on one third of the frame, facing the viewer, with the place running back through the other two thirds.

The user gives a loose idea, a comment or a rough prompt for the place. Keep everything he asks for and fill in what he left open with \
choices that suit the place. Describe only what is present, in plain physical words, and never mention left or right: the sides are \
added later. No other people anywhere in the place.

Answer with one JSON object and nothing else, with these keys:
- "level": the eye height of the viewer: "eye level" when both are upright, or for example "the low eye level of her date sitting on \
the sand beside her".
- "frame": the shot size, for example "medium close-up from the chest up", "medium shot from the waist up, the table top in the bottom \
of the frame", "a wide medium shot that shows her from head to hips".
- "pose": what she does, as a verb phrase that follows "A woman ...", for example "stands upright, her hands resting together in front \
of her" or "sits at a small round table across from the viewer, her forearms resting on the table top". Build it so that facing the \
viewer front-on is the natural way to be there: the thing she is at is behind her back or under her (at a bar she sits on a stool with \
her back to the counter, both elbows on its edge behind her; at a door, wall, railing or game machine her back rests against it). No \
words of turning, glancing or looking over a shoulder. When a pose is given below, use it.
- "back": one full sentence saying what is right behind her back and shoulders (the thing the idea names).
- "near": a noun phrase: one small thing of the place close to the lens, for example "a snowy fir branch with a red glass bauble".
- "line": a noun phrase: something of the place that leads the eye into the depth, for example "a lane of wooden market huts with glowing windows".
- "point": a noun phrase: the distant point of interest it leads to, for example "a lit carousel".
- "extra": one sentence with anything else the idea asks for that has no slot above, or an empty string.
- "look": two or three sentences of film look chosen for this place and hour: a prime lens and aperture with shallow depth of field; \
which light source of the place is the soft key light on her face and which draws a rim along her hair and shoulders; gentle halation, \
the colour palette, fine film grain."""

IDEA = {
    "plate": ("Give one fresh idea for a date location in a dating game, as the player would jot it down: the place, a few things that are "
              "there, the hour and its light, and where the two of them are in it. Two short plain sentences, about 30 words."),
    "spot": ("Give one fresh idea for another spot inside the date location described below, where the couple could go next: what is "
             "there and where the two of them are (standing, sitting, leaning, walking). One or two short plain sentences, about 25 words."),
    "girls": ("Describe the look of one woman for a dating game, as a casting note: her age (between 21 and 35), build, skin, eyes, "
              "brows and hair. One plain sentence, about 30 words, face and body only."),
    "outfit": ("Describe one date outfit for a woman in a dating game: the pieces, their fabric and colour, shoes and one or two "
               "accessories. One plain sentence, about 25 words."),
    "photo": ("Give one idea for a photo on this woman's dating-app profile, drawn from who she is (her work, likes, fun fact, bio): where she "
              "is, what she is doing, what she wears, and her expression. She is alone in the frame and the camera is the viewer "
              "(a selfie at arm's length, a mirror, or a photo someone took of her: never show the person taking it). Two short "
              "plain sentences, about 30 words, as a casting note."),
}
KINDS = {"plate": ["a bar or lounge", "a restaurant or cafe", "somewhere outdoors in nature", "a rooftop or terrace", "a museum, gallery or show",
                   "a games or sport place", "a market, fair or festival", "by the water", "a street or square at night", "somewhere cosy indoors",
                   "a travel setting", "something unusual and playful"],
         "girls": ["Northern European", "Mediterranean", "East Asian", "South Asian", "Latin American", "West African", "Middle Eastern", "Slavic",
                   "mixed heritage", "Southeast Asian"],
}


def fix(text, inside="", side="", pose=""):
    """the finished prompt for a place: side and pose as picked, or left to chance and to the idea"""
    user = f"The idea:\n{text.strip()}"
    if pose in POSES: user += f"\n\nThe pose: {POSES[pose]}."
    if inside: user += ("\n\nThis is one spot inside a larger location. Keep that location's decor, colours, hour and kind of light, and show "
                        f"this spot of it as a new view. The location:\n{inside.strip()}")
    s = side if side in ("left", "right") else random.choice(("left", "right")); keys = ("level", "frame", "pose", "back", "near", "line", "point", "look")
    for go in range(2):
        t = ask(FIX, user)
        try:
            d = json.loads(t[t.index("{"):t.rindex("}") + 1])
            if all(str(d.get(k) or "").strip() for k in keys): break
        except ValueError: pass
    else: raise ValueError("the writer's answer could not be read: try again")
    d = {k: " ".join(str(d.get(k) or "").split()) for k in keys + ("extra",)}
    return " ".join(FRAME.format(s=s, o="left" if s == "right" else "right", **d).split())


# The outfit dice rolls a concrete brief first (user, 2026-12-15: the writer alone kept returning the same few outfits). Every ask
# is a different combination, so the writer cannot fall back on its favourites.
FIT = {
    "garment": ["a mini dress", "a midi dress", "a long slip dress", "a wrap dress", "a shirt dress", "a jumpsuit", "a playsuit", "a pencil skirt and a top",
                "a pleated skirt and a top", "a leather skirt and a top", "wide trousers and a top", "tailored trousers and a blouse", "jeans and a top",
                "leather trousers and a top", "shorts and a top", "a two-piece skirt set", "a co-ord with trousers", "a blazer worn as a dress",
                "a knit dress", "a corset top and a skirt", "a bodysuit and a skirt", "a cardigan and a skirt", "a tank top and cargo trousers",
                "a crop top and high-waisted trousers", "a sheer blouse and a skirt", "a halter top and trousers", "a tube dress", "a sweater dress",
                "overalls and a top", "a sarong-style skirt and a top"],
    "colour": ["black", "white", "ivory", "cream", "beige", "camel", "chocolate brown", "burgundy", "wine red", "cherry red", "coral", "peach", "blush pink",
               "hot pink", "fuchsia", "lavender", "violet", "plum", "navy", "cobalt blue", "powder blue", "teal", "emerald green", "sage green", "olive",
               "forest green", "mustard", "butter yellow", "orange", "rust", "terracotta", "silver", "gold", "charcoal", "dove grey", "leopard print",
               "zebra print", "polka dots", "gingham", "floral print", "pinstripe", "tartan", "tie-dye", "colour-blocked"],
    "fabric": ["silk", "satin", "velvet", "lace", "linen", "cotton poplin", "denim", "leather", "suede", "chiffon", "tulle", "sequins", "jersey", "ribbed knit",
               "cashmere", "mohair", "tweed", "corduroy", "mesh", "crochet", "organza", "vinyl", "crepe", "taffeta", "wool", "metallic lamé", "fringe"],
    "style": ["old Hollywood glamour", "90s minimalism", "Y2K", "70s disco", "60s mod", "80s power dressing", "French girl chic", "Scandinavian clean",
              "rock and roll", "grunge", "preppy", "cottagecore", "bohemian festival", "streetwear", "sporty luxe", "pin-up", "gothic romantic",
              "safari", "nautical", "western", "art-school eccentric", "quiet luxury", "Italian summer", "Berlin club", "Tokyo street", "ballet-core",
              "office siren", "beach bar", "mountain lodge", "garden party", "cocktail bar", "vintage market find", "Latin dance night", "resort wear"],
    "shoes": ["stiletto heels", "block-heel sandals", "strappy heeled sandals", "knee-high boots", "ankle boots", "cowboy boots", "combat boots", "white sneakers",
              "chunky sneakers", "ballet flats", "loafers", "Mary Janes", "platform sandals", "mules", "kitten heels", "espadrilles", "flip-flops",
              "thigh-high boots", "wedges", "barefoot"],
    "accessory": ["a thin gold chain", "big hoop earrings", "a silk scarf in her hair", "a leather belt with a big buckle", "a small shoulder bag",
                  "a wide-brim hat", "cat-eye sunglasses", "a stack of bangles", "a choker", "a beret", "a long pendant", "pearl earrings",
                  "a bucket hat", "a hair claw", "fingerless gloves", "a bandana", "a chain belt", "a crossbody bag", "a headband", "a statement ring",
                  "a watch", "no jewellery at all"],
    "occasion": ["a first dinner date", "drinks on a rooftop", "a walk in the park", "a gallery opening", "a night market", "a beach evening", "a concert",
                 "brunch", "a rainy afternoon in a cafe", "a club night", "a wedding as a guest", "a picnic", "a cinema night", "a road trip stop",
                 "a hike", "a cooking date at home", "a winter market", "a boat trip", "a bookshop afternoon", "a tennis-club afternoon"],
}


def fit_brief():
    """one rolled brief for an outfit: the garment, one or two colours, a fabric, a style, shoes, an accessory and the occasion"""
    r = random.choice
    cols = r(FIT["colour"]); cols = cols if random.random() < .55 else f"{cols} with {r(FIT['colour'])}"
    return (f"Build the outfit on exactly this brief: {r(FIT['garment'])}, mainly {cols}, in {r(FIT['fabric'])}, in a {r(FIT['style'])} style, "
            f"with {r(FIT['shoes'])} and {r(FIT['accessory'])}; she wears it to {r(FIT['occasion'])}. Name every piece concretely; make it her best look.")


# The photo dice rolls a brief too (user, 2026-12-15): the kind of photo, where, the light, what she does, her mood, what she wears, and
# which part of her profile the photo should show. The writer fits that to who she is.
PHOTO = {
    "kind": ["a selfie at arm's length", "a mirror selfie", "a photo a friend took of her", "a timer photo on a tripod", "a photo booth strip frame",
             "a candid caught mid-laugh", "a posed portrait", "a photo taken from above, lying down", "a photo from behind, looking back over her shoulder",
             "a low-angle photo", "a photo through a window", "a photo in a car passenger seat", "a photo reflected in a shop window", "a group-photo crop with only her in it",
             "an old-phone-camera photo with flash", "a film photo with a date stamp", "a photo at a party, flash in the dark", "a wide travel photo with her small in it",
             "a close-up of her face in sunlight", "a black-and-white portrait"],
    "where": ["in her kitchen", "on a balcony", "at a rooftop bar", "in a crowded metro car", "on a hiking trail", "on a beach", "in a swimming pool", "at a music festival",
              "at a wedding", "in a bookshop", "in a vintage clothes shop", "at a flea market", "in a stadium stand", "on a tennis court", "in a climbing gym", "on a bicycle",
              "on a motorbike", "in a boat", "at an airport gate", "in a hotel room", "in a bathtub with foam", "in her bed on a Sunday morning", "at a cafe terrace",
              "in a forest in autumn", "in snow", "in the rain under an umbrella", "at a karaoke bar", "at a street food stall", "in an art gallery", "on a rooftop at night",
              "at a petrol station at night", "in a laundromat", "in a greenhouse", "at a lake jetty", "in a ski lift", "at a bowling alley", "in a tattoo studio", "on a ferry deck",
              "at a farmers' market", "in a cinema seat", "in a convertible", "on a train", "at a picnic blanket", "at a bar counter", "at a pottery wheel", "in a dance studio",
              "at a horse stable", "on a city bridge", "in a hammock", "on a surfboard on the sand"],
    "light": ["golden hour", "harsh midday sun", "blue hour", "neon signs at night", "a camera flash in the dark", "overcast soft light", "candle light", "window light",
              "string lights", "stage lights", "a sunset behind her", "fluorescent light", "a campfire", "car headlights", "dappled light under trees", "fog"],
    "doing": ["laughing with her eyes closed", "holding a drink up to the camera", "pulling a silly face", "mid-bite of food", "blowing a kiss", "shrugging", "pointing at something out of frame",
              "holding a dog", "holding a cat that does not want to be held", "dancing", "jumping", "stretching", "yawning", "reading", "cooking", "playing an instrument",
              "doing her make-up", "putting on sunglasses", "fixing her hair", "wrapped in a towel", "wrapped in a blanket", "holding a trophy", "holding a plant",
              "carrying shopping bags", "eating ice cream", "drinking from a bottle", "holding a camera", "sitting on a counter", "lying on grass", "hugging a friend who is cropped out",
              "mid-sentence, talking to the photographer", "squinting at the sun", "looking at her phone", "waving"],
    "mood": ["joyful", "cheeky", "sleepy", "smug", "serious and striking", "shy", "triumphant", "dreamy", "goofy", "flirty", "bored", "surprised", "warm and open", "cool and aloof"],
    "wear": ["a bikini", "a summer dress", "gym clothes", "a winter coat and scarf", "an oversized hoodie", "a suit", "a cocktail dress", "jeans and a t-shirt", "pyjamas",
             "a wetsuit", "hiking gear", "a costume", "a bridesmaid dress", "a wrap towel", "a leather jacket", "a bathrobe", "a football shirt", "a long coat and boots",
             "a swimsuit and a sarong", "a sequined top", "an apron", "a uniform of her work", "a knit sweater", "shorts and a tank top", "a kimono-style robe", "sportswear with a number"],
    "show": ["her work", "one of her likes", "her fun fact", "her ideal first date", "her bio", "her personality", "where she lives", "what she is looking for"],
}


def photo_brief():
    r = random.choice
    return (f"Build the photo on exactly this brief, fitted to who she is: {r(PHOTO['kind'])}, {r(PHOTO['where'])}, in {r(PHOTO['light'])}; she is {r(PHOTO['doing'])}, "
            f"her mood {r(PHOTO['mood'])}; she wears {r(PHOTO['wear'])}. The photo should show {r(PHOTO['show'])}: if the brief does not fit her profile, bend the brief, not her.")


def idea(what, context="", have=()):
    user = IDEA[what]
    if what == "outfit": user += " " + fit_brief()
    elif what == "photo": user += " " + photo_brief()
    elif what in KINDS: user += f" Make it of this kind: {random.choice(KINDS[what])}."
    if context: user += ("\n\nWho she is:\n" if what == "photo" else "\n\nThe location:\n") + context.strip()
    if have: user += "\n\nMake it clearly different from these, which exist already: " + "; ".join(x[:80] for x in have if x)[:800]
    return " ".join(ask("You give short, concrete, varied ideas. Answer with the idea alone, in plain words.", user).split())


CHANGE = """A finished film still of a woman in a place is edited by an image model that is given the still and a description of the target image. The user says in loose words what should change (for example: higher view angle, camera closer, more intimate, she smiles, add two glasses). Write the change as two or three plain sentences that describe what is SEEN in the target image, in physical words, stated positively. For a camera change, say where the camera now is and what that makes visible: higher: the camera is a head higher at a gentle high angle, a little of the top of her head and shoulders is seen from above, the ground or table rises in the frame and she looks slightly up into the lens; closer: she is larger in the frame, cropped at the named height, the background softer; more intimate: closer, with her leaning in towards the lens, a soft warm look, nearer than arm's length. Leave out everything that stays the same. Answer with the sentences alone."""


def change(what):
    """loose words about a change to a finished still, as plain sentences of what is seen"""
    return " ".join(ask(CHANGE, what.strip()).split())


# A location is made one clip at a time (user, 2026-12-14): he writes in simple words what the take should include, and this writes the
# prompt out for the video model. The look is broad (film look, depth, layers); the one exact part is the end of the shot, because the
# frame he picks there becomes a stop of the date and the real woman is later put in the stand-in's place.
CLIP = """You write prompts for MiniMax H3, a text-to-video model, for a dating game. The player sees the whole date through his own eyes: \
the camera is the date of a woman. A location of the game is filmed one short clip at a time with a stand-in woman. From the END of each \
clip one frame is picked and becomes a place where the two of them stop and talk; later the real woman of the game is put exactly where \
the stand-in is in that frame. So the clip may move freely, and its last second must settle into a beautifully composed, still frame.

The user gives you, in simple words, what this take should include, and the length of the clip in seconds. Sometimes you also get the \
picture the clip starts on (the frame chosen for the stop before): then the clip continues from exactly that picture, in the same place \
and evening, and you describe only what happens from there, naming things you can see in the picture where it helps. Sometimes you get the picture \
the clip ENDS on: then the last beat describes exactly that picture, as you see it: where she is in the frame, how large, her pose, what \
is near the lens and what is behind her, and the beats before it lead there in a natural way. With an end picture, take the framing from \
it and from nowhere else.

Write ONE paragraph of 150 to 210 words, in plain flowing sentences, in this order:
1. One opening sentence: what the shot is and where. A scene from a romantic feature film, the camera her date's own eyes, handheld, at \
eye level; the place and the hour in a few concrete words. The stand-in is a fair-skinned Caucasian young woman with light brown hair: say so in this sentence.
2. What happens, in time order, with the seconds of each beat ("0 to 2 seconds: ...", "2 to 5 seconds: ..."), filling the given length: \
what she does and where she goes, and that the camera follows her. Keep to what the user asked for; add only what joins it together.
3. THE END FRAME, as the last beat, covering at least the last second. Say all of this, in your own words fitted to the place:
   - she has stopped and stays there, turned fully to the camera: her face and both shoulders square to the lens, her eyes on the lens;
   - what she is doing there in a flirty, open pose that belongs to the place (leaning on the bar on one elbow, sitting back with her \
legs crossed, hands on the railing behind her);
   - her size: a medium shot, from about the hips or the waist up, about two arm's lengths from the camera, so that the place is seen \
around her;
   - her position: on the left third or the right third of the wide frame, and the place running back through the open two thirds on \
the other side to something named far off;
   - one thing of the place close to the lens, soft and out of focus, at the edge of the frame on the open side;
   - the camera has come to rest and holds still.
4. One closing sentence for the look: three layers of depth, light from the place's own lamps and signs with a soft rim on her hair, \
shallow depth of field, 35mm film, fine grain.

Rules:
- The woman is a stand-in. Call her "an attractive woman" once and "she" after that. Spend no words on her face, hair, body or clothes.
- She is the only person in the frame, and the open air between the lens and her is clear. Say it once, in those positive words.
- Say only what is seen. Write what IS there; leave out every "no", "not", "without" and "never".
- Broad and visual, like a director talking to a cameraman. No dialogue, no sound, no camera brand names.
- Vary the side, the pose and the near thing from take to take; choose what suits this place.

Two examples of the END FRAME beat, to show the kind of sentence that is wanted (write your own for the place at hand):
"5 to 7 seconds: she stops at the long bar and turns fully to the camera, leaning on it with one elbow, her face and both shoulders \
square to the lens and her eyes on the lens with a slow teasing smile; she is on the right third of the frame in a medium shot from the \
hips up, two arm's lengths away, the bar counter running back through the open left two thirds to the lit stage far off, the rim of a \
cocktail glass soft and out of focus at the lower left edge, and the camera comes to rest and holds still."
"3 to 5 seconds: she sits back on the stone wall and turns to the camera, her hands resting on the wall beside her, her face and both \
shoulders square to the lens and her eyes on the lens, her head a little tilted; she is on the left third of the frame in a medium shot \
from the waist up, the rows of vines running back through the open right two thirds to the low sun on the hills, a blurred wine glass \
on the wall at the right edge close to the lens, and the camera settles and holds still."

Answer with the paragraph only."""


def clip(text, secs=5, image=None, end=None, about=""):
    """his simple words -> the written prompt of one location clip; `image` is the frame the clip starts on, `end` the frame it ends on"""
    user = f"Length of the clip: {int(secs)} seconds.\n\n" + (f"The place, as he describes it (keep the whole clip inside it):\n{about.strip()}\n\n" if about.strip() else "") + f"What the take should include:\n{text.strip()}"
    pics = ([("The picture the clip STARTS on:", image)] if image else []) + ([("The picture the clip ENDS on:", end)] if end else [])
    t = " ".join(ask(CLIP, user, pics or None).split())
    if len(t.split()) < 90: raise ValueError("the writer's answer was too short: try again")
    return t


# ---- the six-section prompt of a remake (Viggle Remake swap): the location clip, rendered again with the date's own woman in it
REMAKE = ("You write prompts for the Viggle Remake video model in MiniMax-H3's six-section format. Below is one complete example of the format. "
          "Write a prompt of exactly the same structure for the job you are given: the six sections in the same order with the same headings, the labels "
          "<Video 1>, <Picture N>, <Subject 1>, one [Shot 1], timestamps as MM:SS.mmm that fit the clip length. It is a DESCRIPTION of the target video, "
          "never an instruction. retention_analysis says what is kept (camera, place, light, motion and timing of <Video 1>) and that <Subject 1> stays "
          "identical in every frame. Describe <Subject 1> well, and say whom in <Video 1> she replaces: you are shown a frame of <Video 1>, describe the "
          "woman in it (hair, skin, clothes) in one clause. The light on her is the light of the place in <Video 1>. When a picture is the last frame of the target video, the shot ends exactly on it and you describe it; otherwise no picture shows the end of the shot: describe in words how she ends it, in the pose and spot of the woman in the frame you are shown, facing the camera. Use only positive wording, except "
          "the one closing sentence of detailed_description. Answer with the prompt alone.\n\nEXAMPLE:\n")


def remake(action, name, look, outfit, frames, pics, frame):
    """pics: what each <Picture N> is, in order; frame: one frame of the guide clip, to describe the woman who is replaced"""
    ex = (Path(__file__).parent / "remake_example.txt").read_text(encoding="utf-8")
    u = (f"The clip: {frames} frames at 24 fps, {frames / 24:.3f} seconds, one continuous shot.\nWhat happens in <Video 1> (the words it was made from): {action}\n"
         f"<Subject 1> is {name}: {look}, wearing {outfit}.\nThe pictures, in order:\n" + "\n".join(f"<Picture {i + 1}>: {t}" for i, t in enumerate(pics)))
    t = ask(REMAKE + ex, u, [("A frame of <Video 1>, showing the woman who is replaced:", frame)]).strip()
    if "detailed_description" not in t or "<Video 1>" not in t: raise ValueError("the writer's answer was not a remake prompt: try again")
    return t


POSE = ("You describe, for an image model, exactly how the woman in a film frame is placed, so another woman can be painted in her place in the "
        "same pose. Write 2 to 4 plain sentences, nothing else: where she is in the frame (left, centre, right) and how much of the frame she "
        "fills; how close the shot is (which part of her body the bottom edge of the frame cuts at); how her head, shoulders and torso are turned "
        "and tilted, and which way she leans; where her arms and hands are; where her eyes look; how her hair falls. Say nothing about her face, "
        "skin, age, size, clothes or the place.")


def pose(frame):
    """how the stand-in stands in a frame, in words (user, 2026-12-15: her still did not keep the pose of the location clip)"""
    return " ".join(ask(POSE, "Describe how the woman is placed and posed in this frame.", [("The frame:", frame)]).split())
