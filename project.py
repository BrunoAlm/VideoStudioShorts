"""A video as layers: project.json (Claude writes it) plus edits.json (the app writes it), merged on load.

A project is tracks of clips. Each clip has an id, a type, a start (at) and a length (dur). Hand edits live in
edits.json as a list of steps, so an undo is one pop and Claude rewriting project.json never erases them.
The player (ui/player) draws the merged project; render.py exports it.
"""
import copy, json, os, re, threading

FORMATS = {"reels": (1080, 1920), "story": (1080, 1920), "shorts": (1080, 1920),
           "feed": (1080, 1350), "square": (1080, 1080), "youtube": (1920, 1080)}

# Margins in px that the app's buttons and texts cover. Right margin rb applies from y=ry down (the like/comment
# column). Shorts from the YouTube safe-zone reference; Reels/Story are an approximation of Instagram's own overlay.
SAFE = {"shorts": {"t": 240, "b": 380, "l": 60, "r": 120, "rb": 200, "ry": 720},
        "reels": {"t": 220, "b": 420, "l": 60, "r": 60, "rb": 170, "ry": 900},
        "story": {"t": 250, "b": 340, "l": 60, "r": 60, "rb": 60, "ry": 0},
        "feed": {"t": 60, "b": 60, "l": 60, "r": 60, "rb": 60, "ry": 0},
        "square": {"t": 60, "b": 60, "l": 60, "r": 60, "rb": 60, "ry": 0},
        "youtube": {"t": 60, "b": 60, "l": 80, "r": 80, "rb": 80, "ry": 0}}

BLOCKS = {"hook", "title", "lower", "price", "cta", "logo", "list", "quote", "caption"}
MOVES = {"none", "zoom-in", "zoom-out", "pan-left", "pan-right", "pan-up"}
POSITIONS = {"top", "middle", "bottom"}
KINDS = {"visual", "overlay", "audio"}
MEDIA = {"image": (".jpg", ".jpeg", ".png", ".webp", ".gif"),
         "video": (".mp4", ".mov", ".webm", ".m4v"),
         "audio": (".mp3", ".wav", ".m4a", ".ogg", ".aac", ".flac"),
         "scene": (".html",)}
COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
MAX_DUR = 3600.0  # one hour: a brand makes long videos too (YouTube, a course, a talk)

# keys each clip type keeps; anything else Claude writes is dropped
KEYS = {"image": {"src", "move", "fit"},
        "video": {"src", "in", "volume", "move", "fit"},
        "audio": {"src", "in", "volume", "fade", "credit"},
        "text": {"text", "size", "color", "pos", "align", "y"},
        "block": {"block", "text", "sub", "was", "now", "items", "size", "color", "pos", "y"},
        "scene": {"src", "data"}}
COMMON = {"id", "type", "at", "dur", "hidden"}
EDITABLE = {"text", "sub", "was", "now", "items", "at", "dur", "in", "volume", "color", "size", "pos", "move", "hidden", "src", "align",
            "credit", "y", "fade", "fit"}
TRACK_EDITABLE = {"hidden", "muted"}
BRAND_KEYS = {"name", "colors", "font", "logo", "handle"}

PROJECT, EDITS = "project.json", "edits.json"
LOCK = threading.RLock()  # edits.json is read, changed and written by several request threads: one at a time


def _num(v, lo, hi, default):
    try: v = float(v)
    except (TypeError, ValueError): return default
    return default if v != v else min(max(v, lo), hi)  # v != v: NaN


def _text(v, n=1000):
    return str(v)[:n] if v is not None else ""


def inside(folder, src):
    """The real path of src when it is a relative path inside folder, else None."""
    if not isinstance(src, str) or not src or os.path.isabs(src) or re.match(r"^[a-zA-Z]:", src) or src.startswith(("/", "\\")):
        return None
    if ".." in re.split(r"[\\/]", src): return None
    root = os.path.realpath(folder)
    real = os.path.realpath(os.path.join(root, src))
    return real if real.startswith(root + os.sep) else None


