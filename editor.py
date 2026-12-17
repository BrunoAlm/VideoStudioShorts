"""Editor tab backend: an episode's timeline lanes, waveforms, notes on frames, and the message that sends them to Claude.

Pure functions over an episode folder plus ffmpeg calls. Never writes pipeline files (shots.json, shots_src.py, out/):
notes live in <episode folder>/editor/. Design: docs/superpowers/specs/2026-11-19-editor-design.md
"""
import array, hashlib, json, math, os, re, subprocess, threading
from urllib.parse import quote

FF = threading.Lock()  # one ffmpeg job at a time: the PC runs hot
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
FPS = 30  # timeline rate of engines that keep video/shots.json + video/out/timing.json
SFX_DIR = os.path.join(os.path.expanduser("~"), "Desktop", "SFX")  # the engine's SFX library (post/audio.py SFX_DIR); config.py sets its own
sfx_url = lambda f: "/file?p=" + quote(os.path.join(SFX_DIR, f))


def norm(w):
    """Word key, as the engine's timeline.norm()."""
    return re.sub(r"[^a-z0-9'²]", "", w.lower().replace("’", "'"))


def end(timing):
    return math.ceil(timing["duration"] * FPS - 1e-6) / FPS


def at(a, timing):
    """Anchor -> seconds, as the engine's timeline.at() (beat is 1-based). Raises KeyError on an ambiguous or missing word."""
    off = a.get("offset", 0.0)
    if a.get("start"): return 0.0 + off
    if a.get("end"): return end(timing) + off
    B = timing["beats"][a["beat"] - 1]
    if "frac" in a: return B["start"] + a["frac"] * (B["end"] - B["start"]) + off
    k = a["word"]
    if isinstance(k, str):
        hits = [i for i, w in enumerate(B["words"]) if norm(w["w"]) == norm(k)]
        nth = a.get("nth", 1)
        if len(hits) < nth or (nth == 1 and "nth" not in a and len(hits) > 1):
            raise KeyError("anchor %r: %d match(es) in beat %d, give nth" % (a, len(hits), a["beat"]))
        k = hits[nth - 1]
    return B["words"][k][a.get("edge", "t0")] + off


def _try_at(a, timing):
    try: return at(a, timing), None
    except (KeyError, IndexError, TypeError) as e: return None, str(e)


def rc_lanes(video_dir):
    """Lanes from video/shots.json + video/out/timing.json; {} when either is missing or unreadable."""
    try:
        with open(os.path.join(video_dir, "out", "timing.json"), encoding="utf-8") as f: T = json.load(f)
        with open(os.path.join(video_dir, "shots.json"), encoding="utf-8") as f: S = json.load(f)
    except (OSError, ValueError): return {}
    dur = end(T)
    beats = [{"n": i + 1, "text": b.get("text", ""), "t0": b["start"], "t1": b["end"]} for i, b in enumerate(T["beats"])]
    words = [{"w": w["w"], "t0": w["t0"], "t1": w["t1"], "beat": i + 1} for i, b in enumerate(T["beats"]) for w in b.get("words", [])]
    shots = []
    for s in S.get("shots", []):
        t0, _ = _try_at(s.get("start") or {}, T)
        if t0 is not None: shots.append({"id": s.get("id", ""), "set": s.get("set", ""), "beat": s.get("beat"), "t0": t0})
    shots.sort(key=lambda s: s["t0"])
    for a, b in zip(shots, shots[1:] + [{"t0": dur}]): a["t1"] = b["t0"]
    sfx = []
    for i, c in enumerate(S.get("sfx", [])):
        t, err = _try_at(c.get("at") or {}, T)
        f = c.get("file", "")
        sfx.append({"i": i, "file": f, "gain_db": c.get("gain_db", 0), "anchor": c.get("at"), "t": t, "err": err,
                    "url": sfx_url(f), "semi": c.get("semi", 0), "whoosh": "oosh" in f})  # url/semi/whoosh: the live preview
    beds = []
    for c in S.get("beds", []):
        t0, _ = _try_at(c.get("from") or {}, T)
        t1, _ = _try_at(c.get("to") or {}, T)
        if t0 is not None and t1 is not None:
            beds.append({"file": c.get("file", ""), "gain_db": c.get("gain_db", 0), "t0": t0, "t1": t1, "url": sfx_url(c.get("file", "")), "fade": c.get("fade", 0)})
    return {"duration": dur, "beats": beats, "words": words, "shots": shots, "sfx": sfx, "beds": beds}


