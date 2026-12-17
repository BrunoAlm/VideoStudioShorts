"""Engine pack import (channels.import_engine) against temp dirs, never the real videos/, skills or channels.json. python test_engine.py"""
import os, sys, json, tempfile, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import app, config, episodes, analytics, channels, automation, sessions
t = tempfile.mkdtemp(); config.VIDEOS, config.SKILLS, config.CHJSON = os.path.join(t, "videos"), os.path.join(t, "skills"), os.path.join(t, "channels.json")
os.makedirs(config.VIDEOS)
def pack(name, files):
    p = os.path.join(t, name)
    with zipfile.ZipFile(p, "w") as z:
        for k, v in files.items(): z.writestr(k, v)
    return p
man = {"id": "quick_tales", "name": "Quick Tales", "about": "Fast stories", "skill": "quicktales-video", "version": "1.0",
       "needs": {"programs": ["blender_xyz"], "env": ["NOPE_KEY"]}}
good = pack("g.zip", {"qt/engine.json": json.dumps(man), "qt/skill/SKILL.md": "# s", "qt/engine/_engine/make.py": "print(1)", "qt/README.md": "x"})
r, e = channels.import_engine(good); print("1", r, e)
assert r["files"] == 2 and r["missing"] == ["blender_xyz", "NOPE_KEY"]
assert os.path.isfile(os.path.join(config.SKILLS, "quicktales-video", "SKILL.md")) and os.path.isfile(os.path.join(config.VIDEOS, "quick_tales", "_engine", "make.py"))
assert config.CH["quick_tales"]["layout"] == "generic" and json.load(open(config.CHJSON))[0]["engine"] == "1.0"
r, e = channels.import_engine(good); print("2", r, e); assert e[1] == 409 and e[0]["exists"] == "Quick Tales"
man["version"] = "1.1"; good2 = pack("g2.zip", {"engine.json": json.dumps(man), "skill/SKILL.md": "# s2", "engine/_engine/make.py": "print(2)"})
r, e = channels.import_engine(good2, True); print("3", r, e)
assert open(os.path.join(config.SKILLS, "quicktales-video", "SKILL.md")).read() == "# s2" and len(json.load(open(config.CHJSON))) == 1 and config.CH["quick_tales"]["engine"] == "1.1"
bad = pack("b.zip", {"engine.json": json.dumps({**man, "id": "evil"}), "skill/SKILL.md": "x", "engine/../../../escape.txt": "x"})
r, e = channels.import_engine(bad); print("4", e); assert e[1] == 400 and not os.path.exists(os.path.join(t, "escape.txt"))
config.CH["older"] = {"id": "older", "name": "Older", "cwd": t, "layout": "generic"}  # a channel that does not come from channels.json keeps its id
r, e = channels.import_engine(pack("c.zip", {"engine.json": json.dumps({**man, "id": "older"}), "skill/SKILL.md": "x"})); print("5", e); assert e[1] == 409
r, e = channels.import_engine(pack("d.zip", {"x.txt": "1"})); print("6", e); assert e[1] == 400
r, e = channels.import_engine(os.path.join(t, "channels.json")); print("7", e); assert e[1] == 400
sessions.EPCONV = os.path.join(t, "episodes.json")
c, e = channels.new_channel("Del Me", "", "a style"); assert not e
os.makedirs(os.path.join(config.SKILLS, c["skill"])); open(os.path.join(config.SKILLS, c["skill"], "SKILL.md"), "w").write("x")
assert channels.delete_channel("del_me") is None  # "Excluir estilo": folder and skill to the Recycle Bin, gone from channels.json
assert "del_me" not in config.CH and not os.path.exists(c["cwd"]) and not os.path.exists(os.path.join(config.SKILLS, c["skill"]))
assert all(u["id"] != "del_me" for u in json.load(open(config.CHJSON)))
# two brands share one skill: deleting one keeps the skill for the other
b1, _ = channels.new_channel("Brand One", "", "x"); b2, _ = channels.new_channel("Brand Two", "", "x")
for b in (b1, b2): config.CH[b["id"]]["skill"] = b["skill"] = "brand-video"
for b in (b1, b2): next(x for x in config.CHANNELS if x["id"] == b["id"])["skill"] = "brand-video"
os.makedirs(os.path.join(config.SKILLS, "brand-video"), exist_ok=True)
assert channels.delete_channel(b1["id"]) is None and os.path.isdir(os.path.join(config.SKILLS, "brand-video"))
if config.my_channels: assert channels.delete_channel(config.my_channels.CHANNELS[0]["id"])[1] == 400  # built-in channels (my_channels.py) stay
# "Excluir episódio": its folder and its deliveries go to the Recycle Bin; the engine, other episodes and a working one stay
config.ENTREGAS, episodes.LAYOUT = os.path.join(t, "deliveries"), os.path.join(t, "layout.json")
qt = config.CH["quick_tales"]
for ep in ("ep_a", "ep_b"): os.makedirs(os.path.join(qt["cwd"], ep, "entrega")); open(os.path.join(qt["cwd"], ep, "entrega", "v.mp4"), "w").write("x")
episodes.collect(qt, "ep_a", [os.path.join(qt["cwd"], "ep_a", "entrega", "v.mp4")])
json.dump({"quick_tales": {"order": ["ep_b", "ep_a"], "posted": ["ep_a"]}}, open(episodes.LAYOUT, "w"))
assert channels.delete_episode("quick_tales", "ep_a") is None
assert not os.path.exists(os.path.join(qt["cwd"], "ep_a")) and not os.path.exists(os.path.join(config.ENTREGAS, "Quick Tales", "ep_a"))
assert os.path.isfile(os.path.join(qt["cwd"], "_engine", "make.py")) and os.path.isdir(os.path.join(qt["cwd"], "ep_b"))
assert json.load(open(episodes.LAYOUT))["quick_tales"] == {"order": ["ep_b"], "posted": []}
assert channels.delete_episode("quick_tales", "ep_a")[1] == 404 and channels.delete_episode("quick_tales", "_engine")[1] == 404
sessions.convs["quick_tales:ep_b"] = type("Busy", (), {"running": True})()
assert channels.delete_episode("quick_tales", "ep_b")[1] == 409 and os.path.isdir(os.path.join(qt["cwd"], "ep_b"))
sessions.convs.pop("quick_tales:ep_b")
print("DELETE_EP_OK")
print("ENGINE_OK")

