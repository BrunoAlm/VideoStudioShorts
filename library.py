"""Sound library: the SFX folder, downloads in logs/library and each brand's media/music, searched by words and tags.
Each root keeps its own library.json {relative file: {kind, tags, dur, license, credit, source}}; files never move.
Freesound downloads are CC0 only, checked against the API, and keep their credit so the exporter can list it."""
import json, os, re, shutil, subprocess, tempfile, threading, unicodedata, urllib.request
from urllib.parse import quote, urlencode, urlsplit
import config

AUDIO = (".wav", ".mp3", ".ogg", ".flac", ".m4a")
KINDS = ("music", "sfx", "ambience")
INDEX = "library.json"  # not index.json: the SFX folder is the user's own and may hold other tools' files
API = "https://freesound.org/apiv2"
PROBES = 40  # ffprobe calls per search: a first search of a big folder stays quick, later ones fill in the rest
LOCK = threading.Lock()
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def roots():
    """Library folders that exist: the SFX folder, our downloads (created) and each brand's media/music."""
    own = os.path.join(config.LOGS, "library"); os.makedirs(own, exist_ok=True)
    return [r for r in [config.SFX, own, *brand_roots()] if os.path.isdir(r)]


def _load(root):
    try:
        with open(os.path.join(root, INDEX), encoding="utf-8") as f: d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError): return {}


