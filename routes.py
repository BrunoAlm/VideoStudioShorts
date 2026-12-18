"""Every HTTP path the UI calls: one function per path, in the GET, POST or SESSION table.
"""
import config, episodes, analytics, channels, automation, sessions, pcsetup, system, codex, updater
import editor, youtube
import brands, project, render, strips, providers
import hashlib, json, os, queue, re, shutil, subprocess, tempfile, threading, time, webbrowser
from urllib.parse import quote

# ---------- HTTP routes ----------
# One function per route, kept in GET / POST / SESSION under its exact path. A route answers with the JSON object,
# with (object, status), or with SENT when it wrote the response itself (a file, the event stream).
#   GET      fn(h, q)         h: the Handler; q: the query string as {name: first value}
#   POST     fn(h, body, c)   body: the JSON sent; c: the channel of body["ch"], or None
#   SESSION  fn(body, s)      a POST to s, the conversation of body["ch"] + body["ep"]; no return value = {"ok": true}
# A new route is a new function here (simple mode's: in routes_brand.py) and nothing else. test_routes.py checks that every path the UI calls has one.
GET, POST, SESSION = {}, {}, {}
SENT = object()


def route(table, *paths):
    def add(fn):
        for p in paths:
            assert p not in table, p  # a second function for the same path would silently replace the first
            table[p] = fn
        return fn
    return add


def ep_notes(c, slug):
    """(episode folder, the folder its notes live in) of a known episode, else (None, None). Notes never go into out/."""
    folder = next((f for s, f, _ in episodes.scan(c) if s == slug), None) if c else None
    return folder, folder and editor.notes_home(folder, config.LOGS, c["id"], slug)


def in_episode(fn):
    """An Editor-tab POST, inside one known episode: fn also gets the episode folder (lanes_folder) and its notes folder."""
    def run(h, body, c):
        lanes_folder, folder = ep_notes(c, body.get("slug"))
        if not folder: return {"error": "unknown episode"}, 404
        return fn(h, body, c, lanes_folder, folder)
    return run


@route(GET, "/api/state")
def get_state(h, q):
    models, conversation_providers = {}, {}
    with sessions.CONVS:
        channel_providers = providers.channel_settings()
        for key, agent in sessions.agents_all().items():
            ch, _, ep = key.partition(":")
            c = config.CH.get(ch)
            if not c or not isinstance(agent, dict): continue
            runtime = agent.get("runtime")
            if runtime == "codex" and not sessions.claude_only(c, ep):
                conversation_providers[key] = "codex"
                if agent.get("model"): models[key] = "codex:" + agent["model"]
            elif runtime == "claude":
                p = channel_providers.get(ch, {}).get("provider", "claude")
                conversation_providers[key] = p if p != "codex" else "claude"
                if agent.get("model"): models[key] = agent["model"]
        for key, s in sessions.convs.items():
            models[key] = s.model
            conversation_providers[key] = s._prov()["provider"]
        efforts = {k: s.effort for k, s in sessions.convs.items()}
    return {"stages": [{"id": i, "label": l, "gate": g, "desc": d} for i, l, g, d in config.STAGES],
            "channels": channels.channels_state(),
            "models": models, "efforts": efforts, "conversationProviders": conversation_providers, "channelProviders": channel_providers,
            "fresh": [c["id"] for c in config.CHANNELS if f"{c['id']}:new" in sessions.epconv() or getattr(sessions.convs.get(f"{c['id']}:new"), "session_id", None)],
            "limits": plan_limits(), "prefs": config.load_prefs(), "deliveries": os.path.basename(config.ENTREGAS), "root": os.path.basename(config.ROOT)}


@route(GET, "/api/prefs")
def get_prefs(h, q): return config.load_prefs()


@route(GET, "/api/setup")
def get_setup(h, q):
    if "fresh=1" in h.path: pcsetup.AUTH["at"] = pcsetup.CODEX["at"] = 0
    return pcsetup.setup_state()


@route(GET, "/api/conversations")
def get_conversations(h, q): return sessions.conversations()


@route(GET, "/api/status")
def get_status(h, q): return episodes.statuses()


def plan_limits():
    """Both plans' usage: Claude's from its sessions, ChatGPT's from Codex's session logs."""
    return {"claude": sessions.load_limits(), "codex": codex.load_limits()}


@route(GET, "/api/limits")
def get_limits(h, q): return plan_limits()


@route(GET, "/api/yt")
def get_yt(h, q): return youtube.state()


@route(GET, "/api/yt/uploads")
def get_yt_uploads(h, q): return episodes.UPLOADS


@route(GET, "/api/yt/report")
def get_yt_report(h, q):  # the last saved report (no YouTube call), Claude's conclusions and a running fetch
    c = config.CH.get(q.get("ch"))
    if not c: return {"error": "unknown channel"}, 404
    return {"report": analytics.an_read(c, "youtube.json"), "job": analytics.REPORTS.get(c["id"]), **analytics.an_state(c)}


