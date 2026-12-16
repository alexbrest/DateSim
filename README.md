# Date Director

One page to direct a whole date: the woman and the place, the script and its stops, the stills, the silent clips (idles, pose
changes, reactions, walks), her voice and talking clips, the endings, and a play-through with the takes in use.

    python director\server.py            http://127.0.0.1:8820   (launch name: director)
    python director\seed_elena.py        makes the starter date "Elena gallery" (does nothing if it is there)

- **Card**: top right. "Stand-in" makes placeholder pictures here, free, to try the flow. The tela card (RTX PRO 6000, volume
  `tela`) is reached over ssh with the address in `rnd\tela\ssh_addr.txt`: stills by `tela render` (H3 Image), clips by
  `tela serve` (pi-H3 on 8765, normal H3 on 8766), voice by ZONOS (1919). Engines that are off have a Start button
  (`director\pod\*.sh` are copied to `/root/dd` on the card). The tool never rents or stops a card.
- **Data**: `director\data\dates\<id>\date.json` + `files\`. Every take keeps its file; "Hide take" only marks it.
- **Plan** (`dd\plan.py`): the script decides which pieces exist. It uses the scripted run's own rules
  (`rnd\scripted_hd\pipe\story.py`, read only). A stop begins at a chosen line; each move gets one direct clip per pose.
- **Prompts** (`dd\prompts.py`): built from the date's descriptions; a piece's Direction or its own wording overrides.
- A piece made from a picture that was later replaced shows amber ("made from an older picture"): retake it.

Not done yet: export to the scripted player (8812), the colour fix at clip ends (`pipe\clips.py` does one), the full win
montage (cut in the endings tool, 8806), a picker for the woman from Girl Studio 2.

## New flow (2026-12-12), served at `/` (the first version is at `/old`)
Steps, quick things first: Girl (sheet, personality, voice) -> Location (no woman in it) -> First still (woman x location, warm) -> Places (more spots or
later moments, made from the first still) -> States (cold / neutral / flirty as clips from each warm still; a state's picture is its clip's last frame)
-> Motion (idle per state, changes between neighbouring states, a walk on to the next place per state) -> Finales (win from the last place's flirty
state, lose from each place's cold state).
Code: `dd\lib.py` (library, prompts, queue), `web\flow\` (page). Data: `data\lib\girls|places|pairs\<id>\it.json` + files. Nothing is deleted from the page.
Not in this flow yet: the script and her spoken lines, the play-through, export to the game.
Added 2026-12-12 (late): sheets render at 3584x1792 like the approved ones (rnd\charsheet); a visible "Reference photo" button on the sheet screen;
Outfits tab on Girl (another outfit = a new sheet made from her chosen sheet; `outfits` in the girl's it.json, key `outfit:<id>`); a date can wear one
(`outfit` in the pair, menu on First still, shown once she has outfits); dice on every personality field; stand-in pictures are an empty frame and are
refused as references on a real card; the server reaches the card at start. Sheet layout test: rnd\scene_change\sheet_test\.
Her own sheet is in plain underwear (`prompts.UNDER`), layout `prompts.SHEET` (4 faces; front/profile/back full body; face close-up). Clothes are
outfits; the Outfits tab shows her own sheet above the outfit's. A new date takes woman, location and outfit; each take keeps its words (`text`).
Top bar: Girls | Locations | Dates; the step timeline (First still, Places, States, Motion, Finales) shows only under Dates. Delete: the bin beside a
name in the title menu, with a confirm; the folder moves to `data\lib\_trash\` (nothing is erased); a woman or location used by a date is refused.
Stills speed (2026-12-12): `tela render` reloads the text encoder for every picture (39 of 50 s). Stills now go to an image server on the card
(`pod\serve_image.sh`, tela serve on 8767, `POST /v1/images/generations` with `refs` as data URIs): 11 s on the card, about 15 s in the tool.
First still composition (2026-12-12): at full size the location picture is copied as the view and she is pasted on it. Now it goes in as a 160 px
blurred mood reference (`lib.loose`), the place comes from its text, and each take gets the next camera idea from `lib.VIEWS`. Test: `rnd\scene_change\still_comp`.
Locations and first still (2026-12-13, user): the location picture is his date's point of view with the seat opposite empty (`lib.PLATE`); the
first still seats her in that very frame (`lib.FIRST`, picture at full size + her sheet). Both follow MiniMax's H3 prompt guide format.
Places belong to the location (2026-12-13, user): a location has its main frame and further places (`spots`, ids l1..), all made with a stand-in
woman (`lib.PLATE`). A date takes its location's places (`lib.sync`); the first still and each place put the real woman in the stand-in's seat
(`lib.FIRST`, `lib.SPOT`: frame + first still + sheet). Further places are made from words only: any picture of the main frame, even small and
blurred, makes the model repeat that view (rnd\scene_change\still_comp run13-15).

## The writer (2026-12-13)
Location and place boxes take loose words. The wand has Claude (dd\writer.py) write the full H3 Image prompt from them, after MiniMax's
image guide and with the film look chosen for the place; the result lands in the box and can be edited. Generate does the same first when
the box holds fewer than 90 words; a longer text is sent as written. The dice asks Claude for a fresh idea (locations, places, looks,
outfits) and falls back to the built-in lists. If the writer cannot be reached, Generate uses the fixed wording in lib.PLATE.

## Fixed frame sentences and the side / pose pickers (2026-12-13)
The writer (`dd\writer.py`) no longer writes a place prompt freely. Claude fills slots (shot size, pose, what is behind her, near thing,
leading line, far point, film look) and `FRAME` puts them into fixed sentences that were tested one at a time
(`rnd\scene_change\compose\phrases.py`, 156 pictures). What the test showed: the sentence "runs back through the open LEFT two thirds"
is what puts her on the right; the near thing needs its own sentence; "eyes looking directly into the lens" holds her gaze;
"foreground / midground / background" and "meets his eyes" work badly; no wording raises the camera above her eye level.
The place box has two pickers, kept on the place as `side` (left / right / none = chance) and `pose` (standing, sitting, leaning, lying /
none = as the idea says). They are used when the prompt is written: by the wand, or by Generate when the box holds a few words.

## Edit a take with words (2026-12-13)
Locations only. The pen beside a take opens a small box ("higher view angle", "camera closer", "more intimate", "add two glasses").
`POST /api2/edit {kind,id,key,take,what}` queues it: `writer.change` turns the words into what is seen, `lib.RETAKE` sends the take as the
only reference, and the result is one more take beside it (`edit_of`, `edit` kept on the take). First test, one take each: all three worked.

## Ten date locations (2026-12-13)
Made through the API by `rnd\scene_change\locs\build.py` (plan in `plan.py`, picks by an automatic judge, then by eye). Found on the way:
"sits on a stool with her back to the counter" gives a poor, far, half-standing frame, and "at the corner of the counter" turns her
side-on; a small table beside the bar, across from the viewer, works. A fresh pod needs the run-time copy and the models link, now done
by `pod\serve_image.sh` itself.

## Locations are made as clips, and he chooses the frame (2026-12-14)
The user compared five place prompts as stills (H3 Image) and as 3-second clips from words alone (pi-H3, no first frame) and found the
clips "way better" in pose and composition (`rnd\scene_change\t2v\compare.html`). So Generate on a location's main frame or place now
makes a 72-frame clip (`lib.PLACE_FRAMES`, about 7 s on the PRO 6000). The clip plays with its controls; "Use this frame" sends the
time the clip is stopped on to `POST /api2/frame {kind,id,key,take,at}`, which cuts that frame (`<take>_frame.png`, kept on the take as
`frame` and `at`) and chooses the take. `lib.picked` gives that frame, so dates, "Same picture as…" and the edit box all use it. Until
he chooses, the last frame stands for the clip. "Same picture as…" places and edits with words are still made by the image model.
The date steps are unchanged.

## A location is one row of stops, all reorderable (2026-12-14)
The user asked for no "Main frame": just a set of stops he can reorder. On the page a location is one row of named stops, each with
move earlier / later, rename and remove. In the data the first stop is still `plate` (a date's `first`) and the others `spots`; when a
stop moves into or out of first position `lib.swap_first` exchanges the two slots' contents (name, prompt, takes, pick) and does the
same in every date of that location (stills and the clips keyed by the two stops), so pictures stay with their stop. Take file names
are now chosen free of clashes (`add_take`), since a slot can hold takes named after another slot.

## A date is the stops of its location, in one outfit (2026-12-14)
The user dropped the "First still" step. Step 1 of a date is Places: the outfit picker, the location's stops in their order, and
"Generate all places" (`POST /api2/makeall {id}` -> `lib.add_all`), which makes one still per stop that has none or is out of date
(for every stop when none is) and makes the new still the chosen one. Every stop is built the same way: the location's chosen frame
plus her sheet in the date's outfit (`FIRST`); no stop depends on another. Each still take records `outfit` and `from` (the frame it
was made from), each clip take `from` (its first frame). `lib.stale(o)` lists chosen stills and clips that no longer fit (other
outfit, other frame, remade still or state); the page shows them amber and "out of date". Nothing is remade on its own.
In the data the first stop is still `first`. A date's own extra moments (not from the location) still use the first stop's still.

## Length of the walk to the next place (2026-12-14)
A walk clip has a length picker in its prompt row: 5 (default), 7 or 10 seconds (`lib.WALK`, kept on the clip as `secs`). The beats in
the prompt scale with the length. Measured on the PRO 6000: 10 seconds asked gave a 10.8 s clip (260 frames) in 24 s.

## Chain test: a date as one film of chained clips (2026-12-14, not built into the tool)
`rnd\scene_change\chain\` (chain.py, film.mp4, sheet.jpg): four pi-H3 clips at a jazz club, broad cinematic words only, the woman just
"an attractive woman in a flirty pose", each clip starting on the last frame of the one before. One take per step, about a minute in all.
My reading of the frames: the place stays one venue, she lands facing the camera at each end, no visible softening over four clips.
"Seen through the eyes of her date" put a man's shoulder in the foreground of every clip (over-the-shoulder, not POV). User's verdict: open.
Second chain (`rnd\scene_change\chain2\`): same four steps with the 4 December lab look wording (attractive woman, flirty expression, three
depth layers, 35mm look, "she is the only person in the frame"). My reading: no man in the frame, her expression and pose far livelier,
much closer framing (close-up at the door, medium at bar and table), she looks back over her shoulder at three of four ends rather than
square to the lens, last street frame dark and soft. User's verdict: open. Relayed from the "Clips creation process" session the same
day: for location stills he found the lab prompt better than writer.FRAME (rnd\scene_change\hookah\hookah.html); writer not switched yet.

## Locations are made one clip at a time, each continuing from the stop before (2026-12-14)
The user prompts each stop himself in a few broad words. `lib.LOOK` (the 4 December composition-lab wording: attractive flirty stand-in,
three depth layers, 35mm look, "she is the only person", ends facing the lens) is put in front of his words; the Claude writer and the
side / pose pickers are no longer used for locations (a prompt of 90+ words is still sent as it is). A stop's "from" is `prev`
(default for a new stop: the clip starts on the frame chosen for the stop before, `sub == "chain"`), empty (a new view from words
alone) or another stop's id (same picture, image model). Length per stop: 3 / 5 / 7 / 10 s (`lib.PLEN`, `secs` on the stop). A chained
take records `from` (the frame it started on); `lib.pstale` marks a stop amber when the stop before has another frame chosen now.
Test location "Chain test" (two stops): works end to end; my reading of one take each: very tight close-ups, other guests in the
background of the first clip, and the second clip ended with her back to the camera looking over her shoulder.

## The clip writer (2026-12-14, replaces the fixed LOOK prefix)
The user found the prewritten prefix did not work. His simple words now go through `writer.clip(text, secs, image)` (Claude, system
prompt `writer.CLIP`): one paragraph with timed beats over the clip's length and an exact END FRAME beat (she stops, square to the lens,
medium shot from hips/waist up, on a third, place running back on the open side, one near thing, camera holds), with two examples.
When the stop continues from the one before, the writer is shown that chosen frame. Generate writes simple words out first
(`lib.fix`); the wand does it on demand so he can read and change the prompt; his own words are kept as the stop's `idea`. A prompt of
90+ words is sent as it is. `lib.LOOK` is only the fallback for a short prompt that reaches build unwritten.
Test (Chain test, one take each, my reading of sampled frames): both end frames have her on the right third, medium, facing the lens,
the place visible and a near thing at the edge; writer about 8 s.

## pi-H3 against normal H3 for location clips (2026-12-14, test only, not switched)
`rnd\scene_change\h3cmp\` (run.py, sheet.jpg): the railing stop of "Chain test", same prompt, start frame and seed, 168 frames, on the
PRO 6000. pi-H3 4 steps: about 17 s. Normal H3 (engine `h3`, serve_h3.sh) 8 steps: about 33 s, mid-clip frames smeared and broken.
Normal H3 25 steps: about 87 s, clean frames. All three engines fit on the card together. One take each, my reading of three frames.
Fast / Best picker (2026-12-14): each location stop has `best`; with it the clip is made on engine `h3` (normal H3, 25 steps),
started on demand, else on pi-H3. Test location "Best test": a 5 s Best clip in 48 s including the writer.
2026-12-14, later: Generate no longer rewrites. The box is sent to the video model exactly as it stands; only the wand calls
`writer.clip`. `lib.LOOK` is unused.

## Locations built around end frames (2026-12-14, the user's design; replaces "Use this frame" and the from-picker)
Every stop has an END FRAME (`end`, a 1216x512 png in the location folder, with `end_from`): a picture he uploads, or a frame of one
of the stop's clips, either one reframed by dragging and zooming. It is the stop's picture everywhere (`lib.picked`, `psig`).
A stop's clip (`build` -> sub "pclip") starts on the end frame of the stop before (none for the first stop, "Entrance") and ends on
the stop's own end frame when it has one; without one it runs free and the last frame of the chosen clip stands for the stop.
`POST /api2/end {id,key, data | take+at | (nothing: reframe the end frame), crop{x,y,w,h}, clear, fix}`; `fix: ""` = Sharpen (image
model redraws the end frame, `lib.SHARP`), `fix: "words"` = change it with words. Page: own slider under the clip ( , and . step a
frame, space plays), drag / wheel / Zoom to reframe, "Use as end frame", an END tile before the takes, "Upload end frame".
The wand shows the writer the start frame and the end frame; with an end frame the last beat describes that picture.
Test location "End frame test": uploaded end frame -> clip ends on it; next stop from it; reframed frame as end -> clip ends on it;
Sharpen. All ran; my reading of last frames: the clips do land on the given end frames.

## Date stops as remade clips (2026-12-14, the user's idea)
"Generate all places" (`lib.add_all`): a stop whose location pick is a clip that ends on the stop's picture (`lib.guide`) gets a job with
`remake`: her still is made by the image model as before, then `lib.remake` renders the location clip again with her (`card.Tela.remake`:
`tela render --preset viggle-remake`, model loaded per clip; prompt by `writer.remake` from `dd/remake_example.txt`). Pins: previous stop's
picture on frame 0, her still on the last frame, sheet unpinned. Saved: the still (take, `pin`), the clip's last frame as the chosen stop take
(`engine: remake`, `clip`), the clip as chosen take of `walk.<stop before>.warm`, or `arrive` for the first stop. Page: "Play the clip".
Tested on Felicity at Rooftop bar: 3 stops in 451 s. Open: the last frame copies the pinned still, so its flat light partly returns there.

## Date flow, steps 1 and 2 (2026-12-14, the user's flow)
Steps: The date (spots) / Idle loops (loop) / Moods (states) / Motion / Reactions (later) / Finales.
Step 1: `add_all(oid, start)` remakes from the first stop that is missing or out of date, or from `start` ("Redo from this stop"), through the
last stop, since the clips are a chain. A stop whose chosen take has `clip` shows that clip on the stage. Remake now passes the sheet only
(no still pinned on the last frame: pin_compare.jpg in rnd\scene_change\remake): the stop is lit by the place.
Step 2: `idle.<stop>.warm` per stop, "Generate all missing". "Play the date" (`playDate` in flow.js, `#pd`): arrival, then at each stop the idle
loop (or the picture), Next plays the way to the next stop, Back and the stop names cut.
Known: a new idle take does not replace an older chosen one; three stops took 788 s (model loaded per clip).


