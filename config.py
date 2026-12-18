"""Where things live and what the user chose: folders, the channels, prefs, API keys, the stages of an episode.

It imports no module that reads it (episodes, sessions, routes...), so every one of them can.
"""
import editor, system
import urllib.request
import ipaddress, json, os, re, tempfile, threading

ROOT = os.path.dirname(os.path.abspath(__file__))
UI = os.path.join(ROOT, "ui")
LOGS = os.path.join(ROOT, "logs")
# deliveries/<channel>/<slug>/; an install that already has entregas/ (the old name) keeps using it
ENTREGAS = next((p for p in (os.path.join(ROOT, n) for n in ("deliveries", "entregas")) if os.path.isdir(p)), os.path.join(ROOT, "deliveries"))
DESK = os.path.join(os.path.expanduser("~"), "Desktop")
VIDEOS = os.path.join(ROOT, "videos")  # one folder per channel, its episodes inside
SFX = next((d for d in (os.path.join(VIDEOS, "SFX"), os.path.join(DESK, "SFX")) if os.path.isdir(d)), os.path.join(VIDEOS, "SFX"))  # sound effects library
editor.SFX_DIR = SFX  # cue urls in the Editor timeline point into the same library /file serves
PORT = int(os.environ.get("SS_PORT", 8765))
# phone access: remote.json ({"token", "ntfy"}, made by `python app.py --remote`) turns it on; user data, kept out of git.
# Only Tailscale addresses get in (WireGuard-encrypted, no open router port), and only with the token; this PC needs neither.
REMOTE_FILE = os.path.join(ROOT, "remote.json")
TAILNET = ipaddress.ip_network("100.64.0.0/10")
try:
    with open(REMOTE_FILE, encoding="utf-8") as f: REMOTE = json.load(f)
except (OSError, ValueError): REMOTE = None

# A channel: {"id", "name", "mono" (two letters for its tile), "about", "skill" (the Claude Code skill that makes
# its videos), "cwd" (its root folder), "layout"}. Channels made in the app ("+ New channel", "Import engine")
# live in channels.json and use the layout "generic":
#   <cwd>/<episode>/script_v*.md        the script, one file per version (## TITLE, ## DESCRIPTION)
#   <cwd>/<episode>/episode.json        the user's approvals ("gates")
#   <cwd>/<episode>/out/                vo*.wav, stills/*.png, test_v*.mp4, final_v*.mp4, stems and mix
#   <cwd>/<episode>/entrega/            the delivered *.mp4 and ENTREGA.txt
#   <cwd>/_style/                       the style study of a channel made from references
#   <cwd>/_analytics/                   youtube.md/.json (the channel's YouTube numbers) and ANALISE.json (Claude's analysis, drawn as cards)
#   <cwd>/_analytics/videos/<id>/       one video's numbers (video.json) and its own ANALISE.json, from its own conversation "<ch>:_an_<id>"
try: import my_channels  # the author's own series with their older layouts; not part of the public repo
except ImportError: my_channels = None
CHANNELS = list(my_channels.CHANNELS) if my_channels else []
CH = {c["id"]: c for c in CHANNELS}
CHJSON = os.path.join(ROOT, "channels.json")  # the channels made in the app; user data, kept out of git like videos/
SKILLS = os.path.join(os.path.expanduser("~"), ".claude", "skills")
PREFS = os.path.join(ROOT, "prefs.json")  # UI language and channel order; user data, kept out of git
EXAMPLE = os.path.join(ROOT, "examples", "starter")  # an engine pack as a folder: "Example channel" in the + dialog installs it
LANGS = {"pt": "pt-BR", "en": "English", "es": "español"}  # UI language -> the language Claude speaks


OS_LANG = system.ui_language()


def load_prefs():
    try:
        with open(PREFS, encoding="utf-8") as f: p = json.load(f)
    except (OSError, ValueError): p = {}
    p = p if isinstance(p, dict) else {}
    p.setdefault("lang", OS_LANG)  # nothing chosen yet: the language of the OS; the UI reads its language from here too
    return p


PREFS_LOCK = threading.RLock()