@route(GET, "/api/an/video")
def get_an_video(h, q):  # one video's analyses (its page and its episode) and a running "Nova análise"
    c, vid = config.CH.get(q.get("ch")), q.get("v", "")
    if not c or not re.fullmatch(analytics.AN_KEY, vid): return {"error": "bad request"}, 400
    return {"job": analytics.REPORTS.get(f"{c['id']}:{vid}"), **analytics.an_state(c, vid)}


@route(GET, "/api/an/episode")
def get_an_episode(h, q):  # the episode's checklist (saved, else the channel analysis' next list) and its video
    c = config.CH.get(q.get("ch"))
    folder = next((f for s, f, _ in episodes.scan(c) if s == q.get("slug")), None) if c else None
    if not folder: return {"error": "not found"}, 404
    m = analytics.ep_meta(folder)
    return {"todo": m.get("todo") or analytics.an_todo(c), "saved": bool(m.get("todo")), "vid": (m.get("youtube") or {}).get("id")}


@route(GET, "/api/yt/overview")
def get_yt_overview(h, q): return analytics.overview()


@route(GET, "/api/yt/analysis")
def get_yt_analysis(h, q):  # one earlier analysis, by its file name (v: of one video)
    c, n, vid = config.CH.get(q.get("ch")), q.get("n", ""), q.get("v") or None
    if not c or (vid and not re.fullmatch(analytics.AN_KEY, vid)) or n not in analytics.an_history(c, vid): return {"error": "not found"}, 404
    return {"text": analytics.an_read(c, os.path.join("analises", n), vid)}


@route(GET, "/api/yt/video")
def get_yt_video(h, q):  # one video's daily numbers, traffic and retention curve for the dashboard
    c, vid, pub = config.CH.get(q.get("ch")), q.get("id", ""), q.get("pub", "")
    if not c or not re.fullmatch(r"[\w-]{11}", vid) or not re.fullmatch(r"\d{4}-\d\d-\d\d", pub): return {"error": "bad request"}, 400
    t, got = analytics.YT_VIDEO.get((c["id"], vid), (0, None))
    if time.time() - t > 600:
        try: got = youtube.video(c["id"], vid, pub); analytics.YT_VIDEO[(c["id"], vid)] = (time.time(), got)
        except youtube.YTError as e: return {"error": str(e)}, 502
    return {**got, "file": analytics.ep_video(c, vid)}  # file: the episode's mp4, played on the retention chart


@route(GET, "/api/yt/stats")
def get_yt_stats(h, q):  # {video id: numbers} of one channel's posted episodes
    c = config.CH.get(q.get("ch"))
    if not c: return {"error": "unknown channel"}, 404
    try: return analytics.yt_stats(c, q.get("fresh") == "1")
    except youtube.YTError as e: return {"error": str(e)}, 502


@route(GET, "/yt/callback")
def get_yt_callback(h, q):  # Google sends the browser back here after the user allows the app
    try: analytics.YT_STATS.pop(youtube.finish(q.get("code", ""), q.get("state", ""), f"http://127.0.0.1:{h.server.server_port}/yt/callback"), None); ok = True
    except (youtube.YTError, KeyError) as e: ok, err = False, str(e)
    b = (config.L("YouTube conectado. Pode fechar esta aba e voltar ao Video Studio.", "YouTube connected. You can close this tab and go back to Video Studio.",
           "YouTube conectado. Puedes cerrar esta pestaña y volver a Video Studio.") if ok else "YouTube: " + err + (" " + q["error"] if q.get("error") else "")).encode()
    h.send_response(200 if ok else 400); h.send_header("Content-Type", "text/plain; charset=utf-8")
    h.send_header("Content-Length", str(len(b))); h.end_headers(); h.wfile.write(b)
    return SENT


@route(GET, "/api/queue")
def get_queue(h, q): return automation.queue_get().get(q.get("ch", ""), [])


@route(GET, "/api/yt/outliers")
def get_yt_outliers(h, q):  # the idea hunt: videos about a niche that beat their channel's average, via this channel's YouTube login
    if q.get("ch") not in config.CH: return {"error": "unknown channel"}, 400
    if not q.get("q", "").strip(): return {"error": "empty search"}, 400
    try: return youtube.outliers(q["ch"], q["q"].strip()[:100], int(q.get("days") or 0), q.get("kind", "any"), q.get("lang") or None, n=150,
                                region=(q.get("region") or "")[:100] or None, order=q.get("order", "viewCount"))
    except (youtube.YTError, ValueError) as e: return {"error": str(e)}, 502


@route(GET, "/api/task_out")
def get_task_out(h, q):
    s = sessions.convs.get(q.get("k", "")); sh = s and s.shells.get(q.get("id"))
    return {"text": sessions.task_output(*sh[:2])} if sh else {}, 200 if sh else 404


@route(GET, "/api/assets")
def get_assets(h, q):
    c = config.CH.get(q.get("ch"))
    folder = next((f for s, f, _ in episodes.scan(c) if s == q.get("slug")), None) if c else None
    return episodes.assets(c, q["slug"], folder) if folder else {}, 200 if folder else 404


