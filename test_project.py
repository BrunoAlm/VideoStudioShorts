"""project.py: load, validation, hand edits that survive Claude, undo. Run: python test_project.py"""
import json, os, tempfile
import project

PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")


def folder():
    d = tempfile.mkdtemp()
    os.makedirs(os.path.join(d, "media"))
    with open(os.path.join(d, "media", "pao.png"), "wb") as f: f.write(PNG)
    with open(os.path.join(d, "words.json"), "w") as f: json.dump([{"w": "Pão", "t0": 0, "t1": 0.4}], f)
    return d


def write(d, p):
    with open(os.path.join(d, "project.json"), "w", encoding="utf-8") as f: json.dump(p, f)


SAMPLE = {"format": "reels", "brand": {"name": "Padaria Sol", "colors": ["#F28C28", "nope"]},
          "tracks": [{"id": "base", "kind": "visual", "clips": [{"id": "c1", "type": "image", "src": "media/pao.png", "at": 0, "dur": 4, "move": "zoom-in"}]},
                     {"id": "texto", "kind": "overlay", "clips": [{"id": "t1", "type": "block", "block": "hook", "at": 0, "dur": 2.5, "text": "Pão quentinho"},
                                                                  {"id": "t2", "type": "block", "block": "price", "at": 3, "dur": 4, "was": "R$ 15", "now": "R$ 9,90", "evil": "<script>"}]}],
          "captions": {"src": "words.json"}}


def test_sample_loads():
    d = folder(); write(d, SAMPLE)
    p, errors = project.load(d)
    assert errors == [], errors
    assert p["size"] == [1080, 1920] and p["duration"] == 7
    assert p["brand"]["colors"] == ["#F28C28"]
    assert "evil" not in project.clips(p)["t2"]
    assert p["captions"]["words"][0]["w"] == "Pão"


def test_paths_outside_refused():
    d = folder()
    for bad in ["../x.png", "C:\\x.png", "/etc/passwd", "media/../../x.png", "\\\\server\\x.png"]:
        write(d, {"tracks": [{"id": "b", "clips": [{"id": "c", "type": "image", "src": bad, "at": 0, "dur": 1}]}]})
        p, errors = project.load(d)
        assert project.clips(p) == {} and errors, bad
    write(d, {"tracks": [{"id": "b", "clips": [{"id": "c", "type": "video", "src": "media/pao.png", "at": 0, "dur": 1}]}]})
    assert project.clips(project.load(d)[0]) == {}  # wrong kind for the extension


def test_numbers_clamped_and_unknowns():
    d = folder()
    write(d, {"format": "tiktok9000", "tracks": [{"id": "b", "clips": [
        {"id": "a", "type": "audio", "at": -5, "dur": 0, "volume": 5},
        {"id": "x", "type": "block", "block": "explode", "at": 0, "dur": 1},
        {"id": "y", "type": "text", "at": "nan", "dur": 1e9, "text": "oi", "color": "red"}]}]})
    p, errors = project.load(d)
    c = project.clips(p)
    assert p["format"] == "reels" and any("formato" in e for e in errors)
    assert "a" not in c or c["a"]["dur"] == 0.1  # audio without src stays (src optional) but clamped
    assert "x" not in c and any("bloco" in e for e in errors)
    assert c["y"]["at"] == 0 and c["y"]["dur"] == project.MAX_DUR and "color" not in c["y"]
    assert "volume" not in c.get("a", {}) or c["a"]["volume"] == 1  # 1 at most: the live player cannot play louder
    os.makedirs(os.path.join(d, "scenes"), exist_ok=True)
    for f in ("media/x.html", "scenes/s.html"): open(os.path.join(d, f), "w").close()
    write(d, {"tracks": [{"id": "b", "clips": [{"id": "s", "type": "scene", "src": "media/x.html", "at": 0, "dur": 1},
                                                {"id": "ok", "type": "scene", "src": "scenes/s.html", "at": 0, "dur": 1}]}]})
    p, errors = project.load(d)
    assert set(project.clips(p)) == {"ok"} and any("scenes/" in e for e in errors)  # the app serves HTML only from scenes/