def file_lanes(path):
    """Lanes an engine wrote itself, in seconds; {} when missing or unreadable:
    {"duration", "beats": [{n, text, t0, t1}], "words": [{w, t0, t1, beat}], "shots": [{id, set, beat, t0, t1}],
     "sfx": [{file, t, gain_db}], "beds": [{file, t0, t1, gain_db}], "stills": [{file, shot, t}], "checks": [{t, t1?, kind, text}],
     "script"}. Every key but duration is optional; still files are relative to out/."""
    try:
        with open(path, encoding="utf-8") as f: T = json.load(f)
        dur = float(T["duration"])
    except (OSError, ValueError, KeyError, TypeError): return {}
    rows = lambda k: [x for x in T.get(k) or [] if isinstance(x, dict)]
    sfx = [{"i": i, "file": c.get("file", ""), "gain_db": c.get("gain_db", 0), "anchor": None, "t": c.get("t"), "err": None,
            "url": sfx_url(c.get("file", "")), "semi": c.get("semi", 0), "whoosh": "oosh" in c.get("file", "")} for i, c in enumerate(rows("sfx"))]
    beds = [{**b, "url": sfx_url(b.get("file", "")), "gain_db": b.get("gain_db", 0), "fade": b.get("fade", 0)} for b in rows("beds")]
    out = os.path.dirname(path)
    stills = [{**s, "name": os.path.basename(str(s.get("file", ""))), "path": os.path.join(out, str(s.get("file", "")))} for s in rows("stills")]
    # beats are numbered by "n" and shots named by "set" in the shots.json engines; other engines may only give an id / a type
    beats = [{**b, "n": b.get("n", b.get("id"))} for b in rows("beats")]
    shots = [{**s, "set": s.get("set") or s.get("type") or ""} for s in rows("shots")]
    return {"duration": dur, "beats": beats, "words": rows("words"), "shots": shots, "sfx": sfx, "beds": beds,
            "stills": stills, "checks": [c for c in rows("checks") if isinstance(c.get("t"), (int, float))], "script": str(T.get("script") or ""),
            "file": path}


def lanes_files(folder, video=None):
    """Where a video's lanes may be, best first: its own sidecar (<video>.json, or out/<video stem>.json for a copy
    elsewhere), then the episode's shared out/timeline.json (older engines)."""
    out = os.path.join(folder, "out")
    side = [os.path.splitext(video)[0] + ".json", os.path.join(out, os.path.splitext(os.path.basename(video))[0] + ".json")] if video else []
    return list(dict.fromkeys(side + [os.path.join(out, "timeline.json")]))


def set_word(folder, old, new, t0, video=None):
    """A caption fix from the Review timeline: the word that reads old and starts at t0 becomes new, in the video's
    sidecar and in out/timeline.json (the file engines draw captions from). True when a file changed; False when the
    engine keeps no such file (the note to Claude carries the fix then)."""
    hit = False
    for p in lanes_files(folder, video):
        try:
            with open(p, encoding="utf-8") as f: T = json.load(f)
            w = next(w for w in T["words"] if isinstance(w, dict) and w.get("w") == old and abs(float(w.get("t0", -9)) - t0) < 0.02)
        except (OSError, ValueError, KeyError, TypeError, StopIteration): continue
        w["w"] = new
        _write_json(p, T)
        hit = True
    return hit


def flashes(yavg, fps, jump=60, most=3):
    """Light pops (a lamp glitch, one stray white frame): a run of 1-3 frames more than `jump` luma levels above the mean
    of the 3 frames before it and of the 3 after it. A cut to a brighter shot never comes back down, so it is no flash."""
    out, i, n = [], 3, len(yavg)
    while i < n - 3:
        before, j = sum(yavg[i - 3:i]) / 3, i
        while j < n and yavg[j] - before > jump: j += 1
        if i < j <= i + most and j + 3 <= n:
            after = sum(yavg[j:j + 3]) / 3
            if all(y - after > jump for y in yavg[i:j]):
                out.append({"t": round(i / fps, 3), "t1": round(j / fps, 3), "kind": "flash", "text": "Clarão rápido (piscada de luz)"})
        i = max(j, i + 1)
    return out


