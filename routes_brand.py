"""Simple mode's HTTP paths: brands, their videos, export, store, library, phone share, providers and the /media/ files
of a brand video. They go in routes' GET / POST tables; routes.py imports this module last, after the tables exist."""
import config, episodes, sessions
import brands, brandscan, project, render, strips, skills_store, library, share, providers, connectors
import hmac, os, threading
from urllib.parse import parse_qs, quote
from routes import GET, POST, route, brand_of

def in_video(fn):
    """A POST on one video of one brand: fn also gets the video folder."""
    def run(h, body, c):
        d = brand_of(c) and brands.video_dir(c, body.get("slug"))
        if not d: return {"error": "Vídeo não encontrado."}, 404
        return fn(h, body, c, d)
    return run


@route(GET, "/api/brands")
def get_brands(h, q):
    return {"brands": [brands.state(c) for c in config.CHANNELS if brands.is_brand(c) and os.path.isdir(c["cwd"])],
            "kinds": brands.KINDS, "lengths": brands.LENGTHS, "fonts": brands.FONTS, "formats": {k: project.FORMATS[k] for k in brands.FORMATS}}


@route(POST, "/api/brand_new")
def post_brand_new(h, body, c):
    b, err = brands.new(body.get("name"), body.get("about", ""), body.get("handle", ""))
    if err: return {"error": err[0]}, err[1]
    if isinstance(body.get("kit"), dict): brands.save(b, body["kit"])
    music_pack()
    return brands.state(b)


@route(POST, "/api/brand_from")
def post_brand_from(h, body, c):  # Nova marca: links and folders; the brand is made at once and its Claude completes it
    b, err = brands.from_sources(body.get("sources"), brandscan.scan_all)
    if err: return {"error": err[0]}, err[1]
    s = sessions.conv(b["id"], brands.KIT)
    if s: s.say(brands.sources_message(b))
    music_pack()
    return brands.state(b)


@route(POST, "/api/brand_scan")
def post_brand_scan(h, body, c):  # the brand form: read the site and/or Instagram, the owner checks the rest
    urls = body.get("urls")
    r = brandscan.scan_all(urls if isinstance(urls, list) else [body.get("url")])
    return (r, 400) if "error" in r else r


@route(POST, "/api/brand_save")
def post_brand_save(h, body, c):
    if not brand_of(c): return {"error": "Marca não encontrada."}, 404
    if not isinstance(body.get("kit"), dict): return {"error": "Dados da marca inválidos."}, 400
    return {"kit": brands.save(c, body["kit"])}


def post_brand_upload(h):  # raw body (the file itself): ?ch=&slug=&name=&role=
    q = {k: v[0] for k, v in parse_qs(h.path.partition("?")[2]).items()}
    c = brand_of(config.CH.get(q.get("ch")))
    if not c: return {"error": "Marca não encontrada."}, 404
    try: size = int(h.headers.get("Content-Length", 0))
    except ValueError: size = 0
    rel, err = brands.upload(c, q.get("slug") or None, q.get("name", ""), h.rfile, size, q.get("role"))
    if err:
        h.close_connection = True  # the unread body must not be taken for the next request
        return {"error": err[0]}, err[1]
    return {"rel": rel, "media": brands.media(c, q.get("slug") or None), "kit": brands.kit(c)}


@route(POST, "/api/video_new")
def post_video_new(h, body, c):
    if not brand_of(c): return {"error": "Marca não encontrada."}, 404
    slug, err = brands.video_new(c, body.get("brief") or {})
    if err: return {"error": err[0]}, err[1]
    s = sessions.conv(c["id"], slug)
    if s: s.say(brands.first_message(c, slug))
    return {"slug": slug}


@route(GET, "/api/project")
def get_project(h, q):
    c = brand_of(config.CH.get(q.get("ch")))
    r = c and brands.project_state(c, q.get("slug"))
    return r or ({"error": "Vídeo não encontrado."}, 404)


@route(POST, "/api/project_edit")
@in_video
def post_project_edit(h, body, c, d):
    try: project.edit(d, body.get("changes"), body.get("add"), body.get("format"), body.get("remove"), body.get("tracks"), body.get("newtrack"))
    except (KeyError, ValueError, TypeError, AttributeError) as e: return {"error": str(e).strip("'")}, 400  # a malformed edit is the page's error
    return brands.project_state(c, body["slug"])


