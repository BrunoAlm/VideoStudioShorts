"""Channels as a whole: the list the UI shows, new, delete, engine packs in and out, and a channel's own commands.
"""
import config, episodes, automation, sessions, system
import glob, json, os, re, shutil, subprocess, sys, threading, time, unicodedata
from urllib.parse import quote


def channels_state():
    res, lay = [], episodes.layout()
    for c in config.CHANNELS:
        if not os.path.isdir(c["cwd"]): continue  # a built-in series whose engine is not on this PC
        eps = []
        for slug, folder, files in episodes.scan(c):
            dst = episodes.collect(c, slug, files)
            got = sorted(os.listdir(dst)) if os.path.isdir(dst) else []
            eps.append({"slug": slug, "folder": folder, "status": episodes.status(c, slug, folder),
                        "files": [{"name": n, "url": f"/entregas/{c['name']}/{slug}/{n}"} for n in got]})
        eps.sort(key=lambda e: -os.path.getmtime(e["folder"]))
        L = lay.get(c["id"], {}); order = L.get("order", [])
        eps.sort(key=lambda e: order.index(e["slug"]) if e["slug"] in order else -1)  # stable: unplaced (new) ones stay newest first, on top
        for e in eps: e["posted"] = e["slug"] in L.get("posted", [])
        res.append({k: c.get(k) for k in ("id", "name", "mono", "about", "skill", "style", "lang", "layout", "kind")} | {"episodes": eps, "study": style_info(c), "mode": automation.mode_get(c["id"])})
    return res


def style_info(c):
    """A channel made in the app: its style study (state, STYLE.md, example frames in _style/). None for the others."""
    d = os.path.join(c["cwd"], "_style")
    if c.get("layout") != "generic" or not os.path.isdir(d): return None
    try:
        with open(os.path.join(d, "STYLE.md"), encoding="utf-8", errors="replace") as f: md = f.read(200000)
    except OSError: md = ""
    ready = os.path.isfile(os.path.join(config.SKILLS, c["skill"], "SKILL.md"))
    pngs = sorted(glob.glob(os.path.join(d, "*.png")), key=os.path.getmtime)[-12:]
    return {"state": "ready" if ready else "waiting" if md.strip() else "studying", "md": md,
            "frames": [{"name": os.path.basename(f), "path": f, "url": "/file?p=" + quote(f), "at": os.path.getmtime(f)} for f in pngs]}


def slugify(name):
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")[:32].strip("_")


def new_channel(name, refs, prompt):
    """ "+ Novo canal": validate, make videos/<id>/_style/ (refs.txt, brief.md) and add it to channels.json.
    Returns (channel, None) or (None, (error, http status))."""
    name, refs, prompt = (str(x or "").strip() for x in (name, refs, prompt))
    base = slugify(name)
    if not name: return None, ("Dê um nome ao canal.", 400)
    # the name is also a folder in entregas/
    if len(name) > 40 or not base or not re.fullmatch(r"[\w][\w ()&'!,.+-]*", name) or name.endswith("."):
        return None, ("Use um nome curto, só com letras, números e espaços.", 400)
    if not (refs or prompt): return None, ("Coloque referências, uma descrição ou as duas.", 400)
    if len(refs) + len(prompt) > 20000: return None, ("Texto longo demais.", 400)
    with sessions.CONVS:
        if any(c["name"].casefold() == name.casefold() and os.path.isdir(c["cwd"]) for c in config.CHANNELS): return None, ("Já existe um canal com esse nome.", 409)
        try: user = config.read_user_channels()
        except (OSError, ValueError): return None, ("Não consegui ler channels.json.", 500)
        try: root = config.prepare_storage(config.generation_root())
        except (OSError, ValueError) as e: return None, (str(e), 400)
        cid, n = base, 1
        while cid in config.CH or os.path.lexists(os.path.join(root, cid)) or os.path.exists(os.path.join(config.SKILLS, cid + "-video")):
            n += 1; cid = f"{base}_{n}"
        words = [w for w in base.split("_") if w]
        lines = [l.strip() for l in refs.splitlines() if l.strip()]
        c = {"id": cid, "name": name, "mono": (words[0][0] + words[1][0] if len(words) > 1 else words[0][:2]).upper(),
             "about": prompt.splitlines()[0][:80] if prompt else "Estilo a partir de referências", "skill": cid + "-video",
             "cwd": os.path.join(root, cid), "storage_root": root, "layout": "generic", "created": time.strftime("%Y-%m-%d %H:%M")}
        st = os.path.join(c["cwd"], "_style")
        os.makedirs(st)
        with open(os.path.join(st, "refs.txt"), "w", encoding="utf-8") as f: f.write("".join(l + "\n" for l in lines))
        with open(os.path.join(st, "brief.md"), "w", encoding="utf-8") as f:
            f.write(f"# {name}\n\nCanal criado no Video Studio em {c['created']}. Skill a criar: {c['skill']}.\n\n"
                    f"## Prompt (o estilo em palavras)\n\n{prompt or '(sem prompt: só referências)'}\n\n## Referências\n\n"
                    + ("".join(f"- {l}\n" for l in lines) or "(nenhuma: crie o estilo a partir do prompt)\n"))
        with open(config.CHJSON, "w", encoding="utf-8") as f: json.dump([*user, c], f, ensure_ascii=False, indent=1)
        config.CHANNELS.append(c); config.CH[cid] = c
    return c, None


