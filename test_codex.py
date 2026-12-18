"""Self-check for codex.py (Codex CLI event translator, argv, prompt and the Codex session).
Never launches codex: Popen is a fake that records argv and stdin and replays the fixture.  Run: python test_codex.py"""
import io, json, os, shutil, tempfile, threading, time
import config
T = tempfile.mkdtemp(prefix="ss_codex_")
config.LOGS, config.PREFS, config.SKILLS = os.path.join(T, "logs"), os.path.join(T, "prefs.json"), os.path.join(T, "skills")
os.makedirs(config.LOGS)
import codex, sessions, providers
sessions.EPCONV, sessions.LIMITS, sessions.PROJECTS = os.path.join(config.LOGS, "episodes.json"), os.path.join(config.LOGS, "limits.json"), os.path.join(T, "projects")
sessions.AGENTS = os.path.join(config.LOGS, "agents.json")

HERE = os.path.dirname(os.path.abspath(__file__))
evs = [e for line in open(os.path.join(HERE, "tests_fixtures", "codex_exec.jsonl"), encoding="utf-8") for e in codex.translate(json.loads(line))]
assert evs[0] == {"ev": "init", "session_id": "01a28041-bcf6-7d83-ba74-ba5df3d96d14", "auth": "chatgpt"}
assert [e["ev"] for e in evs if e["ev"] in ("tool", "tool_done")] == ["tool", "tool_done", "tool", "tool_done"]
assert any(e["ev"] == "text" and e["text"] == "done" for e in evs)
r = next(e for e in evs if e["ev"] == "result"); assert r["tok_in"] == 68256 and r["tok_out"] == 132 and not r["is_error"]
assert any(e["ev"] == "text" and e["text"].startswith("⚠ Codex is ignoring") for e in evs)
assert codex.translate({"type": "turn.failed", "error": {"message": "boom"}})[-1]["is_error"] is True
assert codex.translate({"type": "error", "message": "Reconnecting... 1/5"}) == [{"ev": "text", "agent": None, "text": "⚠ Reconnecting... 1/5"}]
assert codex.translate({"type": "turn.started"}) == [] and codex.translate({"type": "item.completed", "item": {"id": "r", "type": "reasoning"}}) == []
fc = codex.translate({"type": "item.completed", "item": {"id": "f", "type": "file_change", "changes": [{"path": "a.txt", "kind": "add"}, {"path": "b.txt", "kind": "update"}]}})
assert [e["ev"] for e in fc] == ["tool", "tool_done"] and fc[0]["name"] == "Edit" and fc[0]["summary"] == "a.txt, b.txt"
assert codex.translate({"type": "item.completed", "item": {"id": "c", "type": "command_execution", "exit_code": 1}})[0]["is_error"] is True
a = codex.argv(None, "default", ["C:\\v\\demo", "C:\\d"])
assert a[1:3] == ["exec", "--json"] and "-m" not in a and a[-1] == "-" and 'sandbox_mode="workspace-write"' in a
assert a[a.index('sandbox_mode="workspace-write"') - 1] == "-c"
assert 'sandbox_workspace_write.writable_roots=["C:\\\\v\\\\demo", "C:\\\\d"]' in a
assert codex.argv("abc", "gpt-5.5", [])[1:4] == ["exec", "resume", "abc"] and "gpt-5.5" in codex.argv("abc", "gpt-5.5", [])
p = codex.adapt('x "by": "claude" y Rode renders e TTS longos em segundo plano (run_in_background), assim o app mostra o progresso num console.', ["S\\SKILL.md"])
assert "run_in_background" not in p and '"by": "codex"' in p and "S\\SKILL.md" in p
assert len(codex.NOTICE) == 3 and all(codex.NOTICE)
assert "\\u" not in codex.argv(None, "default", ["C:\\v\\🎬"])[-2]  # a non-BMP char stays itself: TOML has no surrogate escapes

# ---- the Codex session: one codex process per turn, the next one resumes; messages sent during a turn wait
FIX = open(os.path.join(HERE, "tests_fixtures", "codex_exec.jsonl"), encoding="utf-8").read().splitlines(True)
C = {"id": "demo", "name": "Demo", "mono": "DM", "about": "", "skill": "demo-video", "cwd": os.path.join(T, "videos", "demo"), "layout": "generic"}
EP = os.path.join(C["cwd"], "fox"); os.makedirs(EP)
json.dump({"series": "demo", "slug": "fox", "title": "Raposa"}, open(os.path.join(EP, "episode.json"), "w"))