@route(GET, "/api/timeline")
def get_timeline(h, q):  # the Editor tab: one video of one episode with its lanes
    c = config.CH.get(q.get("ch"))
    folder = next((f for s, f, _ in episodes.scan(c) if s == q.get("slug")), None) if c else None
    tl = editor.timeline(c["id"], folder, episodes.assets(c, q["slug"], folder), q.get("video")) if folder else None
    if tl:  # what the engine lets the Review tab run itself, and the posted video (retention curve)
        tl["commands"] = sorted(channels.commands(c))
        try:
            with open(os.path.join(folder, "episode.json"), encoding="utf-8") as f: tl["yt"] = (json.load(f).get("youtube") or {}).get("id")
        except (OSError, ValueError, AttributeError): tl["yt"] = None
    return tl or {"error": "not found"}, 200 if tl else 404


@route(GET, "/api/issues")
def get_issues(h, q):  # black, frozen, silent stretches and loudness of one video, by ffmpeg
    p = q.get("p", "")
    if not (episodes.readable(p) and p.lower().endswith(".mp4")): return {"error": "forbidden"}, 403
    return editor.issues(os.path.realpath(p), os.path.join(config.LOGS, "issues"))


@route(GET, "/api/yt/retention")
def get_yt_retention(h, q):  # audience retention of an episode's posted video
    c = config.CH.get(q.get("ch"))
    folder = next((f for s, f, _ in episodes.scan(c) if s == q.get("slug")), None) if c else None
    try:
        with open(os.path.join(folder or "", "episode.json"), encoding="utf-8") as f: vid = (json.load(f).get("youtube") or {}).get("id")
    except (OSError, ValueError, AttributeError): vid = None
    if not vid: return {"error": "not posted"}, 404
    try: return {"id": vid, "curve": youtube.retention(c["id"], vid)}
    except youtube.YTError as e: return {"error": str(e)}, 502


@route(GET, "/api/engine_cmd")
def get_engine_cmd(h, q):  # the command last run from the Review tab for this channel, while it runs and after
    run = channels.RUNS.get(q.get("ch", "")) or {}
    return {k: run.get(k) for k in ("cmd", "slug", "code", "png")} | ({"tail": run.get("out", "")[-600:]} if run.get("code") else {})


@route(GET, "/api/notes")
def get_notes(h, q):
    folder, home = ep_notes(config.CH.get(q.get("ch")), q.get("slug"))
    if not folder: return {"error": "not found"}, 404
    return editor.load_notes(home)


@route(GET, "/api/stills")
def get_stills(h, q):  # the user's ✓/✗ on each loose frame (Teste page, Revisar)
    c = config.CH.get(q.get("ch")); folder, home = ep_notes(c, q.get("slug"))
    if not folder: return {"error": "not found"}, 404
    return editor.live_ratings(editor.load_stills(home), episodes.assets(c, q["slug"], folder)["stills"]["tries"])


@route(GET, "/api/peaks")
def get_peaks(h, q):  # waveform of a stem or video, 10 ms buckets
    p = q.get("p", "")
    if not episodes.readable(p): return {"error": "forbidden"}, 403
    return editor.peaks(os.path.realpath(p), os.path.join(config.LOGS, "peaks"))


@route(GET, "/api/strip")
def get_strip(h, q):  # filmstrip of an episode video, for the shots on Revisar's timeline
    p = q.get("p", "")
    if not episodes.readable(p): return {"error": "forbidden"}, 403
    out = strips.strip_file(os.path.realpath(p), os.path.join(config.LOGS, "editor", "strips"), 40)
    return {"url": "/file?p=" + quote(out) if out else None}


@route(GET, "/file")
def get_file(h, q):
    if episodes.readable(q.get("p", "")): return h._file(os.path.realpath(q["p"]))
    return {"error": "not found"}, 404


@route(GET, "/thumb")
def get_thumb(h, q):  # one frame at 1 s (or at "at" s), cached per file version, so previews show without loading the video
    p = q.get("p", "")
    if not (episodes.readable(p) and os.path.isfile(p) and p.lower().endswith((".mp4", ".png"))): return {"error": "not found"}, 404
    try: at = min(600, max(0, round(float(q.get("at", 1)))))
    except (ValueError, OverflowError): at = 1
    t = os.path.join(config.LOGS, "thumbs", hashlib.md5(f"{p}{os.path.getmtime(p)}{'' if at == 1 else at}".encode()).hexdigest() + ".jpg")
    if not os.path.exists(t):
        os.makedirs(os.path.dirname(t), exist_ok=True)
        tmp = f"{t}.{threading.get_ident()}.jpg"
        with episodes.THUMBS: subprocess.run(["ffmpeg", "-v", "error", "-n", *(["-ss", str(at)] if p.lower().endswith(".mp4") else []), "-i", p, "-frames:v", "1", "-vf", "scale=270:-2", tmp],
                                    capture_output=True, creationflags=system.NOWIN)
        if not os.path.exists(tmp): return {"error": "no frame"}, 500
        os.replace(tmp, t)
    return h._file(t)


@route(GET, "/events")
def get_events(h, q):
    h.send_response(200); h.send_header("Content-Type", "text/event-stream")
    h.send_header("Cache-Control", "no-cache"); h.end_headers()
    q = sessions.bus.subscribe()
    try:
        while True:
            try: data = "data: " + json.dumps(q.get(timeout=15), ensure_ascii=False) + "\n\n"
            except queue.Empty: data = ": ping\n\n"
            h.wfile.write(data.encode()); h.wfile.flush()
    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError): pass
    finally: sessions.bus.unsubscribe(q)
    return SENT