def test_edit_survives_claude_rewrite():
    d = folder(); write(d, SAMPLE)
    project.edit(d, {"t1": {"text": "Pão quente às 7h!"}})
    rewritten = json.loads(json.dumps(SAMPLE)); rewritten["tracks"][1]["clips"][0]["dur"] = 3
    write(d, rewritten)  # Claude rewrites the whole file
    c = project.clips(project.load(d)[0])
    assert c["t1"]["text"] == "Pão quente às 7h!" and c["t1"]["dur"] == 3


def test_edit_rejects_unknown():
    d = folder(); write(d, SAMPLE)
    for bad, exc in [({"nope": {"text": "x"}}, KeyError), ({"t1": {"type": "video"}}, ValueError)]:
        try: project.edit(d, bad); assert False
        except exc: pass
    try: project.edit(d, fmt="cinema"); assert False
    except ValueError: pass


def test_undo_redo_and_add():
    d = folder(); write(d, SAMPLE)
    project.edit(d, {"t1": {"text": "A"}})
    project.edit(d, {"t1": {"text": "B"}})
    assert project.clips(project.undo(d)[0])["t1"]["text"] == "A"
    assert project.clips(project.undo(d, redo=True)[0])["t1"]["text"] == "B"
    p, _ = project.edit(d, add={"track": "texto", "clip": {"id": "n1", "type": "text", "text": "Novo", "at": 1, "dur": 2}})
    assert project.clips(p)["n1"]["text"] == "Novo"
    try: project.edit(d, add={"track": "texto", "clip": {"id": "n2", "type": "image", "src": "../x.png", "at": 0, "dur": 1}}); assert False
    except ValueError: pass
    p, _ = project.edit(d, fmt="feed")
    assert p["size"] == [1080, 1350]
    assert project.undo(d)[0]["format"] == "reels"


def test_new_never_replaces():
    d = folder()
    project.new(d, "square", {"name": "Loja", "secret": 1})
    p, errors = project.load(d)
    assert p["format"] == "square" and p["brand"]["name"] == "Loja" and errors == []
    write(d, SAMPLE)
    assert project.new(d, "feed")["format"] == "reels"


def test_safe_box():
    assert project.safe_box("shorts") == (60, 240, 960, 1540)
    assert project.safe_box("shorts", y=800)[2] == 880


def test_long_and_dragged():
    d = folder(); write(d, SAMPLE)
    p, _ = project.load(d)
    cid = next(c["id"] for t in p["tracks"] for c in t["clips"] if c["type"] in ("text", "block"))
    p, _ = project.edit(d, {cid: {"y": 7}})
    assert next(c for t in p["tracks"] for c in t["clips"] if c["id"] == cid)["y"] == 1  # clamped inside the safe area
    p, _ = project.edit(d, {cid: {"at": 3000, "dur": 500}})
    assert p["duration"] > 600 and project.MAX_DUR >= 3600  # an hour-long brand video is fine


def test_filmstrip_and_peaks():
    import shutil, subprocess, strips
    if not shutil.which("ffmpeg"): return
    d = folder()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=160x90:d=2:r=10", "-f", "lavfi", "-i", "sine=f=440:d=2",
                    "-shortest", "-pix_fmt", "yuv420p", os.path.join(d, "media", "v.mp4")], check=True)
    rel = strips.strip(d, "media/v.mp4")
    assert rel and rel.startswith(".cache/") and os.path.getsize(os.path.join(d, rel)) > 0
    pk = strips.peaks(d, "media/v.mp4")
    assert 35 <= len(pk) <= 45 and max(pk) == 1 and strips.peaks(d, "media/v.mp4") == pk  # second call from the cache
    assert strips.strip(d, "../v.mp4") is None and strips.peaks(d, "media/none.mp3") == []


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"): fn()
    print("ok")
