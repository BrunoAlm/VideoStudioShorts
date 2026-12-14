"""Sound library: index, search, metadata guard, credits and the Freesound calls, in temp folders with a fake network.
Run: python test_library.py"""
import io, json, os, shutil, tempfile
from urllib.parse import parse_qs, urlsplit
import config, library as L

T = tempfile.mkdtemp(prefix="ss_lib_")
config.SFX, config.LOGS = os.path.join(T, "SFX"), os.path.join(T, "logs")
BRAND = {"id": "loja", "kind": "brand", "cwd": os.path.join(T, "videos", "loja")}
config.CHANNELS[:] = [BRAND, {"id": "other", "cwd": os.path.join(T, "videos", "other")}]
L.probe = lambda p: 1.5  # no ffprobe needed here


def touch(*parts):
    p = os.path.join(*parts); os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f: f.write(b"x")
    return p


whoosh = touch(config.SFX, "fast-whoosh.mp3")
bell = touch(config.SFX, "sinos", "Canção do Sino.wav")
song = touch(BRAND["cwd"], "media", "music", "verao.mp3")
touch(config.SFX, "notes.txt"); touch(T, "videos", "other", "media", "music", "x.mp3")  # not audio / not a brand

# ---------- roots: SFX, our downloads (created), brand music only
rs = L.roots()
assert rs == [config.SFX, os.path.join(config.LOGS, "library"), os.path.join(BRAND["cwd"], "media", "music")], rs

# ---------- set_meta + index round trip; search by tag, by accent-free word, by kind
e = L.set_meta(whoosh, {"kind": "sfx", "tags": ["Transição", "rápido"], "credit": "Whoosh by Ana, CC0", "evil": "x"})
assert e == {"kind": "sfx", "tags": ["Transição", "rápido"], "credit": "Whoosh by Ana, CC0"}, e
with open(os.path.join(config.SFX, "library.json"), encoding="utf-8") as f: assert json.load(f)["fast-whoosh.mp3"]["tags"] == ["Transição", "rápido"]
L.set_meta(song, {"kind": "music", "credit": "Verão by Zé, CC BY 4.0"})
assert [r["name"] for r in L.search("transicao")] == ["fast-whoosh.mp3"]  # tag, without the accent
assert [r["name"] for r in L.search("CANCAO sino")] == ["Canção do Sino.wav"]  # file name, accents and case folded
assert [r["name"] for r in L.search("", "music")] == ["verao.mp3"]
r = L.search("whoosh")[0]
assert r["dur"] == 1.5 and r["url"].startswith("/file?p=") and r["credit"] == "Whoosh by Ana, CC0" and r["kind"] == "sfx"
assert len(L.search("")) == 3

# ---------- cleared: what a business may post (the simple mode lists and accepts only these)
for lic, credit, ok in [("CC0", "", True), ("Creative Commons 0", "", True), ("Public Domain", "", True),
                        ("CC BY 4.0", "Song by Ana", True), ("CC BY 4.0", "", False), ("CC-BY-SA 3.0", "x", True),
                        ("CC BY-NC 4.0", "x", False), ("CC BY-ND", "x", False), ("", "", False), ("All rights reserved", "", False)]:
    assert L.cleared(lic, whoosh, credit) is ok, (lic, credit)
assert L.cleared("", song)  # the brand's own upload
assert [r["name"] for r in L.search("", "", 50, True)] == ["verao.mp3"]  # whoosh has a credit but no license
L.set_meta(whoosh, {"license": "CC0"})
assert sorted(r["name"] for r in L.search("", "", 50, True)) == ["fast-whoosh.mp3", "verao.mp3"]
assert L.meta(whoosh)["license"] == "CC0"

# ---------- set_meta refuses anything outside the roots, a non-audio file and a bad kind
for bad in (os.path.join(T, "videos", "other", "media", "music", "x.mp3"), os.path.join(config.SFX, "notes.txt"),
            os.path.join(config.SFX, "..", "SFX", "..", "videos", "other", "media", "music", "x.mp3"), os.path.join(config.SFX, "missing.mp3")):
    try: L.set_meta(bad, {"tags": ["x"]})
    except ValueError: pass
    else: raise AssertionError(bad)