def post_engine_import(h):  # the one POST without a JSON body: it is the pack file itself; ?example=1: the bundled example channel
    fd, tmp = tempfile.mkstemp(suffix=".zip")
    try:
        with os.fdopen(fd, "wb") as f:
            left = int(h.headers.get("Content-Length", 0))
            while left > 0:
                b = h.rfile.read(min(left, 1 << 20))
                if not b: break
                f.write(b); left -= len(b)
        if "example=1" in h.path: shutil.make_archive(tmp[:-4], "zip", config.EXAMPLE)
        r, err = channels.import_engine(tmp, "overwrite=1" in h.path)
    finally: os.remove(tmp)
    return ({"error": err[0]}, err[1]) if err else r


@route(POST, "/api/prefs")
def post_prefs(h, body, c): return config.save_prefs(body)


@route(GET, "/api/storage")
def get_storage(h, q): return channels.storage()


@route(POST, "/api/storage")
def post_storage(h, body, c):  # the generation folder of new channels and brands; existing projects stay where they are
    try: config.set_generation_root(body.get("root"))
    except (OSError, ValueError) as e: return {"error": str(e)}, 400
    return channels.storage()


@route(POST, "/api/channel_storage")
def post_channel_storage(h, body, c):  # move one project, with all its files, to another base folder
    import routes_brand  # late: it imports this module
    if c and c.get("kind") == "brand" and routes_brand.EXPORTING.locked():
        return {"error": "O projeto está trabalhando agora. Espere terminar para mover a pasta."}, 409
    r, err = channels.relocate(str(body.get("ch", "")), body.get("root"))
    return ({"error": err[0]}, err[1]) if err else r


def busy():
    """Something an update would cut: a Claude or Codex turn, a YouTube upload or fetch, a brand video's export."""
    import routes_brand  # late: it imports this module
    return any(s.running for s in sessions.convs.values()) or any(u.get("running") for u in episodes.UPLOADS.values()) \
        or any(r.get("running") for r in analytics.REPORTS.values()) or routes_brand.EXPORTING.locked()


@route(GET, "/api/update")
def get_update(h, q):  # the footer: this version and the newest release; ?refresh=1 asks GitHub now
    updater.check(force=q.get("refresh") == "1")
    return updater.status(busy())


@route(POST, "/api/update")
def post_update(h, body, c):  # install the newest release now (the footer's button, or by itself when nothing is working)
    if busy() and not body.get("force"): return {"error": "Espere o trabalho em andamento terminar."}, 409
    err = updater.install()
    return ({"error": err}, 400) if err else {"ok": True}


@route(POST, "/api/setup/fix")
def post_setup_fix(h, body, c):  # an installer step again, from the Configuração page
    try: pcsetup.run_fix(str(body.get("step", "")))
    except ValueError as e: return {"error": str(e)}, 400
    return {"ok": True}


@route(POST, "/api/setup/readme")
def post_setup_readme(h, body, c):  # the channel engine's README, in the PC's own viewer
    f = pcsetup.engine_readme(c) if c else ""
    if not f: return {"error": "no README"}, 404
    system.open_path(f)
    return {"ok": True}


@route(POST, "/api/setup/key")
def post_setup_key(h, body, c):  # an API key a channel declares; the value never comes back to the page
    try: config.set_key(str(body.get("name", "")), body.get("value"), pcsetup.key_names())
    except (ValueError, OSError) as e: return {"error": str(e)}, 400
    return {"ok": True}


@route(POST, "/api/open")
def post_open(h, body, c):  # only the deliveries root or a known episode/delivery folder
    target = config.ENTREGAS
    if c:
        ep = next((e for e in episodes.scan(c) if e[0] == body.get("slug")), None)
        if ep: target = ep[1] if body.get("which") == "folder" else episodes.collect(c, ep[0], ep[2])  # collect: the links exist even if no delivery pass ran yet
    os.makedirs(target, exist_ok=True) if target.startswith(config.ENTREGAS) else None
    system.open_path(target)
    return {"ok": True}


@route(POST, "/api/reveal")
def post_reveal(h, body, c):  # open Explorer with the file selected
    p = str(body.get("p", ""))
    if not (episodes.readable(p) and os.path.isfile(p)): return {"error": "not found"}, 404
    system.reveal(p)
    return {"ok": True}


@route(POST, "/api/layout")
def post_layout(h, body, c):  # order and "Postados" folder of one channel's episodes
    if not c: return {"error": "unknown channel"}, 400
    lay = episodes.layout()
    lay[c["id"]] = {k: [str(x) for x in body.get(k, [])] for k in ("order", "posted")}
    os.makedirs(config.LOGS, exist_ok=True)
    with open(episodes.LAYOUT, "w", encoding="utf-8") as f: json.dump(lay, f, ensure_ascii=False, indent=1)
    return {"ok": True}


