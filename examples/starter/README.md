# Starter 3D engine

The example channel of Video Studio: narrated explainer Shorts with real-time 3D scenes, big captions and a free voice.

- **Picture:** every beat is a 3D scene drawn with [three.js](https://threejs.org) (MIT, in `_engine/three/`). `_engine/scene.html` holds the
  scene presets; `make.py` opens it in Microsoft Edge without a window (Playwright) and pipes every frame to ffmpeg.
  It is a real-time renderer like a game, not ray tracing: a 10 s video renders in about half a minute, with no Blender and no strong GPU.
- **Scenes:** `<episode>/scenes.json` gives one scene per beat number. A beat without one gets a title card.

  ```json
  {"1": {"preset": "globe", "pin": [-23.5, -46.6], "label": "1,670 km/h", "big": true},
   "2": {"preset": "globe", "axis": true, "view": "wide", "spin": 0.9},
   "3": {"preset": "orbit", "count": [0, 107000], "suffix": " km/h"},
   "4": {"preset": "objects", "items": [{"shape": "box", "color": "#ff8a3d", "pos": [0, 0.5, 0], "label": "1 kg"}]}}
  ```

  | preset | what it shows | options |
  |---|---|---|
  | `globe` | low-poly Earth with clouds and atmosphere | `pin` [lat, lon], `label`, `big` (yellow label), `axis` (tilt + spin arrow), `view` `"wide"`, `spin`, `seed` |
  | `orbit` | Sun, orbit ring, small Earth; the camera pulls back from the Earth to the whole orbit | `count` [from, to], `prefix`, `suffix`, `label`, `speed`, `start`, `seed` |
  | `objects` | free composition of shapes on a ground disc, with shadows | `items` (below), `camera` {`from`, `to`, `look`}, `ground` (colour or `false`), `bg` (CSS) |
  | `title` | one word on a sign (the fallback) | `text` |

  An `objects` item: `shape` (`box`, `sphere`, `cylinder`, `cone`, `torus`, `capsule`), `color`, `pos` [x, y, z], `size` [x, y, z],
  `rot` [degrees], `anim` (`pop`, `grow`, `spin`, `bob`), `at` (seconds into the beat), `label`.
  New presets go in `scene.html` (`P.<name> = (spec, ctx) => ({group, bg, labels, update(t, d), cam(t, d)})`) and in `PRESETS` in `make.py`.
- **Captions and labels:** 1-3 words at a time, numbers in yellow. Captions and world labels are kept inside the YouTube Shorts safe zone in code.
  Beats change with a short whip (blur and slide).
- **Voice:** on Windows, Windows speech (SAPI), free and offline, with exact word times. More voices: Windows Settings > Time & language > Speech.
  On macOS and Linux the first `voice` run installs Piper (below) and uses it.
  Best voice for English (recommended): `python _engine/make.py setup-kokoro` installs Kokoro (`pip install kokoro-onnx`) and downloads
  its model (`kokoro-v1.0.int8.onnx` and `voices-v1.0.bin`, about 120 MB, from the kokoro-onnx `model-files-v1.0` release) into
  `_engine/voices/kokoro/`. Free, offline, natural. It is then the default, before Piper and SAPI, but it speaks English only:
  for a script in another language set `SS_TTS=sapi` (a Windows voice of that language) or `SS_TTS=piper` (a Piper voice of it). Voice `am_michael` by default;
  `SS_VOICE` picks another (`af_heart`, `bf_emma`...). `SS_RATE` (-10..10) speeds it up or down 5% a step. Caption timing is estimated.
  Other voice (optional): `python _engine/make.py setup-piper [voice]` installs Piper (`pip install piper-tts`) and downloads a model
  (default `en_US-lessac-medium`, about 60 MB) into `_engine/voices/`. It is used when Kokoro is not set up. `SS_TTS=sapi` forces Windows speech,
  `SS_TTS=piper` forces Piper, `SS_TTS=kokoro` forces Kokoro. Piper has no word events, so its caption timing is estimated.
  `python _engine/make.py voices` lists all three kinds.
- **No music or sound effects** in this engine.
- **Needs:** ffmpeg and ffprobe on PATH and `pip install playwright` (the Video Studio setup installs it). On Windows it drives the
  Edge already there (no browser download) and speaks with PowerShell; on macOS and Linux it uses Playwright's Chromium
  (`install.sh` downloads it) and Piper.

Environment variables, all optional: `SS_VOICE`, `SS_RATE` (-10..10), `SS_TTS` (`kokoro`, `piper` or `sapi`).

Install it from the app: **+** in the sidebar, then **Example channel**.
Or zip this folder and use **Import engine…**.

Run by hand from the channel root (`videos/starter/`):

```
python _engine/make.py voice   my_episode
python _engine/make.py stills  my_episode
python _engine/make.py test    my_episode
python _engine/make.py final   my_episode
python _engine/make.py deliver my_episode
```

It also writes `out/timeline.json`, which the app's **Review** timeline reads (beats, words, shots and stills).
The captions are drawn from its `words`, so a fix there shows on the next stills/test render.

**Sidecar.** Each `out/test_vN.mp4` / `final_vN.mp4` gets `out/test_vN.json` / `final_vN.json`: that render's timeline
(`duration` from ffprobe, `beats`, `words`, `shots`) plus `"script"` (script file used),
`"stills": [{"file": "stills/01.png", "shot": "b01", "t": 1.09}]` (path relative to `out/`, `t` = seconds in the video) and
`"checks": [{"t": 2.33, "t1": 6.0, "kind": "no-scene", "text": "..."}]` (`t1` optional; empty list when clean).
Checks: `no-scene` (title card), `bad-preset`, `caption-wide`, `caption-long`.

**Frame.** `python _engine/make.py frame my_episode 4.5` renders one full-quality 1080x1920 frame to
`out/stills/frame_4_50.png` and prints that path as its last line (non-zero exit with a message if `t` is out of range
or the voice is missing).

**Commands.** `engine.json` has a `commands` block (`frame`, `test`, `stills`) that the app runs itself from the channel folder,
replacing `{ep}` (episode folder name) and `{t}` (seconds).
Use it as the model for your own engine: copy this folder, change `engine.json`, the skill and `make.py`.
