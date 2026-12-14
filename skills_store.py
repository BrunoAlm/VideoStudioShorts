"""Skill store: vetted third-party skills listed in skills/catalog.json, installed into a channel's .claude/skills/<id>/.
An install downloads the GitHub tarball of the pinned commit (https, codeload.github.com only) and unpacks only the
entry's path, all or nothing: one member that escapes, links or breaks a limit refuses the whole install. Nothing runs."""
import io, json, os, re, shutil, tarfile, tempfile, threading, time, urllib.request
from urllib.parse import urlsplit

CATALOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "skills", "catalog.json")
HOST = "codeload.github.com"
MAX_ARCHIVE, MAX_FILES, MAX_FILE, MAX_TOTAL = 30 << 20, 2000, 20 << 20, 30 << 20
MAX_MEMBERS, MAX_UNPACKED = 50000, 1 << 30  # the whole repo is scanned to find path: bound a gzip bomb outside it too
STORE = ".store.json"
LOCK = threading.Lock()  # one install/remove at a time: two clicks on the same skill must not race on the rename
RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.I)  # Windows device names open a device, not a file


def catalog():
    with open(CATALOG, encoding="utf-8") as f: return json.load(f)


def _entry(sid):
    e = next((e for e in catalog() if e.get("id") == sid), None)
    if e is None: raise ValueError("Essa skill não está na loja.")
    # the catalog is ours, but it ends up in a URL and a folder name: check it like input
    if not (re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", sid) and re.fullmatch(r"[\w.-]+/[\w.-]+", e["repo"])
            and re.fullmatch(r"[0-9a-f]{40}", e["commit"]) and re.fullmatch(r"([\w.-]+(/[\w.-]+)*)?", e["path"])
            and ".." not in e["path"].split("/")):
        raise ValueError("Entrada da loja inválida.")
    return e


def _home(c): return os.path.join(c["cwd"], ".claude", "skills")


def installed(c):
    """{id: {"commit", "at", "license"}} of the skills this store put in channel c."""
    try:
        with open(os.path.join(_home(c), STORE), encoding="utf-8") as f: d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError): return {}


def _save(c, d):
    os.makedirs(_home(c), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=_home(c), suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f: json.dump(d, f, indent=1)
    os.replace(tmp, os.path.join(_home(c), STORE))


def download(e, fetch=urllib.request.urlopen):
    url = f"https://{HOST}/{e['repo']}/tar.gz/{e['commit']}"
    try:
        with fetch(url, timeout=60) as r:
            final = urlsplit(getattr(r, "url", None) or url)  # urlopen follows redirects: refuse one that left codeload
            if final.scheme != "https" or final.hostname != HOST: raise ValueError("Download redirecionado para outro site.")
            data = r.read(MAX_ARCHIVE + 1)
    except OSError as x: raise ValueError(f"Não consegui baixar a skill ({x}).")
    if len(data) > MAX_ARCHIVE: raise ValueError("O pacote da skill passa de 30 MB.")
    return data


def _pick(t, path):
    """[(member, rel path)] under <top>/<path>/, or ValueError for anything unsafe in the archive."""
    picked, top, total, seen, unpacked = [], None, 0, 0, 0
    for m in t:
        seen += 1; unpacked += max(m.size, 0)
        if seen > MAX_MEMBERS or unpacked > MAX_UNPACKED: raise ValueError("O pacote é grande demais.")
        parts = m.name.split("/")
        if m.name.startswith(("/", "\\")) or re.match(r"[A-Za-z]:", m.name) or ".." in parts or "\\" in m.name:
            raise ValueError(f"Caminho inválido no pacote: {m.name}")
        top = top or parts[0]
        if parts[0] != top: raise ValueError("O pacote não veio do GitHub.")
        rel = parts[1:]
        if path:
            if rel[:len(path.split("/"))] != path.split("/"): continue
            rel = rel[len(path.split("/")):]
        rel = [p for p in rel if p not in ("", ".")]
        if not rel: continue
        if any(RESERVED.fullmatch(p) or ":" in p for p in rel): raise ValueError(f"Nome inválido no pacote: {m.name}")
        if m.isdir(): continue
        if not m.isfile(): raise ValueError(f"Link ou arquivo especial no pacote: {m.name}")  # symlink, hardlink, device, fifo
        total += m.size
        if m.size > MAX_FILE: raise ValueError(f"Arquivo grande demais no pacote: {m.name}")
        if total > MAX_TOTAL: raise ValueError("A skill passa de 30 MB.")
        picked.append((m, "/".join(rel)))
        if len(picked) > MAX_FILES: raise ValueError("A skill tem arquivos demais.")
    if not any(r == "SKILL.md" for _, r in picked): raise ValueError("Falta SKILL.md na skill.")
    return picked


def extract(tar_bytes, path, dest):
    """Unpack only <top>/<path>/ of a GitHub tarball as folder dest (replacing it). Checks every member before
    writing anything, writes into a temp folder beside dest and swaps it in, so a refusal leaves dest as it was."""
    try:
        with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:gz") as t:
            picked = _pick(t, path)
            parent = os.path.dirname(os.path.abspath(dest)); os.makedirs(parent, exist_ok=True)
            tmp = tempfile.mkdtemp(dir=parent, prefix=".tmp-")
            try:
                root = os.path.realpath(tmp)
                for m, rel in picked:
                    out = os.path.realpath(os.path.join(tmp, *rel.split("/")))
                    if not out.startswith(root + os.sep): raise ValueError(f"Caminho inválido no pacote: {m.name}")
                    os.makedirs(os.path.dirname(out), exist_ok=True)
                    with t.extractfile(m) as src, open(out, "xb") as f: shutil.copyfileobj(src, f)
                old = dest + ".old"  # Windows cannot rename onto a folder: move the old copy aside, then swap
                shutil.rmtree(old, ignore_errors=True)
                if os.path.exists(dest): os.rename(dest, old)
                try: os.rename(tmp, dest)
                except OSError:
                    if os.path.exists(old): os.rename(old, dest)
                    raise
            except BaseException:
                shutil.rmtree(tmp, ignore_errors=True); raise
    except (tarfile.TarError, EOFError, OSError) as x: raise ValueError(f"Pacote da skill quebrado ({x}).")
    shutil.rmtree(old, ignore_errors=True)
    return len(picked)


def install(c, sid, fetch=urllib.request.urlopen):
    """Download and unpack catalog skill sid into channel c. Returns {"id", "files", "commit", "at", "license"}."""
    e = _entry(sid)
    data = download(e, fetch)
    with LOCK:
        n = extract(data, e["path"], os.path.join(_home(c), sid))
        d = installed(c)
        d[sid] = {"commit": e["commit"], "at": time.strftime("%Y-%m-%d %H:%M"), "license": e["license"]}
        _save(c, d)
    return {"id": sid, "files": n, **d[sid]}


def remove(c, sid):
    """Delete <cwd>/.claude/skills/<sid>, only for a catalog skill this store installed. Returns installed(c)."""
    _entry(sid)
    with LOCK:
        d = installed(c)
        if sid not in d: raise ValueError("Essa skill não foi instalada pela loja.")
        target = os.path.join(_home(c), sid)
        if os.path.islink(target) or getattr(os.path, "isjunction", lambda p: False)(target):
            raise ValueError("A pasta da skill é um atalho: apague à mão.")  # rmtree would follow it out of the channel
        if os.path.isdir(target): shutil.rmtree(target)
        del d[sid]; _save(c, d)
    return d
