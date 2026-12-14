"""Self-check for editor.py (the Editor tab's backend).  Run: python test_editor.py"""
import json, math, os, tempfile
import editor
PROBE = editor.probe if hasattr(editor, "probe") else None

W = lambda w, t0: {"w": w, "t0": t0, "t1": t0 + 0.2}
T = {"duration": 4.0, "beats": [
    {"text": "He sold it.", "start": 0.1, "end": 1.0, "words": [W("He", 0.1), W("sold", 0.3), W("it.", 0.6)]},
    {"text": "A coin, a crown.", "start": 1.2, "end": 3.5, "words": [W("A", 1.2), W("coin,", 1.5), W("a", 2.0), W("crown.", 2.4)]}]}
END = math.ceil(4.0 * 30 - 1e-6) / 30


def raises(f, exc):
    try: f()
    except exc: return True
    return False


# ---- Task 1: anchors and shots.json lanes
assert editor.at({"start": True, "offset": 0.5}, T) == 0.5
assert editor.at({"end": True}, T) == END
assert editor.at({"beat": 2, "word": "a", "nth": 2}, T) == 2.0
assert editor.at({"beat": 2, "word": "coin"}, T) == 1.5  # punctuation ignored, like the engine's norm()
assert editor.at({"beat": 1, "word": 1, "edge": "t1", "offset": -0.1}, T) == 0.3 + 0.2 - 0.1
assert raises(lambda: editor.at({"beat": 2, "word": "a"}, T), KeyError)  # ambiguous without nth
assert abs(editor.at({"beat": 2, "frac": 1.0}, T) - 3.5) < 1e-9

with tempfile.TemporaryDirectory() as d:
    assert editor.rc_lanes(d) == {}
    os.makedirs(os.path.join(d, "out"))
    json.dump(T, open(os.path.join(d, "out", "timing.json"), "w"))
    shots = {"shots": [{"id": "S1", "beat": 1, "set": "A", "start": {"start": True}},
                       {"id": "S2", "beat": 2, "set": "B", "start": {"beat": 2, "word": "coin"}}],
             "sfx": [{"file": "pop.mp3", "at": {"beat": 1, "word": "sold"}, "gain_db": -12},
                     {"file": "bad.mp3", "at": {"beat": 2, "word": "a"}, "gain_db": -10}],
             "beds": [{"file": "wind.mp3", "from": {"beat": 1, "frac": 0}, "to": {"end": True}, "gain_db": -30}]}
    json.dump(shots, open(os.path.join(d, "shots.json"), "w"))
    L = editor.rc_lanes(d)
    assert L["duration"] == END
    assert [(s["id"], s["t0"], s["t1"]) for s in L["shots"]] == [("S1", 0.0, 1.5), ("S2", 1.5, END)]
    assert L["sfx"][0]["t"] == 0.3 and L["sfx"][0]["err"] is None
    assert L["sfx"][1]["t"] is None and L["sfx"][1]["err"]  # one broken cue does not break the rest
    assert L["beds"][0]["t0"] == 0.1 and L["beds"][0]["t1"] == END
    assert L["beats"][1] == {"n": 2, "text": "A coin, a crown.", "t0": 1.2, "t1": 3.5}
    assert L["words"][3] == {"w": "A", "t0": 1.2, "t1": 1.4, "beat": 2}

try: from my_channels import TEST_EP; RCH, RSLUG = TEST_EP  # the author's real episode, when on this PC
except ImportError: RCH, RSLUG = "none", "none"
real = os.path.join(os.path.dirname(os.path.abspath(__file__)), "videos", RCH, RSLUG, "video")
if os.path.isdir(real):
    assert isinstance(editor.rc_lanes(real)["sfx"][0]["t"], float)


# ---- Task 2: timeline
def try_(name, at): return {"name": name, "path": "/x/" + name, "url": "/file?p=/x/" + name, "at": at, "size": 1}

groups = {"video": {"tries": [try_("test_v1.mp4", 1), try_("final_v1.mp4", 2), try_("final_v1_ptbr.mp4", 3)]},
          "voice": {"tries": [try_("stem_voice.wav", 1)]}, "sfx": {"tries": []}, "music": {"tries": [try_("old_music.wav", 1), try_("stem_music.wav", 2)]},
          "mix": {"tries": [try_("mix.wav", 1)]}}