def recycle(p):
    """Send a folder to the Windows Recycle Bin (the user can restore it), never a plain delete. A folder too big for the
    Bin is not destroyed silently: Windows asks first (FOF_WANTNUKEWARNING), and a no raises OSError."""
    if system.PLATFORM != "win32":  # no Recycle Bin API: the user's Trash folder (a plain move; macOS and freedesktop both have one)
        trash = os.path.expanduser("~/.Trash" if system.PLATFORM == "darwin" else "~/.local/share/Trash/files")
        os.makedirs(trash, exist_ok=True)
        shutil.move(p, os.path.join(trash, f"{os.path.basename(p)}-{int(time.time())}"))
        return
    import ctypes
    from ctypes import wintypes
    class Op(ctypes.Structure):  # SHFILEOPSTRUCTW
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR), ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_uint16),
                    ("fAnyOperationsAborted", wintypes.BOOL), ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]
    # FO_DELETE with ALLOWUNDO | NOCONFIRMATION | SILENT | NOERRORUI | WANTNUKEWARNING; pFrom ends with a double NUL
    op = Op(None, 3, os.path.abspath(p) + "\0", None, 0x40 | 0x10 | 0x4 | 0x400 | 0x4000)
    r = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if r or op.fAnyOperationsAborted or os.path.exists(p): raise OSError(r or 1, "not sent to the Recycle Bin", p)


def delete_episode(cid, slug):
    """"Excluir episódio": every folder of the episode (its own, its deliveries) goes to the Recycle Bin; a video already
    on YouTube stays there. Refused while its Claude conversation works or a render of it is live, and for a folder that
    is a link (an archive on another disk). Returns None or (error, http status)."""
    c = config.CH.get(cid)
    hit = next((f for s, f, _ in episodes.scan(c) if s == slug), None) if c else None
    if not hit: return "Episódio não encontrado.", 404
    if episodes.status(c, slug, hit).get("render"): return "Este episódio está renderizando agora. Espere acabar para excluir.", 409
    real = os.path.realpath
    inside = lambda d, root: real(d).startswith(real(root) + os.sep)
    dirs = [os.path.join(config.ENTREGAS, c["name"], slug)] + (config.my_channels.ep_dirs(c, slug, hit) if c.get("layout") != "generic" else [hit])
    dirs = [d for d in dict.fromkeys(dirs) if os.path.isdir(d)]
    for d in dirs:  # only the episode's own folders: never the channel's root, an engine (_...), or anything above them
        if os.path.islink(d) or os.path.isjunction(d): return f"A pasta {d} é um atalho para outro disco. Apague à mão.", 409
        if (os.path.basename(d).startswith("_") or real(d) == real(c["cwd"]) or inside(c["cwd"], d)
                or not (inside(d, c["cwd"]) or inside(d, config.ENTREGAS) or slug in os.path.basename(d))):
            return f"Não exclui {d}: não parece uma pasta só deste episódio.", 400
    with sessions.CONVS:
        s = sessions.convs.get(f"{cid}:{slug}")
        if s and s.running: return "O Claude está trabalhando neste episódio. Pare a conversa antes de excluir.", 409
        if s:
            sessions.convs.pop(f"{cid}:{slug}")
            if s.alive(): s.proc.terminate()
    try:
        for d in sorted(dirs, key=len):
            if os.path.isdir(d): recycle(d)  # an inner folder went with its parent
    except OSError: return "Não consegui mover a pasta para a Lixeira. Feche o que estiver usando ela (Blender, o vídeo, o Explorer).", 409
    m = sessions.epconv()
    if f"{cid}:{slug}" in m:
        with open(sessions.EPCONV, "w", encoding="utf-8") as f: json.dump({k: v for k, v in m.items() if k != f"{cid}:{slug}"}, f, indent=1)
    lay = episodes.layout(); me = lay.get(cid)
    if me:
        lay[cid] = {k: [x for x in me.get(k, []) if x != slug] for k in ("order", "posted")}
        with open(episodes.LAYOUT, "w", encoding="utf-8") as f: json.dump(lay, f, ensure_ascii=False, indent=1)
    return None


