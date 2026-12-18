"""Every HTTP route of the app, over a real socket, against temp folders and a fake conversation:
never your real channels, Claude or YouTube.  Run: python test_routes.py

It fails when: a route answers another status than the one written here, a route has no request here,
the UI calls a path that has no route, or a route sits in the wrong table (GET / POST / SESSION in routes.py),
or a module imports app (app.py runs as "__main__", so that import would make a second copy of everything).
So a new route needs one `expect(...)` line below.
"""
import glob, inspect, json, os, re, tempfile, threading, time, urllib.error, urllib.request
from urllib.parse import quote
from http.server import ThreadingHTTPServer
import app, config, system, episodes, channels, automation, sessions, routes, pcsetup, youtube, library, brands, routes_brand, updater

# ---------- a sandbox: one channel "demo" with one episode "fox", every file the app writes inside a temp folder
T = tempfile.mkdtemp(prefix="ss_routes_")
config.LOGS = os.path.join(T, "logs"); os.makedirs(config.LOGS)
episodes.LAYOUT, automation.QUEUE, automation.MODES_FILE, sessions.LIMITS, sessions.EPCONV = (os.path.join(config.LOGS, f + ".json") for f in ("layout", "queue", "modes", "limits", "episodes"))
sessions.AGENTS = os.path.join(config.LOGS, "agents.json")
config.PREFS, config.KEYS, config.CHJSON = (os.path.join(T, n) for n in ("prefs.json", "keys.json", "channels.json"))
config.VIDEOS, config.SKILLS, channels.EXPORTS, config.ENTREGAS = (os.path.join(T, n) for n in ("videos", "skills", "exports", "deliveries"))
youtube.FILE = os.path.join(T, "youtube.json")  # no YouTube login: nothing here reaches Google
pcsetup.claude_login = lambda: (False, "")
opened = []; system.open_path = opened.append  # /api/open would open Explorer

C = {"id": "demo", "name": "Demo", "mono": "DM", "about": "", "skill": "demo-video", "cwd": os.path.join(config.VIDEOS, "demo"), "layout": "generic"}
config.CHANNELS[:] = [C]; config.CH.clear(); config.CH["demo"] = C
EP = os.path.join(C["cwd"], "fox"); os.makedirs(os.path.join(EP, "out", "stills"))
SCRIPT = os.path.join(EP, "script_v1.md")
with open(SCRIPT, "w", encoding="utf-8") as f: f.write("## TITLE\nFox\n")
open(os.path.join(EP, "out", "stills", "S1_a.png"), "wb").close()


class Fake:
    """Stands in for the episode's Claude conversation: records what it was asked, runs nothing."""
    ch, ep, key, session_id, running, pending, shells = C, "fox", "demo:fox", None, False, None, {}
    def __init__(self): self.calls = []
    def alive(self): return False
    def attach(self, sid, fork=True): return False
    def __getattr__(self, name): return lambda *a, **k: self.calls.append((name, *a))


fake = Fake()
sessions.conv = lambda ch, ep: fake if ch == "demo" else None
srv = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_port}"
hit, log = set(), []


def expect(status, path, body=None, raw=None):
    """GET path, or POST it with a JSON body (raw: the bytes as they are). Returns the answer, JSON when it is JSON."""
    data = raw if raw is not None else None if body is None else json.dumps(body).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(URL + path, data, {"Content-Type": "application/json"}), timeout=60) as r: code, got = r.status, r.read()
    except urllib.error.HTTPError as e: code, got = e.code, e.read()
    try: got = json.loads(got)
    except ValueError: got = got.decode("utf-8", "replace")
    assert code == status, (path, body, code, got)
    hit.add(("GET" if data is None else "POST", path.split("?")[0])); log.append((path, body, code, got))
    return got


D, Q = {"ch": "demo", "slug": "fox"}, "ch=demo&slug=fox"

