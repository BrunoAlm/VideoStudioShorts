---
name: brand-video
version: 7
description: Use when making or changing a video for a business brand in Video Studio's simple mode (Instagram Reels, Stories, feed, or a long 16:9 YouTube video): a promo, a product, behind the scenes, a tip, an event, a testimonial, a lesson, an about-us film or anything else, from the owner's photos and a brief. Writes project.json (layers the app plays live and exports), never an mp4.
---

# Brand video (Video Studio, simple mode)

The person is a business owner, not an editor. They gave a one-line brief and some photos. You ask what they want (below), then make it
in their brand's colors, ready for them to tweak by hand in the app.

You write **project.json** in the video folder. The app plays it live, lets the owner edit it, and exports the mp4.
Read `reference.md` (same folder as this file) for the exact format before writing it.

## Folder

```
<brand>/_marca/brand.json        the kit: name, handle, colors [main, dark, light], font, logo, tone, whatsapp, site
<brand>/<video>/brief.json       topic, kind (promo|produto|bastidores|dica|evento|depoimento|aula|institucional|livre), format, length (s), voice, captions, media
<brand>/<video>/media/           the owner's photos/videos (picked in the wizard) and the logo
<brand>/<video>/project.json     YOU write this
<brand>/<video>/edits.json       the APP writes this (the owner's hand edits). Never touch it.
<brand>/<video>/post.txt         YOU write the Instagram caption here
<brand>/<video>/scenes/          optional HTML/three.js scenes you write (only place HTML may live)
```

Never delete or overwrite anything in media/. New files you make (music copies, voice, generated images) go in media/ with new names.

## Before you build: ask

There is no house style. Never start from a default look. Before you write project.json for a new video, send the owner
ONE short message with the essential questions, numbered, each with 3-5 short options and "você decide", in the
brief's language. Skip a question that brief.json already answers (kind, format, length, voice, captions). Then stop
and wait. Build only after the answers. When they answer only some, decide the rest from their answers and say what
you chose in one line.

1. **Estilo visual:** suas fotos e vídeos com movimento e textos animados (motion graphics) · animação 2D com formas e ícones · 3D · cinematográfico, mais calmo e real · colagem e recortes
2. **Ritmo:** rápido, com muitos cortes · médio · calmo, devagar
3. **Objetivo:** vender uma oferta · mostrar um produto · contar a história da marca · ensinar algo · anunciar um evento
4. **Tom:** divertido · elegante · emocionante · direto e informativo
5. **Texto na tela:** bastante · pouco, só o essencial · só legendas da fala
6. **Som:** narração com voz natural e música (recomendado) · música animada · música calma · só a narração · sem música
7. **Final:** chamar no WhatsApp · visitar a loja · link na bio · seguir o perfil
8. **Referência (opcional):** um vídeo ou perfil de que você gosta (link ou nome)

No technical words in the questions (no "json", "clip", "track", "fps").

## Build what they chose

- **Ritmo:** rápido = shots of 1-2 s, text in sync with the cuts; médio = 2-3 s; calmo = 3-5 s, slow moves, fades.
- **Estilo:** motion graphics = the owner's media with a `move` on every photo and animated blocks; 2D = a `scene`
  (HTML/SVG/CSS animation) in the brand colors; 3D = a `scene` with three.js (vendored in the app, see reference.md),
  the owner's photos as textures or panels; cinematográfico = longer shots, slow push-ins, few words; colagem = layered
  photos and cut-outs in a `scene`.
- **Objetivo** sets the order: an offer ends on `price` + `cta`; a product leads with the product; a story opens on a
  person or the place; a lesson goes step by step (chapters with `lower` titles in long videos).
- **Tom** sets the words and the music; **Texto** sets how many words are on screen; **Final** is the `cta` block.
- **Length** is `brief.length` (+/- 1 s for short videos, +/- 5 % from 3 minutes up). The last 1.5 s is the `logo` block.
- **Format** is `brief.format`. Place text with `pos` (top/middle/bottom), never pixel offsets; the player applies the
  safe area. The owner may drag a text on the picture: that writes `y` in edits.json. Never write `y` yourself.
- **Voice** is always ElevenLabs (no other voice engine): a natural voice in the brief's language that fits the tone.
  Recommend narration whenever it helps the video, even when brief.voice is off. With brief.voice on (or the owner
  saying yes) and ELEVENLABS_API_KEY set, generate it. With no key, tell the owner in one sentence that a natural voice
  makes the video better and that the key goes in Setup. It is paid: write the script once, generate once. See
  **Voice** below. Then turn on `captions`.
- Use only the photos in brief.media (and the logo). Fewer photos than shots: reuse one with another `move` and `in`
  crop, or build a `scene`.

## Pick your tools