# the example channel: install it as the + dialog does, make a 2-beat episode with its engine, read it back like the app
import shutil, subprocess
r, e = channels.import_engine(shutil.make_archive(os.path.join(t, "ex"), "zip", config.EXAMPLE)); assert not e, e
c = config.CH["starter"]; ep = os.path.join(c["cwd"], "two_beats"); os.makedirs(ep)
open(os.path.join(ep, "script_v1.md"), "w").write("## TITLE\nTwo Beats\n\n## DESCRIPTION\nA test.\n\n## BEATS\n1. Cats sleep a lot.\n2. About sixteen hours a day.\n")
for s in ("voice", "stills", "test", "final", "deliver"):
    subprocess.run([sys.executable, os.path.join(c["cwd"], "_engine", "make.py"), s, "two_beats"], cwd=c["cwd"], check=True)
st = episodes.status(c, "two_beats", ep); assert st["delivered"] and {"voice", "stills", "test", "final"} <= set(st["done"]), st
assert episodes.info(c, "two_beats", ep) == {"title": "Two Beats", "desc": "A test.", "tags": []}
tl = __import__("editor").timeline(c["id"], ep, episodes.assets(c, "two_beats", ep), None)
assert [b["n"] for b in tl["lanes"]["beats"]] == [1, 2] and len(tl["lanes"]["words"]) == 9 and not tl["stale"], tl["lanes"]
print("STARTER_OK")

# Exportar engine: the channel minus its episodes, reference videos and secrets; it imports back over itself
channels.EXPORTS = os.path.join(t, "exports")
os.makedirs(os.path.join(c["cwd"], "_style", "refs")); open(os.path.join(c["cwd"], "_style", "refs", "ref.mp4"), "w").write("x")
open(os.path.join(c["cwd"], ".env"), "w").write("KEY=1"); open(os.path.join(c["cwd"], "youtube.json"), "w").write("{}")
out, n, size, warn = channels.export_engine(c)
names = zipfile.ZipFile(out).namelist()
assert "engine.json" in names and "skill/SKILL.md" in names and "engine/_engine/make.py" in names, names
assert not [x for x in names if "two_beats" in x or "refs/" in x or x.endswith((".env", "youtube.json"))], names
assert json.loads(zipfile.ZipFile(out).read("engine.json"))["id"] == "starter"
r, e = channels.import_engine(out, True); assert not e, e
print("EXPORT_OK")