def issues(path, cache_dir):
    """Problems any video can have, found by ffmpeg in one decode: black frames, frozen picture, light flashes, silence,
    and the loudness of the whole mix. {"items": [{t, t1, kind, text}], "lufs", "peak"}; cached per file version."""
    c = os.path.join(cache_dir, hashlib.md5(f"issues3{path}{os.path.getmtime(path)}".encode()).hexdigest() + ".json")
    try:
        with open(c) as f: return json.load(f)
    except (OSError, ValueError): pass
    try:
        with FF:
            r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path,
                                "-vf", "blackdetect=d=0.25:pix_th=0.08,freezedetect=n=-55dB:d=2,signalstats,metadata=print:key=lavfi.signalstats.YAVG", "-af", "silencedetect=n=-45dB:d=0.7,ebur128=peak=true",
                                "-f", "null", "-"], capture_output=True, text=True, errors="replace", creationflags=NOWIN)
    except OSError as e: return {"items": [], "lufs": None, "peak": None, "error": str(e)}  # no ffmpeg: nothing cached, next open tries again
    err = r.stderr
    if r.returncode: return {"items": [], "lufs": None, "peak": None, "error": (err.strip().splitlines() or [""])[-1]}  # e.g. no audio stream
    num = lambda k, s: float(re.search(k + r":\s*(-?[\d.]+)", s).group(1))
    items = [{"t": num("black_start", m), "t1": num("black_end", m), "kind": "black"} for m in re.findall(r"black_start:\S+ black_end:\S+", err)]
    for kind, a, b in (("freeze", "freeze_start", "freeze_end"), ("silence", "silence_start", "silence_end")):
        starts = [float(x) for x in re.findall(a + r":\s*(-?[\d.]+)", err)]
        ends = [float(x) for x in re.findall(b + r":\s*(-?[\d.]+)", err)]
        items += [{"t": max(0.0, s), "t1": e, "kind": kind} for s, e in zip(starts, ends + [None] * len(starts)) if e is not None]
    fps = float(m.group(1)) if (m := re.search(r"Video:.*?, ([\d.]+) fps", err)) else 30.0
    items += flashes([float(x) for x in re.findall(r"lavfi\.signalstats\.YAVG=([\d.]+)", err)], fps)
    summ = err[err.rfind("Summary:"):] if "Summary:" in err else ""
    lufs = float(m.group(1)) if (m := re.search(r"I:\s*(-?[\d.]+) LUFS", summ)) else None
    peak = float(m.group(1)) if (m := re.search(r"Peak:\s*(-?[\d.]+|-inf) dBFS", summ)) and m.group(1) != "-inf" else None
    out = {"items": sorted(items, key=lambda i: i["t"]), "lufs": lufs, "peak": peak}
    os.makedirs(cache_dir, exist_ok=True)
    with open(c + ".tmp", "w") as f: json.dump(out, f)
    os.replace(c + ".tmp", c)
    return out