class Slow:
    """While hold is set, a new fake codex keeps its turn open until release()."""
    hold, lines = False, None
    def __init__(self): self.ev = threading.Event()
    def release(self): self.hold = False; self.ev.set()


class Stdin(io.StringIO):
    def close(self): self.owner.stdin_text = self.getvalue(); super().close()


class Proc:
    def __init__(self, cmd, **kw):
        self.cmd, self.kw, self.held, self.lines, self.done = cmd, kw, slow.hold, slow.lines or FIX, False
        self.stdin, self.stdin.owner, self.stdout = Stdin(), self, self._out()
    def _out(self):
        if self.held: slow.ev.wait(5)
        yield from self.lines
        self.done = True
    def poll(self): return 0 if self.done else None
    def wait(self): return 0
    def terminate(self): pass


slow, started = Slow(), []
sessions.subprocess.Popen = lambda cmd, **kw: started.append(Proc(cmd, **kw)) or started[-1]
def sessions_popen_raises(e):
    def boom(*a, **kw): raise e()
    sessions.subprocess.Popen = boom
def wait_idle(s, n=500):
    while (s.running or s.queue) and n: time.sleep(0.01); n -= 1
    assert not s.running, "turn never ended"
emitted = lambda s: [e for e in sessions.bus.history if e.get("k") == s.key]

os.makedirs(os.path.join(config.SKILLS, C["skill"]), exist_ok=True); open(os.path.join(config.SKILLS, C["skill"], "SKILL.md"), "w").write("# demo\n")  # an episode channel has its skill
s = codex.Codex(C, "fox"); s.say("oi"); wait_idle(s)
assert s.model == "codex:default"
assert started[0].cmd[1:3] == ["exec", "--json"] and "oi" in started[0].stdin_text and "SKILL.md" in started[0].stdin_text
assert started[0].kw["cwd"] == C["cwd"] and started[0].kw["text"] and started[0].kw["encoding"] == "utf-8"
assert s.session_id == "01a28041-bcf6-7d83-ba74-ba5df3d96d14" and sessions.epconv()["demo:fox"] == s.session_id
assert any(e.get("ev") == "text" and e["text"] == codex.NOTICE[0] for e in emitted(s))
assert sum(e.get("ev") == "result" for e in emitted(s)) == 1
s.say("de novo"); wait_idle(s)
assert started[1].cmd[1:4] == ["exec", "resume", s.session_id] and "SKILL.md" not in started[1].stdin_text
# Review Focus 1: queue during the turn
slow.hold = True; s.say("a"); s.say("b"); s.say("c"); slow.release(); wait_idle(s)
assert len(started) == 4 and "b\n\nc" in started[3].stdin_text
assert json.load(open(os.path.join(EP, "episode.json"))) == {"series": "demo", "slug": "fox", "title": "Raposa", "agent": {"runtime": "codex", "model": "default"}}
# Selecting another model during a turn changes the next launch, while this turn keeps its own model record.
slow.ev.clear(); slow.hold = True; s.say("old model")
s.set_model("codex:gpt-5.5"); slow.release(); wait_idle(s)
assert json.load(open(os.path.join(EP, "episode.json")))["agent"]["model"] == "default"
s.say("new model"); wait_idle(s)
assert started[-1].cmd[started[-1].cmd.index("-m") + 1] == "gpt-5.5"
assert json.load(open(os.path.join(EP, "episode.json")))["agent"]["model"] == "gpt-5.5"
s.set_model("codex:default")
# a transient top-level error, then the turn completes: one result, not an error, with its tokens
n = len(sessions.bus.history)
t0 = list(s.tok); slow.lines = ['{"type":"error","message":"Reconnecting... 1/5"}\n', '{"type":"turn.completed","usage":{"input_tokens":7,"output_tokens":3}}\n']; s.say("x"); wait_idle(s)
res = [e for e in sessions.bus.history[n:] if e.get("ev") == "result" and e.get("k") == s.key]
assert [(e["is_error"], e["tok_in"], e["tok_out"]) for e in res] == [(False, t0[0] + 7, t0[1] + 3)]  # running totals
# turn.failed: one error result
n = len(sessions.bus.history)
slow.lines = ['{"type":"error","message":"boom"}\n', '{"type":"turn.failed","error":{"message":"boom"}}\n']; s.say("x"); wait_idle(s)
assert [e["is_error"] for e in sessions.bus.history[n:] if e.get("ev") == "result" and e.get("k") == s.key] == [True]
# a process that ends without any result: an error text and a synthetic error result
n = len(sessions.bus.history)
slow.lines = ['{"type":"turn.started"}\n']; s.say("y"); wait_idle(s); slow.lines = None
new = [e for e in sessions.bus.history[n:] if e.get("k") == s.key]
assert [e["is_error"] for e in new if e.get("ev") == "result"] == [True] and new[-1] == new[-1] | {"ev": "status", "state": "idle"}
# restore: the saved Codex thread, no history replayed
r = codex.Codex(C, "fox"); r.restore(); assert r.session_id == s.session_id and not r.running
# any other launch failure ends the turn too: not stuck "running", the next say starts a turn
sessions_popen_raises(PermissionError); u = codex.Codex(C, "fox"); u.say("x")
assert not u.running and not u.queue
sessions.subprocess.Popen = lambda cmd, **kw: started.append(Proc(cmd, **kw)) or started[-1]
n = len(started); u.say("again"); wait_idle(u); assert len(started) == n + 1
# a channel folder that is gone is not "codex not installed"
sessions_popen_raises(FileNotFoundError); g = codex.Codex(C, "fox"); g.cwd = os.path.join(T, "gone"); n = len(sessions.bus.history); g.say("x")
assert not g.running and not any("npm i" in e.get("text", "") for e in sessions.bus.history[n:])
# Review Focus 2: codex missing
sessions_popen_raises(FileNotFoundError); t = codex.Codex(C, "fox"); t.say("x")
assert not t.running and any("npm i -g @openai/codex" in e.get("text", "") for e in emitted(t))

