"""What an episode is on disk: its folder, stage, files, versions, deliveries and its YouTube post.
"""
import config, analytics
import editor, youtube
import glob, json, os, re, shutil, threading, time
from urllib.parse import quote

# ---------- episodes and deliveries ----------
def newest(paths):
    return max(paths, key=os.path.getmtime) if paths else None


def scan(ch):
    """[(slug, episode folder, [delivered files])], read from the channel's own folders."""
    if ch.get("layout") != "generic": return config.my_channels.scan(ch)
    out = []
    for d in sorted(glob.glob(os.path.join(ch["cwd"], ch.get("eps", ""), "*"))):  # "eps": episodes in a subfolder of the channel root
        if os.path.isdir(d) and not os.path.basename(d).startswith("_"):  # _style, _engine... are not episodes
            out.append((os.path.basename(d), d, [f for f in glob.glob(os.path.join(d, "entrega", "*.mp4")) if "sem_narracao" not in f]))
    return out


def collect(ch, slug, files):
    """Hardlink delivered files into deliveries/<channel>/<slug>/. Never overwrites."""
    dst = os.path.join(config.ENTREGAS, ch["name"], slug)
    if files: os.makedirs(dst, exist_ok=True)
    for f in files:
        t = os.path.join(dst, os.path.basename(f))
        if os.path.exists(t):
            if os.path.samefile(f, t) or os.path.getsize(f) == os.path.getsize(t): continue
            root, ext = os.path.splitext(t)  # same name, new content: keep both
            t = f"{root}_{int(os.path.getmtime(f))}{ext}"
            if os.path.exists(t): continue
        try: os.link(f, t)
        except OSError: shutil.copy2(f, t)
    return dst


def status(ch, slug, folder):
    """Where an episode is: stages done (outputs on disk or gates in episode.json) and the next one."""
    g = lambda *p: [os.path.basename(f) for f in glob.glob(os.path.join(*p))]
    if ch.get("layout") == "generic":
        o, e, live = os.path.join(folder, "out"), os.path.join(folder, "entrega"), None
        fin = g(e, "*.mp4")
        has = {"script": g(folder, "script_v*.md"), "voice": g(o, "vo*.wav"), "stills": g(o, "stills", "*.png"),
               "test": g(o, "test_v*.mp4"), "test2": [f for f in g(o, "test_v*.mp4") if not f.startswith("test_v1")],
               "final": g(o, "final_v*.mp4") + fin, "deliver": fin}
    else: has, live = config.my_channels.has(ch, slug, folder)
    try:
        with open(os.path.join(folder, "episode.json"), encoding="utf-8") as f: meta = json.load(f)
    except (OSError, ValueError): meta = {}
    gates = meta.get("gates", {})
    ids = [s[0] for s in config.STAGES]
    reached = max([ids.index(k) for k, v in has.items() if v and k in ids] + [0])  # topic counts once the folder exists
    # a gate's file alone is not the user's OK: it counts once approved or once a later stage exists
    done = [i for n, (i, _, gate, _) in enumerate(config.STAGES) if n < reached or (n == reached and not gate) or i in gates]
    nxt = next((i for i in ids if i not in done), None)
    return {"done": done, "next": nxt, "delivered": bool(has["deliver"]), "render": live, "gates": gates, "yt": meta.get("youtube")}


# ---------- what an episode has made so far: script, audio, music, videos, every version ----------
ASSETS = [("script", "Roteiro"), ("voice", "Voz"), ("sfx", "SFX"), ("stills", "Stills"), ("music", "Música"), ("mix", "Mix"), ("video", "Vídeos")]