# ---------- GET
st = expect(200, "/api/state")
assert [c["id"] for c in st["channels"]] == ["demo"] and len(st["stages"]) == len(config.STAGES) and st["deliveries"] == "deliveries"
sessions.agent_set("demo:fox", "codex", "gpt-5.5")
st = expect(200, "/api/state")
assert st["models"]["demo:fox"] == "codex:gpt-5.5" and st["conversationProviders"]["demo:fox"] == "codex"
assert "demo" not in st["channelProviders"]  # per-chat selection is not a channel-wide change
os.remove(sessions.AGENTS)
assert "lang" in expect(200, "/api/prefs")
storage = expect(200, "/api/storage")
assert os.path.normcase(storage["root"]) == os.path.normcase(config.VIDEOS)
assert os.path.normcase(storage["defaultRoot"]) == os.path.normcase(config.VIDEOS)
assert {t["id"] for t in expect(200, "/api/setup?fresh=1")["tools"]} == {"claude", "login", "ffmpeg", "ytdlp"}
assert isinstance(expect(200, "/api/conversations"), list)
assert "demo" in expect(200, "/api/status")
assert set(expect(200, "/api/limits")) == {"claude", "codex"}  # both plans, each None until seen
assert expect(200, "/api/yt") == {"client": False, "channels": {}, "money": []}
assert expect(200, "/api/yt/uploads") == {}
assert expect(200, "/api/yt/report?ch=demo")["report"] is None
expect(404, "/api/yt/report?ch=nope")
expect(200, "/api/an/video?ch=demo&v=abcdefghijk")
expect(400, "/api/an/video?ch=demo&v=..")
assert expect(200, f"/api/an/episode?{Q}")["saved"] is False
expect(404, "/api/an/episode?ch=demo&slug=nope")
assert expect(200, "/api/yt/overview") == []
expect(404, "/api/yt/analysis?ch=demo&n=x.md")
expect(400, "/api/yt/video?ch=demo&id=bad&pub=2026-01-01")
expect(404, "/api/yt/stats?ch=nope")
assert expect(400, "/yt/callback?code=x&state=y").startswith("YouTube: ")  # plain text, for the browser tab Google sent back
assert expect(200, "/api/queue?ch=demo") == []
expect(400, "/api/yt/outliers?ch=nope&q=cats")
expect(400, "/api/yt/outliers?ch=demo&q=")
expect(404, "/api/task_out?k=demo:fox&id=1")
assert "S1_a.png" in {s["name"] for s in expect(200, f"/api/assets?{Q}")["stills"]["tries"]}
expect(404, "/api/assets?ch=demo&slug=nope")
expect(404, "/api/timeline?ch=nope&slug=fox")
expect(403, "/api/issues?p=" + quote(SCRIPT))  # only an mp4
expect(404, f"/api/yt/retention?{Q}")  # not posted
assert expect(200, "/api/engine_cmd?ch=demo") == {"cmd": None, "slug": None, "code": None, "png": None}
assert expect(200, f"/api/notes?{Q}") == [] and expect(200, f"/api/stills?{Q}") == {}
expect(404, "/api/notes?ch=demo&slug=nope"); expect(404, "/api/stills?ch=nope&slug=fox")
expect(403, "/api/peaks?p=" + quote(os.path.join(T, "prefs.json")))  # outside the channel folders
expect(403, "/api/strip?p=" + quote(os.path.join(T, "prefs.json")))  # outside the channel folders
assert expect(200, "/file?p=" + quote(SCRIPT)).startswith("## TITLE")
expect(404, "/file?p=" + quote(config.PREFS)); expect(404, "/file?p=" + quote(os.path.join(EP, "..", "..", "..", "prefs.json")))
expect(404, "/thumb?p=" + quote(SCRIPT))  # only mp4 and png
expect(404, "/entregas/nope.mp4"); expect(404, "/entregas/..%2F..%2Fprefs.json")
assert 'id="setup"' in expect(200, "/") and "function" in expect(200, "/app.js")  # the UI's own files
expect(404, "/api/nope")

# /events: the page's event stream gets what the bus emits
got = []
def listen():
    with urllib.request.urlopen(URL + "/events", timeout=30) as r:
        while not got:
            line = r.readline().decode()
            if line.startswith("data: ") and json.loads(line[6:]).get("probe"): got.append(line)
th = threading.Thread(target=listen, daemon=True); th.start()
for _ in range(100):
    if got: break
    sessions.bus.emit(False, probe=1); time.sleep(0.05)
assert got, "/events sent nothing"
hit.add(("GET", "/events"))