# record_agent: only an episode with a folder, never a _ chat, never raises
class S: ch, ep = C, "nope"
sessions.record_agent(S, "claude", "opus")
S.ep = "_style"; sessions.record_agent(S, "claude", "opus")
S.ep = "fox"; sessions.record_agent(S, "claude", "opus")
assert json.load(open(os.path.join(EP, "episode.json")))["agent"] == {"runtime": "claude", "model": "opus"}
os.makedirs(os.path.join(C["cwd"], "bad")); bad = os.path.join(C["cwd"], "bad", "episode.json")
open(bad, "wb").write(b'{"gates": {"roteiro": ')  # an agent mid-edit: left byte-identical
S.ep = "bad"; sessions.record_agent(S, "codex", "default"); assert open(bad, "rb").read() == b'{"gates": {"roteiro": '
os.makedirs(os.path.join(C["cwd"], "bare")); S.ep = "bare"; sessions.record_agent(S, "codex", "default")
assert not os.path.exists(os.path.join(C["cwd"], "bare", "episode.json"))  # never created
# the agent per episode: agents.json picks the class, adopting moves the entry, the model select switches the agent
import routes
sessions.subprocess.Popen = lambda cmd, **kw: started.append(Proc(cmd, **kw)) or started[-1]
config.CH["demo"] = C
sessions.agent_set("demo:fox", "codex", "default")
assert type(sessions.conv("demo", "fox")).__name__ == "Codex"
n = sessions.conv("demo", "new"); sessions.agent_set("demo:new", "codex", "default")
assert type(n).__name__ == "Claude" and n.model == "opus"  # the Codex next door does not leak its model
os.makedirs(os.path.join(C["cwd"], "wolf")); n._adopt()
assert sessions.agent_get("demo:wolf")["runtime"] == "codex" and sessions.agent_get("demo:new") is None  # Review Focus 4
s = sessions.conv("demo", "fox"); routes.s_model({"model": "opus"}, s)
assert type(sessions.convs["demo:fox"]).__name__ == "Claude" and sessions.agent_get("demo:fox")["runtime"] == "claude"
assert "demo:fox" not in sessions.epconv() and sessions.convs["demo:fox"].model == "opus" and not sessions.convs["demo:fox"].session_id
assert any(e.get("ev") == "text" and "Claude" in e["text"] and "ChatGPT" in e["text"] for e in emitted(s))
s = sessions.convs["demo:fox"]
r = routes.s_model({"model": "sonnet"}, s)
assert r == {"ok": True, "model": "sonnet", "provider": "claude", "experimental": False}
assert sessions.agent_get("demo:fox") == {"runtime": "claude", "model": "sonnet"}
assert emitted(s)[-1] == emitted(s)[-1] | {"ev": "model", "model": "sonnet", "provider": "claude"}
r = routes.s_model({"model": "codex:gpt-5.5"}, s)
c2 = sessions.convs["demo:fox"]; assert type(c2).__name__ == "Codex" and c2.model == "codex:gpt-5.5"
assert r == {"ok": True, "model": "codex:gpt-5.5", "provider": "codex", "experimental": True}
assert emitted(c2)[-1] == emitted(c2)[-1] | {"ev": "model", "model": "codex:gpt-5.5", "provider": "codex"}
assert sessions.agent_get("demo:fox") == {"runtime": "codex", "model": "gpt-5.5"}
providers.set("demo", "codex", "gpt-5.5")
r = routes.s_model({"model": "codex:default"}, c2); assert sessions.convs["demo:fox"] is c2 and c2.model == "codex:default"  # same agent: just the model
assert r == {"ok": True, "model": "codex:default", "provider": "codex", "experimental": True}
assert sessions.agent_get("demo:fox") == {"runtime": "codex", "model": "default"}
assert providers.model("demo") == "gpt-5.5"  # a chat's choice is independent of the channel default
sessions.convs.clear(); c2 = sessions.conv("demo", "fox"); assert c2.model == "codex:default"
assert codex.Codex(C).model == "codex:gpt-5.5"  # a fresh Codex with no explicit choice uses the channel default
assert emitted(c2)[-1] == emitted(c2)[-1] | {"ev": "model", "model": "codex:default", "provider": "codex"}
providers.set("demo", "claude")
# a saved model wins over the last chat's: fox reopens on gpt-5.5 next to a Codex on codex:default
sessions.convs.clear(); sessions.agent_set("demo:fox", "codex", "gpt-5.5")
os.makedirs(os.path.join(C["cwd"], "owl")); sessions.agent_set("demo:owl", "codex", "default")
assert sessions.conv("demo", "owl").model == "codex:default"
n = len(sessions.bus.history); f = sessions.conv("demo", "fox"); assert f.model == "codex:gpt-5.5"
assert any(e.get("ev") == "model" and e["model"] == "codex:gpt-5.5" for e in sessions.bus.history[n:] if e.get("k") == "demo:fox")  # the select shows it
# a Claude chat on a codex channel: its own model, and it says provider claude
providers.set("demo", "codex"); slow.lines = ["\n"]
cl = sessions.Claude(C, "fox", "opus"); cl._start(); cmd = started[-1].cmd
assert cmd[cmd.index("--model") + 1] == "opus" and cl._prov() == {"provider": "claude", "experimental": False}
assert [e["provider"] for e in emitted(cl) if e.get("ev") == "status"][-1] == "claude"
assert f._prov()["provider"] == "codex"
providers.set("demo", "claude"); assert f._prov()["provider"] == "codex"  # a Codex chat on a Claude channel says codex
slow.lines = None
# Setup page: the codex row only when a channel or an episode uses Codex
import pcsetup
pcsetup.codex_login = lambda: (True, ""); pcsetup.claude_login = lambda: (True, "")
tl = lambda: [t["id"] for t in pcsetup.setup_state()["tools"]]
providers.set("demo", "codex"); assert "codex" in tl()
providers.set("demo", "claude"); assert "codex" in tl()  # agents.json still has codex episodes
os.remove(sessions.AGENTS); assert "codex" not in tl()
sessions.agent_set("demo:fox", "codex", "default"); assert "codex" in tl()
os.remove(sessions.AGENTS)
# ---- final review fixes
sessions.convs.clear(); slow.lines = None
def fresh_state():
    for f in (sessions.AGENTS, sessions.EPCONV):
        if os.path.exists(f): os.remove(f)