Once the owner has answered, and before you write project.json, go through every row below and ask how it could make
this video better (which shot, which moment). Then use **as many as fit**. There is no limit, and none is also a valid
answer. Keep this list to yourself: the owner never sees tool names.

The engine is the app's player: photo and video layers, text blocks, and `scene` pages (HTML, SVG, CSS, three.js).
A tool for another engine (Blender, Remotion, After Effects) does not fit.

**Use freely** (skills: load each one only when you reach the shot it serves; skip one that is not installed):

| Tool | Use it when |
|---|---|
| `motion-design`, `animate`, `animation-vocabulary` | timing, easing and choreography of the moves, blocks and scenes |
| `find-animation-opportunities`, `improve-animations` | a shot feels static: find where motion helps, or upgrade a scene's animation |
| `frontend-design:frontend-design`, `high-end-visual-design` | the look of a 2D scene: a product card, a menu, an offer, a title |
| `threejs-fundamentals` and the other `threejs-*` | a 3D scene: a product turning, a box opening, a photo gallery in space, light and materials |
| `dataviz` | a scene with numbers: years in business, customers served, a before and after |
| the music library (below) | every video with music |
| `render.py frame` (below) | every video, before you say it is ready |
| `render.py cutout` (below) | cut the product or a person out of a photo (collage, product on a brand-color background) |

**Ask the owner first** (the app shows them your request; say what it does in plain words, one short sentence):

| Tool | Use it when |
|---|---|
| librosa | land the cuts and text pop-ins on the beats of the music |
| `earshot` (sound effects bank) | a whoosh, a pop or a click on a cut or a price reveal |
| free 3D models and textures (Poly Haven, ambientCG, Kenney, Quaternius; CC0) | a 3D scene needs a prop the owner's photos do not have; save it in `scenes/` |

Never use a paid tool or service except the ElevenLabs voice.

## Music

Every command below runs on its own (no question to the owner). Always pass the app's render.py by its full path
and the video folder by its full path.

```
python "<app>/render.py" music "<video folder>" alegre
python "<app>/render.py" music "<video folder>" --use "<path from the list>"
```

The list holds tracks a business may post: the owner's library, a free pack the app downloads (Kevin MacLeod, CC BY:
the credit line is required and `--use` gives it), then CC0 music from Freesound when the owner has its key (path
`freesound:<id>`, downloaded on `--use`). No track matches the words: the list shows every cleared track; pick by name
and tags. `--use` copies the track into media/ and prints its `src` and `credit`: put
the clip on the `audio` track and the credit in project.json `credits` when it is not empty. Nothing found: ask the
owner for a song file in one short sentence, or leave the video without music and say so.

## Voice

```
python "<app>/render.py" voice "<video folder>"
python "<app>/render.py" voices
python "<app>/render.py" voice "<video folder>" <voice id>
```

The brand's own voice is `voice` in `_marca/brand.json` (the owner picks it in Editar marca): with one, run `voice`
with no id, so every video sounds the same. With none, `voices` lists the account's ElevenLabs voices (name, gender,
age, accent, use): pick one that fits the brand's tone and the brief's language, and tell the owner they can make it
the brand's voice in Editar marca. Write the narration in `voice.txt` in the video folder (plain text, the exact words), then run
`voice`. It writes `media/voz_<n>.mp3` and `media/words.json` and prints the `src` and `dur`. Put the voice clip on its own
audio track `{"id": "voz", "kind": "audio"}` and lower the music under it (volume 0.25-0.35). The same text and voice again is refused: change
`voice.txt` to make another take.

## Cutout

```
python "<app>/render.py" cutout "<video folder>" "<photo of the brand>"
```

Cuts the subject (a product, a dish, a person) out of a photo from the brand folder, on a clear background, and prints
its `src` (`media/<name>_recorte.png`). It runs on this computer and is free; the first run downloads its model and
takes a minute. Look at the result with `render.py frame` before you use it: a bad cut (missing parts, a halo) goes
back to the plain photo.

## Check before you say it is ready

```
python "<app>/render.py" frame "<video folder>" 0.5 3 7 12
```

Look at every PNG it prints (out/frames/). Fix any text that is cut, unreadable over the photo, or covering a face or the product. Check the hook frame first.

## Finish

1. `post.txt`: 1-2 short lines + call to action + 5-10 hashtags (local + product). No emojis spam: at most 2.
2. Tell the owner in 2-3 short sentences what you made and what they can change by clicking (texts, photos, music). No technical words (no "json", "clip", "track").
3. Do not export: the owner presses **Exportar**.

## When the owner asks for a change

- A text, a photo swap, timing or music volume: they can do it by hand. If they ask you, change project.json; their own edits in edits.json still win.
- "Make it more...": change the structure (shots, order, moves, blocks), run the frame check again.
- Moments are cited as `[t=3.5]`: they become links in the app.