def _save(root, idx):
    fd, tmp = tempfile.mkstemp(dir=root, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f: json.dump(idx, f, indent=1, ensure_ascii=False)
    os.replace(tmp, os.path.join(root, INDEX))


def fold(s):
    """Lower case without accents: "Música" finds "musica"."""
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().casefold()


def guess(rel):
    f = fold(rel)
    return "music" if re.search(r"music|musica|soundtrack|trilha", f) else "ambience" if re.search(r"ambien|amb_|ambiente", f) else "sfx"


def probe(path):
    """Duration in seconds by ffprobe, or None."""
    exe = shutil.which("ffprobe")
    if not exe: return None
    try:
        r = subprocess.run([exe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                           capture_output=True, text=True, timeout=15, creationflags=NOWIN)
        return round(float(r.stdout.strip()), 2)
    except (OSError, ValueError, subprocess.SubprocessError): return None


def _item(path, rel, m):
    return {"path": path, "name": os.path.basename(path), "kind": m.get("kind") or guess(rel), "tags": m.get("tags", []),
            "dur": m.get("dur"), "license": m.get("license", ""), "credit": m.get("credit", ""), "url": "/file?p=" + quote(path)}


def brand_roots():
    return [os.path.join(c["cwd"], "media", "music") for c in config.CHANNELS if c.get("kind") == "brand"]


def cleared(license_, path="", credit=""):
    """True for sound a business may post: CC0, public domain, CC BY / BY-SA with its credit line (it goes in the post),
    or a file the brand uploaded itself. No license written, or NonCommercial / NoDerivatives, is not cleared."""
    real = os.path.realpath(path) if path else ""
    if real and any(real.startswith(os.path.realpath(r) + os.sep) for r in brand_roots()): return True
    f = re.sub(r"[\s_-]+", " ", fold(license_ or "")).strip()
    if not f or re.search(r"\bnc\b|noncommercial|non commercial|\bnd\b|noderiv", f): return False
    if re.match(r"(cc0|public domain|creative commons 0)", f): return True
    return bool(re.match(r"(cc by|creative commons attribution)", f) and (credit or "").strip())


def search(q="", kind="", limit=200, only_cleared=False):
    """[{path, name, kind, tags, dur, license, credit, url}] of audio files whose name or tags hold every word of q.
    only_cleared: the simple mode's list, sound a business may post (cleared())."""
    words, out, probes = fold(q or "").split(), [], PROBES
    for root in roots():
        with LOCK:
            idx, changed = _load(root), False
            for d, _, files in os.walk(root):
                for f in sorted(files):
                    if not f.lower().endswith(AUDIO) or len(out) >= limit: continue
                    p = os.path.join(d, f); rel = os.path.relpath(p, root).replace(os.sep, "/")
                    m = idx.get(rel, {})
                    if kind and (m.get("kind") or guess(rel)) != kind: continue
                    hay = fold(rel + " " + " ".join(m.get("tags", [])))
                    if not all(w in hay for w in words): continue
                    if only_cleared and not cleared(m.get("license", ""), p, m.get("credit", "")): continue
                    if "dur" not in m and probes > 0:
                        probes -= 1; dur = probe(p)
                        if dur is not None: m = idx[rel] = {**m, "dur": dur}; changed = True
                    out.append(_item(p, rel, m))
            if changed: _save(root, idx)
    return out


def where(path):
    """(root, relative key) of an audio file inside a library root, or ValueError."""
    real = os.path.realpath(path)
    for r in roots():
        rr = os.path.realpath(r)
        if real.startswith(rr + os.sep) and os.path.isfile(real) and real.lower().endswith(AUDIO):
            return r, os.path.relpath(real, rr).replace(os.sep, "/")
    raise ValueError("Esse arquivo não está na biblioteca.")


def _clean(meta):
    out = {}
    if "kind" in meta:
        if meta["kind"] not in KINDS: raise ValueError("Tipo inválido: use music, sfx ou ambience.")
        out["kind"] = meta["kind"]
    if "tags" in meta:
        if not isinstance(meta["tags"], list): raise ValueError("Tags precisam ser uma lista.")
        out["tags"] = [str(t).strip()[:40] for t in meta["tags"] if str(t).strip()][:20]
    for k in ("license", "credit", "source"):
        if k in meta: out[k] = str(meta[k] or "").strip()[:300]
    return out


def set_meta(path, meta):
    """Merge whitelisted keys (kind, tags, license, credit, source) into a library file's entry. Returns the entry."""
    root, rel = where(path)
    clean = _clean(meta if isinstance(meta, dict) else {})
    with LOCK:
        idx = _load(root); idx[rel] = {**idx.get(rel, {}), **clean}; _save(root, idx)
        return idx[rel]


def meta(path):
    """The library entry of a file ({} when it has none); ValueError when the file is not in the library."""
    root, rel = where(path)
    return _load(root).get(rel, {})


def credits(paths):
    """Unique credit lines of the files that have one, in order; unknown files are skipped."""
    out = []
    for p in paths:
        try: root, rel = where(p)
        except ValueError: continue
        c = _load(root).get(rel, {}).get("credit")
        if c and c not in out: out.append(c)
    return out


# Kevin MacLeod's music (incompetech.com), CC BY 4.0: a business may post it with the credit line, which the export
# lists. Downloaded once into logs/library/musica_livre (about 150 MB), so every brand video has music from day one.
PACK_URL = "https://incompetech.com/music/royalty-free/mp3-royaltyfree/"
PACK = {
    "Carefree": "alegre leve ukulele happy light", "Easy Lemon": "alegre leve corporativa happy light corporate",
    "Fresh Air": "alegre leve manha happy morning", "Happy Alley": "alegre divertida happy fun",
    "Life of Riley": "alegre animada happy upbeat", "Upbeat Forever": "animada alegre pop upbeat happy",
    "Hyperfun": "animada energia rapida upbeat energetic fast", "Vivacity": "animada energia upbeat energetic",
    "Cool Vibes": "animada moderna groove upbeat modern", "Funkorama": "animada funk groove upbeat",
    "Amazing Plan": "animada corporativa negocios upbeat corporate business",
    "Sneaky Snitch": "divertida engracada funny fun", "Monkeys Spinning Monkeys": "divertida engracada infantil funny kids",
    "Merry Go": "alegre festa circo divertida happy party", "Inspired": "inspiradora emocionante piano inspiring",
    "Heartwarming": "emocionante acolhedora piano calma warm emotional calm", "Dreamer": "calma sonhadora piano calm dreamy",
    "Gymnopedie No 1": "calma piano classica calm classical", "Wholesome": "calma acolhedora violao calm warm guitar",
    "Laid Back Guitars": "calma violao relax calm guitar chill", "Bossa Antigua": "bossa nova brasileira calma elegante calm elegant",
    "Airport Lounge": "calma lounge jazz elegante calm elegant", "Lobby Time": "calma jazz cafe calm",
    "Local Forecast - Elevator": "calma jazz lounge espera calm", "Smooth Lovin": "romantica jazz calma romantic calm",
    "Wallpaper": "calma eletronica tecnologia calm electronic tech",
}


def music_pack(fetch=urllib.request.urlopen, need=None):
    """Download the tracks of PACK that are missing (4 at a time; the site is slow) and index them with their credit.
    need: stop after about that many new ones (Claude waiting on a search). Returns how many came."""
    own = os.path.join(config.LOGS, "library"); folder = os.path.join(own, "musica_livre"); os.makedirs(folder, exist_ok=True)
    todo = [n for n in PACK if not os.path.isfile(os.path.join(folder, n + ".mp3"))][:need]

    def one(name):
        try:
            with fetch(PACK_URL + quote(name) + ".mp3", timeout=120) as r: data = r.read(40 << 20)
        except OSError: return 0  # offline: the next call tries again
        fd, tmp = tempfile.mkstemp(dir=folder, suffix=".tmp")
        with os.fdopen(fd, "wb") as f: f.write(data)
        os.replace(tmp, os.path.join(folder, name + ".mp3")); return 1
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(4) as ex: added = sum(ex.map(one, todo))
    with LOCK:
        idx = _load(own)
        for name, tags in PACK.items():
            rel = f"musica_livre/{name}.mp3"
            if os.path.isfile(os.path.join(own, rel)) and not idx.get(rel, {}).get("credit"):
                idx[rel] = {**idx.get(rel, {}), "kind": "music", "tags": tags.split(), "license": "CC BY 4.0", "source": "https://incompetech.com",
                            "credit": f'"{name}" Kevin MacLeod (incompetech.com), licensed under Creative Commons: By Attribution 4.0, creativecommons.org/licenses/by/4.0/'}
        _save(own, idx)
    return added


def _get(url, key=None, fetch=urllib.request.urlopen, cap=1 << 20):
    """GET over https from freesound.org only; the key goes in a header so it never lands in a log line or URL."""
    u = urlsplit(url)
    if u.scheme != "https" or not (u.hostname == "freesound.org" or (u.hostname or "").endswith(".freesound.org")):
        raise ValueError("Endereço do Freesound inválido.")
    req = urllib.request.Request(url)
    if key: req.add_unredirected_header("Authorization", f"Token {key}")  # a redirect to another host never gets the key
    try:
        with fetch(req, timeout=30) as r: data = r.read(cap + 1)
    except OSError as x: raise ValueError(f"O Freesound não respondeu ({x}).")
    if len(data) > cap: raise ValueError("Resposta grande demais do Freesound.")
    return data


FIELDS = "id,name,duration,license,username,previews,tags"


def freesound(q, key, fetch=urllib.request.urlopen):
    """CC0 sounds on Freesound for q: [{id, name, dur, license, username, preview, tags}]."""
    if not key: raise ValueError("Falta a chave FREESOUND_API_KEY (Configuração).")
    qs = urlencode({"query": q, "filter": 'license:"Creative Commons 0"', "fields": FIELDS, "page_size": 30})
    res = json.loads(_get(f"{API}/search/?{qs}", key, fetch)).get("results", [])
    return [{"id": s["id"], "name": s.get("name", ""), "dur": s.get("duration"), "license": s.get("license", ""),
             "username": s.get("username", ""), "preview": (s.get("previews") or {}).get("preview-hq-mp3", ""), "tags": s.get("tags", [])[:20]}
            for s in res if isinstance(s, dict) and isinstance(s.get("id"), int)]


def freesound_get(item, key, fetch=urllib.request.urlopen, kind="sfx"):
    """Download the HQ mp3 preview of a CC0 sound into logs/library/freesound and index it with its credit.
    Only item["id"] is trusted: name, licence and preview URL are read again from the API (the original file needs
    OAuth2; the preview needs only the key)."""
    if not key: raise ValueError("Falta a chave FREESOUND_API_KEY (Configuração).")
    sid = item.get("id") if isinstance(item, dict) else None
    if not isinstance(sid, int) or sid <= 0: raise ValueError("Som do Freesound inválido.")
    s = json.loads(_get(f"{API}/sounds/{sid}/?{urlencode({'fields': FIELDS})}", key, fetch))
    lic = str(s.get("license", ""))
    if lic != "Creative Commons 0" and "publicdomain/zero" not in lic: raise ValueError("Esse som não é CC0.")
    data = _get((s.get("previews") or {}).get("preview-hq-mp3", ""), None, fetch, cap=20 << 20)
    own = os.path.join(config.LOGS, "library"); folder = os.path.join(own, "freesound"); os.makedirs(folder, exist_ok=True)
    name = f"{sid}_{re.sub(r'[^A-Za-z0-9-]+', '_', fold(str(s.get('name', ''))))[:60].strip('_') or 'som'}.mp3"
    path = os.path.join(folder, name)
    fd, tmp = tempfile.mkstemp(dir=folder, suffix=".tmp")
    with os.fdopen(fd, "wb") as f: f.write(data)
    os.replace(tmp, path)
    user = str(s.get("username", ""))
    meta = {"kind": kind if kind in KINDS else "sfx", "tags": [str(t)[:40] for t in (s.get("tags") or [])][:20],
            "license": "CC0", "credit": f"{s.get('name', '')} by {user} (freesound.org/s/{sid}), CC0", "source": f"https://freesound.org/s/{sid}/"}
    dur = s.get("duration")
    if isinstance(dur, (int, float)): meta["dur"] = round(float(dur), 2)
    rel = "freesound/" + name
    with LOCK:
        idx = _load(own); idx[rel] = meta; _save(own, idx)
    return _item(path, rel, meta)