@route(POST, "/api/still_rate")
@in_episode
def post_still_rate(h, body, c, lanes_folder, folder):  # only names of this episode's own stills, never a path
    tries = episodes.assets(c, body["slug"], lanes_folder)["stills"]["tries"]; paths = {f["name"]: f["path"] for f in tries}
    name = str(body.get("name", ""))
    if name not in paths: return {"error": "unknown still"}, 404
    return editor.live_ratings(editor.rate_still(folder, name, body.get("r"), body.get("why"), body.get("text")), tries)


@route(POST, "/api/stills_send")
@in_episode
def post_stills_send(h, body, c, lanes_folder, folder):
    tries = episodes.assets(c, body["slug"], lanes_folder)["stills"]["tries"]; paths = {f["name"]: f["path"] for f in tries}
    try: n = editor.send_stills(folder, body["slug"], paths, sessions.conv(c["id"], body["slug"]).say, config.L)
    except Exception as e: return {"error": str(e)}, 500
    return {"sent": n}


@route(POST, "/api/word")
@in_episode
def post_word(h, body, c, lanes_folder, folder):  # a caption fix on the Speech lane: out/timeline.json when the engine keeps one, and a note for Claude
    old, new = str(body.get("old", "")), str(body.get("w", "")).strip()[:60]
    if not new or new == old: return {"error": "nothing to change"}, 400
    try: t0 = float(body.get("t0"))
    except (TypeError, ValueError): return {"error": "bad word"}, 400
    v = str(body.get("path", ""))
    fixed = editor.set_word(lanes_folder, old, new, t0, v if v and episodes.readable(v) else None)
    n = editor.save_note(folder, {"video": str(body.get("video", "")), "t0": t0, "t1": t0, "frame": int(body.get("frame", 0)),
                                  "text": config.L(f"Legenda: “{old}” → “{new}”" + (" (já gravado em out/timeline.json; refaça o vídeo)" if fixed else ""),
                                            f"Caption: “{old}” → “{new}”" + (" (already saved in out/timeline.json; render the video again)" if fixed else ""),
                                            f"Subtítulo: “{old}” → “{new}”" + (" (ya guardado en out/timeline.json; vuelve a renderizar)" if fixed else ""))})
    return {"fixed": fixed, "note": n}


@route(POST, "/api/note")
@in_episode
def post_note(h, body, c, lanes_folder, folder):
    n = editor.save_note(folder, body.get("note") or {})
    return n if n else ({"error": "unknown note"}, 404)


@route(POST, "/api/note_delete")
@in_episode
def post_note_delete(h, body, c, lanes_folder, folder):
    return {"ok": True} if editor.delete_note(folder, str(body.get("id", ""))) else ({"error": "unknown note"}, 404)


BRAND_VIDEO = "project.json"  # what a brand video's notes name as their video


@route(POST, "/api/note_frame")
@in_episode
def post_note_frame(h, body, c, lanes_folder, folder):
    v = str(body.get("video", ""))
    if brand_of(c):  # a brand video has no mp4 while it is edited: the frame is drawn from its layers
        if v != BRAND_VIDEO: return {"error": "forbidden"}, 403
        try: t = max(0.0, float(body.get("t") or 0))
        except (TypeError, ValueError): return {"error": "bad time"}, 400
    else:
        still = v.lower().endswith(".png") and os.path.normcase(os.path.realpath(v)) in {
            os.path.normcase(os.path.realpath(f["path"])) for f in episodes.assets(c, body["slug"], lanes_folder)["stills"]["tries"]}  # a loose frame of this episode
        if not (episodes.readable(v) and (v.lower().endswith(".mp4") or still)): return {"error": "forbidden"}, 403
    if not any(n["id"] == body.get("id") for n in editor.load_notes(folder)): return {"error": "unknown note"}, 404
    if brand_of(c): v = render.frame(lanes_folder, [t])["frames"][0]
    frames = [int(f) for f in (body["frames"] if isinstance(body.get("frames"), list) else [body.get("frame", 0)])][:16]
    return {"imgs": editor.note_frame(folder, os.path.realpath(v), frames, body.get("drawings") or body.get("drawing"), body["id"],
                                       keep=bool(body.get("keep")), redo=body.get("redo") or (), strokes=body.get("strokes"))}


@route(POST, "/api/notes_send")
@in_episode
def post_notes_send(h, body, c, lanes_folder, folder):  # one message to the episode's own conversation; notes stay open if it fails
    sl = body["slug"]
    tl = ({"lanes": brands.note_lanes(project.load(lanes_folder)[0])} if brand_of(c) else
          editor.timeline(c["id"], lanes_folder, episodes.assets(c, sl, lanes_folder), None)) or {"lanes": {}}
    stills = {f["name"]: f["path"] for f in episodes.assets(c, sl, lanes_folder)["stills"]["tries"]}
    try: n = editor.send(folder, tl["lanes"], set(body.get("ids") or []), sessions.conv(c["id"], sl).say, stills, config.L)
    except Exception as e: return {"error": str(e)}, 500
    return {"sent": n}