# ---------- POST: the app itself
assert expect(200, "/api/prefs", {"lang": "en", "bogus": 1}) == {"lang": "en"}
assert os.path.normcase(expect(200, "/api/storage", {"root": config.VIDEOS})["root"]) == os.path.normcase(config.VIDEOS)
expect(404, "/api/channel_storage", {"ch": "nope", "root": config.VIDEOS})
updater.latest_release = lambda timeout=8: updater.VERSION  # no GitHub here: the newest release is this one
u = expect(200, "/api/update?refresh=1")
assert u["version"] == updater.VERSION and u["latest"] is None and not u["auto"] and not u["busy"], u
expect(400, "/api/update", {})  # nothing newer to install
expect(400, "/api/setup/fix", {"step": "nope"})
expect(404, "/api/setup/readme", {"ch": "demo"})
expect(400, "/api/setup/key", {"name": "PATH", "value": "x"})
expect(200, "/api/open", {}); assert opened == [config.ENTREGAS]
expect(200, "/api/open", {**D, "which": "folder"}); assert opened[-1] == EP
expect(404, "/api/reveal", {"p": os.path.join(EP, "nope.mp4")})
expect(200, "/api/layout", {"ch": "demo", "order": ["fox"], "posted": []}); expect(400, "/api/layout", {})
assert json.load(open(episodes.LAYOUT))["demo"] == {"order": ["fox"], "posted": []}
expect(400, "/api/mode", {"ch": "demo", "mode": "bogus"}); expect(400, "/api/mode", {})
assert expect(200, "/api/queue", {"ch": "demo", "add": "a fox"}) == ["a fox"] and expect(200, "/api/queue?ch=demo") == ["a fox"]
expect(400, "/api/queue", {"add": "x"})
expect(400, "/api/engine_import", raw=b"not a zip")
expect(400, "/api/engine_export", {"ch": "nope"})
expect(400, "/api/channel_new", {})
expect(404, "/api/episode_delete", {"ch": "demo", "slug": "nope"})
expect(400, "/api/channel_delete", {"ch": "nope"})
expect(400, "/api/engine_cmd", {**D, "cmd": "nope"}); expect(404, "/api/engine_cmd", {"ch": "demo", "slug": "nope", "cmd": "frame"})

# the Editor tab: notes and stills of one known episode
for p in ("/api/note", "/api/note_frame", "/api/notes_send", "/api/note_delete", "/api/still_rate", "/api/stills_send", "/api/word"):
    expect(404, p, {"ch": "demo", "slug": "nope"}); expect(404, p, {"ch": "nope", "slug": "fox"})
note = expect(200, "/api/note", {**D, "note": {"video": "test_v1.mp4", "t0": 1.5, "text": "too dark"}})
assert note["text"] == "too dark" and note["status"] == "aberta" and expect(200, f"/api/notes?{Q}") == [note]
expect(404, "/api/note", {**D, "note": {"id": "n0", "text": "x"}})
expect(403, "/api/note_frame", {**D, "id": note["id"], "video": SCRIPT})
assert expect(200, "/api/notes_send", {**D, "ids": [note["id"]]}) == {"sent": 1} and "too dark" in fake.calls[-1][1]
expect(200, "/api/note_delete", {**D, "id": note["id"]}); expect(404, "/api/note_delete", {**D, "id": note["id"]})
expect(404, "/api/still_rate", {**D, "name": "../episode.json", "r": "ok"})
assert expect(200, "/api/still_rate", {**D, "name": "S1_a.png", "r": "ok"})["S1_a.png"]["r"] == "ok"
assert expect(200, "/api/stills_send", D) == {"sent": 1} and "S1_a.png" in fake.calls[-1][1]
expect(400, "/api/word", {**D, "old": "a", "w": "a"}); expect(400, "/api/word", {**D, "old": "a", "w": "b", "t0": "x"})

# the script page
expect(400, "/api/script_save", {"ch": "demo", "ep": "fox", "base": SCRIPT, "text": " "})
expect(400, "/api/script_save", {"ch": "demo", "ep": "fox", "base": os.path.join(EP, "episode.json"), "text": "x"})
new = expect(200, "/api/script_save", {"ch": "demo", "ep": "fox", "base": SCRIPT, "text": "## TITLE\nFox two\n"})["file"]
assert os.path.basename(new) == "script_v2.md" and open(new).read() == "## TITLE\nFox two\n" and "script_v2.md" in fake.calls[-1][1]

