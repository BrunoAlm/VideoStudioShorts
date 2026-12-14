# project.json reference

The app checks every field. Unknown keys are dropped, bad clips are skipped with a reason. Run the frame check
(`render.py frame`) after every write: it prints those reasons.

```json
{
  "version": 2,
  "format": "reels",
  "fps": 30,
  "brand": {"name": "Padaria Sol", "handle": "@padariasol", "colors": ["#F28C28", "#1B1510", "#FFF6EC"],
            "font": "Montserrat", "logo": "media/logo.png"},
  "tracks": [
    {"id": "base", "kind": "visual", "clips": [
      {"id": "s1", "type": "image", "src": "media/pao.jpg", "at": 0, "dur": 2.6, "move": "zoom-in"},
      {"id": "s2", "type": "video", "src": "media/forno.mp4", "at": 2.6, "dur": 3, "in": 4.5, "volume": 0}
    ]},
    {"id": "texto", "kind": "overlay", "clips": [
      {"id": "t1", "type": "block", "block": "hook", "text": "Pão quentinho *às 7h*", "at": 0.2, "dur": 2.4},
      {"id": "t2", "type": "block", "block": "price", "text": "Combo café", "was": "R$ 24", "now": "R$ 18", "sub": "só sábado", "at": 8, "dur": 3}
    ]},
    {"id": "audio", "kind": "audio", "clips": [
      {"id": "m1", "type": "audio", "src": "media/musica.mp3", "at": 0, "dur": 15, "volume": 0.8, "fade": [0.3, 1.0]}
    ]}
  ],
  "captions": {"src": "media/words.json", "style": "pop"},
  "credits": ["Música: Sunny Day by X (CC BY 4.0)"]
}
```

- `brand` is filled by the app from the kit when the video is created. Keep it.
- Keep `"base"`, `"texto"` and `"audio"` as the track ids: the app adds the owner's new clips to them.
- **Keep clip ids stable** when you rewrite the project. The owner's hand edits point at ids: a renamed clip loses them.
- Never start an id with `u` followed by a number (`u1`, `u2`): those are the clips the owner added in the app.
- Times are seconds. `at` = start in the video, `dur` = length. Photos overlap by nothing: the player crossfades 0.35 s into each one.
- Every `src` is a path inside the video folder (`media/...`). Absolute paths and `..` are refused.

## Formats (px)

| format | size | text safe area (left, top, right, bottom margins) |
|---|---|---|
| reels | 1080x1920 | 60, 220, 60 (170 below y 900), 420 |
| story | 1080x1920 | 60, 250, 60, 340 |
| feed | 1080x1350 | 60 on every side |
| square | 1080x1080 | 60 on every side |
| youtube | 1920x1080 | 80 left and right, 60 top and bottom |

The player keeps blocks inside it: use `pos`. A video can be up to 1 hour long.

## Clip types

| type | keys |
|---|---|
| image | src, move, fit (`cover` default, `contain`) |
| video | src, in (start inside the file), volume (0-1; default 0 = mute), move, fit |
| audio | src, in, volume (0-1), fade [in s, out s], credit (the line a CC-BY track needs; the app fills it) |
| text | text, size (0.5-2), color, pos, y, align (left/center/right) |
| block | block, text, sub, was, now, items, size, color, pos, y |
| scene | src (`scenes/*.html`), data (any JSON for the scene) |

Common: `id`, `type`, `at`, `dur`, `hidden`.

`y` (0-1) is where the owner dragged a text on the picture: 0 = top of the safe area, 1 = its bottom. It wins over
`pos`. Only the app writes it.

A track may carry `"hidden": true` (nothing on it shows) or `"muted": true` (its sound is off). The owner sets these
in the timeline; keep them when you rewrite the project. The owner can also add tracks (`visual1`, `audio1`...):
keep every track you did not make.

`move`: none, zoom-in, zoom-out, pan-left, pan-right, pan-up. `pos`: top, middle, bottom. `color`: `#rrggbb`
(default: the brand's main color).

## Blocks

Write `*word*` in `text` to highlight a word in the brand color. One highlight per line at most.

| block | uses | default pos | for |
|---|---|---|---|
| hook | text | top | the first 2-3 s: the reason to keep watching |
| title | text, sub | middle | a section title |
| lower | text, sub | bottom | name a product or a person |
| price | text (product), was, now, sub (condition) | middle | the offer; `was` is struck through |
| cta | text (action), sub (default: the handle) | bottom | "Peça pelo WhatsApp", "Vem pra loja" |
| logo | text (default: brand name), sub (default: handle) | middle | the last 1.5 s |
| list | text (title), items (max 6, 80 chars each) | middle | 3 reasons, a menu, steps |
| quote | text, sub (who said it) | middle | a testimonial |
| caption | text | bottom | one plain subtitle line |

## Captions

`media/words.json`: `[{"w": "Pão", "t0": 0.10, "t1": 0.38}, ...]` (seconds). The player groups 3 words, breaks on
pauses over 0.35 s and on punctuation, and highlights the spoken word. Style `pop` (default), `line` or `none`.

## Scenes (optional)

A scene is an HTML page in `scenes/` that draws one animated shot (a 3D product turn, an animated chart, a map).
It must define on `window`:

- `ready = true` once loaded;
- `init(data)` returning a Promise (data = the clip's `data`);
- `show(t)` returning a Promise once the frame for local time `t` (seconds) is drawn. Same t, same picture: no
  `Date.now()`, no `Math.random()` without a seed, no requestAnimationFrame clock.

The page fills its whole window (it is sized to the video). For three.js, copy
`<app>/examples/starter/engine/_engine/three/` into `scenes/three/` and import `./three/three.module.js`.
No network: everything the scene loads sits in `scenes/` or `media/`.