## 2026-12-15: the page made anew (web\v2)
The user found the old page stale: the step timeline (Moods, Motion, Reactions, Finales) was the old per-still design, the tab row was crowded,
and the end-frame tools were spread over three places. `web\v2` replaces it at `/` (the old page stays at `/old`). What it is now:
- Every screen is a **strip of cards** under the title: the stops of a location, the stops of a date, a woman's sheet and outfits. A card shows
  the stop's end frame (or its chosen frame), its name, its length and a status dot (green made, amber out of date, hollow missing, gold making).
  Stops of a location are reordered by dragging a card, renamed by double-clicking the name; the tools (move, rename, remove) show on hover.
- The **stage column is exactly as wide as the picture**, never cropped, and scales up on a 4K screen; the takes fill the rest as a grid that
  scrolls down, each take with its own hide button. Under a clip a **frame ruler**: a tick per frame, a stronger tick per second, the gold needle
  on the frame, buttons for first / play / one back / one on / last (Home, space, comma, period, End).
- A location stop has a **Clip | End frame** switch above the stage; the end-frame tools (apply framing, sharpen, change with words, remove, upload)
  show only in End frame mode. The prompt box has **three tabs**: *The look* (one text per location, `o["look"]`, default `lib.LOOK`), *The action*
  (the stop's own words, `it["prompt"]`) and *The end frame* (`o["ending"]`, default `lib.ENDING`, struck through when the stop has an end frame).
  `lib.build` joins look + action + ending unless the action is a full prompt the writer wrote out (≥ 90 words), which is sent as it stands.
- A date shows the **layers of the chosen stop** above the stage: Walk here (the remade location clip), Idle loop, States (Cold / Neutral / Warm /
  Flirty; Warm is the still itself), Reactions (later), Leave (one per state: `lose.<place>` for cold, `lose.<place>.<pose>` for the rest) and,
  on the last stop, Win. One link makes everything missing at the stop. The outfit is a chip by the title; Play is the round button at the head
  of the strip. The Girl screen keeps who she is and her voice in a side column beside the sheet.
Server additions: `GET /api2/parts?id&key` (the three parts of a stop's prompt), `look` and `ending` accepted by `/api2/set` for places.

2026-12-15 later: **sidelooks** (user's idea) - at any stop, none or several things beside her the camera turns to look at (a painting, the city),
holds on while the player picks a reply, and comes back from. Keys `side.<place>.<k>.away|hold|back` (72 / 124 / 72 frames): away starts on her warm
still and ends on the thing; hold starts and ends on the away clip's last frame; back starts there and ends pinned on her warm still. Stored as
`o["sides"][place] = [{id, what}]`, added / removed through `/api2/set {add_side, rm_side}`. The Sidelooks layer on the Date screen; the play-through
has a "look at" button per sidelook and "Back to her". Also today: Cut to here trims the location clip (`lib.cut_clip`, full clip kept as `full`),
toasts for errors, a Use button on each take tile, play-the-chain on Locations, a clicked take plays at once.

2026-12-15 Best engine switched for a trial (research round, `rnd\h3_research\results.md`): base H3 at 20 steps, shift 12/3 (was 25 steps,
shift 6/3: shift 6 is the Turbo LoRA's schedule, the base model wants 12; 8 steps at shift 6 smeared). Clean at 20 steps and 1.7x
faster. To switch back: `config.json.bak_shift6` and `pod\serve_h3.sh.bak_shift6` hold the old settings.

2026-12-15 evening, **her face in the remade stops** (user: "Mira is Latina on her sheet, Asian in the date"). Measured with ArcFace on the card
(`pod\fid.py`, venv `pod\fid.sh` on the volume; `card.faces`): the remake with only her sheet kept the stand-in's face (0.0 to 0.4 to her sheet,
0.4 is a stranger; the same picture twice is 0.86). A face crop beside the sheet helped a little; describing the stand-in as her did not
(the place pulls the stand-in's face, an Asian night market gave an Asian stand-in whatever the words). What works: **her own still at the stop**
(`lib.her_still`: image engine, the stand-in's frame + her outfit sheet + her face crop `lib.face_crop`, `STILLS` = 4 tries, the best by face
score) **pinned on the LAST frame** of the remake. The stop frame then carries her face lit by the place (0.62 to 0.63 where the sheet alone gave
0.21) and every clip chained from it inherits it; the early frames of the walk still drift toward the stand-in and settle into her. About 100 s
more per stop. The take keeps `still`, `still_score`, `still_scores`. The stand-in of a location is now written as a fair-skinned Caucasian woman
(`lib.LOOK`, the writer's clip prompt): a plain stand-in bleeds less into the dates (user). Pace: the words "real time" do nothing to pi-H3's
tempo (measured, with and without negatives); the location **pace "quick"** does (four times the motion, settled by 5 s); the other session's
play-rate / re-time buttons are the other lever. Test files in `rnd\h3_research\fix\`.

## 2026-12-15 night, the clip model and the Girls page

- A stop's looks sit in a row, cold - neutral - warm - flirty. Warm is the still of the stop. Each other look has a clip into it from its neighbour (`state.<stop>.<look>`) and one back (`change.<stop>.<look>_<neighbour>`): warm->neutral, neutral->warm, neutral->cold, cold->neutral, warm->flirty, flirty->warm. A change between non-neighbours is refused.
- One idle loop per look per stop (`idle.<stop>.<look>`); warm from the still, the others from their state clip's last frame.
- Reactions: `react.<stop>.<look>.like|dislike`, 2 s, start and end on the look's still.
- One leave per stop, from cold only (`lose.<stop>`). The old per-look leaves are gone.
- Girls page: "Her dates" lists every date she has. "Who she is" holds the dating-app profile (age, work, city, personality, bio, likes, dislikes, looking for, fun fact, ideal first date, how she talks). Profile photos are cards after the outfits (`photo:<id>`, 1280x1600 from the sheet); the dice asks the writer for a photo idea from her profile, with her alone in the frame.

## 2026-12-15 night, end framing and beats of a location clip

- The Ends pills (Close / Medium / Waist / Wide) were one soft clause at the tail of the prompt and were mostly ignored. Now the end framing is a timed beat one second before the end, in H3's shot vocabulary with where the bottom edge of the frame falls, and the camera is told to hold that framing to the end. Same-seed check on the Rooftop bar plate: Close gives a real close-up, Wide a full shot (`rnd\h3_research\fix\shot_sheet.jpg`). The framing tends to colour the whole clip, not only its end.
- Beats: the clock button in the action box turns the action into rows of (time in seconds, what happens). Each row is a line "2s: what happens" in the action text; the server turns it into "At 00:02.000, ..." (timestamps land within 0.1 s, ranges drift). Typed forms also work: "2s: she turns", "at 4 s she looks up", "1s - 2s: she leans", and a line ending in a time or range, "door opens 0 - 1s". A row with a time and no words is dropped.
- The framing pills sit in their own row under the box, so the action text has the full width.

## 2026-12-15 night, variety of the dice

- The outfit dice and the profile-photo dice roll a concrete brief before the writer is asked (writer.FIT, writer.PHOTO: garment, colours, fabric, style, shoes, accessory, occasion; kind of photo, where, light, what she does, mood, what she wears, which part of her profile it shows). A language model answers a vague ask with its favourites; a rolled brief gives tens of millions of different asks.
- "5 random photos" on the Girls strip: five new photo cards, an idea each from who she is, one render each, written in a thread (`/api2/photos`).
- Waist (2026-12-15 evening): the one-clause "framed from the waist up" ended in close-ups (chain_test t38-t40). The concrete wording (bottom edge at her waist, face a third of the frame height) ends at the chest (t45-t46): in the 2.4:1 frame that is as loose as the model goes for "waist" while the action says the camera moves in. Saying the end framing up front as well (t47-t48) made the whole clip close and lost the wide opening: left in the code but off. Medium (hips) is the pill for a looser end.
- Beats are joined as sentences: a beat line without an end mark gets a full stop.
- Her still at a stop (2026-12-15 night): the sheet alone did not hold her clothes, the still took the stand-in's dress. The still prompt now says her outfit in words as well (face3(outfit)): the outfit comes through (rnd\h3_research\fix\outfit_sheet.jpg). "Redo, keeping its first and last frame" (More menu of a location stop): the chosen frame becomes the stop's end frame when it has none, three takes pinned at both ends, the stops after it stay valid.
- Sidelooks have two modes (2026-12-15 night): Quick = one 4 s clip, she glances at the thing and the camera comes back, pinned on her warm still at both ends (`side.<stop>.<id>.quick`); Long = the three clips look away, hold, look back. The play-through uses the quick one when no long look is made.
- Out of date is decided by the picture, not the file name (2026-12-15 night): a redo copies the chosen frame to an end-frame file, and the stop after it read as out of date though nothing had changed; sig_same compares the files' content. Adding a sidelook asks in a popover box, not a browser prompt.
- "Her still" (2026-12-15 night, user: the pinned still was seen only after the whole remake): her still at a stop is a step of its own, `still.<stop>` under the date's clips, first layer of a stop. Each take is one try with its face score, the best is chosen; the remake pins the chosen one and remembers it (`still_of`), so choosing another still reads the stop as out of date. Generate-everything queues the still before the stop when none is chosen.
- Her still, measured 2026-12-15 night (rnd\h3_research\fix\pose_sheet.jpg, body_sheet.jpg, nowords_sheet.jpg): references are the stand-in's frame, her full-length front panel (body_crop) and her face crop; the stand-in's placement and pose are described by the writer (writer.pose, cached per frame) and put in the prompt; the outfit is not said in words (a "neon skirt" painted the top neon). Result: the close-up framing and placement of the stand-in, her clothes as on the sheet.
- Remake recipe E (2026-12-15 night, measured in rnd\h3_research\pin2, user's pick): no frame pinned; identity pictures = her face crop, her full-length panel and her chosen still at the stop; the writer is told she moves exactly as the stand-in does to the end (lib.MOVE). The pinned still (the recipe before) froze her pose and flattened the light at the end. The stop's picture is now the clip's own last frame. card._remake omits --pins when nothing is pinned (tela refuses an all-none pins list).
- Her still tab removed (2026-12-15 night, user): the still is made inside the remake (four tries, best face, kept under still.<stop> on disk) and used only as her lit reference; no layer, no counter, generate-everything queues nothing for it.

## Running it elsewhere (2026-12-16)

The folder is a repo of its own and needs nothing from the big project: the story rules are `dd\story.py` and `dd\import_tree.py`
(copies of `rnd\scripted_hd\pipe`), the ZONOS speaker codes are in `voices\`, keys and paths come from `director\.env`
(see `.env.example`; `game\.env` of the big project is read as a fallback). `DATA_DIR` moves the data folder, for a shared
Google Drive folder. Setup for a second person: `SETUP.md`.

- **Card type `gate`** (`dd\card.py` class Gate, design in `gate\SPEC.md`): the same RTX PRO 6000 reached without any key on the PC.
  The gate on Cloud Run holds the RunPod and ssh keys, starts and stops one pod per user and hands back the address and token of
  an agent on the pod; stills, clips, remakes and face scores go to that agent. The card menu has "Start my card" / "Stop my card";
  a queued job starts the card by itself; the agent stops the pod after 30 idle minutes. Opening the page only looks at the card.
- **Data format**: every `it.json` carries `"v"` (`lib.FORMAT`). When the layout changes, bump FORMAT and add a step to `lib.MIGRATE`,
  so the other person's pull does not break the dates made before.
- **Shared folder**: `lib.save` re-reads the file when it changed since `lib.load` and keeps the takes the other Director added
  (`lib.merge_takes`); picks and words of the one saving win.