# YouTube and the analyses, without a login
expect(400, "/api/yt/report", {}); expect(400, "/api/an/video", {"ch": "demo", "v": ".."})
expect(200, "/api/an/todo", {**D, "items": [{"do": "hook", "done": True}], "from": "x"}); expect(400, "/api/an/todo", D)
assert expect(200, f"/api/an/episode?{Q}")["todo"]["items"] == [{"do": "hook", "why": "", "done": True}]
expect(404, "/api/yt/analysis_delete", {"ch": "demo", "n": "x.md"}); expect(400, "/api/yt/analysis_delete", {})
expect(400, "/api/yt/client", {"text": "not json"}); expect(400, "/api/yt/connect", {})
assert expect(200, "/api/yt/forget", {}) == {"client": False, "channels": {}, "money": []}
expect(400, "/api/yt/link", {**D, "url": "not a link"}); expect(404, "/api/yt/link", {"ch": "demo", "slug": "nope"})
assert expect(200, "/api/yt/link", {**D, "url": "https://youtu.be/abcdefghijk"}) == {"id": "abcdefghijk"}
assert expect(200, f"/api/an/episode?{Q}")["vid"] == "abcdefghijk"
expect(400, "/api/yt/upload", D); expect(404, "/api/yt/upload", {"ch": "demo", "slug": "nope"})  # fox is not delivered
expect(400, "/api/yt/pick", {})

# ---------- POST to the episode's conversation
E = {"ch": "demo", "ep": "fox"}
said = lambda: fake.calls[-1]
assert expect(200, "/api/say", {**E, "text": "hi"}) == {"ok": True} and said() == ("say", "hi")
expect(200, "/api/perm", {**E, "rid": "r1", "allow": True}); assert said() == ("answer", "r1", True, None)
expect(200, "/api/interrupt", E); assert said() == ("interrupt",)
expect(200, "/api/stop_agent", {**E, "id": "a1"}); assert said() == ("stop_agent", "a1")
expect(200, "/api/model", {**E, "model": "opus"}); assert said() == ("set_model", "opus")
expect(200, "/api/effort", {**E, "effort": "high"}); assert said() == ("set_effort", "high")
n = len(fake.calls); expect(200, "/api/episode", E); assert len(fake.calls) == n
assert expect(200, "/api/new_episode", E) == {"kept": False}
expect(200, "/api/reset", E); assert said() == ("reset",)
expect(404, "/api/attach", {**E, "id": "nope"}); expect(404, "/api/task_open", {**E, "id": "nope"})
expect(400, "/api/terminal", {**E, "text": "rm -rf"}); expect(200, "/api/terminal", {**E, "text": "/compact now"}); assert said() == ("terminal", "/compact now")
expect(400, "/api/approve", {**E, "slug": "fox", "stage": "voice"})  # not a gate
expect(200, "/api/approve", {**E, "slug": "fox", "stage": "script"}); assert said()[0] == "say" and "fox" in said()[1]
assert episodes.status(C, "fox", EP)["next"] != "script"
expect(400, "/api/say", {"ch": "nope", "text": "hi"}); expect(404, "/api/nope", E)