def assets(ch, slug, folder):
    """{group: {"tries": [file, ...] oldest first, "cues": [...]}} for one episode."""
    def files(*pats):
        fs = {f for p in pats for f in glob.glob(p) if os.path.isfile(f)}
        return [{"name": os.path.basename(f), "path": f, "url": "/file?p=" + quote(f) + "&v=%d" % os.path.getmtime(f), "at": os.path.getmtime(f), "size": os.path.getsize(f)}  # v: a still re-rendered under its own name must not show the browser's cached old picture
                for f in sorted(fs, key=lambda f: (os.path.getmtime(f), f))]  # the name breaks a date tie: v1 before v2
    J = os.path.join
    if ch.get("layout") == "generic":
        o = J(folder, "out")
        g = {"script": files(J(folder, "script_v*.md")), "voice": files(J(o, "vo*.wav"), J(o, "stems", "voice*.wav")),
             "sfx": files(J(o, "stem_sfx*.wav"), J(o, "stems", "sfx*.wav")), "music": files(J(o, "stem_music*.wav"), J(o, "stems", "music*.wav")), "credit": files(J(o, "music_credit.txt")), "mix": files(J(o, "mix*.wav")),
             "stills": files(J(o, "stills", "*.png"))[-24:], "video": files(J(o, "*.mp4"), J(folder, "entrega", "*.mp4"))}
    else: g = config.my_channels.groups(ch, slug, folder, files)
    g["stills"] = [f for f in g.get("stills", []) if "sheet" not in f["name"].lower()]  # loose frames only: contact sheets are hard to judge (user)
    g["stills"] = editor.current_round(g["stills"], editor.load_stills(editor.notes_home(folder, config.LOGS, ch["id"], slug)))  # redo stills leave once the new round lands
    out = {k: {"tries": g.get(k, [])} for k, _ in ASSETS}
    if g.get("cues"): out["sfx"]["cues"] = g["cues"]
    if g.get("credit"): out["music"]["credit"] = g["credit"][-1]["url"]
    out["info"] = info(ch, slug, folder)
    return out


def info(ch, slug, folder):
    """{title, desc} for YouTube, from the pipeline's own files, or None."""
    J = os.path.join
    if ch.get("layout") == "generic":
        srcs = [J(folder, "entrega", "ENTREGA.txt"), newest(glob.glob(J(folder, "script_v*.md")))]
    else: srcs = config.my_channels.info_srcs(ch, slug, folder)
    for p in filter(None, srcs):
        try:
            with open(p, encoding="utf-8") as f: txt = f.read()
        except OSError: continue
        if p.endswith(".json"):
            try: return {"title": json.loads(txt)["title"], "desc": ""}
            except (ValueError, KeyError): continue
        t = re.search(r"^(?:## )?(?:TITLE|TITULO|Title)(?: EN)?:?[ \t]*\n?[ \t]*(\S.*)$", txt, re.M)
        # the description runs until the music credit or the next header
        d = re.search(r"^(?:## )?(?:DESCRIPTION|DESCRICAO)(?: EN)?:?[ \t]*\n((?:(?!Music from|#+ |[A-Z ]{4,}:?\s*$).*\n?)*)", txt, re.M)
        g = re.search(r"^(?:## )?TAGS:?[ \t]*\n?[ \t]*(\S.*)$", txt, re.M)
        # the music licence needs its credit in the description: 7 posts went up without it (2026-12-06)
        c = re.search(r"^Music from .*\n(?:.+\n?)*", txt, re.M)
        if t: return {"title": re.sub(r"\s*\(\d+ chars\)$", "", t.group(1).strip()),
                      "desc": "\n\n".join(filter(None, [d.group(1).strip() if d else "", c.group(0).strip() if c else ""])),
                      "tags": [x.strip(" #") for x in g.group(1).split(",") if x.strip(" #")][:15] if g else []}
    return None


THUMBS = threading.Semaphore(3)  # ffmpeg frame grabs running at once


def readable(path):
    """Only channel folders, the SFX library and the deliveries are served to the UI."""
    real = os.path.realpath(path)
    generic = [c["cwd"] for c in config.CHANNELS if c.get("layout") == "generic"]
    roots = [os.path.realpath(r) for r in [*generic, *(config.my_channels.roots() if config.my_channels else []), config.SFX, config.ENTREGAS, os.path.join(config.LOGS, "editor"), os.path.join(config.LOGS, "library")]]
    return os.path.isfile(real) and not SECRET.search(os.path.basename(real)) and any(real.startswith(r + os.sep) for r in roots)


def statuses():
    return {c["id"]: {slug: status(c, slug, folder) for slug, folder, _ in scan(c)} for c in config.CHANNELS}


def ep_update(ch, slug, fn):
    """Change the episode's episode.json in place with fn(dict)."""
    folder = next(f for s, f, _ in scan(ch) if s == slug)
    path = os.path.join(folder, "episode.json")
    try:
        with open(path, encoding="utf-8") as f: ep = json.load(f)
    except (OSError, ValueError): ep = {"series": ch["id"], "slug": slug}
    fn(ep)
    with open(path, "w", encoding="utf-8") as f: json.dump(ep, f, ensure_ascii=False, indent=2)