def delete_channel(cid):
    """"Excluir estilo": a channel made in the app (channels.json) leaves the app; its videos/<id> folder and its skill go
    to the Recycle Bin. The built-in channels (my_channels.py) are refused. Returns None or (error, http status)."""
    with sessions.CONVS:
        try: user = config.read_user_channels()
        except (OSError, ValueError): return "Não consegui ler channels.json.", 500
        c = config.CH.get(cid)
        if not c or not any(isinstance(u, dict) and u.get("id") == cid for u in user): return "Só canais criados no app podem ser excluídos.", 400
        for k in [k for k in sessions.convs if k.split(":")[0] == cid]:
            s = sessions.convs.pop(k)
            if s.alive(): s.proc.terminate()
        # a skill other channels still use (every brand shares brand-video) stays
        shared = any(x["id"] != cid and x.get("skill") == c.get("skill") for x in config.CHANNELS)
        try:
            if os.path.isdir(c["cwd"]) and config.managed_cwd(c): recycle(c["cwd"])
            d = os.path.join(config.SKILLS, c["skill"])
            if not shared and os.path.isdir(d) and os.path.realpath(d).startswith(os.path.realpath(config.SKILLS) + os.sep): recycle(d)
        except OSError: return "Não consegui mover a pasta para a Lixeira. Feche o que estiver usando ela.", 409
        with open(config.CHJSON, "w", encoding="utf-8") as f: json.dump([u for u in user if not (isinstance(u, dict) and u.get("id") == cid)], f, ensure_ascii=False, indent=1)
        config.CHANNELS[:] = [x for x in config.CHANNELS if x["id"] != cid]; config.CH.pop(cid, None)
        m = sessions.epconv()
        if any(k.split(":")[0] == cid for k in m):
            with open(sessions.EPCONV, "w", encoding="utf-8") as f: json.dump({k: v for k, v in m.items() if k.split(":")[0] != cid}, f, indent=1)
    return None


def storage():
    """The generation folder for new projects and the folder of every project made in the app."""
    try: user = {u.get("id") for u in config.read_user_channels() if isinstance(u, dict)}
    except (OSError, ValueError): user = set()
    return {"root": config.generation_root(), "defaultRoot": os.path.realpath(config.VIDEOS),
            "channels": {c["id"]: c["cwd"] for c in config.CHANNELS if c["id"] in user and config.managed_cwd(c)}}