# ---------- simple mode: a brand, one video, its project, uploads, media, export, store, library, providers
os.environ.pop("FREESOUND_API_KEY", None); os.environ.pop("ELEVENLABS_API_KEY", None)
library.music_pack = lambda *a, **k: 0  # a new brand fetches the free music pack: not in a test
routes_brand.EXPORT.clear()
assert expect(200, "/api/brands")["brands"] == []
expect(400, "/api/brand_new", {"name": ""}); expect(400, "/api/brand_new", {"name": "a/b"})
B = expect(200, "/api/brand_new", {"name": "Padaria Sol", "handle": "padaria.sol", "kit": {"colors": ["#123456", "red"], "font": "Comic"}})
BID = B["id"]; assert B["kit"]["colors"] == ["#123456"] and B["kit"]["font"] == "Montserrat" and B["kit"]["handle"] == "@padaria.sol"
expect(409, "/api/brand_new", {"name": "padaria sol"})
assert expect(200, "/api/brand_save", {"ch": BID, "kit": {"tone": "alegre"}})["kit"]["tone"] == "alegre"
assert expect(200, "/api/brand_save", {"ch": BID, "kit": {"voice": {"id": "EXAVITQu4vr4xnSDxMaL", "name": "Sarah", "x": 1}}})["kit"]["voice"] == {"id": "EXAVITQu4vr4xnSDxMaL", "name": "Sarah"}
assert "voice" not in expect(200, "/api/brand_save", {"ch": BID, "kit": {"voice": {"id": "../x"}}})["kit"]
assert "Falta a chave" in expect(400, "/api/voices")["error"]
expect(404, "/api/brand_save", {"ch": "demo", "kit": {}})  # a channel, not a brand
expect(400, "/api/brand_save", {"ch": BID, "kit": "x"})
expect(400, "/api/brand_scan", {"url": "oi tudo bem"}); expect(400, "/api/brand_scan", {"url": "http://127.0.0.1:1/"})  # never a private address
expect(400, "/api/brand_scan", {"urls": ["http://127.0.0.1:1/", "http://192.168.0.1/"]}); expect(400, "/api/brand_scan", {"urls": []})
PNG = bytes([137, 80, 78, 71, 13, 10, 26, 10]) + b"0" * 64
up = lambda q, data=PNG: expect(*q[:1], f"/api/brand/upload?ch={BID}&{q[1]}", raw=data)
assert up((200, "role=logo&name=meu%20logo.png"))["kit"]["logo"] == "logo.png"
assert up((200, "name=../../p%C3%A3o.jpg"))["rel"] == "media/p_o.jpg"  # no way out of media/
up((400, "name=x.html")); up((400, "role=logo&name=x.mp3")); expect(404, "/api/brand/upload?ch=demo&name=x.png", raw=PNG)
expect(400, "/api/brand_from", {"sources": []}); expect(400, "/api/brand_from", {"sources": [os.path.join(T, "nope")]})
SRC = os.path.join(T, "Loja Sol"); os.makedirs(os.path.join(SRC, "fotos"))  # Nova marca from a folder: its photos, logo* as the logo
for n in ("fotos/vitrine.jpg", "Logo Sol.png", "nota.txt"): open(os.path.join(SRC, n), "wb").write(PNG)
sessions.conv = lambda ch, ep: fake if ch == "demo" or (ch, ep) == ("loja_sol", "_marca") else None  # the new brand's own chat
F = expect(200, "/api/brand_from", {"sources": [SRC, ""]})
assert F["name"] == "Loja Sol" and F["kit"]["logo"] == "logo.png" and [m["name"] for m in F["media"]] == ["vitrine.jpg"], F
assert said()[0] == "say" and SRC in said()[1] and "copiou 2 arquivos" in said()[1], said()
assert expect(200, "/api/brand_from", {"sources": [SRC]})["name"] == "Loja Sol 2"  # the name is taken: the next one
expect(400, "/api/video_new", {"ch": BID, "brief": {"topic": "x"}}); expect(404, "/api/video_new", {"ch": "demo", "brief": {"topic": "promo"}})
V = expect(200, "/api/video_new", {"ch": BID, "brief": {"topic": "Promoção de sábado", "media": ["media/p_o.jpg", "../brand.json"]}})["slug"]
VQ = f"ch={BID}&slug={V}"
P = expect(200, f"/api/project?{VQ}"); MB = P["base"]; assert MB == f"/media/{brands.MEDIA_KEY}/{BID}/{V}/" and P["undo"] == 0
expect(404, f"/api/project?ch={BID}&slug=..")
assert expect(200, MB + "media/p_o.jpg") and expect(200, MB + "media/marca_logo.png")
expect(404, f"/media/{BID}/{V}/media/p_o.jpg"); expect(404, f"/media/wrongkey/{BID}/{V}/media/p_o.jpg")  # only with this run's key
for bad in ("brief.json/../../x", "..%2f_marca/brand.json", "media/../../_marca/brand.json"):
    expect(404, MB + bad)
os.makedirs(os.path.join(config.VIDEOS, BID, V, "scenes")); open(os.path.join(config.VIDEOS, BID, V, "media", "x.html"), "w").close()
expect(404, MB + "media/x.html")  # html only from scenes/
open(os.path.join(config.VIDEOS, BID, V, "scenes", "s.html"), "w").write("<p>scene</p>")
def heads(path, site=None):
    req = urllib.request.Request(URL + path, headers={"Sec-Fetch-Site": site} if site else {})
    try:
        with urllib.request.urlopen(req, timeout=10) as r: return r.status, r.headers
    except urllib.error.HTTPError as e: return e.code, e.headers