# a caption fix from the Speech lane lands in out/timeline.json (word found by text and start time)
import editor
w0 = tl["lanes"]["words"][0]
assert not editor.set_word(ep, w0["w"], "Dogs", w0["t0"] + 1, tl["video"]["path"])  # wrong time: untouched
assert editor.set_word(ep, w0["w"], "Dogs", w0["t0"], tl["video"]["path"])
assert editor.timeline(c["id"], ep, episodes.assets(c, "two_beats", ep), None)["lanes"]["words"][0]["w"] == "Dogs"
assert not editor.set_word(os.path.join(t, "nowhere"), "a", "b", 0)
print("WORD_OK")

# review contract: each video's own sidecar (stills with shot/t, checks), caption fix in it, ffmpeg checks,
# the engine's commands run by the app, notes Claude marks fixed
A = episodes.assets(c, "two_beats", ep)
test_mp4 = next(v["path"] for v in A["video"]["tries"] if v["name"] == "test_v1.mp4")
tl1 = editor.timeline(c["id"], ep, A, test_mp4)
assert tl1["lanes"]["file"].endswith("test_v1.json") and not tl1["stale"], tl1["lanes"].get("file")
assert tl1["lanes"]["stills"] and all("shot" in s and "t" in s and os.path.isfile(s["path"]) for s in tl1["lanes"]["stills"]), tl1["lanes"]["stills"]
assert isinstance(tl1["lanes"]["checks"], list) and tl1["lanes"]["script"] == "script_v1.md"
w1 = tl1["lanes"]["words"][1]
assert editor.set_word(ep, w1["w"], "purr", w1["t0"], test_mp4)
assert editor.timeline(c["id"], ep, A, test_mp4)["lanes"]["words"][1]["w"] == "purr"
assert next(w for w in json.load(open(os.path.join(ep, "out", "timeline.json"), encoding="utf-8"))["words"] if abs(w["t0"] - w1["t0"]) < 0.02)["w"] == "purr"
iss = editor.issues(test_mp4, os.path.join(t, "issues"))
assert set(iss) == {"items", "lufs", "peak"} and iss["lufs"] is not None and all(i["t1"] >= i["t"] for i in iss["items"]), iss
assert editor.issues(test_mp4, os.path.join(t, "issues")) == iss  # cached
assert config.CH["starter"]["commands"]["frame"] and json.loads(zipfile.ZipFile(out).read("engine.json"))["commands"] == config.CH["starter"]["commands"]
config.LOGS = t; c = config.CH["starter"]
# a channel made in the app has no pack: its own engine.json in the channel folder gives the commands, read live
made = {"id": "made", "cwd": os.path.join(t, "made"), "layout": "generic"}; os.makedirs(made["cwd"])
assert channels.commands(made) == {}
json.dump({"commands": {"frame": "python x.py {ep} {t}", "rm": "del *"}}, open(os.path.join(made["cwd"], "engine.json"), "w"))
assert channels.commands(made) == {"frame": "python x.py {ep} {t}"}  # only the known names
open(os.path.join(made["cwd"], "engine.json"), "w").write("{broken")
assert channels.commands({**made, "commands": {"test": "a"}}) == {"test": "a"}  # unreadable file: what the channel list gave
assert channels.commands(c) == c["commands"]
def done(run):
    while run["code"] is None: __import__("time").sleep(0.3)
    return run
