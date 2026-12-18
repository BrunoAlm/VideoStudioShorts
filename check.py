"""Self-checks of the app against temp folders, never your real channels.  Run: python check.py"""
import os, re, tempfile
import app, config, episodes, analytics, channels, automation, sessions, pcsetup, system
config.PREFS = os.devnull; assert config.load_prefs() == {"lang": config.OS_LANG} and config.OS_LANG in config.LANGS  # first run: the language of Windows
config.load_prefs = dict  # no prefs.json: the messages come in the source language, whatever this PC uses


def demo(root, cid="demo", name="Demo"):
    """A channel with the generic layout, rooted in a temp folder."""
    c = {"id": cid, "name": name, "mono": "DM", "about": "", "skill": cid + "-video", "cwd": root, "layout": "generic"}
    config.CHANNELS.append(c); config.CH[cid] = c
    return c


def drop(c):
    config.CHANNELS.remove(c); del config.CH[c["id"]]


# episodes.status(): a gate needs the user's OK or a later stage on disk
with tempfile.TemporaryDirectory() as root:
    c, ep = demo(root), os.path.join(root, "fox")
    os.makedirs(os.path.join(ep, "out"))
    touch = lambda *p: open(os.path.join(ep, *p), "w").close()
    nxt = lambda: episodes.status(c, "fox", ep)["next"]
    touch("script_v1.md"); assert nxt() == "script"
    episodes.approve(c, "fox", "script"); assert nxt() == "voice"
    touch("out", "test_v1.mp4"); assert nxt() == "analysis"
    touch("out", "test_v2.mp4"); assert nxt() == "test2"
    drop(c)
print("STATUS_OK")

# Roteiro page: an edited script is saved as the next free _vN, never over an existing file
with tempfile.TemporaryDirectory() as d:
    put = lambda n, t: open(os.path.join(d, n), "w", encoding="utf-8").write(t)
    read = lambda p: open(p, encoding="utf-8").read()
    put("script_v1.md", "one")
    p = episodes.next_version(d, "script_v1.md", "two")
    assert os.path.basename(p) == "script_v2.md" and read(p) == "two"
    put("notes.txt", "x")
    assert os.path.basename(episodes.next_version(d, "notes.txt", "y")) == "notes_v2.txt"  # no _vN: append _v2
    put("plan_v1.md", "a"); put("plan_v2.md", "b"); put("plan_v3.md", "c")
    p = episodes.next_version(d, "plan_v1.md", "d")
    assert os.path.basename(p) == "plan_v4.md" and read(p) == "d"
    assert [read(os.path.join(d, f"plan_v{i}.md")) for i in (1, 2, 3)] == ["a", "b", "c"]  # nothing overwritten
    assert read(os.path.join(d, "script_v1.md")) == "one"
print("SCRIPT_SAVE_OK")