code, hd = heads(MB + "scenes/s.html")  # Claude's HTML runs sandboxed: an opaque origin, no reach into the app
assert code == 200 and hd["Content-Security-Policy"] == "sandbox allow-scripts" and hd["Access-Control-Allow-Origin"] == "null"
assert heads(MB + "media/p_o.jpg", "cross-site")[0] == 200  # the sandboxed scene's own loads look cross-site: the key lets them in
assert heads(f"/media/nokey/{BID}/{V}/media/p_o.jpg", "cross-site")[0] == 403 and heads("/api/state", "cross-site")[0] == 403
assert heads("/player/scene.js", "cross-site")[0] == 200  # every scene loads the bridge from its opaque origin (a 403 left 3D scenes blank)
assert "</script" not in open(os.path.join(config.UI, "player", "scene.js"), encoding="utf-8").read().lower()  # safe to inline in a <script>
add = {"track": "base", "clip": {"type": "image", "src": "media/p_o.jpg", "at": 0, "dur": 3}}
P = expect(200, "/api/project_edit", {"ch": BID, "slug": V, "add": add}); assert P["undo"] == 1
cid = P["project"]["tracks"][0]["clips"][0]["id"]
expect(400, "/api/project_edit", {"ch": BID, "slug": V, "changes": {cid: {"src": "../../_marca/brand.json"}}})
expect(400, "/api/project_edit", {"ch": BID, "slug": V, "changes": {"nope": {"dur": 2}}})
expect(400, "/api/project_edit", {"ch": BID, "slug": V, "add": {"track": "base", "clip": "x"}})  # malformed: 400, not 500
# split = shorten one clip and add its second half; move to another track = remove plus add with the same id
half = {"track": "base", "clip": {"type": "image", "src": "media/p_o.jpg", "at": 1.5, "dur": 1.5}}
P = expect(200, "/api/project_edit", {"ch": BID, "slug": V, "changes": {cid: {"dur": 1.5}}, "add": [half]})
assert [c["dur"] for c in P["project"]["tracks"][0]["clips"]] == [1.5, 1.5] and P["undo"] == 2
P = expect(200, "/api/project_edit", {"ch": BID, "slug": V, "newtrack": {"kind": "visual"}, "add": [{**half, "track": "new"}]})
nt = P["project"]["tracks"][-1]["id"]; assert nt == "visual1" and len(P["project"]["tracks"][-1]["clips"]) == 1
P = expect(200, "/api/project_undo", {"ch": BID, "slug": V})
P = expect(200, "/api/project_edit", {"ch": BID, "slug": V, "newtrack": {"kind": "visual"}})
assert P["project"]["tracks"][-1]["id"] == nt
moved = {**P["project"]["tracks"][0]["clips"][0]}; moved.pop("type", None)
P = expect(200, "/api/project_edit", {"ch": BID, "slug": V, "remove": [cid], "add": [{"track": nt, "clip": {**moved, "type": "image"}}]})
assert [c["id"] for c in P["project"]["tracks"][-1]["clips"]] == [cid] and cid not in [c["id"] for c in P["project"]["tracks"][0]["clips"]]
P = expect(200, "/api/project_edit", {"ch": BID, "slug": V, "tracks": {nt: {"hidden": True}}})
assert P["project"]["tracks"][-1].get("hidden") is True
expect(400, "/api/project_edit", {"ch": BID, "slug": V, "tracks": {nt: {"locked": True}}})
expect(400, "/api/project_edit", {"ch": BID, "slug": V, "tracks": {"nope": {"hidden": True}}})
expect(400, "/api/project_edit", {"ch": BID, "slug": V, "remove": ["nope"]})
for _ in range(4): expect(200, "/api/project_undo", {"ch": BID, "slug": V})
info = expect(200, "/api/media_info", {"ch": BID, "slug": V, "rel": "media/p_o.jpg"})
assert info["strip"] is None and info["peaks"] == [] and info["dur"] is None
expect(404, "/api/media_info", {"ch": BID, "slug": V, "rel": "../brand.json"})
expect(404, "/api/media_info", {"ch": BID, "slug": V, "rel": "media/none.mp4"})
assert expect(200, "/api/project_undo", {"ch": BID, "slug": V})["redo"] == 5
expect(404, "/api/project_undo", {"ch": BID, "slug": "nope"})
VD = brands.video_dir(config.CH[BID], V)
try: brands.copy_music(VD, os.path.join(T, "x.mp3")); raise AssertionError("a file outside the library")
except ValueError: pass
calls = []  # the narration: ElevenLabs is faked; the same text twice is refused (paid)
brands._eleven = lambda path, body=None: calls.append(path) or {"audio_base64": "SUQz", "alignment": {
    "characters": list("Oi, pão!"), "character_start_times_seconds": [i / 10 for i in range(8)], "character_end_times_seconds": [i / 10 + .1 for i in range(8)]}}