fr = channels.engine_cmd(c, "two_beats", "frame", 1.0)
try: channels.engine_cmd(c, "two_beats", "test"); assert False  # one command at a time per channel
except RuntimeError as e: assert str(e) == "busy"
assert done(fr)["code"] == 0 and fr["png"].endswith("frame_1_00.png") and os.path.isfile(fr["png"]), fr
assert "frame_1_00.png" in {s["name"] for s in episodes.assets(c, "two_beats", ep)["stills"]["tries"]}  # the editor opens it by name
# argv: the app's own python, {ep} as the episode folder (channels with "eps"), Windows paths kept, other programs refused
a = channels.engine_args(c, 'python "C:\\x y\\m.py" {ep} {t}', os.path.join("episodes", "two_beats"), 1.5)
assert os.path.isfile(a[0]) and a[1:] == ["C:\\x y\\m.py", os.path.join("episodes", "two_beats"), "1.50"], a
for bad_cmd in ("powershell -c x", "C:\\Windows\\System32\\cmd.exe /c x", "..\\evil.exe"):
    try: channels.engine_args(c, bad_cmd, "e", 0); assert False, bad_cmd
    except ValueError: pass
bad = done(channels.engine_cmd(c, "two_beats", "frame", 99))
assert bad["code"] and "png" not in bad and "outside" in bad["out"], bad
try: channels.engine_cmd(c, "two_beats", "nope"); assert False
except ValueError: pass
run = done(channels.engine_cmd(c, "two_beats", "test"))
assert run["code"] == 0 and any(v["name"] == "test_v2.mp4" for v in episodes.assets(c, "two_beats", ep)["video"]["tries"]), run.get("out")
assert os.path.isfile(os.path.join(ep, "out", "test_v2.json"))
home = editor.notes_home(ep, t, "starter", "two_beats")
n1 = editor.save_note(home, {"video": "test_v1.mp4", "t0": 1, "t1": 1.5, "text": "too dark", "anchor": {"a0": {"b": 1, "w": "cats", "k": 0, "off": 0.1}, "a1": None}})
assert n1["anchor"]["a0"]["w"] == "cats"
msg_ = editor.compose([n1], tl1["lanes"], folder=home)
assert f"#{n1['id']}" in msg_ and "editor.py\" fixed" in msg_, msg_
p = subprocess.run([sys.executable, editor.__file__, "fixed", home, "test_v2.mp4", "#" + n1["id"]], capture_output=True, text=True)
assert p.returncode == 0 and editor.load_notes(home)[0]["fixed_in"] == "test_v2.mp4" and editor.load_notes(home)[0]["status"] == "resolvida", p.stdout + p.stderr
assert subprocess.run([sys.executable, editor.__file__, "fixed", home, "x.mp4", "#nobody"], capture_output=True).returncode == 1
print("REVIEW_OK")

# episode queue: the next topic starts only when the channel is free
automation.QUEUE, config.LOGS, episodes.LAYOUT = os.path.join(t, "queue.json"), t, os.path.join(t, "layout.json")
sessions.epconv = dict
said = []
class Fake:
    running, session_id, ch = False, None, c
    def say(self, text): said.append(text)
    def alive(self): return False
sessions.conv = lambda cid, ep: sessions.convs.setdefault(f"{cid}:{ep}", Fake())
assert automation.queue_set("starter", [" cats ", "", "x" * 2500, "dogs"]) == ["cats", "x" * 2000, "dogs"]
automation.queue_tick(); assert len(said) == 1 and "cats" in said[0] and automation.queue_get()["starter"][0] == "x" * 2000
sessions.convs["starter:new"].session_id = "s1"; automation.queue_tick(); assert len(said) == 1  # a new episode under way: wait
sessions.convs.clear(); automation.queue_tick(); assert len(said) == 2
print("QUEUE_OK")