def clip(folder, c, errors):
    """One clip cleaned up: known keys only, numbers in range, media inside the folder. None if unusable."""
    cid, kind = c.get("id"), c.get("type")
    where = f"clip {cid or '?'}"
    if not isinstance(cid, str) or not re.match(r"^[\w.-]{1,40}$", cid):
        errors.append(f"{where}: id inválido"); return None
    if kind not in KEYS:
        errors.append(f"{where}: tipo desconhecido {kind!r}"); return None
    out = {"id": cid, "type": kind, "at": _num(c.get("at"), 0, MAX_DUR, 0), "dur": _num(c.get("dur"), 0.1, MAX_DUR, 3)}
    if c.get("hidden"): out["hidden"] = True
    for k in KEYS[kind] & c.keys():
        v = c[k]
        if k == "src":
            if not inside(folder, v):
                errors.append(f"{where}: arquivo fora da pasta do vídeo: {v!r}"); return None
            if kind == "scene" and not str(v).replace("\\", "/").startswith("scenes/"):
                errors.append(f"{where}: cenas ficam em scenes/: {v!r}"); return None  # the app serves HTML only from there
            if not str(v).lower().endswith(MEDIA[kind]):
                errors.append(f"{where}: {v!r} não é {kind}"); return None
            if not os.path.isfile(inside(folder, v)):
                errors.append(f"{where}: arquivo não encontrado: {v}"); return None
            out[k] = str(v).replace("\\", "/")
        elif k in ("in",): out[k] = _num(v, 0, 36000, 0)
        elif k == "volume": out[k] = _num(v, 0, 1, 1)  # 1 at most: a browser cannot play louder, and the mp4 must match
        elif k == "credit": out[k] = _text(v, 200)
        elif k == "size": out[k] = _num(v, 0.5, 2, 1)
        elif k == "y":  # dragged on the picture: 0 touches the top of the safe area, 1 its bottom; None = use pos
            if v is not None: out[k] = _num(v, 0, 1, 0.5)
        elif k == "fade": out[k] = [_num(x, 0, 10, 0) for x in (list(v) + [0, 0])[:2]] if isinstance(v, (list, tuple)) else [0, 0]
        elif k == "color":
            if isinstance(v, str) and COLOR.match(v): out[k] = v
        elif k == "move": out[k] = v if v in MOVES else "none"
        elif k == "pos": out[k] = v if v in POSITIONS else "middle"
        elif k == "fit": out[k] = "contain" if v == "contain" else "cover"
        elif k == "align": out[k] = v if v in ("left", "center", "right") else "center"
        elif k == "block":
            if v not in BLOCKS:
                errors.append(f"{where}: bloco desconhecido {v!r}"); return None
            out[k] = v
        elif k == "items": out[k] = [_text(x, 80) for x in v][:6] if isinstance(v, list) else []
        elif k == "data": out[k] = v if isinstance(v, dict) and len(json.dumps(v)) < 200_000 else {}
        else: out[k] = _text(v)
    if kind == "block" and "block" not in out:
        errors.append(f"{where}: bloco sem nome"); return None
    return out


def brand(b, folder, errors):
    b = b if isinstance(b, dict) else {}
    out = {"name": _text(b.get("name"), 80), "handle": _text(b.get("handle"), 60), "font": _text(b.get("font") or "Montserrat", 40)}
    out["colors"] = [c for c in b.get("colors", []) if isinstance(c, str) and COLOR.match(c)][:5] or ["#F28C28", "#16181D", "#FFFFFF"]
    if b.get("logo"):
        if inside(folder, b["logo"]) and os.path.isfile(inside(folder, b["logo"])): out["logo"] = str(b["logo"]).replace("\\", "/")
        else: errors.append(f"logo não encontrado: {b['logo']!r}")
    return out


def normalise(folder, p):
    """(project, errors): every part checked; bad clips dropped with a readable reason."""
    errors = []
    p = p if isinstance(p, dict) else {}
    fmt = p.get("format") if p.get("format") in FORMATS else "reels"
    if p.get("format") not in (None, fmt): errors.append(f"formato desconhecido {p.get('format')!r}, usando reels")
    out = {"version": 1, "format": fmt, "size": list(FORMATS[fmt]), "safe": SAFE[fmt], "fps": int(_num(p.get("fps"), 24, 60, 30)),
           "brand": brand(p.get("brand"), folder, errors), "tracks": [], "credits": [_text(c, 200) for c in p.get("credits", []) if c][:20]}
    seen = set()
    for i, t in enumerate(p.get("tracks", []) if isinstance(p.get("tracks"), list) else []):
        if not isinstance(t, dict): continue
        tid = t.get("id") if isinstance(t.get("id"), str) else f"t{i}"
        track = {"id": tid[:40], "kind": t.get("kind") if t.get("kind") in KINDS else "visual", "clips": []}
        for k in TRACK_EDITABLE:
            if t.get(k): track[k] = True
        for c in t.get("clips", []) if isinstance(t.get("clips"), list) else []:
            c = clip(folder, c, errors) if isinstance(c, dict) else None
            if not c: continue
            if c["id"] in seen: errors.append(f"clip {c['id']}: id repetido"); continue
            seen.add(c["id"]); track["clips"].append(c)
        out["tracks"].append(track)
    cap = p.get("captions")
    if isinstance(cap, dict) and cap.get("src"):
        words = _words(folder, cap["src"], errors)
        if words is not None: out["captions"] = {"style": cap.get("style") if cap.get("style") in ("pop", "line", "none") else "pop", "words": words}
    out["duration"] = duration(out)
    return out, errors