brands._eleven = (lambda f: lambda path, body=None: {"voices": [{"voice_id": "v1", "name": "Ana", "preview_url": "https://x/p.mp3", "labels": {"gender": "female"}}]}
                  if path == "/voices" else f(path, body))(brands._eleven)
assert expect(200, "/api/voices")["voices"][0] == {"id": "v1", "name": "Ana", "preview": "https://x/p.mp3", "gender": "female", "age": None, "accent": None, "use_case": None, "description": None}
try: brands.cutout(VD, os.path.join(T, "fora.png")); raise AssertionError("a photo outside the brand")
except ValueError: pass
open(os.path.join(VD, "voice.txt"), "w", encoding="utf-8").write("Oi, pão!")
vo = brands.voice(VD, "EXAVITQu4vr4xnSDxMaL")
assert vo == {"src": "media/voz_1.mp3", "dur": 0.8, "words": "media/words.json"}, vo
assert json.load(open(os.path.join(VD, "media", "words.json"), encoding="utf-8")) == [{"w": "Oi,", "t0": 0.0, "t1": 0.3}, {"w": "pão!", "t0": 0.4, "t1": 0.8}]
try: brands.voice(VD, "EXAVITQu4vr4xnSDxMaL"); raise AssertionError("paid twice")
except ValueError: assert len(calls) == 1
assert expect(200, "/api/export") == []
expect(200, "/api/export", {"ch": BID, "slug": V})  # nothing on the timeline: the job ends with an error, the app stays up
for _ in range(100):
    if expect(200, "/api/export")[0]["stage"] == "error": break
    time.sleep(0.1)
X = expect(200, "/api/export"); assert len(X) == 1 and X[0]["stage"] == "error" and X[0]["ch"] == BID and X[0]["title"], X
expect(200, "/api/export_seen", {"ch": BID, "slug": V}); assert expect(200, "/api/export") == []  # closed: no card after a reload
expect(400, "/api/share", {"ch": BID, "slug": V, "name": "video_v1.mp4"}); expect(404, "/api/share", {"ch": BID, "slug": "x"})
expect(200, "/api/share_stop", {})
assert expect(200, f"/api/store?ch={BID}")["installed"] == {}
expect(400, "/api/store_install", {"ch": BID, "id": "nope"}); expect(400, "/api/store_install", {"id": "promo-video"})
expect(400, "/api/store_remove", {"ch": BID, "id": "promo-video"})
lib = os.path.join(config.LOGS, "library"); os.makedirs(lib, exist_ok=True)
open(os.path.join(lib, "song.mp3"), "wb").write(b"ID3" + b"0" * 64)
library.set_meta(os.path.join(lib, "song.mp3"), {"kind": "music", "license": "CC BY 4.0", "credit": "Song by Ana (CC BY 4.0)"})
M = expect(200, "/api/project_music", {"ch": BID, "slug": V, "path": os.path.join(lib, "song.mp3")})
mus = [c for t in M["project"]["tracks"] for c in t["clips"] if c["type"] == "audio"]
assert [(c["src"], c["credit"]) for c in mus] == [("media/song.mp3", "Song by Ana (CC BY 4.0)")] and mus[0]["id"].startswith("u") and "Song by Ana" in M["post"]
expect(400, "/api/project_music", {"ch": BID, "slug": V, "path": SCRIPT}); expect(404, "/api/project_music", {"ch": BID, "slug": "x", "path": ""})
open(os.path.join(lib, "two.mp3"), "wb").write(b"ID3" + b"1" * 64)
expect(400, "/api/project_music", {"ch": BID, "slug": V, "path": os.path.join(lib, "two.mp3")})  # no license: a business may not post it
assert [i["name"] for i in expect(200, "/api/library?kind=music&cleared=1")["items"]] == ["song.mp3"]
library.set_meta(os.path.join(lib, "two.mp3"), {"license": "CC0"})
M = expect(200, "/api/project_music", {"ch": BID, "slug": V, "path": os.path.join(lib, "two.mp3")})  # a second pick replaces the music, never adds a 2nd track
assert [c["src"] for t in M["project"]["tracks"] for c in t["clips"] if c["type"] == "audio"] == ["media/two.mp3"] and M["post"].count("Song by Ana") == 1
assert isinstance(expect(200, "/api/library?q=whoosh&limit=x")["items"], list)
expect(400, "/api/library_meta", {"path": SCRIPT, "meta": {}}); expect(400, "/api/library_fetch", {"q": "rain"})  # no key: nothing leaves the PC
assert "claude" in expect(200, "/api/providers")["providers"]
expect(400, "/api/provider", {"ch": BID, "provider": "nope"}); expect(400, "/api/provider", {"provider": "claude"})
assert expect(200, "/api/provider", {"ch": BID, "provider": "claude"})["provider"] == "claude"
assert expect(200, f"/api/connectors?ch={BID}")["connectors"]; expect(400, "/api/connectors?ch=nope")
expect(400, "/api/connectors", {"ch": BID, "id": "nope", "on": True}); expect(400, "/api/connectors", {"id": "playwright"})
# notes on a brand video: the channel note routes, the frame drawn from the layers, the clips and texts as context
sessions.conv = lambda ch, ep: fake if ch in ("demo", BID) else None
expect(200, "/api/project_edit", {"ch": BID, "slug": V, "newtrack": {"kind": "overlay"}, "add": [
    {"track": "new", "clip": {"type": "text", "text": "Só sábado", "at": 0, "dur": 3}}, {"track": "base", "clip": {"type": "image", "src": "media/p_o.jpg", "at": 0, "dur": 3}}]})