def approve(ch, slug, stage):
    """Record the user's OK for a gate in the episode's episode.json."""
    ep_update(ch, slug, lambda ep: ep.setdefault("gates", {}).__setitem__(stage, {"by": "user", "at": time.strftime("%Y-%m-%d %H:%M")}))


UPLOADS, UP_LOCK = {}, threading.Lock()  # "ch:slug" -> {running, pct, error, title}: YouTube uploads sent in the background


def ep_thumb(c, slug, path):
    """The episode's thumbnail: thumb.jpg / thumb.png next to the delivered mp4, in entrega or in out, or None."""
    folder = next((f for sl, f, _ in scan(c) if sl == slug), None)
    dirs = [os.path.dirname(path)] + ([os.path.join(folder, "entrega"), os.path.join(folder, "out")] if folder else [])
    return next((p for d in dirs for p in (os.path.join(d, "thumb.jpg"), os.path.join(d, "thumb.png")) if os.path.isfile(p)), None)


def yt_upload_job(c, slug, path, title, desc, privacy, pa, tags=()):
    """Send one episode to YouTube while the app stays usable, then its thumbnail; the page reads UPLOADS for the progress."""
    k = f"{c['id']}:{slug}"
    try:
        vid = youtube.upload(c["id"], path, title, desc, privacy, pa, tags, progress=lambda p: UPLOADS[k].update(pct=min(100, round(p * 100))))
        rec = {"id": vid, "at": time.strftime("%Y-%m-%d %H:%M"), "privacy": privacy, "publish_at": pa}
        th = ep_thumb(c, slug, path)
        if th:
            try: youtube.thumbnail(c["id"], vid, th); rec["thumb"] = True
            except youtube.YTError as e: rec["thumb_error"] = str(e)  # the video is up; the page says why the thumbnail is not
        set_youtube(c, slug, rec)
        auto = UPLOADS.pop(k, {}).get("auto")
        if auto and config.REMOTE and config.REMOTE.get("ntfy"):
            config.ntfy(config.REMOTE["ntfy"], config.L(f"{c['name']}: {title} agendado para {pa}", f"{c['name']}: {title} scheduled for {pa}", f"{c['name']}: {title} programado para {pa}"), "default")
    except Exception as e:  # noqa: BLE001 - the page shows it; nothing else would
        UPLOADS[k].update(running=False, error=str(e) or type(e).__name__)
        if UPLOADS[k].get("auto") and config.REMOTE and config.REMOTE.get("ntfy"):
            config.ntfy(config.REMOTE["ntfy"], config.L(f"{c['name']}: não postou {slug}: ", f"{c['name']}: did not post {slug}: ", f"{c['name']}: no publicó {slug}: ") + UPLOADS[k]["error"][:200])


def set_youtube(ch, slug, rec):
    """episode.json "youtube": {id, at, privacy, publish_at} (None removes it); a posted video moves to the Posted folder."""
    todo = rec and analytics.an_todo(ch)
    def put(ep):
        if rec: ep["youtube"] = rec; todo and ep.setdefault("todo", todo)
        else: ep.pop("youtube", None)
    ep_update(ch, slug, put)
    lay = layout(); me = lay.setdefault(ch["id"], {"order": [], "posted": []})
    me["posted"] = [s for s in me.get("posted", []) if s != slug] + ([slug] if rec else [])
    os.makedirs(config.LOGS, exist_ok=True)
    with open(LAYOUT, "w", encoding="utf-8") as f: json.dump(lay, f, ensure_ascii=False, indent=1)


def next_version(folder, base, text):
    """Write text in folder as the next free <base stem without _vN>_v<N+1><ext> (no _vN: _v2). Never overwrites."""
    stem, ext = os.path.splitext(base)
    m = re.fullmatch(r"(.*)_v(\d+)", stem)
    stem, n = (m.group(1), int(m.group(2))) if m else (stem, 1)
    while True:
        n += 1
        p = os.path.join(folder, f"{stem}_v{n}{ext}")
        try:
            with open(p, "x", encoding="utf-8", newline="") as f: f.write(text)
            return p
        except FileExistsError: continue


LAYOUT = os.path.join(config.LOGS, "layout.json")  # {channel: {"order": [slug, ...], "posted": [slug, ...]}}, set by dragging cards


def layout():
    try:
        with open(LAYOUT, encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError): return {}


# never served by /file and never packed by "Export engine"
SECRET = re.compile(r"(^\.env|\.key$|\.pem$|^youtube\.json$|^instagram\.json$|^remote\.json$|^keys\.json$|token)", re.I)
