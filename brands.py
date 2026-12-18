"""Brands: the simple mode for a business that wants videos for Instagram.

A brand is a channel of kind "brand" (channels.json, videos/<id>/). Its kit and its own photos live in _marca/; each
video is a folder with brief.json, project.json (project.py), media/ and out/. Claude makes the video with the bundled
skill brand-video; the app edits and exports it (render.py).
"""
import base64, glob, hashlib, io, json, os, re, secrets, shutil, time, urllib.request
from urllib.parse import quote

import config, library, project, sessions
from channels import slugify

KIT = "_marca"
SKILL = "brand-video"
FONTS = ["Montserrat", "Poppins", "Bebas Neue", "Playfair Display", "Inter"]
KINDS = ["promo", "produto", "bastidores", "dica", "evento", "depoimento", "aula", "institucional", "livre"]
LENGTHS = [15, 30, 60, 180, 600]  # the wizard's presets in seconds; any length from 5 s to 1 h is accepted
FORMATS = ["reels", "feed", "story", "square", "youtube"]
# what can be uploaded, and how big: a phone video is large, a logo is not
UPLOAD_EXT = {".jpg": "image", ".jpeg": "image", ".png": "image", ".webp": "image",
              ".mp4": "video", ".mov": "video", ".m4v": "video", ".webm": "video",
              ".mp3": "audio", ".m4a": "audio", ".wav": "audio"}
MAX = {"image": 25 << 20, "video": 500 << 20, "audio": 50 << 20}
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def is_brand(c): return bool(c) and c.get("kind") == "brand"


def kit_dir(c): return os.path.join(c["cwd"], KIT)


# /media/<KEY>/... : the player's scenes run sandboxed (an opaque origin), so their loads look cross-site to app.foreign;
# the key, known only to the app page, lets those through and no other site.
MEDIA_KEY = secrets.token_urlsafe(18)


def _url(path): return "/file?p=" + quote(path) + "&v=%d" % os.path.getmtime(path)