def _words(folder, src, errors):
    """Word timings for captions: [{"w", "t0", "t1"}], from a json list in the folder."""
    path = inside(folder, src)
    try:
        with open(path, encoding="utf-8") as f: raw = json.load(f)
    except (TypeError, OSError, ValueError):
        errors.append(f"legenda não encontrada: {src!r}"); return None
    out = []
    for w in raw if isinstance(raw, list) else []:
        if isinstance(w, dict) and w.get("w"):
            t0 = _num(w.get("t0"), 0, MAX_DUR, 0)
            out.append({"w": _text(w["w"], 40), "t0": t0, "t1": _num(w.get("t1"), t0, MAX_DUR, t0 + 0.3)})
    return out[:5000]


def duration(p):
    ends = [c["at"] + c["dur"] for t in p["tracks"] if not t.get("hidden") for c in t["clips"] if not c.get("hidden")]
    return round(max(ends, default=0.0), 3)


def clips(p):
    return {c["id"]: c for t in p["tracks"] for c in t["clips"]}


def playable(p):
    """The project as it plays and exports: a hidden track's clips hidden, a muted track's clips silent.
    ui/player/player.js applies the same two rules."""
    p = copy.deepcopy(p)
    for t in p["tracks"]:
        for c in t["clips"]:
            if t.get("hidden"): c["hidden"] = True
            if t.get("muted") and c["type"] in ("audio", "video"): c["volume"] = 0
    return p


# ---------- files ----------
def _read(path, default):
    try:
        with open(path, encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError): return default