def within(path, root):
    """True when a canonical path is the root itself or a child of it, including Windows drive boundaries."""
    path, root = (os.path.normcase(os.path.realpath(p)) for p in (path, root))
    try: return os.path.commonpath((path, root)) == root
    except ValueError: return False


def generation_root():
    """Folder for new channels and brands. Each existing project's cwd is saved separately."""
    root = load_prefs().get("generation_root")
    return os.path.realpath(root) if isinstance(root, str) and os.path.isabs(root) else os.path.realpath(VIDEOS)


def storage_root(value):
    """Validate a parent directory without creating files; the default videos directory is allowed inside the app."""
    if not isinstance(value, str) or not value.strip() or not os.path.isabs(value) or "\0" in value:
        raise ValueError("Escolha um caminho absoluto para uma pasta.")
    root = os.path.realpath(value)
    if os.path.normcase(root) != os.path.normcase(os.path.realpath(VIDEOS)) and (within(root, ROOT) or within(ROOT, root)):
        raise ValueError("Escolha uma pasta fora dos arquivos do aplicativo.")
    for protected in (SKILLS, ENTREGAS, LOGS, SFX):
        if within(root, protected): raise ValueError("Escolha uma pasta fora dos arquivos do aplicativo.")
    if any(within(root, c["cwd"]) for c in CHANNELS):
        raise ValueError("A pasta deve ficar fora das pastas dos canais e marcas.")
    return root


def prepare_storage(value):
    root = storage_root(value)
    os.makedirs(root, exist_ok=True)
    # Test the directory itself, not only its permissions flag (which is not reliable on Windows).
    with tempfile.TemporaryFile(dir=root): pass
    return root


def _write_prefs(p):
    with open(PREFS + ".tmp", "w", encoding="utf-8") as f: json.dump(p, f, ensure_ascii=False)
    os.replace(PREFS + ".tmp", PREFS)


def set_generation_root(value):
    with PREFS_LOCK:
        root = prepare_storage(value)
        p = load_prefs(); p["generation_root"] = root; _write_prefs(p)
        return root


def managed_cwd(c):
    """The app may manage its old videos children or an explicitly registered custom root/<channel id>."""
    cwd, root = c["cwd"], c.get("storage_root")
    if not os.path.isabs(cwd): return False
    if root is None: return within(cwd, VIDEOS) and os.path.normcase(os.path.realpath(cwd)) != os.path.normcase(os.path.realpath(VIDEOS))
    if not isinstance(root, str) or not os.path.isabs(root): return False
    try: root = storage_root(root)
    except ValueError: return False
    expected = os.path.normcase(os.path.join(root, c["id"]))
    return os.path.normcase(os.path.abspath(cwd)) == expected and os.path.normcase(os.path.realpath(cwd)) == expected


def remap_storage_path(c, path):
    """A saved conversation can name an earlier root after the channel's folder was relocated."""
    for old in c.get("storage_history", []):
        if isinstance(old, str) and os.path.isabs(old) and within(path, old):
            return os.path.normpath(os.path.join(c["cwd"], os.path.relpath(path, old)))
    return path


def L(pt, en, es):
    """A message the app sends in the user's name, in the UI language."""
    return {"en": en, "es": es}.get(load_prefs().get("lang"), pt)


def save_prefs(body):
    """Merge the known keys only: lang (one of LANGS) and order (channel ids)."""
    with PREFS_LOCK:
        p = load_prefs()
        if body.get("lang") in LANGS: p["lang"] = body["lang"]
        if isinstance(body.get("order"), list): p["order"] = [str(x) for x in body["order"]][:200]
        _write_prefs(p)
        return p


KEYS = os.path.join(ROOT, "keys.json")  # API keys typed on the Configuração page, {NAME: value}; user data, kept out of git, packs and the installer
KEY_NAME = re.compile(r"[A-Z][A-Z0-9_]{1,63}")
NOT_KEY = re.compile(r"PATH\w*|COMSPEC|SYSTEMROOT|WINDIR|PYTHON\w*|USERPROFILE|HOME\w*|APPDATA|LOCALAPPDATA|TEMP|TMP|PROGRAM\w*|SS_\w+")  # never set from the UI