def probe(path):
    """{duration, fps, w, h} of a video, read by ffprobe."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate,width,height:format=duration",
                        "-of", "json", path], capture_output=True, text=True, creationflags=NOWIN)
    j = json.loads(r.stdout or "{}")
    s = (j.get("streams") or [{}])[0]
    n, _, d = s.get("r_frame_rate", "30/1").partition("/")
    return {"duration": float(j.get("format", {}).get("duration", 0)), "fps": float(n) / float(d or 1), "w": s.get("width", 0), "h": s.get("height", 0)}


STEMS = ("voice", "sfx", "music")


def rc_stills(files, shots):
    """shots.json engine stills placed by their name: frames/preview/comp/00123.png is frame 123 (preview step 1),
    out/review/stills_t3.40.png (the frame command) is 3.40 s. Sheets and crops have no time and stay off the lane."""
    out = []
    for f in files:
        m = re.fullmatch(r"(\d{5})\.png", f["name"]) or re.fullmatch(r"stills_t(\d+(?:\.\d+)?)(?:_\d+)?\.png", f["name"])
        if not m: continue
        t = int(m.group(1)) / FPS if f["name"][0].isdigit() else float(m.group(1))
        sh = next((s for s in shots if s["t0"] <= t < s.get("t1", s["t0"])), None)
        out.append({"file": f["name"], "name": f["name"], "path": f["path"], "t": round(t, 3), "shot": sh["id"] if sh else ""})
    return out


def timeline(ch_id, folder, groups, video):
    """Everything the Editor tab draws for one video of one episode, or None when `video` is not one of its videos.
    groups = episodes.assets() for the episode; video = a path, or None for the newest."""
    vids = [v for v in groups.get("video", {}).get("tries", []) if "ptbr" not in v["name"].lower()]
    main = [v for v in vids if "sem_narracao" not in v["name"]] or vids  # the SFX-only export opens only when picked
    pick = next((v for v in vids if os.path.normcase(v["path"]) == os.path.normcase(video)), None) if video else (main[-1] if main else None)
    if not pick: return None
    newest = lambda k: (groups.get(k, {}).get("tries") or [None])[-1]
    stems = {k: newest(k)["url"] for k in STEMS if newest(k)}
    if not stems and newest("mix"): stems = {"mix": newest("mix")["url"]}
    # the video's own sidecar, else the engine's out/timeline.json; shots.json engines keep theirs in video/shots.json instead
    lanes = next((L for p in lanes_files(folder, pick["path"]) if (L := file_lanes(p))), {})
    if not lanes:  # an engine that keeps video/shots.json + video/out/timing.json ({} when it does not)
        lanes = rc_lanes(os.path.join(folder, "video"))
        if lanes: lanes["stills"] = rc_stills(groups.get("stills", {}).get("tries") or [], lanes.get("shots") or [])
    info = probe(pick["path"])
    # stems stand in for the mp4's audio only when all three exist and are this cut's length; else the mp4 plays its own
    play = all(newest(k) for k in STEMS) and all(abs(probe(newest(k)["path"])["duration"] - info["duration"]) <= 0.5 for k in STEMS)
    return {"video": {"url": pick["url"], "name": pick["name"], "path": pick["path"], **info},
            "videos": [{k: v[k] for k in ("name", "url", "path")} for v in vids],
            "lanes": {**lanes, "stems": stems}, "play_stems": play,
            "stale": bool(lanes) and abs(info["duration"] - lanes["duration"]) > 0.5}


def peaks(path, cache_dir):
    """[[min, max], ...] per 10 ms of a sound or video file, in int8 range; cached per file version."""
    c = os.path.join(cache_dir, hashlib.md5(f"{path}{os.path.getmtime(path)}".encode()).hexdigest() + ".json")
    try:
        with open(c) as f: return json.load(f)
    except (OSError, ValueError): pass
    with FF:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                             capture_output=True, creationflags=NOWIN).stdout
    a = array.array("h", raw[:len(raw) // 2 * 2])
    out = [[min(a[i:i + 80]) >> 8, max(a[i:i + 80]) >> 8] for i in range(0, len(a), 80)]
    os.makedirs(cache_dir, exist_ok=True)
    with open(c + ".tmp", "w") as f: json.dump(out, f)
    os.replace(c + ".tmp", c)
    return out


# ---------- notes: <episode folder>/editor/notes.json and editor/notes/<id>_<epoch>.png ----------
NOTES_LOCK = threading.RLock()  # readers too: on Windows os.replace fails while another thread has notes.json open
EDITABLE = ("text", "t0", "t1", "status", "anchor", "fixed_in")  # anchor {a0, a1}: where the note sits in the words, so it follows a re-timed version
NOTE_TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "editor.py")
STATUSES = ("aberta", "enviada", "resolvida")


def notes_home(folder, logs, ch_id, slug):
    """Where an episode's editor/ folder goes: the episode folder, or logs/editor/<ch>/<slug> when that folder is a
    pipeline output (an older layout keeps some episodes in out/<style>/<slug>)."""
    return os.path.join(logs, "editor", ch_id, slug) if "out" in os.path.normpath(folder).split(os.sep) else folder


def _notes_path(folder): return os.path.join(folder, "editor", "notes.json")


def load_notes(folder):
    with NOTES_LOCK:
        try:
            with open(_notes_path(folder), encoding="utf-8") as f: return json.load(f)
        except (OSError, ValueError): return []


def _write_json(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".tmp", "w", encoding="utf-8") as f: json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(p + ".tmp", p)


def _write_notes(folder, notes): _write_json(_notes_path(folder), notes)


def save_note(folder, note):
    """Insert a note (no id), or change only text/t0/t1/status of an existing one. Returns the stored note, or None for
    an id this episode does not have (a card left over from another episode must not become a blank new note)."""
    import time
    with NOTES_LOCK:
        notes = load_notes(folder)
        old = next((n for n in notes if note.get("id") and n["id"] == note["id"]), None)
        if note.get("id") and not old: return None
        if old:
            old.update({k: note[k] for k in EDITABLE if k in note and (k != "status" or note[k] in STATUSES)})
            out = old
        else:
            out = {"id": f"n{int(time.time() * 1000)}", "video": note.get("video", ""), "t0": float(note.get("t0", 0)),
                   "t1": float(note.get("t1", note.get("t0", 0))), "frame": int(note.get("frame", 0)), "text": note.get("text", ""),
                   "status": "aberta", "created": time.strftime("%Y-%m-%d %H:%M"), "img": None,
                   **({"anchor": note["anchor"]} if isinstance(note.get("anchor"), dict) else {})}
            while any(n["id"] == out["id"] for n in notes): out["id"] += "b"
            notes.append(out)
        _write_notes(folder, notes)
        return out


def set_status(folder, ids, status, fixed_in=None):
    """fixed_in: the video that has the fix (Claude says so with `python editor.py fixed ...`); the Review tab then offers a compare."""
    with NOTES_LOCK:
        notes = load_notes(folder)
        hit = [n for n in notes if n["id"] in ids]
        for n in hit:
            n["status"] = status
            if fixed_in: n["fixed_in"] = fixed_in
        _write_notes(folder, notes)
        return len(hit)


def note_frame(folder, video, frames, drawing, note_id, keep=False, redo=(), strokes=None):
    """Cut frames (a number, or the list the user picked) from the mp4, exact by number, in one decode (a png still: frame 0 is
    the still itself). `drawing` is a PNG
    data URL (any size, scaled to the frame) for the first frame, or {frame: data URL} for one per frame. Saves
    editor/notes/<id>_<epoch>_<frame>.png and stores note["imgs"] = [{f, img}], note["img"] and note["frame"] = the first.
    keep=True (editing): a frame the note already has a picture of, with no new drawing and not in `redo`, keeps its
    file, and pictures no longer picked are deleted. `strokes` ({frame: pen strokes}) is stored so an edit can redraw.
    Frames past the end are dropped. Returns the paths (one path, or None, when `frames` was a number)."""
    import base64, shutil, tempfile, time
    one = isinstance(frames, int)
    frames = sorted({int(f) for f in ([frames] if one else frames)})
    draws = {int(f): u for f, u in drawing.items() if u} if isinstance(drawing, dict) else ({frames[0]: drawing} if drawing and frames else {})
    out_dir = os.path.join(folder, "editor", "notes")
    os.makedirs(out_dir, exist_ok=True)
    had = next((imgs_of(n) for n in load_notes(folder) if n["id"] == note_id), []) if keep else []
    reuse = {i["f"]: i["img"] for i in had if i["f"] not in draws and i["f"] not in {int(f) for f in redo} and os.path.isfile(i["img"])}
    cut = [f for f in frames if f not in reuse]
    stem = os.path.join(out_dir, f"{re.sub(r'[^\w-]', '', note_id)}_{int(time.time() * 1000)}")
    new = {}
    if cut:
        with tempfile.TemporaryDirectory() as tmp, FF:
            if video.lower().endswith(".png"): shutil.copyfile(video, os.path.join(tmp, "1.png")); cut = cut[:1]  # a still: its one frame
            else:
                sel = "select=" + "+".join(f"eq(n\\,{f})" for f in cut)
                subprocess.run(["ffmpeg", "-v", "error", "-i", video, "-vf", sel, "-fps_mode", "passthrough", os.path.join(tmp, "%d.png")],
                               check=True, capture_output=True, creationflags=NOWIN)
            for k, f in enumerate(cut):  # ffmpeg numbers what it wrote 1..n in order; frames past the end are never written
                src = os.path.join(tmp, f"{k + 1}.png")
                if not os.path.isfile(src): break
                new[f] = dst = f"{stem}_{f}.png"
                if f in draws:
                    dpng = os.path.join(tmp, "d.png")
                    with open(dpng, "wb") as fh: fh.write(base64.b64decode(draws[f].split(",", 1)[-1]))
                    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-i", dpng, "-filter_complex",
                                    "[1:v][0:v]scale2ref[d][f];[f][d]overlay=format=auto", "-frames:v", "1", "-update", "1", dst],
                                   check=True, capture_output=True, creationflags=NOWIN)
                else: shutil.copyfile(src, dst)
    got = [{"f": f, "img": reuse.get(f) or new[f]} for f in frames if f in reuse or f in new]
    if got or keep:
        with NOTES_LOCK:
            notes = load_notes(folder)
            for n in notes:
                if n["id"] != note_id: continue
                n.update(imgs=got, img=got[0]["img"] if got else None)
                if got: n["frame"] = got[0]["f"]
                if strokes is not None: n["strokes"] = {str(f): v for f, v in strokes.items() if v}
            _write_notes(folder, notes)
        home = os.path.realpath(out_dir) + os.sep
        for i in had:  # pictures the user no longer picked (or redid)
            if i["img"] not in {g["img"] for g in got} and os.path.realpath(i["img"]).startswith(home) and os.path.isfile(i["img"]): os.remove(i["img"])
    paths = [g["img"] for g in got]
    return (paths[0] if paths else None) if one else paths


imgs_of = lambda n: n.get("imgs") or ([{"f": n["frame"], "img": n["img"]}] if n.get("img") else [])  # notes from before several pictures


def delete_note(folder, note_id):
    """Remove a note and its pictures (only files inside this episode's editor/notes). False for an unknown id."""
    with NOTES_LOCK:
        notes = load_notes(folder)
        n = next((n for n in notes if n["id"] == note_id), None)
        if not n: return False
        _write_notes(folder, [x for x in notes if x is not n])
    home = os.path.realpath(os.path.join(folder, "editor", "notes")) + os.sep
    for p in {i["img"] for i in n.get("imgs") or []} | ({n["img"]} if n.get("img") else set()):
        if os.path.realpath(p).startswith(home) and os.path.isfile(p): os.remove(p)
    return True


# ---------- the message that sends notes to the episode's Claude conversation ----------
def context(lanes, t0, t1=None):
    """{shot, beat, words} at a time or span: the shot and beat at t0, the words spoken within 1 s of the span."""
    t1 = t0 if t1 is None else t1
    at = lambda r, k: r.get(k) if isinstance(r.get(k), (int, float)) else None  # any engine's lanes: a row without times is skipped
    span = lambda r: at(r, "t0") is not None and at(r, "t1") is not None
    shot = next((s for s in lanes.get("shots", []) if span(s) and s["t0"] <= t0 < s["t1"]), None)
    beat = next((b for b in lanes.get("beats", []) if span(b) and b["t0"] <= t0 <= b["t1"]), None)
    words = [w for w in lanes.get("words", []) if span(w) and w["t1"] >= t0 - 1 and w["t0"] <= t1 + 1]
    return {"shot": (f"{shot.get('id', '')} set {shot['set']}" if shot.get("set") else str(shot.get("id", ""))) if shot else None,
            "beat": beat.get("n", beat.get("id")) if beat else None, "words": " ".join(str(w.get("w", "")) for w in words)}


def compose(notes, lanes, stills=None, L=lambda pt, en, es: pt, folder=None):
    """stills = {file name: path} of the episode's loose frames: a note on one names the still, not a time.
    L(pt, en, es) picks the UI language. folder (the notes' home) adds how to mark a note fixed."""
    lines = [L(f"Notas do editor ({len(notes)}):", f"Editor notes ({len(notes)}):", f"Notas del editor ({len(notes)}):")]
    for n in notes:
        if n["video"].lower().endswith(".png"):
            p = (stills or {}).get(n['video'], n['video'])
            line = L(f"[quadro solto {n['video']}] {n['text']} (quadro: {p})", f"[still {n['video']}] {n['text']} (frame: {p})",
                     f"[fotograma suelto {n['video']}] {n['text']} (fotograma: {p})")
        else:
            c = context(lanes, n["t0"], n["t1"])
            when = f"{n['t0']:.2f} s" if abs(n["t1"] - n["t0"]) < 1e-6 else f"{n['t0']:.2f}–{n['t1']:.2f} s"
            head = [when, f"f {n['frame']}", c["shot"], f"beat {c['beat']}" if c["beat"] else None, f'"{c["words"]}"' if c["words"] else None]
            line = f"[{' | '.join(h for h in head if h)}] {n['text']} ({L('vídeo', 'video', 'video')}: {n['video']})"
        imgs = n.get("imgs") or ([{"f": n["frame"], "img": n["img"]}] if n.get("img") else [])
        if len(imgs) > 1: line += f" {L('Imagens', 'Images', 'Imágenes')} (f {', '.join(str(i['f']) for i in imgs)}): " + ", ".join(i["img"] for i in imgs)
        elif imgs: line += f" {L('Imagem', 'Image', 'Imagen')}: {imgs[0]['img']}"
        lines.append(f"#{n['id']} {line}" if folder else line)
    if folder:
        cmd = f'python "{NOTE_TOOL}" fixed "{folder}" <{L("vídeo novo", "new video", "video nuevo")}> #id #id ...'
        lines.append(L(f"Quando um vídeo novo tiver a correção, marque as notas corrigidas: {cmd}",
                       f"When a new video has the fix, mark the fixed notes: {cmd}",
                       f"Cuando un video nuevo tenga la corrección, marca las notas corregidas: {cmd}"))
    return "\n".join(lines)


def send(folder, lanes, ids, say, stills=None, L=lambda pt, en, es: pt):
    """Send the open notes (or those in ids) with say(text); mark them sent only once say() returned. Returns how many."""
    notes = [n for n in load_notes(folder) if (n["id"] in ids if ids else n["status"] == "aberta")]
    if not notes: return 0
    say(compose(notes, lanes, stills, L, folder))
    set_status(folder, {n["id"] for n in notes}, "enviada")
    return len(notes)


# ---------- stills: the user's OK or "redo" on each loose frame, <episode folder>/editor/stills.json ----------
# {file name: {r: "ok"|"bad", why: [reason], text, at: epoch of the rating, sent}}. A still re-rendered under the same
# name keeps its rating; the UI shows "quadro novo" when the png is newer than `at`.
# ponytail: keyed by file name, so two stills with one name in different folders share a rating
REASONS = ("Enquadramento", "Luz", "Personagem", "Objeto", "Cor", "Zona segura")


def _stills_path(folder): return os.path.join(folder, "editor", "stills.json")


def load_stills(folder):
    with NOTES_LOCK:
        try:
            with open(_stills_path(folder), encoding="utf-8") as f: d = json.load(f)
        except (OSError, ValueError): return {}
    return d if isinstance(d, dict) else {}


def rate_still(folder, name, r, why=(), text=""):
    """Rate one still ok/bad (reasons and one line of text only for bad), or clear it for any other r. A new or changed
    rating is unsent. Returns all ratings."""
    import time
    with NOTES_LOCK:
        d = load_stills(folder)
        if r in ("ok", "bad"):
            bad = r == "bad"
            d[name] = {"r": r, "why": [w for w in REASONS if bad and isinstance(why, list) and w in why],
                       "text": " ".join(str(text or "").split())[:1000] if bad else "", "at": time.time(), "sent": False}
        else: d.pop(name, None)
        _write_json(_stills_path(folder), d)
        return d


# the reasons in English / Spanish, for the message only (stills.json keeps the Portuguese ids)
REASONS_L = dict(zip(REASONS, zip(("Framing", "Light", "Character", "Object", "Color", "Safe zone"),
                                  ("Encuadre", "Luz", "Personaje", "Objeto", "Color", "Zona segura"))))


def compose_stills(slug, rated, paths, L=lambda pt, en, es: pt):
    bad = [(n, v) for n, v in rated.items() if v["r"] == "bad"]
    ok = [n for n, v in rated.items() if v["r"] == "ok"]
    lines = [L(f"Avaliação dos quadros soltos de {slug}, pelo Video Studio:", f"Review of the stills of {slug}, from Video Studio:",
               f"Evaluación de los fotogramas sueltos de {slug}, desde Video Studio:")]
    if bad:
        lines.append(L(f"Refazer ({len(bad)}):", f"Redo ({len(bad)}):", f"Rehacer ({len(bad)}):"))
        for n, v in bad:
            why = ", ".join(L(w, *REASONS_L.get(w, (w, w))) for w in v.get("why") or []) or L("sem motivo marcado", "no reason ticked", "sin motivo marcado")
            note = f' "{v["text"]}"' if v.get("text") else ""
            lines.append(f"- {n}: {why}.{note} ({paths[n]})")
    if ok: lines.append(L(f"Aprovados ({len(ok)}): ", f"Approved ({len(ok)}): ", f"Aprobados ({len(ok)}): ") + ", ".join(ok))
    lines.append(L("Refaça só os quadros marcados para refazer; os aprovados ficam como estão. Grave cada quadro refeito no mesmo caminho, "
                   "por cima do PNG antigo (o caminho entre parênteses): o estúdio só mostra essa pasta. Testes e folhas de contato ficam fora dela.",
                   "Redo only the stills marked to redo; the approved ones stay as they are. Save each redone still at the same path, "
                   "over the old PNG (the path in brackets): the studio only shows that folder. Tests and contact sheets stay out of it.",
                   "Rehaz solo los fotogramas marcados para rehacer; los aprobados quedan como están. Guarda cada fotograma rehecho en la misma ruta, "
                   "sobre el PNG viejo (la ruta entre paréntesis): el estudio solo muestra esa carpeta. Pruebas y hojas de contacto quedan fuera.") if bad
                 else L("Pode seguir com eles.", "Go ahead with them.", "Puedes seguir con ellos."))
    lines.append(L("Antes de etapas caras (voz paga, render de teste ou final), me pergunte.",
                   "Before costly steps (paid voice, test or final render), ask me.",
                   "Antes de pasos caros (voz de pago, render de prueba o final), pregúntame."))
    return "\n".join(lines)


def live_ratings(rated, stills):
    """The ratings the UI shows: a sent rating whose still was re-rendered since is about the old picture and leaves
    (user 2026-11-26: one new ✗ brought back every old ✗ of the round before). stills = the files, with "at"."""
    at = {f["name"]: f["at"] for f in stills}
    return {k: v for k, v in rated.items() if not (v.get("sent") and at.get(k, 0) > v.get("at", 0))}


def current_round(stills, rated):
    """Drop the stills the user rated and sent (redo or approved) once a newer round exists (user 2026-11-26: on a stills
    revision the studio shows only the frames still under review, never the old ones next to them), for every engine
    whatever its file names. A still re-rendered under its own name is newer than its rating and stays (the UI marks it "quadro novo")."""
    def old(f):
        v = rated.get(f["name"]) or {}
        return (v.get("r") in ("ok", "bad") and v.get("sent") and f["at"] <= v.get("at", 0)
                and any(g["at"] > v["at"] for g in stills))
    return [f for f in stills if not old(f)]


def send_stills(folder, slug, paths, say, L=lambda pt, en, es: pt):
    """One message with the unsent ratings of stills that still exist (paths = {name: path}); they are marked sent only
    once say() returned and only if not re-rated meanwhile. Returns how many."""
    rated = {n: v for n, v in load_stills(folder).items() if not v.get("sent") and n in paths}
    if not rated: return 0
    say(compose_stills(slug, rated, paths, L))
    with NOTES_LOCK:
        d = load_stills(folder)
        for n, v in rated.items():
            if d.get(n, {}).get("at") == v["at"]: d[n]["sent"] = True
        _write_json(_stills_path(folder), d)
    return len(rated)


if __name__ == "__main__":  # python editor.py fixed <notes home> <video name> #id ...: Claude closes the notes loop
    import sys
    a = sys.argv[1:]
    if len(a) < 4 or a[0] != "fixed": sys.exit("usage: python editor.py fixed <notes home> <video name> #id [#id ...]")
    n = set_status(a[1], {i.lstrip("#") for i in a[3:]}, "resolvida", os.path.basename(a[2]))
    print(f"{n} note(s) marked fixed in {os.path.basename(a[2])}")
    sys.exit(0 if n else 1)
