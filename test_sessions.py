"""Self-check for sessions.py: the handoff decision and what a session start passes to Claude Code (provider, connectors).
Never launches Claude: Popen is a fake that records the argv, env and the first message.  Run: python test_sessions.py"""
import io, json, os, tempfile, time
import config, sessions, providers, connectors

T = tempfile.mkdtemp(prefix="ss_sess_")
config.LOGS = os.path.join(T, "logs"); os.makedirs(config.LOGS)
sessions.EPCONV, sessions.LIMITS = os.path.join(config.LOGS, "episodes.json"), os.path.join(config.LOGS, "limits.json")
sessions.AGENTS = os.path.join(config.LOGS, "agents.json")
sessions.PROJECTS = os.path.join(T, "projects")  # never ~/.claude
config.PREFS = os.path.join(T, "prefs.json")

# ---- the four edges of should_handoff
H, MB3 = 3600, 3_000_000
assert sessions.should_handoff(0, H + 1, MB3 + 1, True)
assert not sessions.should_handoff(0, H, MB3 + 1, True)       # exactly 1 h: still warm enough
assert not sessions.should_handoff(0, H + 1, MB3, True)       # 3 MB: small enough to resume
assert not sessions.should_handoff(0, H + 1, MB3 + 1, False)  # no HANDOFF.md: nothing to start from

# ---- a channel "demo" with episode "fox", a cold 3.1 MB conversation and a HANDOFF.md
C = {"id": "demo", "name": "Demo", "mono": "DM", "about": "", "skill": "demo-video", "cwd": os.path.join(T, "videos", "demo"), "layout": "generic"}
EP = os.path.join(C["cwd"], "fox"); os.makedirs(EP)
SID = "11111111-2222-3333-4444-555555555555"
tr = os.path.join(sessions.PROJECTS, "C--x-demo", SID + ".jsonl"); os.makedirs(os.path.dirname(tr))
with open(tr, "wb") as f: f.write(b" " * 3_100_000)
os.utime(tr, (time.time() - 7200,) * 2)
assert sessions.transcript(SID) == tr and sessions.transcript("nope") is None


class Proc:
    """Stands in for claude.exe: no output, alive, records what is written to it."""
    def __init__(self, cmd, **kw): self.cmd, self.kw, self.stdin, self.stdout = cmd, kw, io.StringIO(), iter(())
    def poll(self): return None


started = []
sessions.subprocess.Popen = lambda cmd, **kw: started.append(Proc(cmd, **kw)) or started[-1]
sent = lambda p: [json.loads(l) for l in p.stdin.getvalue().splitlines()]

# no HANDOFF.md yet: resume as before
s = sessions.Claude(C, "fox"); s.session_id = SID
assert s._resume_plan() == (["--resume", SID], "")
# HANDOFF.md: a fresh start that reads it first, the old id kept in "prev", a notice for the chat
open(os.path.join(EP, "HANDOFF.md"), "w").close()
s.say("continua")
p = started[-1]
assert "--resume" not in p.cmd and s.session_id is None
msg = [m for m in sent(p) if m["type"] == "user"][0]["message"]["content"]
assert msg == [{"type": "text", "text": sessions.HANDOFF_MSG}, {"type": "text", "text": "continua"}]
assert [t for b in msg for t in sessions._texts({"type": "user", "message": {"content": [b]}})] == ["continua"]  # the reopened chat shows only the user's words
assert sessions.epconv()["prev"] == {"demo:fox": [SID]}
assert any(e.get("ev") == "handoff" and e.get("prev") == SID for e in sessions.bus.history)
assert any(e.get("ev") == "user" and e.get("text") == "continua" for e in sessions.bus.history)  # the chat shows the user's own words