bn = expect(200, "/api/note", {"ch": BID, "slug": V, "note": {"video": "project.json", "t0": 1, "frame": 30, "text": "logo maior"}})
expect(403, "/api/note_frame", {"ch": BID, "slug": V, "id": bn["id"], "video": SCRIPT, "t": 1})
expect(400, "/api/note_frame", {"ch": BID, "slug": V, "id": bn["id"], "video": "project.json", "t": "x"})
img = expect(200, "/api/note_frame", {"ch": BID, "slug": V, "id": bn["id"], "video": "project.json", "t": 1, "frames": [30]})["imgs"]
assert len(img) == 1 and os.path.isfile(img[0]) and expect(200, f"/api/notes?{VQ}")[0]["img"] == img[0]
assert expect(200, "/api/notes_send", {"ch": BID, "slug": V}) == {"sent": 1}
assert all(w in fake.calls[-1][1] for w in ("logo maior", "Só sábado", "p_o.jpg", "1.00 s"))
assert expect(200, "/api/brands")["brands"][0]["videos"][0]["slug"] == V

# ---------- the route tables
want = {("GET", p) for p in routes.GET} | {("POST", p) for p in (*routes.POST, *routes.SESSION, "/api/engine_import", "/api/brand/upload")}
assert not want - hit, f"routes without a request in test_routes.py: {sorted(want - hit)}"
assert not set(routes.POST) & set(routes.SESSION), "a path in POST hides the same path in SESSION"
for table, n in ((routes.GET, 2), (routes.POST, 3), (routes.SESSION, 2)):  # fn(h, q) / fn(h, body, c) / fn(body, s)
    for p, fn in table.items(): assert len(inspect.signature(fn).parameters) == n, f"{p}: {fn.__name__} is in the wrong table"
known = set(routes.GET) | set(routes.POST) | set(routes.SESSION) | {"/api/engine_import", "/api/brand/upload"}
ui = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui")
for f in glob.glob(os.path.join(ui, "*.js")):
    for p in set(re.findall(r"""['"`](/api/[a-z_/]+|/file|/thumb|/events)(?=['"`?])""", open(f, encoding="utf-8").read())):
        assert p in known, f"{os.path.basename(f)} calls {p}, which has no route in routes.py"
for f in glob.glob(os.path.join(os.path.dirname(ui), "*.py")):
    if not re.match(r"(test_\w+|check)\.py$", os.path.basename(f)):
        assert not re.search(r"^\s*(import|from)\s+app\b", open(f, encoding="utf-8").read(), re.M), f"{os.path.basename(f)} imports app"
print(f"ROUTES_OK {len(want)} routes, {len(log)} requests")