def load_keys():
    try:
        with open(KEYS, encoding="utf-8") as f: k = json.load(f)
    except (OSError, ValueError): return {}
    return {n: v for n, v in k.items() if isinstance(v, str) and v and KEY_NAME.fullmatch(n) and not NOT_KEY.fullmatch(n)} if isinstance(k, dict) else {}


os.environ.update(load_keys())  # Claude and the engines are child processes: they inherit the keys


APP_KEYS = {"DEEPSEEK_API_KEY", "OPENROUTER_API_KEY", "FREESOUND_API_KEY", "ELEVENLABS_API_KEY"}  # the app's own (providers, library, connectors): settable with no channel declaring them


def set_key(name, value, allowed):
    """Save one key a channel declares (needs.env) or the app uses (APP_KEYS) and put it in this process's environment; "" removes it."""
    if name not in allowed and name not in APP_KEYS or not KEY_NAME.fullmatch(name) or NOT_KEY.fullmatch(name): raise ValueError("unknown key")
    value = str(value or "").strip()
    if len(value) > 500 or any(ch in value for ch in "\r\n\0"): raise ValueError("bad value")
    k = load_keys(); old = k.pop(name, None)
    if value: k[name] = os.environ[name] = value
    elif old is not None and os.environ.get(name) == old: os.environ.pop(name)  # a key set in Windows itself stays
    with open(KEYS, "w", encoding="utf-8") as f: json.dump(k, f, indent=1)


def read_user_channels():
    """channels.json as a list; missing = []. A broken file raises, so it is never overwritten."""
    try:
        with open(CHJSON, encoding="utf-8") as f: user = json.load(f)
    except FileNotFoundError: return []
    if not isinstance(user, list): raise ValueError("channels.json is not a list")
    return user


def load_user_channels():
    """Add the app-made channels to CHANNELS: generic layout, root inside videos/."""
    try: user = read_user_channels()
    except (OSError, ValueError): return
    for c in user:
        if isinstance(c, dict) and re.fullmatch(r"[a-z0-9][a-z0-9_]*", str(c.get("id", ""))) and c["id"] not in CH \
                and all(isinstance(c.get(k), str) for k in ("name", "mono", "about", "skill", "cwd")) \
                and managed_cwd(c):
            c = {**c, "layout": "generic"}
            CHANNELS.append(c); CH[c["id"]] = c


load_user_channels()

# Stage gates common to every series (HANDOFF.md section 3). gate=True: the user approves.
# No preview stage: the 30% test is the review (user, 2026-10-30).
# gate labels in the messages sent in English / Spanish
GATE_L = {"script": ("Script", "Guion"), "test2": ("Test v2", "Prueba v2"), "retro": ("Retro", "Retro")}
STAGES = [
    ("topic", "Tema", False, "O Claude propõe 3 ideias e você escolhe uma."),
    ("script", "Roteiro", True, "Roteiro e beats. Nada roda antes da aprovação."),
    ("voice", "Voz", False, "Narração do roteiro aprovado."),
    ("stills", "Stills", False, "Quadros soltos para conferir o enquadramento e a zona segura."),
    ("test", "Teste 30%", False, "Render em 30% com voz, legendas, SFX e música, e o overlay da zona segura."),
    ("analysis", "Análise", False, "O Claude revê o teste (folha de contato e medidores de áudio) e propõe melhorias."),
    ("test2", "Teste v2", True, "As melhorias aplicadas, assistidas e aprovadas."),
    ("final", "Final", False, "Render final em qualidade total."),
    ("deliver", "Entrega", False, "Final na pasta de entregas, com o crédito da música."),
    ("clean", "Limpeza", False, "Apaga testes, frames e versões antigas."),
    ("retro", "Retro", True, "Um agente propõe melhorias nas skills. Você aprova cada trecho."),
]


def ntfy(topic, msg, prio="high"):
    """A note on the phone (the ntfy app, subscribed to the topic in remote.json)."""
    try: urllib.request.urlopen(urllib.request.Request(f"https://ntfy.sh/{topic}", data=msg.encode(), headers={"Title": "Video Studio", "Priority": prio}), timeout=10)
    except OSError: pass