@route(POST, "/api/engine_cmd")
def post_engine_cmd(h, body, c):  # run the engine's own frame / stills / test / final command, no Claude needed
    slug = body.get("slug")
    folder = next((f for sl, f, _ in episodes.scan(c) if sl == slug), None) if c else None
    if not folder: return {"error": "unknown episode"}, 404
    try: t = max(0.0, float(body.get("t") or 0))
    except (TypeError, ValueError): return {"error": "bad time"}, 400
    try: r = channels.engine_cmd(c, slug, str(body.get("cmd", "")), t, folder)
    except ValueError as e: return {"error": str(e)}, 400
    except RuntimeError as e: return {"error": str(e)}, 409 if str(e) == "busy" else 500
    return {k: r.get(k) for k in ("cmd", "code", "png")}


@route(POST, "/api/script_save")
def post_script_save(h, body, c):  # the Roteiro page: an edited script becomes the next version, then Claude is told
    slug, base, text = body.get("ep"), str(body.get("base", "")), body.get("text")
    folder = next((f for sl, f, _ in episodes.scan(c) if sl == slug), None) if c else None
    if not folder: return {"error": "unknown episode"}, 400
    if not isinstance(text, str) or not text.strip(): return {"error": "empty script"}, 400
    real, root = os.path.realpath(base), os.path.realpath(folder)
    known = {os.path.realpath(f["path"]) for f in episodes.assets(c, slug, folder)["script"]["tries"]}
    if real not in known or not real.startswith(root + os.sep) or not real.lower().endswith((".md", ".txt")):
        return {"error": "not an editable script of this episode"}, 400
    with open(real, "rb") as f: crlf = b"\r\n" in f.read()  # keep the base's line endings, so the diff shows only the edit
    text = text.replace("\r\n", "\n")
    try: new = episodes.next_version(os.path.dirname(real), os.path.basename(real), text.replace("\n", "\r\n") if crlf else text)
    except OSError as e: return {"error": str(e)}, 409
    sessions.conv(c["id"], slug).say(config.L(
        f"Salvei pelo Video Studio uma versão nova do roteiro de {slug}: {new}, editada a partir de {real}. "
        f"Compare as duas (diff) e refaça só o que a mudança pede. Antes de etapas caras (voz paga, render final), me pergunte.",
        f"I saved a new version of the script of {slug} from Video Studio: {new}, edited from {real}. "
        f"Compare the two (diff) and redo only what the change asks for. Before costly steps (paid voice, final render), ask me.",
        f"Guardé desde Video Studio una versión nueva del guion de {slug}: {new}, editada a partir de {real}. "
        f"Compara las dos (diff) y rehaz solo lo que pide el cambio. Antes de pasos caros (voz de pago, render final), pregúntame."))
    return {"file": new}


@route(POST, "/api/yt/report")
def post_yt_report(h, body, c):  # the channel's numbers into _analytics/ in a thread; analyze=1 also asks Claude to read them
    if not c: return {"error": "unknown channel"}, 400
    job = analytics.REPORTS.setdefault(c["id"], {})
    if not job.get("running"):
        job.update(running=True, step="", error=None)
        threading.Thread(target=analytics.yt_report_job, args=(c, bool(body.get("analyze")), str(body.get("scope") or "")), daemon=True).start()
    return job


@route(POST, "/api/an/video")
def post_an_video(h, body, c):  # one video's "Nova análise"
    vid = str(body.get("v") or "")
    if not c or not re.fullmatch(analytics.AN_KEY, vid): return {"error": "bad request"}, 400
    job = analytics.REPORTS.setdefault(f"{c['id']}:{vid}", {})
    if not job.get("running"):
        job.update(running=True, step="", error=None)
        threading.Thread(target=analytics.an_cmp_job if "." in vid else analytics.an_video_job, args=(c, vid), daemon=True).start()
    return job


@route(POST, "/api/an/todo")
def post_an_todo(h, body, c):  # the episode checklist's ticks
    ep = next((e for e in episodes.scan(c) if e[0] == body.get("slug")), None) if c else None
    items = body.get("items")
    if not ep or not isinstance(items, list): return {"error": "bad request"}, 400
    items = [{"do": str(x.get("do", ""))[:300], "why": str(x.get("why", ""))[:300], "done": bool(x.get("done"))} for x in items[:12] if isinstance(x, dict)]
    episodes.ep_update(c, ep[0], lambda e: e.update(todo={"from": str(body.get("from") or "")[:20], "items": items}))
    return {"ok": True}


@route(POST, "/api/yt/analysis_delete")
def post_yt_analysis_delete(h, body, c):  # the Apagar button on the Análises page: n "" = the current one, else a file in analises/
    n, vid = str(body.get("n") or ""), body.get("v") or None
    if not c or (vid and not re.fullmatch(analytics.AN_KEY, str(vid))): return {"error": "bad request"}, 400
    x = analytics.an_current(c, vid)[0] if not n else os.path.join(analytics.an_dir(c, vid), "analises", n) if n in analytics.an_history(c, vid) else None
    if not x: return {"error": "not found"}, 404
    os.remove(x)
    return {"ok": True}


@route(POST, "/api/yt/client")
def post_yt_client(h, body, c):  # the user's OAuth client JSON, pasted in the YouTube dialog
    try: youtube.set_client(str(body.get("text", "")))
    except youtube.YTError as e: return {"error": str(e)}, 400
    return youtube.state()