def relocate(cid, value):
    """Move a project made in the app, with every file it has, to <value>/<id>. Returns ({"path"}, None) or (None, (error, status))."""
    with sessions.CONVS:
        try: user = config.read_user_channels()
        except (OSError, ValueError): return None, ("Não consegui ler channels.json.", 500)
        c, mine = config.CH.get(cid), next((u for u in user if isinstance(u, dict) and u.get("id") == cid), None)
        if not c or not mine: return None, ("Projeto não encontrado.", 404)
        if not config.managed_cwd(c) or not os.path.isdir(c["cwd"]): return None, ("Pasta do projeto inválida.", 400)
        try: root = config.storage_root(value)
        except ValueError as e: return None, (str(e), 400)
        old, dest = os.path.realpath(c["cwd"]), os.path.join(root, cid)
        if os.path.normcase(old) == os.path.normcase(os.path.realpath(dest)): return {"path": old}, None
        if os.path.lexists(dest): return None, ("Já existe uma pasta com esse nome no destino.", 409)
        mine_convs = [k for k in sessions.convs if k.split(":")[0] == cid]
        if any(sessions.convs[k].running or sessions.convs[k].pending or sessions.convs[k].shells for k in mine_convs) \
                or (RUNS.get(cid) or {}).get("code", 0) is None \
                or any(k.split(":")[0] == cid and u.get("running") for k, u in episodes.UPLOADS.items()):
            return None, ("O projeto está trabalhando agora. Espere terminar para mover a pasta.", 409)
        try: config.prepare_storage(root)
        except (OSError, ValueError) as e: return None, (str(e), 400)
        for k in mine_convs:  # an idle process keeps the old folder open; the chat comes back from its saved session
            s = sessions.convs.pop(k)
            if s.alive(): s.proc.terminate(); s.proc.wait(10)
        copied = False
        try: os.rename(old, dest)
        except OSError:  # another drive: copy first; the old folder goes only once the project points to the copy
            try: shutil.copytree(old, dest, symlinks=True); copied = True
            except OSError:
                shutil.rmtree(dest, ignore_errors=True)  # only the half copy: the original is untouched
                return None, ("Não consegui mover a pasta. Feche o que estiver usando ela e tente de novo.", 409)
        history = [h for h in mine.get("storage_history", []) if isinstance(h, str)][-9:] + [old]
        change = {"cwd": dest, "storage_root": root, "storage_history": history}
        mine.update(change); c.update(change)
        with open(config.CHJSON, "w", encoding="utf-8") as f: json.dump(user, f, ensure_ascii=False, indent=1)
        if copied: shutil.rmtree(old, ignore_errors=True)
    return {"path": dest}, None