fresh_state()
results = lambda s, n: [e for e in sessions.bus.history[n:] if e.get("ev") == "result" and e.get("k") == s.key]
# 6: translate never raises; a line the reader cannot take is a ⚠ text, the turn goes on
assert codex.translate({"type": "error", "message": {"x": 1}})[0]["text"].startswith("⚠ ")
assert codex.translate({"type": "turn.failed", "error": "boom"})[0]["text"] == "boom"
orig = codex.translate; codex.translate = lambda m: 1 / 0 if m.get("type") == "turn.started" else orig(m)
x = codex.Codex(C, "fox"); n = len(sessions.bus.history)
slow.lines = ['{"type":"turn.started"}\n', '{"type":"turn.completed","usage":{"input_tokens":7,"output_tokens":3}}\n']; x.say("x"); wait_idle(x)
codex.translate = orig
assert [e["is_error"] for e in results(x, n)] == [False] and any(e.get("ev") == "text" and e["text"].startswith("⚠") for e in sessions.bus.history[n:] if e.get("k") == x.key)
# 5: duration, the ChatGPT mark and tokens as a running total over the session's turns
n = len(sessions.bus.history); x.say("y"); wait_idle(x); r2 = results(x, n)
assert [(e["tok_in"], e["tok_out"], e["sub"]) for e in r2] == [(14, 6, "chatgpt")] and isinstance(r2[0]["duration_ms"], int)
slow.lines = None
# 4: the plain-text "by claude" of the auto rules becomes "by codex"
import automation
ar = codex.adapt(automation.auto_rules(), [])
assert "by claude" not in ar and "by codex" in ar and '"by": "codex"' in ar and '"by": "claude"' not in ar
# 8: shorts-quality only where Claude's prompt would name it
real_sk = automation.skills; automation.skills = lambda *n: list(n)
assert not any("shorts-quality" in f for f in codex.Codex(C, "fox")._skills())
assert any("shorts-quality" in f for f in codex.Codex(dict(C, layout="series"), "fox")._skills())
automation.skills = real_sk
# 3: Codex on a keyed provider's channel: its own login, no key, no Anthropic route; the turn starts
fresh_state(); providers.set("demo", "openrouter")
old_env = dict(os.environ); os.environ.update(OPENROUTER_API_KEY="k", ANTHROPIC_BASE_URL="https://openrouter.ai/api", ANTHROPIC_AUTH_TOKEN="t")
n = len(started); k3 = codex.Codex(C, "fox"); k3.say("x"); wait_idle(k3)
os.environ.clear(); os.environ.update(old_env)
assert len(started) == n + 1 and not any(v.startswith("ANTHROPIC_") or v in providers.KEYS or v in providers.SLOTS for v in started[-1].kw["env"])
assert providers.env("demo", {"PATH": "x", "OPENROUTER_API_KEY": "k"}, "codex") == {"PATH": "x"}
providers.set("demo", "codex")  # a Claude chat on a codex channel: the user's own Claude env, not "missing key"
assert providers.env("demo", {"PATH": "x", "OPENROUTER_API_KEY": "k"}, "claude") == {"PATH": "x"}
# 2: the first session id pins the runtime; a saved id of the other runtime is never resumed
fresh_state(); k2 = codex.Codex(C, "fox"); k2.say("x"); wait_idle(k2)
assert sessions.agent_get("demo:fox")["runtime"] == "codex"
fresh_state(); nw = codex.Codex(C); nw.say("x"); wait_idle(nw); assert sessions.agent_get("demo:new")["runtime"] == "codex"
fresh_state(); json.dump({"demo:fox": "claude-id"}, open(sessions.EPCONV, "w")); sessions.agent_set("demo:fox", "claude", "opus")
r = codex.Codex(C, "fox"); r.restore(); assert r.session_id is None
fresh_state(); json.dump({"demo:fox": "codex-id"}, open(sessions.EPCONV, "w")); sessions.agent_set("demo:fox", "codex", "default")
cl = sessions.Claude(C, "fox"); tried = []; cl.attach = lambda sid, fork=True: tried.append(sid) or False; cl.restore(); assert "codex-id" not in tried
sessions.agent_set("demo:fox", "claude", "opus"); cl.restore(); assert tried == ["codex-id"]  # same runtime: resumed as before
# 1: Analyses, Ideas and brand chats stay Claude, even on a codex channel or with a codex record
fresh_state(); sessions.convs.clear(); os.makedirs(os.path.join(C["cwd"], "_analytics"))
an = sessions.conv("demo", "_analytics"); assert type(an) is sessions.Claude
sessions.convs.clear(); sessions.agent_set("demo:_analytics", "codex", "gpt-5.5")
an = sessions.conv("demo", "_analytics"); assert type(an) is sessions.Claude and not an.model.startswith("codex:")
r = routes.s_model({"model": "codex:default"}, an); assert r[1] == 400 and sessions.convs["demo:_analytics"] is an
B = dict(C, id="br", kind="brand"); config.CH["br"] = B; providers.set("br", "codex")
bf = sessions.conv("br", "fox"); assert type(bf) is sessions.Claude and routes.s_model({"model": "codex:gpt-5.5"}, bf)[1] == 400
providers.set("br", "claude"); providers.set("demo", "claude"); fresh_state()
# 1b: the style chat of a channel made in the app runs on the channel's agent: Codex studies the style and writes the skill
fresh_state(); sessions.convs.clear(); os.makedirs(os.path.join(C["cwd"], "_style"), exist_ok=True)
assert not sessions.claude_only(C, "_style") and sessions.claude_only(C, "_analytics") and sessions.claude_only(B, "_style")
sk = os.path.join(config.SKILLS, C["skill"]); shutil.rmtree(sk, ignore_errors=True)
st_cl = sessions.conv("demo", "_style"); assert type(st_cl) is sessions.Claude  # a claude channel: Claude, as before
r = routes.s_model({"model": "codex:default"}, st_cl); assert not isinstance(r, tuple), r  # switching to ChatGPT is allowed here
sty = sessions.convs["demo:_style"]; assert type(sty) is codex.Codex
sessions.convs.clear(); fresh_state(); providers.set("demo", "codex")
sty = sessions.conv("demo", "_style"); assert type(sty) is codex.Codex  # a codex channel: its style chat is Codex
started.clear(); sty.say("estude o estilo"); wait_idle(sty)
roots = json.loads(next(x for x in started[-1].cmd if x.startswith("sandbox_workspace_write.writable_roots=")).split("=", 1)[1])
assert sk in roots and os.path.isdir(sk), roots  # the skill's folder is writable and there before codex starts
assert os.path.join(sk, "SKILL.md") not in started[-1].stdin_text  # no "read the skill" for a skill not written yet
providers.set("demo", "claude"); shutil.rmtree(sk, ignore_errors=True); fresh_state(); sessions.convs.clear()
# ---- the ChatGPT plan's usage, from Codex's session logs: the newest rate_limits wins, other limit ids are skipped
codex.SESSIONS = os.path.join(T, "codex_sessions"); assert codex.load_limits() is None
def rollout(day, name, *lines):
    d = os.path.join(codex.SESSIONS, "2026", "12", day); os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, name), "w", encoding="utf-8") as f: f.write("".join(json.dumps(l) + "\n" for l in lines))