@route(POST, "/api/yt/connect")
def post_yt_connect(h, body, c):  # Google's consent page in the default browser; it comes back to /yt/callback
    if not c: return {"error": "unknown channel"}, 400
    try: webbrowser.open(youtube.auth_url(f"http://127.0.0.1:{h.server.server_port}/yt/callback", c["id"]))
    except youtube.YTError as e: return {"error": str(e)}, 400
    return {"ok": True}


@route(POST, "/api/yt/forget")
def post_yt_forget(h, body, c):
    if c: youtube.forget(c["id"]); analytics.YT_STATS.pop(c["id"], None)
    return youtube.state()


@route(POST, "/api/yt/link")
def post_yt_link(h, body, c):  # an episode posted outside the app, or "" to unlink it
    ep = next((e for e in episodes.scan(c) if e[0] == body.get("slug")), None) if c else None
    if not ep: return {"error": "unknown episode"}, 404
    url = str(body.get("url", "")).strip(); vid = youtube.video_id(url)
    if url and not vid: return {"error": "not a YouTube link"}, 400
    episodes.set_youtube(c, ep[0], vid and {"id": vid, "at": time.strftime("%Y-%m-%d %H:%M")})
    return {"id": vid}


@route(POST, "/api/yt/upload")
def post_yt_upload(h, body, c):
    ep = next((e for e in episodes.scan(c) if e[0] == body.get("slug")), None) if c else None
    if not ep: return {"error": "unknown episode"}, 404
    if not ep[2]: return {"error": "not delivered"}, 400
    pa = str(body.get("publish_at") or "") or None
    if pa and not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d(\.\d+)?)?Z", pa): return {"error": "bad publish_at"}, 400
    k = f"{c['id']}:{ep[0]}"
    with episodes.UP_LOCK:
        if episodes.UPLOADS.get(k, {}).get("running"): return {"error": "already uploading"}, 409
        episodes.UPLOADS[k] = {"running": True, "pct": 0, "error": None, "title": youtube.clean(body.get("title"), 100)}
    tags = [str(t) for t in body.get("tags") or [] if str(t).strip()] if isinstance(body.get("tags"), list) else []
    threading.Thread(target=episodes.yt_upload_job, args=(c, ep[0], episodes.newest(ep[2]), body.get("title"), body.get("desc"),
                                                 str(body.get("privacy", "private")), pa, tags), daemon=True).start()
    return {"started": True}


@route(POST, "/api/mode")
def post_mode(h, body, c):
    if not c: return {"error": "unknown channel"}, 400
    try: return automation.mode_set(c["id"], body.get("mode"), body.get("times"))
    except ValueError as e: return {"error": str(e)}, 400


@route(POST, "/api/yt/pick")
def post_yt_pick(h, body, c):  # Ideias: Claude picks the best hunted videos for this channel
    if not c or not isinstance(body.get("videos"), list): return {"error": "bad request"}, 400
    try: return analytics.pick_ideas(c, body["videos"], str(body.get("lang") or "pt"))
    except ValueError as e: return {"error": str(e)}, 502


@route(POST, "/api/queue")
def post_queue(h, body, c):
    if not c: return {"error": "unknown channel"}, 400
    return automation.queue_op(c["id"], body)


@route(POST, "/api/engine_export")
def post_engine_export(h, body, c):
    if not c or c.get("layout") != "generic": return {"error": "unknown channel"}, 400
    try: out, n, size, warn = channels.export_engine(c)
    except (ValueError, OSError) as e: return {"error": str(e)}, 400
    if body.get("reveal"): system.reveal(out)
    return {"path": out, "files": n, "size": size, "warnings": warn}


@route(POST, "/api/channel_new")
def post_channel_new(h, body, c):  # then Claude studies the style in the conversation "<id>:_style"
    c, err = channels.new_channel(body.get("name"), body.get("refs"), body.get("prompt"))
    if err: return {"error": err[0]}, err[1]
    try: sessions.conv(c["id"], "_style").say(automation.style_msg(c))
    except Exception as e: return {"id": c["id"], "error": str(e)}
    return {"id": c["id"]}


@route(POST, "/api/episode_delete")
def post_episode_delete(h, body, c):
    err = channels.delete_episode(str(body.get("ch", "")), str(body.get("slug", "")))
    return ({"error": err[0]}, err[1]) if err else {"ok": True}


@route(POST, "/api/channel_delete")
def post_channel_delete(h, body, c):
    err = channels.delete_channel(str(body.get("ch", "")))
    return ({"error": err[0]}, err[1]) if err else {"ok": True}


@route(SESSION, "/api/say")
def s_say(body, s): s.say(body["text"])


@route(SESSION, "/api/perm")
def s_perm(body, s): s.answer(body["rid"], body["allow"], body.get("answers"))


@route(SESSION, "/api/interrupt")
def s_interrupt(body, s): s.interrupt()


@route(SESSION, "/api/stop_agent")
def s_stop_agent(body, s): s.stop_agent(body["id"])