def _write(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f: json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def raw(folder):
    return _read(os.path.join(folder, PROJECT), {})


def history(folder):
    h = _read(os.path.join(folder, EDITS), {})
    return {"steps": h.get("steps", []) if isinstance(h.get("steps"), list) else [], "undone": h.get("undone", []) if isinstance(h.get("undone"), list) else []}


def apply(p, steps):
    """Hand edits applied in order. A step may hold, in this order: "track" {track id: {hidden, muted}},
    "newtrack" {"id", "kind"}, "set" {clip id: changes}, "remove" [clip ids], "add" [{"track", "clip"}] (one dict in
    older files), "format". Edits to clips or tracks Claude has since removed are skipped, not errors."""
    p = copy.deepcopy(p)
    for s in steps:
        tracks = p.get("tracks") if isinstance(p.get("tracks"), list) else []
        nt = s.get("newtrack")
        if isinstance(nt, dict) and nt.get("id") not in {t.get("id") for t in tracks}:
            tracks.append({"id": nt.get("id"), "kind": nt.get("kind"), "clips": []}); p["tracks"] = tracks
        for t in tracks:
            t.update({k: bool(v) for k, v in (s.get("track") or {}).get(t.get("id"), {}).items() if k in TRACK_EDITABLE})
            for c in t.get("clips", []):
                c.update({k: v for k, v in s.get("set", {}).get(c.get("id"), {}).items() if k in EDITABLE})
            gone = set(s.get("remove") or [])
            if gone: t["clips"] = [c for c in t.get("clips", []) if c.get("id") not in gone]
        adds = s.get("add")
        for add in [adds] if isinstance(adds, dict) else adds or []:
            track = next((t for t in tracks if t.get("id") == add.get("track")), None)
            if track is not None and add.get("clip", {}).get("id") not in clips_raw(p): track.setdefault("clips", []).append(dict(add["clip"]))
        if s.get("format") in FORMATS: p["format"] = s["format"]
    return p


def clips_raw(p):
    return {c.get("id") for t in p.get("tracks", []) for c in t.get("clips", [])}


def load(folder):
    """(the project as the player should draw it, errors)."""
    return normalise(folder, apply(raw(folder), history(folder)["steps"]))


def edit(folder, changes=None, add=None, fmt=None, remove=None, tracks=None, newtrack=None):
    """One undo step. changes = {clip id: {key: value}}; add = {"track", "clip"} or a list of them (a split adds the
    second half; a move to another track is a remove plus an add with the same id); remove = [clip ids];
    tracks = {track id: {"hidden"|"muted": bool}}; newtrack = {"kind"} makes a track (id kind + n), which an add may
    name "new"; fmt = a FORMATS key.
    Raises KeyError for an unknown clip or track, ValueError for a bad value. Returns load(folder)."""
    with LOCK: return _edit(folder, changes, add, fmt, remove, tracks, newtrack)


def _edit(folder, changes, add, fmt, remove=None, tracks=None, newtrack=None):
    p = apply(raw(folder), history(folder)["steps"])
    ids = clips_raw(p)
    tids = {t.get("id") for t in p.get("tracks", [])}
    by_id = {c.get("id"): c for t in p.get("tracks", []) for c in t.get("clips", [])}
    step = {}
    if newtrack:
        if not isinstance(newtrack, dict) or newtrack.get("kind") not in KINDS: raise ValueError("trilha inválida")
        n = 1
        while f"{newtrack['kind']}{n}" in tids: n += 1
        step["newtrack"] = {"id": f"{newtrack['kind']}{n}", "kind": newtrack["kind"]}
        tids.add(step["newtrack"]["id"])
    if tracks:
        if not isinstance(tracks, dict): raise ValueError("trilha inválida")
        for tid, ch in tracks.items():
            if tid not in tids: raise KeyError(tid)
            if not isinstance(ch, dict) or set(ch) - TRACK_EDITABLE: raise ValueError("trilha inválida")
        step["track"] = {tid: {k: bool(v) for k, v in ch.items()} for tid, ch in tracks.items()}
    if changes:
        if not isinstance(changes, dict): raise ValueError("mudanças inválidas")
        for cid, ch in changes.items():
            if cid not in ids: raise KeyError(cid)
            if not isinstance(ch, dict): raise ValueError("mudanças inválidas")
            bad = set(ch) - EDITABLE
            if bad: raise ValueError(f"não editável: {', '.join(sorted(bad))}")
            errors = []  # the clip as it would be: a bad value (a file outside the folder) is refused now, not at export
            if not clip(folder, {**by_id[cid], **ch}, errors): raise ValueError("; ".join(errors))
        step["set"] = changes
    if remove:
        if not isinstance(remove, list) or not all(isinstance(x, str) for x in remove): raise ValueError("mudanças inválidas")
        for cid in remove:
            if cid not in ids: raise KeyError(cid)
        step["remove"] = remove
    if add:
        adds, out = [add] if isinstance(add, dict) else add, []
        if not isinstance(adds, list): raise ValueError("mudanças inválidas")
        left = ids - set(step.get("remove", []))  # a moved clip keeps its id
        for a in adds:
            if isinstance(a, dict) and a.get("track") == "new" and "newtrack" in step:  # dropped below the last track
                a = {**a, "track": step["newtrack"]["id"]}
            if not isinstance(a, dict) or a.get("track") not in tids: raise KeyError(a.get("track") if isinstance(a, dict) else None)
            c = dict(a.get("clip") or {})
            if not c.get("id"):  # the app adds clips without an id: u1, u2... (Claude never uses u ids: see the skill)
                n = 1
                while f"u{n}" in left: n += 1
                c["id"] = f"u{n}"
            if c["id"] in left: raise ValueError("id repetido")
            errors = []
            if not clip(folder, c, errors): raise ValueError("; ".join(errors))
            left.add(c["id"]); out.append({"track": a["track"], "clip": c})
        step["add"] = out
    if fmt:
        if fmt not in FORMATS: raise ValueError(f"formato desconhecido {fmt!r}")
        step["format"] = fmt
    if not step: return load(folder)
    h = history(folder)
    h["steps"].append(step); h["undone"] = []
    _write(os.path.join(folder, EDITS), h)
    return load(folder)


def undo(folder, redo=False):
    """Take back the last hand edit (or put back the last one taken back)."""
    with LOCK:
        h = history(folder)
        a, b = ("undone", "steps") if redo else ("steps", "undone")
        if h[a]:
            h[b].append(h[a].pop())
            _write(os.path.join(folder, EDITS), h)
        return load(folder)


def new(folder, fmt="reels", brand_kit=None):
    """An empty project for a new video. Never replaces an existing one."""
    path = os.path.join(folder, PROJECT)
    if os.path.exists(path): return raw(folder)
    p = {"version": 1, "format": fmt if fmt in FORMATS else "reels", "fps": 30,
         "brand": {k: v for k, v in (brand_kit or {}).items() if k in BRAND_KEYS},
         "tracks": [{"id": "base", "kind": "visual", "clips": []}, {"id": "texto", "kind": "overlay", "clips": []},
                    {"id": "audio", "kind": "audio", "clips": []}]}
    os.makedirs(folder, exist_ok=True)
    _write(path, p)
    return p


def safe_box(fmt, y=None):
    """(x0, y0, x1, y1) of the safe area; with y, the right edge at that height."""
    w, h = FORMATS[fmt]
    s = SAFE[fmt]
    right = w - (s["rb"] if y is not None and y >= s["ry"] else s["r"])
    return s["l"], s["t"], right, h - s["b"]
