"""Self-check for connectors.py (opt-in MCP servers per channel) and the Blender always-ask rule.  Run: python test_connectors.py"""
import json, os, tempfile
import config, connectors, sessions, automation

config.LOGS = tempfile.mkdtemp(prefix="ss_conn_")
os.environ["ELEVENLABS_API_KEY"] = "sk-el-secret"

assert connectors.config_file("a") is None and not any(v["on"] for v in connectors.get("a").values())
connectors.set("a", "elevenlabs", True); connectors.set("a", "blender", True); connectors.set("a", "playwright", False)
p = connectors.config_file("a")
with open(p, encoding="utf-8") as f: m = json.load(f)
assert set(m["mcpServers"]) == {"elevenlabs", "blender"} and p.startswith(config.LOGS)
assert m["mcpServers"]["elevenlabs"]["env"] == {"ELEVENLABS_API_KEY": "${ELEVENLABS_API_KEY}"}  # a reference, never the key
assert "sk-el-secret" not in open(p, encoding="utf-8").read() and "sk-el-secret" not in json.dumps(connectors.get("a"))
assert connectors.get("a")["elevenlabs"]["key_set"] is True
assert connectors.config_file("b") is None  # other channels get nothing
connectors.set("a", "elevenlabs", False); connectors.set("a", "blender", False)
assert connectors.config_file("a") is None and not os.path.exists(p)
try: connectors.set("a", "nope", True); raise AssertionError("unknown id")
except ValueError: pass

assert connectors.ALWAYS_ASK.match("mcp__blender__execute_blender_code") and not connectors.ALWAYS_ASK.match("Bash")

# automatic mode allows a plain tool by itself but leaves Blender's code runner to the user
C = {"id": "demo", "name": "Demo", "cwd": config.LOGS, "skill": "x", "layout": "generic"}
automation.mode_get = lambda ch: {"mode": "auto"}
config.REMOTE = None
s = sessions.Claude(C, "fox")
sent = []; s._send = sent.append
s.pending = {"r1": {"code": "import bpy"}, "r2": {"file_path": "a.txt"}}
assert s._auto_perm("r1", "mcp__blender__execute_blender_code", {"code": "import bpy"}) is False and not sent and "r1" in s.pending
assert s._auto_perm("r2", "Read", {"file_path": "a.txt"}) is True and sent[0]["response"]["response"]["behavior"] == "allow"
print("CONNECTORS_OK")
