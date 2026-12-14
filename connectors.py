"""Opt-in MCP servers per channel, from a small catalog, handed to Claude Code with --mcp-config.

Toggles: logs/connectors.json {ch: [ids]}. The generated logs/mcp/<ch>.json names the servers only: a key is written as
Claude Code's ${VAR} reference, filled from the session's environment (keys.json is loaded into it), never its value.
The user's own .mcp.json files are never touched.
"""
import config
import json, os, re, sys

CATALOG = {  # launch lines from each server's README, pinned: a new release runs only after we update this line
    "playwright": {"label": "Ler sites (ex.: o site da empresa para o kit da marca)", "needs": "node",
                   "command": "npx", "args": ["-y", "@playwright/mcp@0.0.87"]},
    "elevenlabs": {"label": "Vozes ElevenLabs (pago)", "needs": "uv", "key": "ELEVENLABS_API_KEY",
                   "command": "uvx", "args": ["elevenlabs-mcp==0.12.2"]},
    "blender": {"label": "Controlar o Blender (roda código: sempre pergunta)", "needs": "uv",
                "command": "uvx", "args": ["mcp-for-blender==2.5.2"]},  # ahujasid/blender-mcp, renamed on PyPI
}
ALWAYS_ASK = re.compile(r"^mcp__blender")  # runs code inside Blender: the user says yes each time, even in automatic mode


def _file(): return os.path.join(config.LOGS, "connectors.json")


def _load():
    try:
        with open(_file(), encoding="utf-8") as f: m = json.load(f)
    except (OSError, ValueError): return {}
    return m if isinstance(m, dict) else {}


def _write(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".tmp", "w", encoding="utf-8") as f: json.dump(obj, f, indent=1)
    os.replace(p + ".tmp", p)


def get(ch_id):
    """{id: {label, needs, on, key_set}} for the page; key_set is a bool, never the value."""
    on = _load().get(ch_id) or []
    return {i: {"label": c["label"], "needs": c["needs"], "on": i in on, "key": c.get("key", ""),
                "key_set": bool(c.get("key") and os.environ.get(c["key"]))} for i, c in CATALOG.items()}


def set(ch_id, cid, on):
    if cid not in CATALOG: raise ValueError("unknown connector")
    m = _load()
    ids = [i for i in m.get(ch_id) or [] if i in CATALOG and i != cid] + ([cid] if on else [])
    if ids: m[ch_id] = ids
    else: m.pop(ch_id, None)
    _write(_file(), m)
    config_file(ch_id)
    return get(ch_id)


def config_file(ch_id):
    """Write logs/mcp/<ch>.json with the enabled servers; its path, or None when none is on."""
    ids = [i for i in _load().get(ch_id) or [] if i in CATALOG]
    p = os.path.join(config.LOGS, "mcp", ch_id + ".json")
    if not ids:
        if os.path.isfile(p): os.remove(p)
        return None
    servers = {}
    for i in ids:
        c = CATALOG[i]
        cmd, args = c["command"], list(c["args"])
        if cmd == "npx" and sys.platform == "win32": cmd, args = "cmd", ["/c", "npx"] + args  # npx is a .cmd: Claude Code docs ask for the cmd /c wrapper
        servers[i] = {"command": cmd, "args": args} | ({"env": {c["key"]: "${%s}" % c["key"]}} if c.get("key") else {})
    _write(p, {"mcpServers": servers})
    return p