def import_engine(path, overwrite=False):
    """Install an engine pack (.zip / .ssengine) as a channel. The pack holds engine.json
    {"id", "name", "about", "skill", "version"?, "mono"?, "needs"?: {"programs": [...], "env": [...]}},
    skill/ (copied to ~/.claude/skills/<skill>/) and engine/ (copied to videos/<id>/, generic layout).
    An installed engine is replaced only with overwrite; its episodes stay. Returns (result, None) or (None, (error, status))."""
    import zipfile
    try: z = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile): return None, ("O arquivo não é um pacote de engine (.zip).", 400)
    with z:
        names = [n for n in z.namelist() if not n.endswith("/")]
        top = "" if "engine.json" in names else next((n[:-len("engine.json")] for n in names if n.count("/") == 1 and n.endswith("/engine.json")), None)
        if top is None: return None, ("Falta engine.json no pacote.", 400)
        try: m = json.loads(z.read(top + "engine.json").decode("utf-8-sig"))
        except (ValueError, UnicodeDecodeError): return None, ("engine.json está quebrado.", 400)
        if not isinstance(m, dict): return None, ("engine.json está quebrado.", 400)
        cid, name, skill = (str(m.get(k) or "") for k in ("id", "name", "skill"))
        if not re.fullmatch(r"[a-z0-9][a-z0-9_]{0,31}", cid) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", skill) \
                or not re.fullmatch(r"[\w][\w ()&'!,.+-]{0,39}", name) or name.endswith("."):
            return None, ("engine.json precisa de id, name e skill válidos.", 400)
        if f"{top}skill/SKILL.md" not in names: return None, ("Falta skill/SKILL.md no pacote.", 400)
        with sessions.CONVS:
            try: user = config.read_user_channels()
            except (OSError, ValueError): return None, ("Não consegui ler channels.json.", 500)
            mine = next((c for c in user if isinstance(c, dict) and c.get("id") == cid), None)
            if cid in config.CH and not mine: return None, (f'"{cid}" já é um canal deste app.', 409)
            if mine and not config.managed_cwd(mine): return None, ("Pasta do canal inválida.", 400)
            try: root = config.prepare_storage(mine.get("storage_root", os.path.dirname(mine["cwd"])) if mine else config.generation_root())
            except (OSError, ValueError) as e: return None, (str(e), 400)
            dest = {"skill/": os.path.join(config.SKILLS, skill), "engine/": mine["cwd"] if mine else os.path.join(root, cid)}
            files = []
            for n in names:
                rel = n[len(top):]
                d = next((d for p, d in dest.items() if rel.startswith(p)), None)
                if d is None: continue
                out = os.path.realpath(os.path.join(d, rel.split("/", 1)[1]))
                if not out.startswith(os.path.realpath(d) + os.sep): return None, (f"Caminho inválido no pacote: {n}", 400)
                files.append((n, out))
            if any(c["name"].casefold() == name.casefold() and c["id"] != cid for c in config.CHANNELS): return None, ("Já existe um canal com esse nome.", 409)
            if (mine or any(os.path.exists(d) for d in dest.values())) and not overwrite:
                return None, ({"exists": name, "version": (mine or {}).get("engine", "")}, 409)
            for n, out in files:
                os.makedirs(os.path.dirname(out), exist_ok=True)
                with z.open(n) as src, open(out, "wb") as f: shutil.copyfileobj(src, f)
            os.makedirs(dest["engine/"], exist_ok=True)
            words = [w for w in cid.split("_") if w]
            c = {"id": cid, "name": name, "mono": str(m.get("mono") or (words[0][0] + words[1][0] if len(words) > 1 else words[0][:2]))[:2].upper(),
                 "about": str(m.get("about") or "")[:80], "skill": skill, "cwd": dest["engine/"], "layout": "generic",
                 "engine": str(m.get("version") or "")[:20], "needs": m.get("needs") if isinstance(m.get("needs"), dict) else {},
                 "commands": commands_of(m), "created": (mine or {}).get("created") or time.strftime("%Y-%m-%d %H:%M")}
            if mine and "storage_history" in mine: c["storage_history"] = mine["storage_history"]
            if not mine or "storage_root" in mine: c["storage_root"] = root
            with open(config.CHJSON, "w", encoding="utf-8") as f:
                json.dump([c if x is mine else x for x in user] + ([] if mine else [c]), f, ensure_ascii=False, indent=1)
            if cid in config.CH: config.CH[cid].update(c)
            else: config.CHANNELS.append(c); config.CH[cid] = c
    return {"id": cid, "name": name, "files": len(files), "missing": lacking(needs_of(c))}, None


EXPORTS = os.path.join(config.ROOT, "exports")  # engine packs made by "Export engine"; kept out of git
NOT_ENGINE = {"refs", "__pycache__", ".git", "_analytics"}  # reference videos (other people's work), caches and the channel's numbers stay home


def export_engine(c):
    """A channel as an engine pack others can import: engine.json, skill/ and engine/ (the channel root minus its
    episodes, the reference videos and anything that looks like a secret). Returns (path, files, bytes)."""
    import zipfile
    skill = os.path.join(config.SKILLS, c["skill"])
    if not os.path.isfile(os.path.join(skill, "SKILL.md")): raise ValueError("no skill")
    eps = {os.path.realpath(f) for _, f, _ in episodes.scan(c)}
    files = []
    for base, arc in ((skill, "skill"), (c["cwd"], "engine")):
        for d, dirs, names in os.walk(base):
            dirs[:] = [x for x in dirs if x not in NOT_ENGINE and os.path.realpath(os.path.join(d, x)) not in eps]
            files += [(os.path.join(d, n), arc + "/" + os.path.relpath(os.path.join(d, n), base).replace(os.sep, "/"))
                      for n in names if not episodes.SECRET.search(n) and not n.endswith(".pyc")]
    warn, keys = portability(c, files)
    n = needs_of(c); n["env"] = sorted(set(n["env"]) | keys)  # a key the code reads is asked for on the other PC's Configuração page
    man = {"id": c["id"], "name": c["name"], "about": c.get("about", ""), "skill": c["skill"], "version": c.get("engine") or "1.0",
           "mono": c.get("mono", ""), "needs": n, **({"commands": cm} if (cm := commands(c)) else {})}
    os.makedirs(EXPORTS, exist_ok=True)
    out = os.path.join(EXPORTS, f"{c['id']}_{man['version']}.zip")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("engine.json", json.dumps(man, ensure_ascii=False, indent=1))
        for src, arc in files: z.write(src, arc)
    return out, len(files), os.path.getsize(out), warn


TEXT_EXT = (".md", ".py", ".json", ".ps1", ".txt", ".cmd", ".bat", ".js", ".yml", ".yaml", ".toml")


def portability(c, files):
    """What would tie a pack to this PC: this user's home or a network share written in a file, or another skill of this
    PC that does not go in the pack. Also the *_API_KEY names its files read. Returns ([warning, ...], {key, ...})."""
    home = os.path.expanduser("~").lower().replace("/", "\\")  # compared with flat, where every / became \
    others = [n for n in (os.listdir(config.SKILLS) if os.path.isdir(config.SKILLS) else []) if "-" in n and n != c["skill"]]  # one-word names hit plain words
    warn, keys = [], set()
    for src, arc in files:
        if not src.lower().endswith(TEXT_EXT) or os.path.getsize(src) > 2_000_000: continue
        try:
            with open(src, encoding="utf-8", errors="replace") as f: t = f.read()
        except OSError: continue
        flat = t.lower().replace("\\\\", "\\").replace("/", "\\")
        if home in flat or re.search(r"\\\\\d{1,3}(?:\.\d{1,3}){3}\\", flat):
            warn.append(f"{arc}: " + config.L("caminho deste PC", "a path of this PC", "una ruta de este PC"))
        used = [s for s in others if re.search(rf"(?<![\w-]){re.escape(s)}(?![\w-])", t)]
        if used: warn.append(f"{arc}: " + config.L("usa a skill ", "uses the skill ", "usa la skill ") + ", ".join(used) + config.L(", que não vai no pacote", ", which is not in the pack", ", que no va en el paquete"))
        keys |= set(re.findall(r"\b[A-Z][A-Z0-9_]*_API_KEY\b", t))
    return warn, keys


CMDS = ("frame", "stills", "test", "final")  # what an engine.json "commands" block may name


def commands_of(m):
    """engine.json "commands": {"frame": "python _engine/make.py frame {ep} {t}", ...}, only the known names."""
    cm = m.get("commands") if isinstance(m.get("commands"), dict) else {}
    return {k: str(cm[k])[:300] for k in CMDS if isinstance(cm.get(k), str) and cm[k].strip()}


def engine_json(c):
    """<channel folder>/engine.json as a dict, or None. A channel made in the app writes its own there; edits count at once."""
    try:
        with open(os.path.join(c["cwd"], "engine.json"), encoding="utf-8") as f: m = json.load(f)
    except (OSError, ValueError): return None
    return m if isinstance(m, dict) else None


def commands(c):
    """The channel's engine commands: its engine.json when it has a "commands" block, else what the pack or channel list gave."""
    m = engine_json(c)
    return commands_of(m) if m and "commands" in m else dict(c.get("commands") or {})


def needs_of(c):
    """{"programs": [...], "env": [...]}: what the channel needs on this PC, from its engine.json or else its pack."""
    m = engine_json(c)
    n = m["needs"] if m and isinstance(m.get("needs"), dict) else c.get("needs") if isinstance(c.get("needs"), dict) else {}
    return {k: [x for x in (n.get(k) if isinstance(n.get(k), list) else []) if isinstance(x, str) and x][:20] for k in ("programs", "env")}


# How Configuração helps with a program a channel needs: the winget package that installs it, the official download page,
# and the folders a normal install puts it in when it does not go on PATH (Blender, for one, never does).
PROGRAMS = {
    "blender": {"winget": "BlenderFoundation.Blender", "url": "https://www.blender.org/download/",
                "dirs": [r"%ProgramFiles%\Blender Foundation\Blender*", r"%LOCALAPPDATA%\Programs\Blender Foundation\Blender*"]
                if os.name == "nt" else ["/Applications/Blender.app/Contents/MacOS"]},  # macOS file system ignores case: "blender" finds Blender
    "ffmpeg": {"fix": "ffmpeg", "url": "https://www.gyan.dev/ffmpeg/builds/"},
    "ffprobe": {"fix": "ffmpeg", "url": "https://www.gyan.dev/ffmpeg/builds/"},
    "yt-dlp": {"fix": "ytdlp", "url": "https://github.com/yt-dlp/yt-dlp#installation"},
    "node": {"winget": "OpenJS.NodeJS.LTS", "url": "https://nodejs.org/en/download"},
    "npx": {"winget": "OpenJS.NodeJS.LTS", "url": "https://nodejs.org/en/download"},
    "python": {"winget": "Python.Python.3.13", "url": "https://www.python.org/downloads/"},
    "git": {"winget": "Git.Git", "url": "https://git-scm.com/download/win"},
}


def find_program(name):
    """Where a program is: on PATH, or in a known install folder of PROGRAMS (newest version first). "" if nowhere."""
    hit = shutil.which(name)
    if hit: return hit
    for d in PROGRAMS.get(name, {}).get("dirs", []):
        for f in sorted(glob.glob(os.path.join(os.path.expandvars(d), name + (".exe" if os.name == "nt" else ""))), reverse=True):
            if os.path.isfile(f): return f
    return ""


def lacking(n):
    """The programs not on this PC and the keys not set, of a needs_of() dict."""
    return [p for p in n["programs"] if not find_program(p)] + [e for e in n["env"] if not os.environ.get(e)]


RUNS, RUNS_LOCK = {}, threading.Lock()  # channel id: {cmd, slug, code, log}: the engine command last run from the Review tab (one at a time per channel)


ENGINE_TIMEOUT = 3 * 3600  # s; a hung engine would keep the channel "busy" until the app restarts


def engine_args(c, tpl, ep, t):
    """A command template as argv, never through a shell. {ep} is the episode folder relative to the channel folder.
    Only python (run with the app's own Python, so the Store's python alias or an old PATH cannot get in the way) or a
    program inside the channel folder: an imported pack cannot start any other program from a Review button."""
    import shlex
    args = [a[1:-1] if len(a) > 1 and a[0] == a[-1] == '"' else a for a in shlex.split(tpl, posix=False)]  # keeps C:\ paths
    args = [a.replace("{ep}", ep).replace("{t}", f"{t:.2f}") for a in args]
    if not args: raise ValueError("empty command")
    if args[0].lower() in ("python", "python3", "py", "python.exe"):
        exe = os.path.join(os.path.dirname(sys.executable), "python.exe" if os.name == "nt" else os.path.basename(sys.executable))
        args[0] = exe if os.path.isfile(exe) else sys.executable  # pythonw under the shortcut: its python.exe sits next to it
    elif not ((p := os.path.realpath(os.path.join(c["cwd"], args[0]))).startswith(os.path.realpath(c["cwd"]) + os.sep) and os.path.isfile(p)):
        raise ValueError("the command must start with python or a program in the channel folder")
    return args


def engine_cmd(c, slug, cmd, t=0.0, folder=None):
    """Run one of the channel's engine commands in its folder, in the background, {ep} and {t} filled in per argument.
    Returns the run (see RUNS); "frame" adds the png it printed last, when readable."""
    tpl = commands(c).get(cmd)
    if not tpl: raise ValueError("no such command")
    if slug.startswith("-"): raise ValueError("bad episode name")  # would read as an option
    args = engine_args(c, tpl, os.path.relpath(folder, c["cwd"]) if folder else slug, t)
    log = os.path.join(config.LOGS, "editor", c["id"], f"{slug}_{cmd}.log")
    os.makedirs(os.path.dirname(log), exist_ok=True)
    with RUNS_LOCK:
        if (RUNS.get(c["id"]) or {}).get("code", 0) is None: raise RuntimeError("busy")
        RUNS[c["id"]] = run = {"cmd": cmd, "slug": slug, "code": None, "log": log}
    def go():
        try:
            with open(log, "w", encoding="utf-8", errors="replace") as f:
                p = subprocess.run(args, cwd=c["cwd"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True, errors="replace", timeout=ENGINE_TIMEOUT, creationflags=system.NOWIN)
                f.write(p.stdout)
            code, out = p.returncode, p.stdout
            if cmd == "frame" and code == 0:
                last = (out.strip().splitlines() or [""])[-1].strip()
                png = os.path.realpath(os.path.join(c["cwd"], last)) if last else ""
                if png.lower().endswith(".png") and os.path.isfile(png) and episodes.readable(png): run["png"] = png
                else: code, out = 1, out + "\nno png on the last line"
        except Exception as e: code, out = -1, f"{type(e).__name__}: {e}"  # any error ends the run, or the channel stays busy
        run["out"] = out; run["code"] = code  # code last: a poller that sees it also sees out and png
    threading.Thread(target=go, daemon=True).start()
    return run