editor.probe = lambda p: {"duration": 4.6, "fps": 30.0, "w": 1080, "h": 1920}
with tempfile.TemporaryDirectory() as d:
    tl = editor.timeline("demo", d, groups, None)
    assert [v["name"] for v in tl["videos"]] == ["test_v1.mp4", "final_v1.mp4"]  # pt-BR hidden
    assert tl["video"]["name"] == "final_v1.mp4" and tl["video"]["fps"] == 30.0  # newest by default
    assert tl["lanes"] == {"stems": {"voice": "/file?p=/x/stem_voice.wav", "music": "/file?p=/x/stem_music.wav"}}
    assert tl["stale"] is False  # no lanes, nothing to be stale against
    only_mix = {"video": groups["video"], "mix": groups["mix"]}
    assert editor.timeline("demo", d, only_mix, "/x/test_v1.mp4")["lanes"]["stems"] == {"mix": "/file?p=/x/mix.wav"}
    assert editor.timeline("demo", d, only_mix, "/x/test_v1.mp4")["video"]["name"] == "test_v1.mp4"
    assert editor.timeline("demo", d, only_mix, "/x/nope.mp4") is None
    v = os.path.join(d, "video"); os.makedirs(os.path.join(v, "out"))
    json.dump(T, open(os.path.join(v, "out", "timing.json"), "w")); json.dump(shots, open(os.path.join(v, "shots.json"), "w"))
    tl = editor.timeline("demo3d", d, groups, None)
    assert tl["lanes"]["shots"] and tl["stale"] is True  # 4.6 s mp4 vs 4.0 s timing
    # stills land by their name (comp frame number, frame command time), sheets stay off
    st = lambda n: {"name": n, "path": "/x/" + n}
    g2 = {**groups, "stills": {"tries": [st("00045.png"), st("stills_t2.50.png"), st("stills_t2.50_2.png"), st("stills_v1.png"), st("crop_9.png")]}}
    L2 = editor.timeline("demo3d", d, g2, None)["lanes"]
    assert [(s["name"], s["t"]) for s in L2["stills"]] == [("00045.png", 1.5), ("stills_t2.50.png", 2.5), ("stills_t2.50_2.png", 2.5)], L2["stills"]
    assert all(s["shot"] == next(x["id"] for x in L2["shots"] if x["t0"] <= s["t"] < x["t1"]) for s in L2["stills"])
    # a stills revision: rated stills sent (redo or approved) leave once a newer round lands; unsent and re-rendered ones stay
    sf = lambda n, at: {"name": n, "at": at}
    bad = lambda at, sent=True: {"r": "bad", "at": at, "sent": sent}
    rated = {"a.png": bad(10), "b.png": {"r": "ok", "at": 10, "sent": True}, "c.png": bad(10, False), "d.png": bad(10)}
    olds = [sf("a.png", 5), sf("b.png", 5), sf("c.png", 5), sf("d.png", 12)]
    assert editor.current_round(olds, rated) == olds[2:]  # a, b: sent frames gone; c: unsent; d: re-rendered under its own name
    assert editor.current_round(olds[:3], rated) == olds[:3]  # no newer round yet: the redo frame stays visible
    assert set(editor.live_ratings(rated, olds)) == {"a.png", "b.png", "c.png"}  # d: re-rendered after its sent ✗, the old mark leaves


import threading, urllib.request, urllib.error
from http.server import ThreadingHTTPServer
import app


def get(path):
    """GET on a throwaway app server: (status, json)."""
    srv = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}{path}") as r: return r.status, json.load(r)
    except urllib.error.HTTPError as e: return e.code, None
    finally: srv.shutdown()


editor.probe = PROBE
if os.path.isdir(real):
    code, tl = get(f"/api/timeline?ch={RCH}&slug={RSLUG}")
    assert code == 200 and tl["lanes"]["shots"] and tl["lanes"]["beats"] and tl["lanes"]["sfx"], code
assert get("/api/timeline?ch=demo3d&slug=__nope__")[0] == 404

# ---- Task 3: waveform peaks
import subprocess
ff = lambda *a: subprocess.run(["ffmpeg", "-v", "error", "-y", *a], check=True)
with tempfile.TemporaryDirectory() as d:
    wav = os.path.join(d, "tone.wav")
    ff("-f", "lavfi", "-i", "aevalsrc=0.9*sin(440*2*PI*t):d=1", wav)
    P = editor.peaks(wav, os.path.join(d, "cache"))
    assert len(P) == 100 and all(mx > 50 for mn, mx in P), (len(P), P[:3])
    assert len(os.listdir(os.path.join(d, "cache"))) == 1 and editor.peaks(wav, os.path.join(d, "cache")) == P