@route(POST, "/api/project_undo")
@in_video
def post_project_undo(h, body, c, d):
    project.undo(d, bool(body.get("redo")))
    return brands.project_state(c, body["slug"])


@route(POST, "/api/media_info")
@in_video
def post_media_info(h, body, c, d):
    """For the timeline: a filmstrip of a video file, the waveform of anything with sound, its length."""
    rel = body.get("rel")
    real = project.inside(d, rel)
    if not real or not os.path.isfile(real): return {"error": "Arquivo não encontrado."}, 404
    ext = os.path.splitext(real)[1].lower()
    kind = brands.UPLOAD_EXT.get(ext) or ("audio" if ext in (".ogg", ".flac", ".aac", ".opus") else None)
    if not kind: return {"strip": None, "peaks": [], "dur": None, "per_s": strips.PEAKS_PER_S}
    return {"strip": strips.strip(d, rel) if kind == "video" else None,
            "peaks": strips.peaks(d, rel) if kind in ("video", "audio") else [],
            "dur": library.probe(real) if kind != "image" else None, "per_s": strips.PEAKS_PER_S}


@route(POST, "/api/project_music")
@in_video
def post_project_music(h, body, c, d):
    try: return brands.use_music(c, body["slug"], body.get("path"))
    except (KeyError, ValueError, OSError) as e: return {"error": str(e).strip("'")}, 400


def music_pack():  # the free music pack, in the background: a brand's first video already has music to pick
    threading.Thread(target=library.music_pack, daemon=True).start()


@route(GET, "/api/voices")
def get_voices(h, q):  # Editar marca: the account's ElevenLabs voices, to pick the brand's own
    try: return {"voices": brands.voices()}
    except ValueError as e: return {"error": str(e)}, 400


def _exports(): return os.path.join(config.LOGS, "exports.json")  # ended cards survive an app restart until closed


EXPORT = {k: v for k, v in (brands._read(_exports(), {}) or {}).items() if v.get("stage") in ("done", "error")}  # "ch:slug" -> last progress event of an export running or ended and not yet seen (the sidebar card)
EXPORTING = threading.Lock()  # taken by the request, so a double click cannot start two (render.LOCK waits, it never refuses)


@route(POST, "/api/export")
@in_video
def post_export(h, body, c, d):
    if not EXPORTING.acquire(blocking=False): return {"error": "Já tem um vídeo sendo exportado. Espere ele terminar."}, 409
    key, scale = f"{c['id']}:{body['slug']}", 1.0 if body.get("quality") != "draft" else 0.5
    title = brands._read(os.path.join(d, "brief.json"), {}).get("topic") or body["slug"]

    def say(ev):
        EXPORT[key] = ev = {**ev, "ch": c["id"], "slug": body["slug"], "title": title}
        sessions.bus.emit(False, ev="export", **ev)
        if ev["stage"] in ("done", "error"): brands._write(_exports(), EXPORT)

    def job():
        try:
            r = render.export(d, scale=scale, progress=say)
            say({"stage": "done", "mp4": r["mp4"], "url": "/file?p=" + quote(r["mp4"])})
        except Exception as e:  # shown to the user in the export card; the app stays up
            say({"stage": "error", "error": str(e)[:300]})
        finally: EXPORTING.release()
    say({"stage": "start"})
    threading.Thread(target=job, daemon=True).start()
    return {"ok": True}


@route(GET, "/api/export")
def get_export(h, q): return list(EXPORT.values())  # the page puts the cards back after a reload


@route(POST, "/api/export_seen")
def post_export_seen(h, body, c):  # the owner closed the card of an ended export
    ev = EXPORT.get(key := f"{c['id']}:{body.get('slug')}")
    if ev and ev["stage"] in ("done", "error"): EXPORT.pop(key); brands._write(_exports(), EXPORT)
    return {"ok": True}


@route(POST, "/api/share")
def post_share(h, body, c):
    d = brand_of(c) and brands.video_dir(c, body.get("slug"))
    if not d: return {"error": "Vídeo não encontrado."}, 404
    path = os.path.realpath(os.path.join(d, "out", os.path.basename(str(body.get("name", "")))))
    if not path.endswith(".mp4") or not os.path.isfile(path): return {"error": "Exporte o vídeo antes."}, 400
    try: return share.start(path)
    except (OSError, ValueError) as e: return {"error": str(e)}, 400