# YouTube against a fake Google: connect, upload, numbers, token refresh, link parsing
import threading, time, youtube
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
seen = []
class G(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def reply(self, obj, hd=()):
        b = json.dumps(obj).encode(); self.send_response(200)
        for k, v in hd: self.send_header(k, v)
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode(); seen.append(("POST", self.path, body))
        if self.path == "/token": return self.reply({"access_token": "A" + str(len(seen)), "expires_in": 3600, **({"refresh_token": "R"} if "authorization_code" in body else {})})
        self.reply({}, [("Location", f"http://127.0.0.1:{self.server.server_port}/put")])
    def do_PUT(self):
        seen.append(("PUT", self.path, len(self.rfile.read(int(self.headers["Content-Length"])))))
        self.reply({"id": "abcdefghijk"})
    def do_GET(self):
        seen.append(("GET", self.path, self.headers["Authorization"]))
        if self.path.startswith("/api/channels"): return self.reply({"items": [{"id": "UC1", "snippet": {"title": "My Channel"}, "statistics": {"subscriberCount": "10", "viewCount": "5000", "videoCount": "1"},
                                                                         "contentDetails": {"relatedPlaylists": {"uploads": "UU1"}}}]})
        if self.path.startswith("/api/playlistItems"): return self.reply({"items": [{"contentDetails": {"videoId": "abcdefghijk"}}]})
        if self.path.startswith("/api/videos"): return self.reply({"items": [{"id": "abcdefghijk", "statistics": {"viewCount": "1200", "likeCount": "30"},
                                                                       "snippet": {"title": "Two Beats", "publishedAt": "2026-11-01T10:00:00Z"}, "contentDetails": {"duration": "PT45S"}}]})
        if "relativeRetentionPerformance" in self.path:  # one video's dashboard curve
            return self.reply({"columnHeaders": [{"name": n} for n in ("elapsedVideoTimeRatio", "audienceWatchRatio", "relativeRetentionPerformance")], "rows": [[0.01, 1.1, 0.6], [1.0, 0.4, 0.55]]})
        if "elapsedVideoTimeRatio" in self.path: return self.reply({"rows": [[0.01, 1.1], [0.5, 0.62], [1.0, 0.4]]})
        if "engagedViews" in self.path:  # an Analytics API that does not know the metric: the report must still come back
            self.send_response(400); self.send_header("Content-Length", "2"); self.end_headers(); return self.wfile.write(b"{}")
        if "dimensions=day%2CinsightTrafficSourceType" in self.path:  # a year of traffic per day: one row today, one too old for the 90-day total
            return self.reply({"columnHeaders": [{"name": n} for n in ("day", "insightTrafficSourceType", "views")],
                               "rows": [[time.strftime("%Y-%m-%d"), "SHORTS", 90], [time.strftime("%Y-%m-%d"), "YT_SEARCH", 10], ["2000-01-01", "SHORTS", 5]]})
        if "dimensions=country" in self.path: return self.reply({"columnHeaders": [{"name": "country"}, {"name": "views"}], "rows": [["BR", 70], ["US", 30]]})
        if "dimensions=deviceType" in self.path or "dimensions=ageGroup" in self.path: return self.reply({"columnHeaders": [], "rows": []})
        if "dimensions=day" in self.path: return self.reply({"columnHeaders": [{"name": "day"}, {"name": "views"}], "rows": [["2026-11-01", 100], ["2026-11-02", 50]]})
        if "insightTrafficSourceType" in self.path: return self.reply({"columnHeaders": [{"name": "insightTrafficSourceType"}, {"name": "views"}], "rows": [["SHORTS", 90], ["YT_SEARCH", 10]]})
        if "sort=-views" in self.path: return self.reply({"columnHeaders": [{"name": n} for n in ("video", "views", "averageViewDuration", "averageViewPercentage", "subscribersGained")],
                                                          "rows": [["abcdefghijk", 1100, 21.6, 61.23, 4]]})
        self.reply({"rows": [["abcdefghijk", 61.23, 21.6]]})
srv = ThreadingHTTPServer(("127.0.0.1", 0), G); threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_port}"
youtube.FILE, youtube.TOKEN, youtube.UPLOAD, youtube.API, youtube.ANALYTICS = os.path.join(t, "yt.json"), base + "/token", base + "/up", base + "/api", base + "/an"
try: youtube.set_client('{"installed": {"client_id": "x"}}'); assert False
except youtube.YTError: pass
youtube.set_client('{"installed": {"client_id": "1-a.apps.googleusercontent.com", "client_secret": "s"}}')
assert youtube.state() == {"client": True, "channels": {}, "money": []}
st_ = __import__("urllib.parse").parse.parse_qs(youtube.auth_url("http://127.0.0.1:1/yt/callback", "starter").split("?")[1])["state"][0]
try: youtube.finish("c", "forged", "r"); assert False
except youtube.YTError: pass
assert youtube.finish("c", st_, "http://127.0.0.1:1/yt/callback") == "starter"
s_ = youtube.state(); assert s_["client"] and s_["channels"] == {"starter": "My Channel"} and s_["money"] in ([], ["starter"])
try: youtube.upload("other", __file__, "t", "d"); assert False  # another app channel is not connected: never posts with starter's token
except youtube.YTError: pass
mp4 = os.path.join(c["cwd"], "two_beats", "entrega", "two_beats.mp4")
assert youtube.upload("starter", mp4, "Two <Beats>", "d", "public", "2030-01-01T10:00:00Z") == "abcdefghijk"
meta = json.loads(next(b for m, p, b in seen if p.startswith("/up")))
assert meta["snippet"]["title"] == "Two Beats" and meta["status"] == {"privacyStatus": "private", "selfDeclaredMadeForKids": False, "publishAt": "2030-01-01T10:00:00Z"}
assert next(b for m, p, b in seen if m == "PUT") == os.path.getsize(mp4)
episodes.set_youtube(c, "two_beats", {"id": "abcdefghijk"})
assert episodes.status(c, "two_beats", ep)["yt"]["id"] == "abcdefghijk" and json.load(open(episodes.LAYOUT))["starter"]["posted"] == ["two_beats"]
d = youtube.load(); d["channels"]["starter"]["exp"] = 0; youtube.save(d)  # expired: the next call refreshes the token first
assert analytics.yt_stats(c) == {"abcdefghijk": {"views": 1200, "likes": 30, "comments": 0, "avg_pct": 61.2, "avg_s": 22}}
assert any("refresh_token" in str(b) for m, p, b in seen if p == "/token")
assert youtube.retention("starter", "abcdefghijk") == [[0.01, 1.1], [0.5, 0.62], [1.0, 0.4]]
rep = analytics.yt_report(c); v = rep["videos"][0]  # the channel report Claude reads: every upload tied to its episode
assert (v["episode"], v["duration_s"], v["avg_pct"], v["avg_s"], v["subs"], v["retention"]["0.05"], v["retention"]["1.0"]) == ("two_beats", 45, 61.2, 22, 4, 1.1, 0.4)
assert rep["channel"]["subscribers"] == 10 and rep["traffic"] == {"SHORTS": 90, "YT_SEARCH": 10} and len(rep["daily"]) == 2 and not rep["errors"], rep["errors"]
assert len(rep["traffic_daily"]) == 3 and rep["audience"]["28"]["country"] == {"BR": 70, "US": 30} and rep["audience"]["7"]["device"] == {}
assert v["rel"] == 57  # mean of 0.6 and 0.55 (57.4999 in floats), in 0..100
rep2 = youtube.report("starter", prev=rep, progress=lambda t: None)  # a video under a month old asks for its retention again
assert rep2["videos"][0]["retention"]["1.0"] == 0.4
vd = youtube.video("starter", "abcdefghijk", "2026-11-01")  # one video's dashboard page
assert vd["retention"] == [[0.01, 1.1, 0.6], [1.0, 0.4, 0.55]] and len(vd["daily"]) == 2 and not vd["errors"], vd
analytics.REPORTS[c["id"]] = {"running": True}; open(os.path.join(c["cwd"], "_analytics", "ANALISE.md"), "w", encoding="utf-8").write("old")
said, resets, _conv = [], [], sessions.conv
sessions.conv = lambda *a: type("C", (), {"say": lambda self, m: said.append(m), "reset": lambda self: resets.append(a), "running": False})()
analytics.yt_report_job(c, True)  # "Nova análise": the old analysis is archived, Claude is asked, the job ends
assert analytics.REPORTS[c["id"]]["running"] is False and not analytics.REPORTS[c["id"]]["error"] and said
assert [analytics.an_read(c, "analises/" + n) for n in analytics.an_history(c)] == ["old"] and analytics.an_current(c) == (None, None) and "ANALISE.json" in said[0]
open(os.path.join(c["cwd"], "_analytics", "ANALISE.json"), "w", encoding="utf-8").write('{"headline": "H", "summary": "S", "cards": []}')
assert analytics.an_current(c)[1]["headline"] == "H" and analytics.an_head(analytics.an_current(c)[1]) == {"title": "H", "summary": "S"}
analytics.REPORTS[c["id"]] = {"running": True}; analytics.yt_report_job(c, True)  # the cards move to the history too
assert len(analytics.an_history(c)) == 2 and analytics.an_current(c) == (None, None) and len(resets) == 2  # each analysis: a new chat
open(os.path.join(c["cwd"], "_analytics", "ANALISE.json"), "w", encoding="utf-8").write('{"headline": "H", "next": [{"do": "Hook in 1 s"}]}')
todo = analytics.an_todo(c); assert todo["items"] == [{"do": "Hook in 1 s", "why": "", "done": False}]
analytics.REPORTS[c["id"]] = {"running": True}; analytics.yt_report_job(c, True)  # the next analysis checks the last one's suggestions
assert "Hook in 1 s" in said[-1] and "followup" in said[-1]
vid = rep["videos"][0]["id"]
assert analytics.an_video_job(c, vid) and resets[-1] == (c["id"], "_an_" + vid)  # one video: its own chat, its own folder
assert "videos\\" + vid + "\\ANALISE.json" in said[-1] and os.path.isfile(os.path.join(analytics.an_dir(c, vid), "video.json"))
assert analytics.AN_EP.fullmatch("_an_" + vid) and "videos" in sessions.Claude(c, "_an_" + vid)._prompt()
# posting freezes the checklist; 48 h later the first analysis runs by itself, only once
open(os.path.join(c["cwd"], "_analytics", "ANALISE.json"), "w", encoding="utf-8").write('{"headline": "H", "next": [{"do": "Hook in 1 s"}]}')
episodes.set_youtube(c, "two_beats", {"id": vid, "at": time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() - 50 * 3600))})
assert analytics.ep_meta(ep)["todo"]["items"][0]["do"] == "Hook in 1 s"
n = len(said); analytics.an_auto_tick(); assert len(said) == n + 1 and analytics.ep_meta(ep)["auto_an"]["asked"]
open(os.path.join(analytics.an_dir(c, vid), "ANALISE.json"), "w", encoding="utf-8").write('{"headline": "V"}')
os.utime(os.path.join(analytics.an_dir(c, vid), "ANALISE.json"), (time.time() + 5,) * 2)
analytics.an_auto_tick(); assert len(said) == n + 1 and analytics.ep_meta(ep)["auto_an"]["told"]  # told once, never asked again
analytics.an_auto_tick(); assert len(said) == n + 1
assert analytics.an_state(c, vid)["analysis"] == {"headline": "V"} and any(o["ch"] == c["id"] for o in analytics.overview())
episodes.set_youtube(c, "two_beats", {"id": vid, "at": "2020-01-01 10:00"}); e2 = analytics.ep_meta(ep); e2.pop("auto_an")
open(os.path.join(ep, "episode.json"), "w", encoding="utf-8").write(json.dumps(e2)); analytics.an_auto_tick(); assert len(said) == n + 1  # old video: left alone
sessions.conv = _conv
md = open(os.path.join(c["cwd"], "_analytics", "youtube.md"), encoding="utf-8").read()
assert "| 2026-11-01 | Two Beats | two_beats | 45 | 1,200 |" in md and "SHORTS 90%" in md, md
assert "_analytics" in sessions.Claude(c, "two_beats")._prompt() and "ANALISE.json" in sessions.Claude(c, "_analytics")._prompt()
assert not [n for n in __import__("zipfile").ZipFile(channels.export_engine(c)[0]).namelist() if "_analytics" in n]  # the numbers stay home
episodes.set_youtube(c, "two_beats", None); assert "yt" not in episodes.status(c, "two_beats", ep) or not episodes.status(c, "two_beats", ep)["yt"]
youtube.forget("starter"); assert youtube.state() == {"client": True, "channels": {}, "money": []}
assert [youtube.video_id(u) for u in ("https://youtube.com/shorts/abcdefghijk?si=1", "https://youtu.be/abcdefghijk", "watch?v=abcdefghijk", "abcdefghijk", "nope")] == ["abcdefghijk"] * 4 + [None]
srv.shutdown()
old = lambda d: time.strftime("%Y-%m-%d", time.localtime(time.time() - d * 86400))
vs = youtube.flag_skipped([{"published": old(30), "views": n} for n in (20000, 30000, 25000, 114)] + [{"published": old(1), "views": 50}])
assert [bool(v.get("skip")) for v in vs] == [False, False, False, True, False], vs  # a feed miss is skipped; a new video still waits
print("YT_OK")