assert get("/api/peaks?p=C:/Windows/win.ini")[0] == 403

# ---- Task 4: notes and note pictures
import base64
px = lambda png, x, y: tuple(subprocess.run(["ffmpeg", "-v", "error", "-i", png, "-vf", f"crop=1:1:{x}:{y}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                            capture_output=True, check=True).stdout)
size = lambda png: tuple(map(int, subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", png],
                                                 capture_output=True, text=True).stdout.strip().split("x")))
with tempfile.TemporaryDirectory() as d:
    a = editor.save_note(d, {"video": "v.mp4", "t0": 0.5, "t1": 0.5, "frame": 15, "text": "braço torto"})
    b = editor.save_note(d, {"video": "v.mp4", "t0": 0.2, "t1": 0.8, "frame": 6, "text": "luz pisca"})
    assert a["status"] == "aberta" and a["id"] != b["id"] and len(editor.load_notes(d)) == 2
    editor.save_note(d, {"id": a["id"], "text": "braço do guarda torto", "frame": 99, "video": "x"})
    n = editor.load_notes(d)[0]
    assert n["text"] == "braço do guarda torto" and n["frame"] == 15 and n["video"] == "v.mp4"  # only text/t0/t1/status change
    mp4 = os.path.join(d, "v.mp4")  # every frame a different grey: lum = 8 * frame number
    ff("-f", "lavfi", "-i", "nullsrc=s=1080x1920:r=30:d=1,geq=lum='8*N':cb=128:cr=128", "-pix_fmt", "yuv420p", mp4)
    dot = os.path.join(d, "dot.png")  # the player at 405x720 CSS px, a red dot at its centre
    ff("-f", "lavfi", "-i", "nullsrc=s=405x720,format=rgba,geq=r='255*lt(abs(X-202),6)*lt(abs(Y-360),6)':g=0:b=0:a='255*lt(abs(X-202),6)*lt(abs(Y-360),6)'", "-frames:v", "1", dot)
    url = "data:image/png;base64," + base64.b64encode(open(dot, "rb").read()).decode()
    img = editor.note_frame(d, mp4, 15, url, a["id"])
    assert os.path.dirname(img) == os.path.join(d, "editor", "notes") and editor.load_notes(d)[0]["img"] == img
    assert size(img) == (1080, 1920)
    r, g, bl = px(img, 540, 960); assert r > 200 and g < 60, (r, g, bl)  # the drawing lands at the frame centre
    ref = os.path.join(d, "ref.png"); ff("-i", mp4, "-ss", "0.5", "-frames:v", "1", ref)  # output seek is frame-exact
    assert abs(px(img, 100, 100)[0] - px(ref, 100, 100)[0]) <= 2  # frame 15, not a neighbour (8 grey levels apart)
    assert editor.note_frame(d, mp4, 15, None, a["id"]) != img  # a second picture never overwrites the first
assert get("/api/notes?ch=demo3d&slug=__nope__")[0] == 404


def post(path, body):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    req = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}{path}", json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r: return r.status, json.load(r)
    except urllib.error.HTTPError as e: return e.code, None
    finally: srv.shutdown()


if os.path.isdir(real):
    assert post("/api/note_frame", {"ch": RCH, "slug": RSLUG, "id": "x", "video": "C:/Windows/win.ini", "frame": 1})[0] == 403

# ---- Task 5: the message to Claude
LN = {"shots": [{"id": "S4", "set": "A", "beat": 5, "t0": 10.0, "t1": 14.0}], "beats": [{"n": 5, "text": "", "t0": 11.0, "t1": 15.0}],
      "words": [{"w": "You", "t0": 11.9, "t1": 12.0, "beat": 5}, {"w": "see,", "t0": 12.0, "t1": 12.3, "beat": 5},
                {"w": "the", "t0": 12.5, "t1": 12.6, "beat": 5}, {"w": "coin", "t0": 13.0, "t1": 13.4, "beat": 5},
                {"w": "later", "t0": 15.5, "t1": 15.8, "beat": 5}]}
assert editor.context(LN, 12.4) == {"shot": "S4 set A", "beat": 5, "words": "You see, the coin"}
N1 = {"id": "a", "video": "test_v2.mp4", "t0": 12.4, "t1": 13.1, "frame": 372, "text": "braço do guarda torto", "status": "aberta", "img": "C:/ep/editor/notes/a_1.png"}
N2 = {"id": "b", "video": "test_v1.mp4", "t0": 12.4, "t1": 12.4, "frame": 372, "text": "luz pisca", "status": "aberta", "img": None}
assert editor.compose([N1, N2], LN) == (
    "Notas do editor (2):\n"
    '[12.40–13.10 s | f 372 | S4 set A | beat 5 | "You see, the coin"] braço do guarda torto (vídeo: test_v2.mp4) Imagem: C:/ep/editor/notes/a_1.png\n'
    '[12.40 s | f 372 | S4 set A | beat 5 | "You see, the coin"] luz pisca (vídeo: test_v1.mp4)')
assert editor.compose([N2], {}) == "Notas do editor (1):\n[12.40 s | f 372] luz pisca (vídeo: test_v1.mp4)"
with tempfile.TemporaryDirectory() as d:
    for n in (N1, N2): editor.save_note(d, {k: v for k, v in n.items() if k != "id"})  # ids are given by save_note
    def boom(text): raise RuntimeError("Claude não abriu")
    assert raises(lambda: editor.send(d, {}, None, boom), RuntimeError)
    assert {n["status"] for n in editor.load_notes(d)} == {"aberta"}  # a failed send changes nothing
    said = []
    assert editor.send(d, {}, None, said.append) == 2 and said[0].startswith("Notas do editor (2):")
    assert {n["status"] for n in editor.load_notes(d)} == {"enviada"} and editor.send(d, {}, None, said.append) == 0

# ---- Final review fixes
# notes never land in a pipeline out/ folder (a scan() can return out/<style>/<slug>)
ybi = os.path.join("C:/y", "out", "cutaway", "gold_mine")
assert editor.notes_home(ybi, "C:/logs", "ybi_cutaway", "gold_mine") == os.path.join("C:/logs", "editor", "ybi_cutaway", "gold_mine")
ep = os.path.join("C:/v", "demo3d", "ep1")
assert editor.notes_home(ep, "C:/logs", "demo3d", "ep1") == ep

# stems replace the mp4 audio only when all three exist and match the video length
three = {"video": groups["video"], "voice": groups["voice"], "music": groups["music"], "sfx": {"tries": [try_("stem_sfx.wav", 1)]}}
lens = {"/x/final_v1.mp4": 4.6, "/x/stem_voice.wav": 4.6, "/x/stem_sfx.wav": 4.5, "/x/stem_music.wav": 4.6}
editor.probe = lambda p: {"duration": lens[p], "fps": 30.0, "w": 1080, "h": 1920}
with tempfile.TemporaryDirectory() as d:
    assert editor.timeline("demo", d, three, None)["play_stems"] is True
    lens["/x/stem_music.wav"] = 3.0
    assert editor.timeline("demo", d, three, None)["play_stems"] is False  # stems of another cut
    assert editor.timeline("demo", d, {"video": groups["video"], "voice": groups["voice"]}, None)["play_stems"] is False

with tempfile.TemporaryDirectory() as d:
    a = editor.save_note(d, {"video": "v.mp4", "t0": 0.5, "t1": 0.5, "frame": 30, "text": "fim"})
    assert editor.save_note(d, {"id": "n_other_episode", "status": "resolvida"}) is None and len(editor.load_notes(d)) == 1  # unknown id: no blank insert
    mp4 = os.path.join(d, "v.mp4")
    ff("-f", "lavfi", "-i", "nullsrc=s=108x192:r=30:d=1", "-pix_fmt", "yuv420p", mp4)
    assert editor.note_frame(d, mp4, 30, None, a["id"]) is None and editor.load_notes(d)[0]["img"] is None  # past the last frame: no picture named
    # a reader holding notes.json open must not make a write fail (Windows os.replace)
    real = editor.json.load
    class Slow:
        def __getattr__(self, k): return getattr(json, k)
        def load(self, f): import time; time.sleep(0.4); return real(f)
    editor.json = Slow()
    t = threading.Thread(target=editor.load_notes, args=(d,)); t.start()
    import time; time.sleep(0.1)
    editor.json = json
    editor.set_status(d, {a["id"]}, "enviada")
    t.join()
    assert editor.load_notes(d)[0]["status"] == "enviada"

# ---- Round 2: several pictures per range note, delete, live SFX preview data
with tempfile.TemporaryDirectory() as d:
    editor.SFX_DIR = "C:/sfx"
    os.makedirs(os.path.join(d, "out"))
    json.dump(T, open(os.path.join(d, "out", "timing.json"), "w"))
    json.dump({"sfx": [{"file": "woosh-slow.mp3", "at": {"beat": 1, "word": "sold"}, "gain_db": -10, "semi": -3}],
               "beds": [{"file": "wind.mp3", "from": {"start": True}, "to": {"end": True}, "gain_db": -30, "fade": 0.2}]},
              open(os.path.join(d, "shots.json"), "w"))
    L = editor.rc_lanes(d)
    c = L["sfx"][0]
    assert c["url"] == "/file?p=" + editor.quote(os.path.join("C:/sfx", "woosh-slow.mp3")) and c["semi"] == -3 and c["whoosh"] is True
    assert L["beds"][0]["url"].endswith("wind.mp3") and L["beds"][0]["fade"] == 0.2

with tempfile.TemporaryDirectory() as d:
    a = editor.save_note(d, {"video": "v.mp4", "t0": 0.1, "t1": 0.9, "frame": 3, "text": "trecho"})
    mp4 = os.path.join(d, "v.mp4")  # lum = 8 * frame number
    ff("-f", "lavfi", "-i", "nullsrc=s=1080x1920:r=30:d=1,geq=lum='8*N':cb=128:cr=128", "-pix_fmt", "yuv420p", mp4)
    imgs = editor.note_frame(d, mp4, [3, 15, 27, 40], url, a["id"])  # 40 is past the end: dropped
    n = editor.load_notes(d)[0]
    assert [i["f"] for i in n["imgs"]] == [3, 15, 27] and n["img"] == n["imgs"][0]["img"] == imgs[0] and len(imgs) == 3
    lum = [px(i["img"], 100, 100)[0] for i in n["imgs"]]
    assert lum[0] < lum[1] < lum[2], lum  # each picture is its own frame
    assert px(n["imgs"][0]["img"], 540, 960)[0] > 200 and px(n["imgs"][1]["img"], 540, 960)[1] > 60  # drawing on the in frame only
    msg = editor.compose([n], {})
    assert all(i["img"] in msg for i in n["imgs"]) and "Imagens (f 3, 15, 27):" in msg
    b = editor.save_note(d, {"video": "v.mp4", "t0": 0.5, "t1": 0.5, "frame": 15, "text": "outra"})
    assert editor.delete_note(d, a["id"]) is True and [x["id"] for x in editor.load_notes(d)] == [b["id"]]
    assert not any(os.path.exists(i["img"]) for i in n["imgs"])  # its pictures go with it
    assert editor.delete_note(d, "nope") is False

# ---- Round 3: a drawing per picture, the user picks the pictures, editing keeps what did not change
with tempfile.TemporaryDirectory() as d:
    a = editor.save_note(d, {"video": "v.mp4", "t0": 0.1, "t1": 0.9, "frame": 3, "text": "trecho"})
    mp4 = os.path.join(d, "v.mp4")
    ff("-f", "lavfi", "-i", "nullsrc=s=1080x1920:r=30:d=1,geq=lum='8*N':cb=128:cr=128", "-pix_fmt", "yuv420p", mp4)
    S = {"15": [{"kind": "pen", "pts": [[0.5, 0.5], [0.6, 0.6]]}]}
    imgs = editor.note_frame(d, mp4, [3, 15, 27], {"15": url}, a["id"], strokes=S)
    n = editor.load_notes(d)[0]
    assert [i["f"] for i in n["imgs"]] == [3, 15, 27] and n["strokes"] == S and n["frame"] == 3
    grey = lambda png: (lambda r, g, b: abs(r - g) < 20)(*px(png, 540, 960))  # no red drawing at the centre
    assert grey(imgs[0]) and px(imgs[1], 540, 960)[0] > 200 and not grey(imgs[1]) and grey(imgs[2])  # drawing on frame 15 only
    # edit: drop 3, keep 15 untouched (same file, drawing kept), add 20, redraw nothing
    again = editor.note_frame(d, mp4, [15, 20], {}, a["id"], keep=True)
    n = editor.load_notes(d)[0]
    assert [i["f"] for i in n["imgs"]] == [15, 20] and again[0] == imgs[1] and n["frame"] == 15
    assert not os.path.exists(imgs[0]) and not os.path.exists(imgs[2]) and os.path.exists(imgs[1])  # unpicked pictures are deleted
    # redo frame 15 with its drawing erased: a fresh clean cut replaces it
    clean = editor.note_frame(d, mp4, [15, 20], {}, a["id"], keep=True, redo=[15], strokes={})
    n = editor.load_notes(d)[0]
    assert clean[0] != imgs[1] and not os.path.exists(imgs[1]) and grey(clean[0]) and clean[1] == again[1] and n["strokes"] == {}
    # no picture picked: the note keeps its text and loses its pictures
    assert editor.note_frame(d, mp4, [], {}, a["id"], keep=True) == []
    n = editor.load_notes(d)[0]
    assert n["imgs"] == [] and n["img"] is None and n["text"] == "trecho" and not os.listdir(os.path.join(d, "editor", "notes"))

# ---- Round 4: a note on a loose frame (png still): the still is its one picture, the message names the still
with tempfile.TemporaryDirectory() as d:
    png = os.path.join(d, "S4_market.png")
    ff("-f", "lavfi", "-i", "color=c=gray:s=1080x1920", "-frames:v", "1", png)
    a = editor.save_note(d, {"video": "S4_market.png", "t0": 0, "t1": 0, "frame": 0, "text": "mão torta"})
    imgs = editor.note_frame(d, png, [0], {"0": url}, a["id"])
    n = editor.load_notes(d)[0]
    assert len(imgs) == 1 and n["imgs"] == [{"f": 0, "img": imgs[0]}] and size(imgs[0]) == (1080, 1920) and px(imgs[0], 540, 960)[0] > 200
    msg = editor.compose([n], LN, {"S4_market.png": png})
    assert f"[quadro solto S4_market.png] mão torta (quadro: {png}) Imagem: {imgs[0]}" in msg and "S4 set" not in msg

if os.path.isdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "videos", RCH, RSLUG)):
    assert post("/api/note_delete", {"ch": RCH, "slug": RSLUG, "id": "nope"})[0] == 404