@route(POST, "/api/share_stop")
def post_share_stop(h, body, c):
    share.stop(); return {"ok": True}


@route(GET, "/api/store")
def get_store(h, q):
    c = config.CH.get(q.get("ch"))
    return {"catalog": skills_store.catalog(), "installed": skills_store.installed(c) if c else {}}


@route(POST, "/api/store_install")
def post_store_install(h, body, c):
    if not c: return {"error": "Escolha um canal ou marca."}, 400
    try: return {"installed": {**skills_store.installed(c)}, "done": skills_store.install(c, str(body.get("id", "")))}
    except ValueError as e: return {"error": str(e)}, 400


@route(POST, "/api/store_remove")
def post_store_remove(h, body, c):
    if not c: return {"error": "Escolha um canal ou marca."}, 400
    try: return {"installed": skills_store.remove(c, str(body.get("id", "")))}
    except ValueError as e: return {"error": str(e)}, 400


@route(GET, "/api/library")
def get_library(h, q):
    try: lim = max(1, min(500, int(q.get("limit", 200))))
    except ValueError: lim = 200
    return {"items": library.search(q.get("q", ""), q.get("kind", ""), lim, q.get("cleared") == "1")}


@route(POST, "/api/library_meta")
def post_library_meta(h, body, c):
    try: return library.set_meta(str(body.get("path", "")), body.get("meta") or {})
    except ValueError as e: return {"error": str(e)}, 400


@route(POST, "/api/library_fetch")
def post_library_fetch(h, body, c):  # Freesound, CC0 only: a search, or one sound into the library
    key = os.environ.get("FREESOUND_API_KEY", "")
    try:
        if body.get("item"): return library.freesound_get(body["item"], key, kind=body.get("kind", "sfx"))
        return {"items": library.freesound(str(body.get("q", ""))[:100], key)}
    except ValueError as e: return {"error": str(e)}, 400


@route(GET, "/api/connectors")
def get_connectors(h, q):
    return {"connectors": connectors.get(q["ch"])} if q.get("ch") in config.CH else ({"error": "unknown channel"}, 400)


@route(POST, "/api/connectors")
def post_connectors(h, body, c):
    if not c: return {"error": "unknown channel"}, 400
    try: return {"connectors": connectors.set(c["id"], str(body.get("id", "")), bool(body.get("on")))}
    except ValueError as e: return {"error": str(e)}, 400


@route(GET, "/api/providers")
def get_providers(h, q): return providers.state()


@route(POST, "/api/provider")
def post_provider(h, body, c):
    if not c: return {"error": "unknown channel"}, 400
    with sessions.CONVS:
        if any(s.ch is c and s.alive() and s.running for s in sessions.convs.values()):  # never cut a render or a tool call
            return {"error": config.L("O Claude está trabalhando neste canal. Troque o modelo quando ele terminar.",
                                      "Claude is working on this channel. Change the model when it is done.",
                                      "Claude está trabajando en este canal. Cambia el modelo cuando termine.")}, 409
        try: r = providers.set(c["id"], str(body.get("provider", "")), body.get("model") or None)
        except ValueError as e: return {"error": str(e)}, 400
        for s in sessions.convs.values():  # an idle conversation keeps its old provider: end it, the next message starts on the new one
            if s.ch is c and s.alive(): s.proc.terminate()
    return r


def media_key(path):
    """True when a /media/<key>/... path carries this run's key (brands.MEDIA_KEY)."""
    parts = path.split("/", 3)
    return len(parts) == 4 and parts[1] == "media" and hmac.compare_digest(parts[2].encode(), brands.MEDIA_KEY.encode())


def media_path(rest):
    """The real path of /media/<brand>/<video>/<rel>, or None. Only inside that video's folder, never a secret file.
    Scenes (html/js/css) only from the video's scenes/ folder, which Claude writes: an upload can never be one."""
    parts = rest.split("/", 2)
    if len(parts) != 3: return None
    c = brand_of(config.CH.get(parts[0]))
    d = c and brands.video_dir(c, parts[1])
    real = d and project.inside(d, parts[2])
    if not real or not os.path.isfile(real) or episodes.SECRET.search(os.path.basename(real)): return None
    if real.lower().endswith((".html", ".js", ".mjs", ".css")) and not real.startswith(os.path.realpath(os.path.join(d, "scenes")) + os.sep): return None
    return real