try: L.set_meta(bell, {"kind": "video"})
except ValueError: pass
else: raise AssertionError("bad kind")

# ---------- credits: unique, in order, files with no credit or outside the library skipped
assert L.credits([whoosh, song, whoosh, bell, "C:/nowhere.mp3"]) == ["Whoosh by Ana, CC0", "Verão by Zé, CC BY 4.0"]

# ---------- Freesound: CC0 filter in the query, key in the header and never in the URL, licence re-checked
KEY = "sekret123"
reqs = []
SOUND = {"id": 42, "name": "Door Slam!", "duration": 2.0, "license": "Creative Commons 0", "username": "bob",
         "previews": {"preview-hq-mp3": "https://cdn.freesound.org/previews/0/42-hq.mp3"}, "tags": ["door"]}
def fake(req, timeout=None):
    reqs.append(req); u = req.full_url
    if "/search/" in u: return io.BytesIO(json.dumps({"results": [SOUND, {"id": "bad"}]}).encode())
    if "/sounds/42/" in u: return io.BytesIO(json.dumps(SOUND).encode())
    if u.endswith("42-hq.mp3"): return io.BytesIO(b"ID3mp3")
    raise AssertionError(u)
res = L.freesound("porta", KEY, fetch=fake)
assert [s["id"] for s in res] == [42] and res[0]["preview"].endswith("42-hq.mp3")
u = urlsplit(reqs[0].full_url); qs = parse_qs(u.query)
assert u.scheme == "https" and u.hostname == "freesound.org" and u.path == "/apiv2/search/", u
assert qs["filter"] == ['license:"Creative Commons 0"'] and qs["query"] == ["porta"]
assert KEY not in reqs[0].full_url and reqs[0].get_header("Authorization") == "Token " + KEY
got = L.freesound_get({"id": 42, "license": "lie"}, KEY, fetch=fake)
assert got["license"] == "CC0" and got["credit"] == "Door Slam! by bob (freesound.org/s/42), CC0", got
assert os.path.basename(got["path"]) == "42_door_slam.mp3" and open(got["path"], "rb").read() == b"ID3mp3"
assert reqs[-1].get_header("Authorization") is None  # the preview CDN does not get the key
assert L.credits([got["path"]]) == [got["credit"]] and L.search("door")[0]["license"] == "CC0"
SOUND["license"] = "Attribution"
try: L.freesound_get({"id": 42}, KEY, fetch=fake)
except ValueError: pass
else: raise AssertionError("non-CC0 downloaded")
SOUND["license"] = "Creative Commons 0"; SOUND["previews"]["preview-hq-mp3"] = "https://evil.example/x.mp3"
try: L.freesound_get({"id": 42}, KEY, fetch=fake)
except ValueError: pass
else: raise AssertionError("preview from another host")
for bad in ({"id": "42/../x"}, {"id": -1}, None):
    try: L.freesound_get(bad, KEY, fetch=fake)
    except ValueError: pass
    else: raise AssertionError(bad)

# the free music pack: downloaded once, indexed with its CC BY credit, so a business may post it
import io, contextlib
asked = []
def pack_fetch(url, timeout=None):
    asked.append(url)
    if "Hyperfun" in url: raise OSError("offline")
    return contextlib.closing(io.BytesIO(b"ID3 mp3"))
L.PACK = {"Carefree": "alegre happy", "Hyperfun": "animada"}
assert L.music_pack(fetch=pack_fetch) == 1 and len(asked) == 2
got = L.search("alegre", "music", only_cleared=True)
assert [x["name"] for x in got] == ["Carefree.mp3"] and "Kevin MacLeod" in got[0]["credit"] and got[0]["license"] == "CC BY 4.0", got
assert L.music_pack(fetch=pack_fetch) == 0 and len(asked) == 3  # only the missing one is asked again

shutil.rmtree(T, ignore_errors=True)
print("test_library OK")