# lanes from an engine with no "set" on shots and no "n" on beats (an infographic engine) still compose a message
_L = {"shots": [{"id": "c0b01", "type": "TAGS", "t0": 0, "t1": 9}], "beats": [{"id": "c0b01", "t0": 0, "t1": 9, "text": "x"}], "words": [{"w": "In", "t0": 0.3, "t1": 0.4}]}
_m = editor.compose([{"id": "n1", "video": "test_v2.mp4", "t0": 1, "t1": 2, "frame": 30, "text": "fix"}], _L)
assert "c0b01" in _m and '"In"' in _m, _m

# ---- flash check: a 1-3 frame light pop, not a cut and not a bright stretch
F = lambda *runs: [v for v, n in runs for _ in range(n)]
fl = editor.flashes(F((40, 30), (200, 2), (40, 30)), 30)
assert [(f["t"], f["t1"], f["kind"]) for f in fl] == [(1.0, round(32 / 30, 3), "flash")] and fl[0]["text"], fl
assert editor.flashes(F((40, 30), (200, 30)), 30) == []  # a cut to a bright shot: it never comes back down
assert editor.flashes(F((40, 30), (200, 6), (40, 30)), 30) == []  # a bright section of 6 frames is a shot, not a flash
assert editor.flashes(F((40, 30), (90, 2), (40, 30)), 30) == []  # 50 levels: under the threshold
with tempfile.TemporaryDirectory() as d:  # the real ffmpeg pass reads YAVG per frame and finds the same pop
    mp4 = os.path.join(d, "f.mp4")
    ff("-f", "lavfi", "-i", r"nullsrc=s=320x240:r=30:d=2,geq=lum='if(between(N\,30\,31)\,235\,60)':cb=128:cr=128",
       "-f", "lavfi", "-i", "sine=d=2", "-pix_fmt", "yuv420p", "-shortest", mp4)
    got = [i for i in editor.issues(mp4, os.path.join(d, "cache"))["items"] if i["kind"] == "flash"]
    assert len(got) == 1 and abs(got[0]["t"] - 1.0) < 0.05, got

print("EDITOR_OK")