@route(SESSION, "/api/model")
def s_model(body, s):
    """A codex: model in a Claude chat, or the reverse, switches the agent: a new conversation, histories never mix."""
    import codex  # codex imports sessions
    m = body["model"]
    to = codex.Codex if str(m).startswith("codex:") else sessions.Claude
    if to is codex.Codex and sessions.claude_only(s.ch, s.ep):
        return {"error": config.L("Esta conversa é só com o Claude.", "This conversation is Claude only.", "Esta conversación es solo con Claude.")}, 400
    with sessions.CONVS:
        s = sessions.convs.get(s.key, s)
        if isinstance(s, codex.Codex) == (to is codex.Codex): return s.set_model(m)
        s.reset()
        n = to(s.ch, s.ep, m, s.effort)
        n.new_at = s.new_at
        if sessions.convs.get(s.key) is s: sessions.convs[s.key] = n
        sessions.agent_set(s.key, "codex" if to is codex.Codex else "claude", m[6:] if to is codex.Codex else m)
        e = sessions.epconv()
        if e.pop(s.key, None) is not None:
            with open(sessions.EPCONV, "w", encoding="utf-8") as f: json.dump(e, f, indent=1)
        who = "ChatGPT (Codex)" if to is codex.Codex else "Claude"
        n.emit(ev="text", agent=None, text=config.L(f"Conversa nova com {who}: os históricos de Claude e ChatGPT não se misturam.",
                                                    f"New conversation with {who}: Claude and ChatGPT histories don't mix.",
                                                    f"Conversación nueva con {who}: los historiales de Claude y ChatGPT no se mezclan."))
        return n.emit_model()


@route(SESSION, "/api/effort")
def s_effort(body, s): s.set_effort(body.get("effort"))


@route(SESSION, "/api/episode")
def s_episode(body, s): pass  # conv() above made it, with its saved conversation


@route(SESSION, "/api/new_episode")
def s_new_episode(body, s):  # a new episode already under way is kept, "Nova conversa" drops it
    return {"kept": bool(s.session_id or s.running)}


@route(SESSION, "/api/reset")
def s_reset(body, s):
    with sessions.CONVS:
        s.reset()
        if not s.ep:
            s.new_at = time.time(); m = sessions.epconv()
            if m.pop(s.key, None):
                with open(sessions.EPCONV, "w", encoding="utf-8") as f: json.dump(m, f, indent=1)


@route(SESSION, "/api/attach")
def s_attach(body, s):
    with sessions.CONVS:
        if s.alive() and s.pending: return {"error": "busy"}, 409
        if not s.attach(str(body.get("id", ""))): return {"error": "not found"}, 404


@route(SESSION, "/api/task_open")
def s_task_open(body, s):
    sh = s.shells.get(body.get("id"))
    if not sh: return {"error": "not found"}, 404
    sessions.tail_console(*sh)


@route(SESSION, "/api/terminal")
def s_terminal(body, s):
    text = str(body.get("text", ""))
    if not re.fullmatch(r"/[\w:-]+( [^\r\n]*)?", text): return {"error": "not a command"}, 400
    s.terminal(text)


@route(SESSION, "/api/approve")
def s_approve(body, s):
    # "final_ok": the user's OK on the finished video (Aprovar final), not a stage gate; cleanup and retro follow
    gate = "Final" if body.get("stage") == "final_ok" else next((l for i, l, g, _ in config.STAGES if g and i == body.get("stage")), None)
    if not gate or not any(e[0] == body.get("slug") for e in episodes.scan(s.ch)): return {"error": "bad stage"}, 400
    episodes.approve(s.ch, body["slug"], body["stage"])
    slug, en_g, es_g = body["slug"], *config.GATE_L.get(body["stage"], (gate, gate))
    s.say(config.L(f"Aprovei o vídeo final do episódio {slug} no Video Studio (gravado em episode.json). Agora:\n"
            "1. Limpeza: liste o que vai apagar (testes, frames, versões antigas) e me pergunte se pode. Só apague depois do meu OK.\n"
            "2. Retro: proponha as melhorias nas skills e no motor e me mostre cada trecho para aprovar antes de gravar.",
            f"I approved the final video of episode {slug} in Video Studio (saved in episode.json). Now:\n"
            "1. Cleanup: list what you will delete (tests, frames, old versions) and ask me first. Delete only after my OK.\n"
            "2. Retro: propose the improvements to the skills and the engine, and show me each piece to approve before saving it.",
            f"Aprobé el video final del episodio {slug} en Video Studio (guardado en episode.json). Ahora:\n"
            "1. Limpieza: enumera lo que vas a borrar (pruebas, fotogramas, versiones viejas) y pregúntame si puedo. Borra solo después de mi OK.\n"
            "2. Retro: propón las mejoras en las skills y en el motor, y muéstrame cada parte para aprobarla antes de guardarla.")
          if body["stage"] == "final_ok" else
          config.L(f"Aprovei a etapa {gate} do episódio {slug} no Video Studio (gravado em episode.json). Pode seguir.",
            f"I approved the {en_g} step of episode {slug} in Video Studio (saved in episode.json). Go ahead.",
            f"Aprobé la etapa {es_g} del episodio {slug} en Video Studio (guardado en episode.json). Puedes seguir."))


def brand_of(c):
    return c if brands.is_brand(c) else None


import routes_brand  # noqa: E402,F401  simple mode's paths, put in the same tables (it imports this module)
