---
name: starter-video
description: Use when the user wants a Short on the Starter 3D channel of Video Studio (a narrated explainer with real-time 3D scenes made with three.js, big captions, a free voice and ffmpeg), or works on an episode in its folder.
---

# Starter 3D channel

A 20-45 s vertical Short: one surprising fact, told in short beats, each beat a moving 3D scene, with big captions.
The engine is `_engine/make.py` in the channel root (the working folder); the scenes are drawn by `_engine/scene.html`.

## Scene presets (`<slug>/scenes.json`, keyed by beat number)

```json
{"1": {"preset": "globe", "pin": [-23.5, -46.6], "label": "1,670 km/h", "big": true},
 "2": {"preset": "globe", "axis": true, "view": "wide", "spin": 0.9},
 "3": {"preset": "orbit", "count": [0, 107000], "suffix": " km/h"},
 "4": {"preset": "objects", "items": [{"shape": "box", "color": "#ff8a3d", "pos": [0, 0.5, 0], "label": "1 kg"}]}}
```

- `globe`: low-poly Earth. `pin` [lat, lon], `label`, `big` (yellow label), `axis` (tilt + spin arrow), `view` `"wide"`, `spin`, `seed`.
- `orbit`: Sun, orbit ring, small Earth; the camera pulls back from the Earth to the whole orbit. `count` [from, to], `prefix`, `suffix`, `label`, `speed`.
- `objects`: shapes on a ground disc, with shadows. `items`, `camera` {`from`, `to`, `look`} (the camera glides from `from` to `to`),
  `ground` (colour or `false`), `bg` (CSS background). An item: `shape` (`box`, `sphere`, `cylinder`, `cone`, `torus`, `capsule`),
  `color`, `pos` [x, y, z] (y up, ground at 0), `size` [x, y, z], `rot` [degrees], `anim` (`pop`, `grow`, `spin`, `bob`),
  `at` (seconds into the beat), `label`. With the default camera the frame is about 3.5 units wide: keep x within -1.5..1.5 and stack things up (y) or back (z) instead.
- `title`: one word on a sign (also what a beat without a scene gets). `text`.

## Steps

Stop at every **gate** and wait for the user's OK in the chat. When they approve, write the gate in
`<slug>/episode.json` as the app's system prompt says.

1. **Topic.** Propose 3 facts in one line each. The user picks one. Make the folder `<slug>/` (lowercase, `_` between words).
   Prefer facts that a few shapes can show: a planet, a scale comparison, a count going up, objects stacking or growing.
2. **Script and scenes (gate).** Write `<slug>/script_v1.md`:

   ```
   ## TITLE
   A title under 60 characters

   ## DESCRIPTION
   Two sentences and 3 hashtags.

   ## BEATS
   1. The hook: the surprising claim, in under 12 words.
   2. ...
   ```

   6 to 10 beats, 8-16 words each. Beat 1 is the hook; the last beat is the payoff and leads back to the first.
   Then write `<slug>/scenes.json`, one scene per beat number, from the presets `globe`, `orbit`, `objects`, `title`
   (options in the README). Show the user each beat with its scene in one line. Rules for scenes:
   - Something moves or pops in every 2-4 s: use `anim` and `at` in `objects`, a `pin` or `count` in the planet presets.
   - Put a number or a short word on a `label` (under 14 characters); the captions already carry the sentence.
   - Neighbouring beats change preset or camera, so each cut reads as a new picture.
   A change after the user's notes goes into the next version (`script_v2.md`); never overwrite an approved script.
3. **Voice.** `python _engine/make.py voice <slug>`. Write the script in the language of the voice.
   Kokoro is the recommended voice for English (free, offline, natural): if `python _engine/make.py voices` says
   "Kokoro voices: none", run `python _engine/make.py setup-kokoro` once (installs `kokoro-onnx` and downloads about 120 MB).
   It is then the default, with the voice `am_michael`, but it speaks English only: for a script in another language
   put `SS_TTS=sapi` (a Windows voice of that language) or `SS_TTS=piper` (a Piper voice of it) before the command. Set `SS_VOICE` to another name from `voices`
   (`af_heart`, `bf_emma`...) and `SS_RATE` (-10..10, 5% a step) before the command to change it.
   Without Kokoro: Piper if set up (`python _engine/make.py setup-piper`, one English voice, about 60 MB), else Windows speech
   on Windows (`SS_VOICE` = a Windows voice name from `voices`); on macOS and Linux the first run installs Piper by itself.
   `SS_TTS=kokoro`, `piper` or `sapi` forces one.
4. **Stills.** `python _engine/make.py stills <slug>` writes one frame per beat in `out/stills/`, with the
   blocked parts of the YouTube Shorts screen shaded. Look at every still: the subject and labels in the clear area,
   nothing cut by the frame edge, the subject lit and readable. Fix `scenes.json` (camera, `view`, `pos`, `size`) and run it again.
5. **Test.** `python _engine/make.py test <slug>` renders `out/test_vN.mp4` at half size with the safe zone shaded.
   Tell the user to open it with **Review**. Next to each video the engine writes a sidecar `out/test_vN.json` (that render's
   timeline, the script used, `stills` with shot id and time, and `checks`: beats without a scene, unknown presets, too-wide or
   too-long captions). Read `checks` and fix what it lists before showing the test. The app can also run `frame <slug> <t>`
   (one full-quality frame), `test` and `stills` itself (see `commands` in `engine.json`), so the user may ask for a frame or a
   re-render from Review; a caption fix in `out/timeline.json` shows on the next stills/test run. Their notes arrive as one
   message: fix the script or the scenes, then run voice (if the words changed) and test again.
6. **Final (gate: the user approves the test).** `python _engine/make.py final <slug>`.
7. **Deliver.** `python _engine/make.py deliver <slug>` copies the final to `<slug>/entrega/` with `ENTREGA.txt`
   (title and description for YouTube).
8. **Clean.** List what `python _engine/make.py clean <slug>` removes (tests, stills, older finals), ask, then run it.

## Rules

- One fact per video, and it must be true: name the source in the description when it is not common knowledge.
- No music or sound effects in this engine. Say so if the user asks; adding them is an engine change.
- A scene the presets cannot show is an engine change: add a preset to `_engine/scene.html` only when the user asks for it.
  Otherwise do not edit `_engine/`.