tc = lambda ts, rl: {"timestamp": ts, "type": "event_msg", "payload": {"type": "token_count", "rate_limits": rl}}
rollout("15", "rollout-2026-12-15T10-00-00-a.jsonl", tc("2026-12-15T10:00:00.000Z", {"primary": {"used_percent": 50.0, "window_minutes": 300, "resets_at": 1}}))
old = codex.load_limits(); assert old["five_hour"]["utilization"] == .5 and "seven_day" not in old
rollout("16", "rollout-2026-12-16T16-08-41-b.jsonl", {"timestamp": "2026-12-16T19:09:00.000Z", "type": "session_meta", "payload": {}},
        tc("2026-12-16T19:09:14.048Z", {"limit_id": "codex", "primary": {"used_percent": 1.0, "window_minutes": 300, "resets_at": 1797466130},
                                        "secondary": {"used_percent": 2.0, "window_minutes": 10080, "resets_in_seconds": 100}}),
        tc("2026-12-16T19:10:00.000Z", {"limit_id": "codex_other", "primary": {"used_percent": 99.0, "window_minutes": 300, "resets_at": 5}}),
        {"timestamp": "2026-12-16T19:11:00.000Z", "type": "event_msg", "payload": {"type": "token_count", "rate_limits": None}})
L = codex.load_limits(); at = 1797448154.048
assert L["five_hour"] == {"utilization": .01, "resetsAt": 1797466130.0}, L
assert L["seven_day"]["utilization"] == .02 and abs(L["seven_day"]["resetsAt"] - (at + 100)) < .01 and abs(L["seen"] - at) < .01
print("test_codex ok")