# Teste page: stills rated ✓/✗ per episode (editor/stills.json), sent as one message; only real stills of the episode
import json, threading, urllib.error, urllib.request
from http.server import ThreadingHTTPServer
with tempfile.TemporaryDirectory() as root:
    c = demo(root)
    ep = os.path.join(root, "stillsdemo"); rv = os.path.join(ep, "out", "stills")
    os.makedirs(rv)
    for n in ("S1_a.png", "S2_b.png"): open(os.path.join(rv, n), "wb").close()
    said = []
    sessions.conv = lambda ch, ep: type("Conv", (), {"say": staticmethod(said.append)})()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
    def call(path, body=None):
        req = urllib.request.Request(f"http://127.0.0.1:{srv.server_port}{path}", None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r: return r.status, json.load(r)
        except urllib.error.HTTPError as e: return e.code, None
    q, get = {"ch": "demo", "slug": "stillsdemo"}, lambda: call("/api/stills?ch=demo&slug=stillsdemo")[1]
    assert get() == {} and call("/api/stills?ch=demo&slug=nope")[0] == 404 and call("/api/stills?ch=nope&slug=stillsdemo")[0] == 404
    for bad in ("../../episode.json", os.path.join(rv, "S1_a.png"), "S9.png"):  # names only, of real stills
        assert call("/api/still_rate", {**q, "name": bad, "r": "ok"})[0] == 404
    s, d = call("/api/still_rate", {**q, "name": "S1_a.png", "r": "bad", "why": ["Luz", "bogus"], "text": "escuro\ndemais"})
    assert s == 200 and d["S1_a.png"]["why"] == ["Luz"] and d["S1_a.png"]["text"] == "escuro demais" and d["S1_a.png"]["sent"] is False
    call("/api/still_rate", {**q, "name": "S2_b.png", "r": "ok"})
    assert call("/api/stills_send", q) == (200, {"sent": 2}) and len(said) == 1
    assert all(w in said[0] for w in ("S1_a.png", "Luz", '"escuro demais"', os.path.join(rv, "S1_a.png"), "Aprovados (1): S2_b.png", "me pergunte"))
    assert all(v["sent"] for v in get().values())
    assert call("/api/stills_send", q) == (200, {"sent": 0}) and len(said) == 1  # nothing new: no message
    call("/api/still_rate", {**q, "name": "S2_b.png", "r": None})
    assert list(get()) == ["S1_a.png"] and os.path.isfile(os.path.join(ep, "editor", "stills.json"))
    other = os.path.join(ep, "x.png"); open(other, "wb").close()  # Revisar: a note's picture may come from a still, not any png
    assert call("/api/note_frame", {**q, "id": "nope", "video": other, "frames": [0]})[0] == 403
    assert call("/api/note_frame", {**q, "id": "nope", "video": os.path.join(rv, "S1_a.png"), "frames": [0]})[0] == 404  # past the gate; no such note
    srv.shutdown(); srv.server_close(); drop(c)
print("STILLS_OK")

# "+ New channel": a generic channel under videos/, its style study in "<id>:_style"
with tempfile.TemporaryDirectory() as tmp:
    b = demo(os.path.join(tmp, "videos", "space_facts"), "space", "Space Facts")  # a channel that was there before
    keep = (config.VIDEOS, config.CHJSON, config.SKILLS, list(config.CHANNELS), dict(config.CH), config.PREFS)
    config.VIDEOS, config.CHJSON, config.SKILLS = os.path.join(tmp, "videos"), os.path.join(tmp, "channels.json"), os.path.join(tmp, "skills")
    config.PREFS = os.path.join(tmp, "prefs.json")  # the user's own generation folder is not this test's
    os.makedirs(config.VIDEOS)
    said = []
    sessions.conv = lambda ch, ep: type("Conv", (), {"say": staticmethod(lambda m: said.append((ch, ep, m)))})()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
    for bad in ({}, {"name": "  ", "prompt": "x"}, {"name": "Ok", "refs": " ", "prompt": ""}, {"name": "a/b", "prompt": "x"},
                {"name": "!!!", "prompt": "x"}, {"name": "x" * 41, "prompt": "x"}):
        assert call("/api/channel_new", bad)[0] == 400, bad
    os.makedirs(b["cwd"])
    assert call("/api/channel_new", {"name": "space facts", "prompt": "x"})[0] == 409  # same name as a channel on this PC
    os.rmdir(b["cwd"])  # a channel whose folder is missing (another PC) does not hold its name
    assert not os.listdir(config.VIDEOS) and not os.path.exists(config.CHJSON) and not said
    s, d = call("/api/channel_new", {"name": "Contos Rápidos", "refs": "https://youtube.com/@x/shorts\n\nD:/v/a.mp4", "prompt": "Fábulas curtas\nsegunda linha"})
    assert s == 200 and d == {"id": "contos_rapidos"}, d
    c, st = config.CH["contos_rapidos"], os.path.join(config.VIDEOS, "contos_rapidos", "_style")
    assert c["skill"] == "contos_rapidos-video" and c["mono"] == "CR" and c["about"] == "Fábulas curtas" and c["layout"] == "generic"
    assert open(os.path.join(st, "refs.txt"), encoding="utf-8").read() == "https://youtube.com/@x/shorts\nD:/v/a.mp4\n"
    assert "Fábulas curtas" in open(os.path.join(st, "brief.md"), encoding="utf-8").read()
    assert [x["id"] for x in json.load(open(config.CHJSON, encoding="utf-8"))] == ["contos_rapidos"]
    assert len(said) == 1 and said[0][:2] == ("contos_rapidos", "_style") and all(w in said[0][2] for w in ("brief.md", "refs.txt", "yt-dlp", "STYLE.md", "Não copiar", "contos_rapidos-video"))
    assert call("/api/channel_new", {"name": "Contos Rapidos!", "prompt": "y"})[1] == {"id": "contos_rapidos_2"}  # same slug: a free id
    # style card: studying, waiting (STYLE.md), ready (skill written); frames from _style/*.png
    info = lambda: next(x for x in channels.channels_state() if x["id"] == "contos_rapidos")["study"]
    assert info()["state"] == "studying" and info()["frames"] == []
    open(os.path.join(st, "STYLE.md"), "w", encoding="utf-8").write("# Estilo\n"); open(os.path.join(st, "f1.png"), "wb").close()
    assert info()["state"] == "waiting" and info()["md"] == "# Estilo\n" and [f["name"] for f in info()["frames"]] == ["f1.png"]
    assert episodes.readable(os.path.join(st, "f1.png")) and not episodes.readable(os.path.join(tmp, "channels.json"))
    os.makedirs(os.path.join(config.SKILLS, "contos_rapidos-video")); open(os.path.join(config.SKILLS, "contos_rapidos-video", "SKILL.md"), "w").close()
    assert info()["state"] == "ready"
    # generic layout on a fake episode, for the new channel and for the older one
    for ch in (c, b):
        ep = os.path.join(ch["cwd"], "fox"); os.makedirs(os.path.join(ep, "out", "stills")); os.makedirs(os.path.join(ep, "entrega"))
        for f in ("script_v1.md", "out/vo1.wav", "out/stills/s1.png", "out/test_v1.mp4", "entrega/fox_final.mp4", "entrega/fox_sem_narracao.mp4"):
            open(os.path.join(ep, f), "w").close()
        open(os.path.join(ep, "entrega", "ENTREGA.txt"), "w").write("## TITLE\nThe Fox\n## DESCRIPTION\nA fox.\n")
        sc = episodes.scan(ch)
        assert [(e[0], [os.path.basename(f) for f in e[2]]) for e in sc] == [("fox", ["fox_final.mp4"])], sc  # _style is no episode
        assert episodes.status(ch, "fox", ep)["delivered"]
        a = episodes.assets(ch, "fox", ep)
        assert [f["name"] for f in a["stills"]["tries"]] == ["s1.png"] and a["info"]["title"] == "The Fox" and len(a["video"]["tries"]) == 3
        assert episodes.readable(os.path.join(ep, "out", "vo1.wav"))
    # channels.json is read at startup; a root outside videos/ is ignored
    json.dump([*json.load(open(config.CHJSON, encoding="utf-8")), {"id": "evil", "name": "E", "mono": "E", "about": "", "skill": "e", "cwd": tmp}], open(config.CHJSON, "w", encoding="utf-8"))
    config.CHANNELS[:], config.CH = keep[3], dict(keep[4]); config.load_user_channels()
    assert [x["id"] for x in config.CHANNELS[len(keep[3]):]] == ["contos_rapidos", "contos_rapidos_2"]
    srv.shutdown(); srv.server_close()
    config.VIDEOS, config.CHJSON, config.SKILLS, config.CHANNELS[:], config.CH, config.PREFS = keep[:3] + (keep[3], keep[4], keep[5]); drop(b)
print("CHANNEL_NEW_OK")

# phone access: a non-loopback client needs a Tailscale address and the token; the token link sets a cookie
import ipaddress, socket
lan = socket.gethostbyname(socket.gethostname())
if not ipaddress.ip_address(lan).is_loopback:
    keep = config.REMOTE, config.TAILNET
    config.REMOTE = {"token": "tok123"}
    srv = ThreadingHTTPServer(("0.0.0.0", 0), app.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        redirect_request = lambda *a: None
    op = urllib.request.build_opener(NoRedirect)
    def code(path, cookie=""):
        try: return op.open(urllib.request.Request(f"http://{lan}:{srv.server_port}{path}", headers={"Cookie": cookie} if cookie else {})).status, None
        except urllib.error.HTTPError as e: return e.code, e.headers.get("Set-Cookie")
    config.TAILNET = ipaddress.ip_network("192.0.2.0/24")  # this address is not in the tailnet: shut out even with the token
    assert code("/?t=tok123")[0] == 403
    config.TAILNET = ipaddress.ip_network(lan + "/32")  # pretend the LAN address is a Tailscale one
    assert code("/api/prefs")[0] == 403 and code("/?t=bad")[0] == 403 and code("/api/prefs", "ss_t=bad")[0] == 403
    s, ck = code("/?t=tok123")
    assert s == 302 and ck.startswith("ss_t=tok123;") and "HttpOnly" in ck
    assert code("/api/prefs", "x=1; ss_t=tok123")[0] == 200
    assert urllib.request.urlopen(f"http://127.0.0.1:{srv.server_port}/api/prefs").status == 200  # this PC: no token
    def hit(path, method="GET", **h):  # another web page must not drive or read the server
        try: return urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{srv.server_port}{path}", b"{}" if method == "POST" else None, h, method=method)).status
        except urllib.error.HTTPError as e: return e.code
    assert hit("/api/yt/analysis_delete", "POST", **{"Sec-Fetch-Site": "cross-site"}) == 403
    assert hit("/api/yt/analysis_delete", "POST", Origin="http://evil.example") == 403
    assert hit("/api/prefs", Host=f"evil.example:{srv.server_port}") == 403
    assert hit("/api/prefs", **{"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "no-cors"}) == 403
    assert hit("/", **{"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate"}) == 200
    assert hit("/api/prefs", Host=f"localhost:{srv.server_port}", **{"Sec-Fetch-Site": "same-origin"}) == 200
    skip = lambda n: bool(re.search(analytics.EP_SKIP, n, re.I))
    assert [skip(n) for n in ("latest_video.mp4", "clean_energy_v3.mp4", "ep_clean.mp4", "x_sem_sfx_v1.mp4", "a_test_v2.mp4", "preview_v1.mp4", "final_v3.mp4")] == [False, False, True, True, True, True, False]
    srv.shutdown(); srv.server_close()
    config.REMOTE, config.TAILNET = keep
print("REMOTE_OK")

# analytics.an_scope(): "Nova análise" reads all videos, the last <days> or the newest <count>
import time
vs = [{"id": str(i), "published": time.strftime("%Y-%m-%d", time.localtime(time.time() - i * 40 * 86400))} for i in range(10)]
assert len(analytics.an_scope(vs, "")) == 10 and len(analytics.an_scope(vs, "n3")) == 3 and len(analytics.an_scope(vs, "bad")) == 10
assert [v["id"] for v in analytics.an_scope(vs, "d90")] == ["0", "1", "2"]
print("SCOPE_OK")

# automation: tags from the script, the next posting time, "since" keeps the backlog home, risky asks still wait
from datetime import datetime
with tempfile.TemporaryDirectory() as root:
    c = demo(root, "auto_demo", "AutoDemo"); ep = os.path.join(root, "ep1"); os.makedirs(os.path.join(ep, "entrega"))
    with open(os.path.join(ep, "script_v1.md"), "w", encoding="utf-8") as f: f.write("## TITLE\nThe title\n\n## DESCRIPTION\nAbout it.\n\n## TAGS\nchina, #history , money\n")
    assert episodes.info(c, "ep1", ep) == {"title": "The title", "desc": "About it.", "tags": ["china", "history", "money"]}
    local = lambda iso: datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone().strftime("%m-%d %H:%M")
    assert local(automation.next_slot(c, ["18:00", "09:00"], datetime(2026, 12, 1, 17, 50).timestamp())) == "12-02 09:00"  # 18:00 is under 15 min away
    with open(os.path.join(ep, "episode.json"), "w", encoding="utf-8") as f:
        f.write('{"youtube": {"id": "x", "publish_at": "%s"}}' % automation.next_slot(c, ["18:00"], datetime(2026, 12, 2, 12, 0).timestamp()))
    assert local(automation.next_slot(c, ["18:00", "09:00"], datetime(2026, 12, 1, 17, 40).timestamp())) == "12-03 09:00"  # after the scheduled one
    automation.MODES_FILE = os.path.join(root, "modes.json")
    m1 = automation.mode_set("auto_demo", "mixed", ["9:00", "18:00", "bad"]); assert m1["times"] == ["18:00"] and m1["mode"] == "mixed"
    assert automation.mode_set("auto_demo", "auto", [])["since"] == m1["since"]  # mixed -> auto keeps the start
    assert automation.mode_get("nobody")["mode"] == "review"
    risky = lambda cmd: bool(sessions.Claude.RISKY.search(cmd))
    assert risky("Remove-Item -Recurse out") and risky("git push origin main") and not risky("ffmpeg -pix_fmt yuv420p -f mp4 out.mp4")
print("AUTO_OK")

# Configuração: API keys a channel declares, the queue list, what an export would tie to this PC, GET /api/setup
with tempfile.TemporaryDirectory() as root:
    keep = (config.KEYS, config.LOGS, automation.QUEUE, config.SKILLS, pcsetup.claude_login)
    config.KEYS, config.LOGS, config.SKILLS = os.path.join(root, "keys.json"), os.path.join(root, "logs"), os.path.join(root, "skills")
    automation.QUEUE = os.path.join(config.LOGS, "queue.json")
    pcsetup.claude_login = lambda: (True, "")  # no `claude auth status` from a check
    c = demo(root, "setup_demo", "SetupDemo")
    with open(os.path.join(root, "engine.json"), "w", encoding="utf-8") as f:
        json.dump({"needs": {"programs": ["blender_xyz_nope"], "env": ["CHECK_DEMO_API_KEY", 5]}}, f)
    assert channels.needs_of(c) == {"programs": ["blender_xyz_nope"], "env": ["CHECK_DEMO_API_KEY"]}
    assert pcsetup.key_names() >= {"CHECK_DEMO_API_KEY"}
    for bad in ("PATH", "CHECK_OTHER_API_KEY", "lower_key"):  # only declared names, never the PATH and friends
        try: config.set_key(bad, "x", pcsetup.key_names() | {"PATH"}); raise AssertionError(bad)
        except ValueError: pass
    try: config.set_key("CHECK_DEMO_API_KEY", "a\nb", pcsetup.key_names()); raise AssertionError("newline")
    except ValueError: pass
    config.set_key("CHECK_DEMO_API_KEY", " sk-123 ", pcsetup.key_names())
    assert os.environ["CHECK_DEMO_API_KEY"] == "sk-123" and config.load_keys() == {"CHECK_DEMO_API_KEY": "sk-123"}
    assert channels.lacking(channels.needs_of(c)) == ["blender_xyz_nope"]
    srv = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
    def call(path, body=None):
        req = urllib.request.Request(f"http://127.0.0.1:{srv.server_port}{path}", None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r: return r.status, r.read().decode()
        except urllib.error.HTTPError as e: return e.code, None
    s, body = call("/api/setup")
    j = json.loads(body); mine = next(x for x in j["channels"] if x["id"] == "setup_demo")
    assert s == 200 and "sk-123" not in body and [t["id"] for t in j["tools"]] == ["claude", "login", "ffmpeg", "ytdlp"]  # the value never reaches the page
    assert mine["programs"] == [{"name": "blender_xyz_nope", "ok": False, "at": "", "fix": "", "url": "", **({"hint": system.install_hint("blender_xyz_nope")} if system.PLATFORM != "win32" else {})}] and mine["keys"] == [{"name": "CHECK_DEMO_API_KEY", "ok": True, "saved": True}]
    assert mine["readme"] is False and call("/api/setup/readme", {"ch": "setup_demo"})[0] == 404  # no README, nothing opens
    open(os.path.join(root, "README.md"), "w").close()
    assert pcsetup.engine_readme(c) == os.path.join(root, "README.md")
    assert call("/api/setup/key", {"name": "PATH", "value": "x"})[0] == 400 and call("/api/setup/fix", {"step": "python"})[0] == 400
    assert call("/api/setup/fix", {"step": "winget:Evil.Package"})[0] == 400  # only the packages of PROGRAMS install from the page
    # a program outside PATH counts when it sits in a known install folder (Blender never goes on PATH)
    os.makedirs(os.path.join(root, "Prog", "Tool 2")); exe = os.path.join(root, "Prog", "Tool 2", "xyz_tool" + (".exe" if os.name == "nt" else "")); open(exe, "w").close()
    channels.PROGRAMS["xyz_tool"] = {"dirs": [os.path.join(root, "Prog", "Tool*")]}
    assert channels.find_program("xyz_tool") == exe and channels.lacking({"programs": ["xyz_tool"], "env": []}) == []
    del channels.PROGRAMS["xyz_tool"]
    assert call("/api/setup/key", {"name": "CHECK_DEMO_API_KEY", "value": ""})[0] == 200
    assert "CHECK_DEMO_API_KEY" not in os.environ and config.load_keys() == {}
    # the queue: add (no repeats), move up, remove; the loop pops the first
    assert automation.queue_op("setup_demo", {"add": "a"}) == ["a"] and automation.queue_op("setup_demo", {"add": " b "}) == ["a", "b"]
    assert automation.queue_op("setup_demo", {"add": "a"}) == ["a", "b"] and automation.queue_op("setup_demo", {"add": "z", "first": True}) == ["z", "a", "b"]
    assert automation.queue_op("setup_demo", {"up": "b"}) == ["z", "b", "a"] and automation.queue_op("setup_demo", {"up": "z"}) == ["z", "b", "a"]
    assert automation.queue_op("setup_demo", {"remove": "b"}) == ["z", "a"] and call("/api/queue", {"ch": "setup_demo", "remove": "z"}) == (200, '["a"]')
    srv.shutdown(); srv.server_close()
    # an export names what ties it to this PC: a home path, a share, another skill of this PC; and the keys its code reads
    os.makedirs(os.path.join(config.SKILLS, "other-skill")); os.makedirs(os.path.join(config.SKILLS, "plain"))
    src = os.path.join(root, "make.py")
    with open(src, "w", encoding="utf-8") as f:
        f.write(f"P = r'{os.path.expanduser('~')}\\x'\nS = r'\\\\fileserver\\Shared'\n# see other-skill, plain words stay\nk = os.environ['PEXELS_API_KEY']\n")
    warn, keys = channels.portability(c, [(src, "engine/make.py")])
    assert keys == {"PEXELS_API_KEY"} and len(warn) == 2 and "other-skill" in warn[1] and "plain" not in warn[1], warn
    drop(c)
    config.KEYS, config.LOGS, automation.QUEUE, config.SKILLS, pcsetup.claude_login = keep
print("SETUP_OK")