def _write(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f: json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _read(path, default=None):
    try:
        with open(path, encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError): return default


# ---------- the brand and its kit ----------
def new(name, about="", handle=""):
    """(channel, None) or (None, (error, http status)). The brand starts with a default kit."""
    name = str(name or "").strip()
    base = slugify(name)
    if not name or not base: return None, ("Dê um nome à sua marca.", 400)
    if len(name) > 40 or not re.fullmatch(r"[\w][\w ()&'!,.+-]*", name) or name.endswith("."):
        return None, ("Use um nome curto, só com letras, números e espaços.", 400)
    with sessions.CONVS:
        if any(c["name"].casefold() == name.casefold() and os.path.isdir(c["cwd"]) for c in config.CHANNELS): return None, ("Já existe uma marca ou canal com esse nome.", 409)
        try: user = config.read_user_channels()
        except (OSError, ValueError): return None, ("Não consegui ler channels.json.", 500)
        try: root = config.prepare_storage(config.generation_root())
        except (OSError, ValueError) as e: return None, (str(e), 400)
        cid, n = base, 1
        while cid in config.CH or os.path.lexists(os.path.join(root, cid)):
            n += 1; cid = f"{base}_{n}"
        words = [w for w in base.split("_") if w]
        c = {"id": cid, "name": name, "mono": (words[0][0] + words[1][0] if len(words) > 1 else words[0][:2]).upper(),
             "about": str(about or "")[:80], "skill": SKILL, "kind": "brand", "cwd": os.path.join(root, cid),
             "storage_root": root, "layout": "generic", "created": time.strftime("%Y-%m-%d %H:%M")}
        os.makedirs(os.path.join(c["cwd"], KIT, "media"))
        _write(os.path.join(kit_dir(c), "brand.json"), clean_kit({"name": name, "about": about, "handle": handle}))
        with open(config.CHJSON, "w", encoding="utf-8") as f: json.dump([*user, c], f, ensure_ascii=False, indent=1)
        config.CHANNELS.append(c); config.CH[cid] = c
    ensure_skill()
    return c, None


def clean_kit(k):
    """Only known fields, each checked: this file is read by the player and by Claude."""
    k = k if isinstance(k, dict) else {}
    handle = re.sub(r"[^\w.@]", "", str(k.get("handle") or ""))[:31]
    out = {"name": str(k.get("name") or "")[:60], "about": str(k.get("about") or "")[:1000],
           "handle": ("@" + handle.lstrip("@")) if handle.strip("@") else "",
           "site": str(k.get("site") or "")[:300], "whatsapp": re.sub(r"[^\d+ ()-]", "", str(k.get("whatsapp") or ""))[:25],
           "tone": str(k.get("tone") or "")[:500],
           "colors": [c for c in (k.get("colors") or []) if isinstance(c, str) and HEX.match(c)][:4] or ["#F28C28", "#1B1510", "#FFF6EC"],
           "font": k.get("font") if k.get("font") in FONTS else "Montserrat"}
    v = k.get("voice")
    if isinstance(v, dict) and re.fullmatch(r"\w{8,40}", str(v.get("id") or "")): out["voice"] = {"id": v["id"], "name": str(v.get("name") or "")[:60]}
    if isinstance(k.get("logo"), str) and re.fullmatch(r"(?:logo|media/[\w-]+)\.(png|jpg|jpeg|webp)", k["logo"]): out["logo"] = k["logo"]  # its own file, or one of the media
    return out


def kit(c):
    k = clean_kit(_read(os.path.join(kit_dir(c), "brand.json"), {}))
    if k.get("logo") and not os.path.isfile(os.path.join(kit_dir(c), k["logo"])): k.pop("logo")
    return k


def save(c, changes):
    """Merge changes into the kit; returns the kit."""
    k = clean_kit({**kit(c), **(changes or {})})
    _write(os.path.join(kit_dir(c), "brand.json"), k)
    return k


# ---------- a new brand from what the owner already has: links (site, Instagram, anything) and folders on this PC ----------
SOURCES = "fontes.json"  # in _marca: the links and folders the brand was made from (Claude may read those links)
FOLDER_MAX = 60  # files copied from the owner's folders, at most


def split_sources(lines):
    """(links, folders, unknown) from the owner's lines: a path that exists here is a folder (or one file), else a link."""
    links, folders, bad = [], [], []
    for s in dict.fromkeys(str(x or "").strip().strip('"') for x in lines if str(x or "").strip()):
        if os.path.isabs(s) or s.startswith(("\\\\", "~")):
            p = os.path.expanduser(s)
            (folders if os.path.exists(p) else bad).append(p)
        else: links.append(s)
    return links, folders, bad


def _files_in(folders):
    """The photos and videos in the owner's folders (two levels deep), at most FOLDER_MAX, logo files first."""
    out = []
    for top in folders:
        if os.path.isfile(top): out.append(top); continue
        for d, subs, files in os.walk(top):
            if d[len(top):].count(os.sep) >= 2: subs[:] = []
            subs[:] = [x for x in subs if not x.startswith(".")]
            out += [os.path.join(d, f) for f in sorted(files) if UPLOAD_EXT.get(os.path.splitext(f)[1].lower()) in ("image", "video")]
    return sorted(dict.fromkeys(out), key=lambda f: "logo" not in os.path.basename(f).lower())[:FOLDER_MAX]


def import_files(c, folders):
    """Copy the folders' photos and videos into the brand's media; an image named logo* becomes the logo if there is none.
    Returns how many files came in."""
    n = 0
    for f in _files_in(folders):
        try: size = os.path.getsize(f)
        except OSError: continue
        logo = "logo" in os.path.basename(f).lower() and UPLOAD_EXT.get(os.path.splitext(f)[1].lower()) == "image" and not kit(c).get("logo")
        with open(f, "rb") as fh: rel, err = upload(c, None, os.path.basename(f), fh, size, "logo" if logo else None)
        n += not err
    return n


def from_sources(lines, scan):
    """(channel, None) or (None, (error, status)): a brand made from the owner's links and folders. scan(links) is
    brandscan.scan_all: what the pages give fills the kit at once; the folders' photos and videos go to the media;
    then Claude (sources_message) reads it all and completes the kit."""
    links, folders, bad = split_sources(lines if isinstance(lines, list) else [])
    if bad: return None, ("Não achei esta pasta neste computador: " + bad[0], 400)
    if not links and not folders: return None, ("Cole pelo menos um link ou o caminho de uma pasta.", 400)
    r = scan(links) if links else {}
    found = r.get("found", {})
    first = found.get("name") or (os.path.basename(folders[0].rstrip("\\/")) if folders else "") or "Minha marca"
    for name in dict.fromkeys(f"{b} {i}".removesuffix(" 1") for b in (first, "Minha marca") for i in range(1, 10)):
        c, err = new(name, found.get("about", ""), found.get("handle", ""))  # taken (409) or not a usable name (400): the next one
        if c: break
    if not c: return None, err
    save(c, {k: v for k, v in found.items() if k in ("about", "handle", "whatsapp", "site", "colors", "font")})
    logo = found.get("logo")
    if logo:
        data = base64.b64decode(logo["data"].partition(",")[2])
        upload(c, None, "logo." + logo["ext"], io.BytesIO(data), len(data), "logo")
    copied = import_files(c, folders)
    _write(os.path.join(kit_dir(c), SOURCES), {"links": links, "folders": folders, "copied": copied, "read": r.get("from", []), "failed": r.get("failed", [])})
    return c, None


def sources(c):
    return _read(os.path.join(kit_dir(c), SOURCES), {}) or {}


def sources_message(c):
    """What the app sends to the brand page's Claude after a brand is made from links and folders."""
    s = sources(c)
    ls = "\n".join(f"- {x}" for x in s.get("links", [])) or "- (nenhum)"
    fs = "\n".join(f"- {x}" for x in s.get("folders", [])) or "- (nenhuma)"
    return (f"Criei a marca a partir disto:\n\nLinks:\n{ls}\n\nPastas neste computador:\n{fs}\n\n"
            f"O app já leu os links o que conseguiu e copiou {s.get('copied', 0)} arquivos das pastas (fotos e vídeos em {KIT}/media; um logo* virou {KIT}/logo.*). "
            f"Leia tudo (as páginas dos links, os arquivos das pastas, as imagens) e complete {KIT}/brand.json: nome, o que a empresa faz, "
            f"@ do Instagram, WhatsApp, site, jeito de falar, as 3 cores e a letra. Corrija o que o app pegou errado. "
            f"Se o logo for uma das fotos de {KIT}/media, ponha em \"logo\" o caminho dela (ex.: \"media/logo_loja.png\"). "
            f"No fim, me diga em 2 ou 3 frases o que achou e pergunte só o que não deu para descobrir.")


# ---------- uploads ----------
def safe_name(name):
    """(stem, ext) of an uploaded file name, made safe for any file system; ext lower case."""
    base = os.path.basename(str(name or "").replace("\\", "/"))
    stem, ext = os.path.splitext(base)
    stem = re.sub(r"[^\w-]+", "_", stem, flags=re.ASCII).strip("_.")[:60] or "arquivo"
    return stem, ext.lower()


def upload(c, slug, name, stream, size, role=None):
    """Save one uploaded file. slug None: the brand's own media (or its logo with role "logo"); else the video's media/.
    Returns (path relative to the brand or video folder, None) or (None, (error, status)). Nothing partial is left."""
    stem, ext = safe_name(name)
    kind = UPLOAD_EXT.get(ext)
    if not kind: return None, ("Esse tipo de arquivo não serve. Use foto (JPG, PNG), vídeo (MP4, MOV) ou música (MP3).", 400)
    if role == "logo" and kind != "image": return None, ("O logo precisa ser uma imagem.", 400)
    if not isinstance(size, int) or size <= 0: return None, ("Arquivo vazio.", 400)
    if size > MAX[kind]: return None, (f"Arquivo grande demais (máximo {MAX[kind] >> 20} MB).", 413)
    if slug is None: base = kit_dir(c)
    else:
        base = video_dir(c, slug)
        if not base: return None, ("Vídeo não encontrado.", 404)
    sub = "" if role == "logo" else "media"
    os.makedirs(os.path.join(base, sub) if sub else base, exist_ok=True)
    if role == "logo": final = "logo" + (".jpg" if ext == ".jpeg" else ext)
    else:
        final, n = stem + ext, 1
        while os.path.exists(os.path.join(base, sub, final)): n += 1; final = f"{stem}_{n}{ext}"
    dst = os.path.join(base, sub, final)
    tmp = dst + ".part"
    try:
        left = size
        with open(tmp, "wb") as f:
            while left > 0:
                b = stream.read(min(left, 1 << 20))
                if not b: break
                f.write(b); left -= len(b)
        if left: raise OSError("upload cut short")
        os.replace(tmp, dst)
        if role == "logo":  # a logo in another format goes; never the one just saved
            for old in glob.glob(os.path.join(base, "logo.*")):
                if os.path.normcase(old) != os.path.normcase(dst): os.remove(old)
    except OSError:
        if os.path.exists(tmp): os.remove(tmp)
        return None, ("O envio do arquivo não terminou. Tente de novo.", 400)
    if role == "logo": save(c, {"logo": final})
    return (final if role == "logo" else f"media/{final}"), None


def media(c, slug=None):
    """The brand's photos/videos (slug None) or one video's, newest first."""
    base = kit_dir(c) if slug is None else video_dir(c, slug)
    if not base: return []
    out = []
    for f in glob.glob(os.path.join(base, "media", "*")):
        kind = UPLOAD_EXT.get(os.path.splitext(f)[1].lower())
        if kind and os.path.isfile(f):
            out.append({"name": os.path.basename(f), "rel": "media/" + os.path.basename(f), "kind": kind, "url": _url(f), "at": os.path.getmtime(f)})
    return sorted(out, key=lambda m: -m["at"])


# ---------- videos ----------
def video_dir(c, slug):
    """The folder of one video of this brand, or None (never a path outside the brand)."""
    if not isinstance(slug, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,60}", slug): return None
    d = os.path.join(c["cwd"], slug)
    return d if os.path.isfile(os.path.join(d, "brief.json")) else None


def note_lanes(p):
    """A project as the lanes editor.compose reads: the picture on screen as the shot, the texts as the words."""
    vis = [(t, c) for t in reversed(p["tracks"]) if t["kind"] == "visual" for c in t["clips"]]  # top layer first: it is what shows
    return {"shots": [{"id": f"{c['id']} ({c.get('src') or c['type']})", "t0": c["at"], "t1": c["at"] + c["dur"]} for _, c in vis],
            "words": sorted(({"w": c.get("text") or c.get("now") or "", "t0": c["at"], "t1": c["at"] + c["dur"]}
                             for t in p["tracks"] for c in t["clips"] if c["type"] in ("text", "block") and (c.get("text") or c.get("now"))),
                            key=lambda w: w["t0"])}


def clean_brief(b):
    b = b if isinstance(b, dict) else {}
    return {"topic": str(b.get("topic") or "").strip()[:5000],
            "kind": b.get("kind") if b.get("kind") in KINDS else "promo",
            "format": b.get("format") if b.get("format") in FORMATS else "reels",
            "length": int(min(max(b["length"], 5), project.MAX_DUR)) if isinstance(b.get("length"), (int, float)) and b["length"] == b["length"] else 15,
            "voice": bool(b.get("voice")), "captions": b.get("captions", True) is not False,
            "media": [m for m in b.get("media", []) if isinstance(m, str)][:30]}


def video_new(c, brief):
    """Make the video folder from the wizard's brief: brief.json, the chosen media, the logo, an empty project.
    Returns (slug, None) or (None, (error, status))."""
    b = clean_brief(brief)
    if len(b["topic"]) < 3: return None, ("Conte em poucas palavras sobre o que é o vídeo.", 400)
    base = slugify(b["topic"])[:28].strip("_") or "video"
    slug, n = base, 1
    while os.path.exists(os.path.join(c["cwd"], slug)): n += 1; slug = f"{base}_{n}"
    d = os.path.join(c["cwd"], slug)
    os.makedirs(os.path.join(d, "media"))
    kd, k = kit_dir(c), kit(c)
    picked = []
    for rel in b.get("media") or []:
        src = project.inside(kd, rel)
        if not src or not os.path.isfile(src) or os.path.dirname(src) != os.path.realpath(os.path.join(kd, "media")): continue
        dst = os.path.join(d, "media", os.path.basename(src))
        try: os.link(src, dst)
        except OSError: shutil.copy2(src, dst)
        picked.append("media/" + os.path.basename(src))
    b["media"] = picked
    if k.get("logo"):
        # _marca/logo.png gets its own name: a brand photo called logo.png may be among the picked media
        name = os.path.basename(k["logo"]) if k["logo"].startswith("media/") else "marca_" + k["logo"]
        if not os.path.exists(os.path.join(d, "media", name)): shutil.copy2(os.path.join(kd, k["logo"]), os.path.join(d, "media", name))
        k["logo"] = "media/" + name
    b["created"] = time.strftime("%Y-%m-%d %H:%M")
    _write(os.path.join(d, "brief.json"), b)
    project.new(d, b["format"], {**k, "colors": k["colors"]})
    return slug, None


def use_music(c, slug, path):
    """Put a library track under the video: copied into media/, set as the clip "music" (one undo step).
    A credit that must be shown goes into post.txt. Returns project_state, or raises ValueError."""
    d = video_dir(c, slug)
    if not d: raise ValueError("Vídeo não encontrado.")
    rel, credit = copy_music(d, path)
    with project.LOCK:
        p, _ = project.load(d)
        track = next((t for t in p["tracks"] if t["kind"] == "audio"), None)
        if not track: raise ValueError("Este vídeo não tem faixa de áudio.")
        now = next((x for x in track["clips"] if x["type"] == "audio"), None)  # the music, whatever id Claude gave it (the editor shows the same one)
        if now: project.edit(d, changes={now["id"]: {"src": rel, "credit": credit}})
        else: project.edit(d, add={"track": track["id"], "clip": {"type": "audio", "src": rel, "at": 0, "credit": credit,
                                                                  "dur": max(p["duration"], 1), "volume": 0.7, "fade": [0.3, 1.0]}})
    for credit in filter(None, [credit]):  # the post must name the author
        post = _post(d)
        if credit not in post:
            with open(os.path.join(d, "post.txt"), "a", encoding="utf-8") as f: f.write(("\n\n" if post else "") + "Música: " + credit)
    return project_state(c, slug)


def copy_music(d, path):
    """Copy a sound-library track a business may post into the video's media/. Returns (rel, credit); raises ValueError."""
    try: library.where(path)  # only a file of the sound library, never any path the page or Claude sends
    except ValueError: raise ValueError("Música fora da biblioteca.") from None
    real = os.path.realpath(path)
    m = library.meta(real)
    if not library.cleared(m.get("license", ""), real, m.get("credit", "")):  # a business post with an unlicensed track can be muted or taken down
        raise ValueError("Essa música não tem licença para uso comercial. Escolha outra, ou envie a sua pelo botão Adicionar do painel Mídia.")
    stem, ext = safe_name(os.path.basename(real))
    rel = f"media/{stem}{ext}"
    if os.path.realpath(os.path.join(d, rel)) != real: shutil.copyfile(real, os.path.join(d, rel))
    return rel, next(iter(library.credits([real])), "")  # CC0 has no credit line


# ---------- the narration (ElevenLabs, paid): Claude runs it through render.py voice ----------
ELEVEN = "https://api.elevenlabs.io/v1"
VOICE_MODEL = "eleven_multilingual_v2"


def _eleven(path, body=None):
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key: raise ValueError("Falta a chave da ElevenLabs: o dono coloca em Configuração.")
    req = urllib.request.Request(ELEVEN + path, data=json.dumps(body).encode() if body else None,
                                 headers={"xi-api-key": key, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r: return json.load(r)
    except urllib.error.HTTPError as e: raise ValueError(f"ElevenLabs recusou ({e.code}): {e.read()[:300].decode('utf-8', 'replace')}") from None


def voices():
    """The account's voices, to pick one that fits the brand: [{id, name, gender, age, accent, use_case, description}]."""
    return [{"id": v["voice_id"], "name": v["name"], "preview": v.get("preview_url"),
             **{k: (v.get("labels") or {}).get(k) for k in ("gender", "age", "accent", "use_case", "description")}}
            for v in _eleven("/voices")["voices"]]


def cutout(d, image):
    """The subject of a photo of this brand (rembg, local and free) as media/<name>_recorte.png; returns that src."""
    real, top = os.path.realpath(image), os.path.realpath(os.path.dirname(d))
    if not real.startswith(top + os.sep) or not os.path.isfile(real) or not real.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
        raise ValueError("Use uma foto (png, jpg ou webp) da pasta da marca.")
    try: from rembg import remove
    except ImportError: raise ValueError("O recorte precisa do rembg: pip install rembg")
    stem = re.sub(r"[^\w-]+", "_", os.path.splitext(os.path.basename(real))[0])[:50] or "foto"
    src = f"media/{stem}_recorte.png"
    with open(real, "rb") as f: data = remove(f.read())
    with open(os.path.join(d, src), "wb") as f: f.write(data)
    return src


def words_of(a):
    """ElevenLabs character timings -> words.json [{w, t0, t1}] (punctuation stays on its word: the captions break on it)."""
    out, cur = [], None
    for ch, t0, t1 in zip(a["characters"], a["character_start_times_seconds"], a["character_end_times_seconds"]):
        if ch.isspace(): cur = None; continue
        if cur is None: cur = {"w": "", "t0": round(t0, 3)}; out.append(cur)
        cur["w"] += ch; cur["t1"] = round(t1, 3)
    return out


def voice(d, voice_id, model=VOICE_MODEL):
    """Narrate the video's voice.txt once: media/voz_<n>.mp3 and media/words.json. The same text, voice and model again
    is refused, so a loop cannot spend twice (the log is in media/, where Claude cannot write). Returns {src, dur, words}."""
    try: text = open(os.path.join(d, "voice.txt"), encoding="utf-8").read().strip()
    except OSError: text = ""
    if not text: raise ValueError("Escreva o texto da narração em voice.txt na pasta do vídeo.")
    if not re.fullmatch(r"\w{8,40}", voice_id or "") or not re.fullmatch(r"[\w.-]{3,60}", model): raise ValueError("Voz ou modelo inválido: veja render.py voices.")
    sig, log = hashlib.sha1(f"{voice_id}\n{model}\n{text}".encode()).hexdigest(), os.path.join(d, "media", "voz.json")
    last = _read(log, {})
    if last.get("sig") == sig: raise ValueError(f"Essa narração já foi gerada ({last.get('src')}). Mude voice.txt para gerar outra.")
    j = _eleven(f"/text-to-speech/{voice_id}/with-timestamps?output_format=mp3_44100_128", {"text": text, "model_id": model})
    n = 1
    while os.path.exists(os.path.join(d, "media", f"voz_{n}.mp3")): n += 1
    rel = f"media/voz_{n}.mp3"
    with open(os.path.join(d, rel), "wb") as f: f.write(base64.b64decode(j["audio_base64"]))
    words = words_of(j["alignment"])
    _write(os.path.join(d, "media", "words.json"), words)
    _write(log, {"sig": sig, "src": rel, "voice": voice_id, "model": model})
    return {"src": rel, "dur": words[-1]["t1"] if words else 0, "words": "media/words.json"}


def first_message(c, slug):
    """What the app sends to Claude when a video is created: the brief is in the folder, so this stays short."""
    b = _read(os.path.join(c["cwd"], slug, "brief.json"), {})
    return (f"Novo vídeo para a marca {c['name']}: {b.get('topic', '')}\n\n"
            f"Tudo está em brief.json, nas fotos/vídeos de media/ e no kit da marca em ../{KIT}/brand.json. "
            f"A skill {SKILL} explica o formato do projeto. Antes de montar, me faça numa só mensagem as perguntas "
            f"essenciais sobre o vídeo (estilo, ritmo, objetivo, tom, texto, som, final), cada uma com opções curtas, "
            f"e espere minha resposta. Depois monte e me diga em 2 ou 3 frases o que fez e o que posso mudar.")


def videos(c):
    out = []
    for d in glob.glob(os.path.join(c["cwd"], "*", "brief.json")):
        d = os.path.dirname(d); slug = os.path.basename(d)
        b = _read(os.path.join(d, "brief.json"), {})
        exports = sorted(glob.glob(os.path.join(d, "out", "video_v*.mp4")), key=os.path.getmtime)
        p = project.raw(d)
        # the tile shows a rendered frame, else the video's first photo, else a photo picked for it
        first = next((project.inside(d, x.get("src")) for t in p.get("tracks", []) for x in t.get("clips", []) if x.get("type") == "image"), None)
        thumbs = sorted(glob.glob(os.path.join(d, "out", "frames", "*.png")), key=os.path.getmtime)[-1:] or \
                 ([first] if first and os.path.isfile(first) else []) or \
                 [m for m in sorted(glob.glob(os.path.join(d, "media", "*"))) if UPLOAD_EXT.get(os.path.splitext(m)[1].lower()) == "image" and "logo." not in m][:1]
        has_clips = any(t.get("clips") for t in p.get("tracks", []))
        out.append({"slug": slug, "topic": b.get("topic", slug), "kind": b.get("kind"), "format": p.get("format", b.get("format", "reels")),
                    "created": b.get("created", ""), "at": os.path.getmtime(d), "state": "exported" if exports else "ready" if has_clips else "making",
                    "thumb": _url(thumbs[0]) if thumbs else None,
                    "exports": [{"name": os.path.basename(f), "url": _url(f), "path": f, "at": os.path.getmtime(f)} for f in exports],
                    "post": _post(d)})
    return sorted(out, key=lambda v: -v["at"])


def _post(d):
    try:
        with open(os.path.join(d, "post.txt"), encoding="utf-8") as f: return f.read(4000)
    except OSError: return ""


def state(c):
    return {"id": c["id"], "name": c["name"], "kit": kit(c), "logo": _url(os.path.join(kit_dir(c), kit(c)["logo"])) if kit(c).get("logo") else None,
            "media": media(c), "videos": videos(c), "fonts": FONTS}


def project_state(c, slug):
    """What the editor needs: the merged project, problems found, the media prefix, undo/redo counts."""
    d = video_dir(c, slug)
    if not d: return None
    p, errors = project.load(d)
    h = project.history(d)
    return {"project": p, "errors": errors, "base": f"/media/{MEDIA_KEY}/{c['id']}/{slug}/", "undo": len(h["steps"]), "redo": len(h["undone"]),
            "media": media(c, slug), "post": _post(d)}


# ---------- the bundled skill ----------
def ensure_skill(home=None):
    """Copy skills/brand-video to the user's skills when missing or older (the 'version:' line in SKILL.md)."""
    src = os.path.join(config.ROOT, "skills", SKILL)
    dst = os.path.join(home or config.SKILLS, SKILL)
    ver = lambda p: (re.search(r"^version:\s*(\S+)", open(os.path.join(p, "SKILL.md"), encoding="utf-8").read(), re.M) or [None, None])[1] if os.path.isfile(os.path.join(p, "SKILL.md")) else None
    if not os.path.isdir(src) or (ver(dst) and ver(dst) == ver(src)): return False
    if os.path.isdir(dst): shutil.rmtree(dst)
    shutil.copytree(src, dst)
    return True