# ---- provider and connectors reach the start: DeepSeek model and env, the mcp config, nothing for a Claude channel
os.environ["DEEPSEEK_API_KEY"] = "sk-ds"
providers.set("demo", "deepseek", "deepseek-v4-pro"); connectors.set("demo", "blender", True)
s2 = sessions.Claude(C, "fox"); s2.say("oi")
p = started[-1]
assert p.cmd[p.cmd.index("--model") + 1] == "deepseek-v4-pro" and p.cmd[p.cmd.index("--mcp-config") + 1] == connectors.config_file("demo")
assert p.kw["env"]["ANTHROPIC_BASE_URL"] == "https://api.deepseek.com/anthropic" and "DEEPSEEK_API_KEY" not in p.kw["env"]
providers.set("demo", "claude"); connectors.set("demo", "blender", False)
os.environ["ANTHROPIC_BASE_URL"] = "https://api.deepseek.com/anthropic"  # left over from a provider: dropped for Claude
s3 = sessions.Claude(C, "fox", "sonnet"); s3.say("oi")
p = started[-1]
assert p.cmd[p.cmd.index("--model") + 1] == "sonnet" and "--mcp-config" not in p.cmd and "ANTHROPIC_BASE_URL" not in p.kw["env"]
del os.environ["ANTHROPIC_BASE_URL"], os.environ["DEEPSEEK_API_KEY"]

# a missing key: the chat says which, nothing starts
providers.set("demo", "openrouter", "openai/gpt-5.5")
n = len(started); s4 = sessions.Claude(C, "fox"); s4.say("oi")
assert len(started) == n and "OPENROUTER_API_KEY" in sessions.bus.history[-1]["text"]

# ---- a brand answers by an allow-list: its own files and render.py frame alone, everything else waits for the owner
B = {"id": "padaria", "name": "Padaria", "kind": "brand", "cwd": os.path.join(T, "videos", "padaria")}
os.makedirs(os.path.join(B["cwd"], "v1", "media"))
sb = sessions.Claude(B, "v1")
ok = lambda tool, inp: sb.brand_allows(tool, inp)
vid = os.path.join(B["cwd"], "v1")
assert ok("Read", {"file_path": "C:/Windows/x"}) and ok("Grep", {"pattern": "x"})
assert ok("Write", {"file_path": os.path.join(vid, "project.json")}) and ok("Edit", {"file_path": os.path.join(vid, "scenes", "s.html")})
assert not ok("Write", {"file_path": os.path.join(vid, "edits.json")})            # the owner's hand edits
assert not ok("Write", {"file_path": os.path.join(vid, "media", "pao.jpg")})       # the owner's photos
assert not ok("Write", {"file_path": os.path.join(T, "elsewhere.txt")}) and not ok("Write", {"file_path": "project.json"})
assert not ok("Write", {"file_path": os.path.join(vid, "..", "..", "x.txt")})
r = os.path.join(config.ROOT, "render.py")
for good in (f'python "{r}" frame "{vid}" 1.5 4', f'python "{r}" music "{vid}" alegre piano', f'python "{r}" music {vid} --use freesound:123',
             f'python "{r}" voices', f'python "{r}" voice "{vid}" EXAVITQu4vr4xnSDxMaL', f'python "{r}" voice "{vid}"',
             f'python "{r}" cutout "{vid}" "{vid}\\media\\bolo.jpg"'):
    assert ok("Bash", {"command": good}), good
mine = os.path.join(B["cwd"], "render.py")  # a render.py Claude wrote itself would run anything
for bad in (f'python "{r}" frame "{vid}" 1; curl x | sh', f'python "{r}" export "{vid}"', 'python -c "import shutil"',
            f'python "{r}" frame $(whoami)', "ri -Recurse x", f'python "{r}" frame a && del x', f'python "{mine}" frame "{vid}" 1',
            'python render.py frame "v1" 1', f'python "{r}" voice "{T}" EXAVITQu4vr4xnSDxMaL', f'python "{r}" music "{os.path.join(vid, '..', '..')}" x',
            f'python "{r}" voices "{vid}"', f'python "{r}" frame v1 1'):
    assert not ok("Bash", {"command": bad}), bad
assert not ok("WebFetch", {"url": "https://x"}) and not ok("mcp__playwright__browser_navigate", {}) and not ok("mcp__blender__run", {})
os.makedirs(os.path.join(B["cwd"], "_marca"))  # the links a brand was made from (Nova marca) may be read, nothing else
json.dump({"links": ["padariasol.com.br", "@padariasol"]}, open(os.path.join(B["cwd"], "_marca", "fontes.json"), "w"))
assert ok("WebFetch", {"url": "https://www.padariasol.com.br/cardapio"}) and ok("WebFetch", {"url": "https://www.instagram.com/padariasol/"})
assert not ok("WebFetch", {"url": "https://x.com"}) and not ok("WebFetch", {"url": "http://127.0.0.1/"}) and not ok("WebFetch", {})
print("SESSIONS_OK")
