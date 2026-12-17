"""Codex CLI as a second agent runtime: its `exec --json` events as UI events, the command line and the prompt.
"""
import glob, json, os, shutil, subprocess, tempfile, threading, time
from datetime import datetime

NOTICE = ("ChatGPT (Codex) roda sem aprovação por comando: ele pode criar, mudar e apagar arquivos na pasta do canal sem perguntar. As aprovações de roteiro e teste continuam valendo.",
          "ChatGPT (Codex) runs without per-command approval: it can create, change and delete files in the channel folder without asking. Script and test approvals still apply.",
          "ChatGPT (Codex) funciona sin aprobación por comando: puede crear, cambiar y borrar archivos en la carpeta del canal sin preguntar. Las aprobaciones de guion y prueba siguen vigentes.")
BG = " Rode renders e TTS longos em segundo plano (run_in_background), assim o app mostra o progresso num console."
FG = " Rode renders e TTS longos em primeiro plano: o turno pode levar minutos."


def codex_exe():
    """The native codex.exe: the npm codex.cmd shim goes through cmd.exe, which mangles the quotes in -c args."""
    w = shutil.which("codex") or "codex"
    for exe in glob.glob(os.path.join(os.path.dirname(w), "node_modules", "@openai", "codex", "node_modules", "@openai", "codex-*", "vendor", "*", "bin", "codex.exe")):
        return exe
    return w


def translate(m):
    """One `codex exec --json` line as a list of emit kwargs."""
    t, it = m.get("type"), m.get("item") or {}
    if t == "thread.started":
        return [{"ev": "init", "session_id": m["thread_id"], "auth": "chatgpt"}]
    if t == "turn.completed":
        u = m.get("usage") or {}
        return [{"ev": "result", "cost": 0, "is_error": False, "tok_in": u.get("input_tokens", 0), "tok_out": u.get("output_tokens", 0), "duration_ms": None}]
    if t == "error":  # often transient ("Reconnecting... 1/5"): the turn may still complete
        return [{"ev": "text", "agent": None, "text": "⚠ " + str(m.get("message") or "error")}]
    if t == "turn.failed":
        er = m.get("error")
        return [{"ev": "text", "agent": None, "text": str((er.get("message") if isinstance(er, dict) else er) or m.get("message") or "error")},
                {"ev": "result", "cost": 0, "is_error": True, "tok_in": 0, "tok_out": 0, "duration_ms": None}]
    k, i = it.get("type"), it.get("id")
    if t == "item.started" and k == "command_execution":
        return [{"ev": "tool", "agent": None, "id": i, "name": "Bash", "summary": (it.get("command") or "")[:300]}]
    if t != "item.completed":
        return []
    if k == "command_execution":
        return [{"ev": "tool_done", "id": i, "is_error": it.get("exit_code") not in (0, None)}]
    if k == "file_change":
        return [{"ev": "tool", "agent": None, "id": i, "name": "Edit", "summary": ", ".join(c.get("path", "") for c in it.get("changes") or [])},
                {"ev": "tool_done", "id": i, "is_error": it.get("status") == "failed"}]
    if k == "agent_message":
        return [{"ev": "text", "agent": None, "text": it.get("text", "")}]
    if k == "error":
        return [{"ev": "text", "agent": None, "text": "⚠ " + it.get("message", "")}]
    return []


def argv(sid, model, roots):
    """New session or `resume sid`; resume takes no --sandbox/-C, so everything goes through -c (cwd is the Popen's)."""
    a = [codex_exe(), "exec"] + (["resume", sid] if sid else []) + ["--json", "--skip-git-repo-check",
         "-c", 'sandbox_mode="workspace-write"', "-c", "sandbox_workspace_write.network_access=true",
         "-c", "sandbox_workspace_write.writable_roots=" + json.dumps(list(roots), ensure_ascii=False)]
    return a + (["-m", model] if model != "default" else []) + ["-"]


SESSIONS = os.path.join(os.environ.get("CODEX_HOME") or os.path.join(os.path.expanduser("~"), ".codex"), "sessions")


def _window(w, at):
    """One Codex rate-limit window as the app's {utilization, resetsAt}; older Codex wrote resets_in_seconds."""
    reset = w.get("resets_at") or (at + w["resets_in_seconds"] if w.get("resets_in_seconds") is not None else None)
    return {"utilization": float(w["used_percent"]) / 100, "resetsAt": float(reset)} if reset and w.get("used_percent") is not None else None


def load_limits(files=8):
    """The ChatGPT plan's usage as Codex last saw it: the newest rate_limits in its session logs, any Codex run included.
    Same shape as sessions.load_limits(): five_hour / seven_day by window length, and seen. None when there is none."""
    for f in sorted(glob.glob(os.path.join(SESSIONS, "*", "*", "*", "rollout-*.jsonl")), reverse=True)[:files]:
        try:
            with open(f, encoding="utf-8", errors="replace") as fh: lines = fh.readlines()
        except OSError: continue
        for line in reversed(lines):
            if '"rate_limits"' not in line: continue
            try:
                m = json.loads(line); rl = (m.get("payload") or {}).get("rate_limits") or {}
                if rl.get("limit_id") not in (None, "codex"): continue
                at = datetime.fromisoformat(m["timestamp"].replace("Z", "+00:00")).timestamp()
            except (ValueError, KeyError, TypeError, AttributeError): continue
            out = {}
            for k in ("primary", "secondary"):
                w = rl.get(k)
                if isinstance(w, dict) and (v := _window(w, at)):
                    out["five_hour" if (w.get("window_minutes") or 0) <= 1440 else "seven_day"] = v
            if out: return out | {"seen": at}
    return None


def adapt(prompt, skill_files):
    """The Claude session prompt made right for Codex."""
    p = prompt.replace(BG, FG).replace('"by": "claude"', '"by": "codex"').replace(" by claude", " by codex")  # the auto rules' JSON and their plain "retro gate as by claude"
    return p + "".join(f" A skill está em {f}: leia o arquivo inteiro antes de começar e siga-o." for f in skill_files)


# ---------- the session: below the pure functions above, which test_codex checks without it ----------
import config, automation, providers, sessions

MISSING = ("O Codex não está instalado: rode  npm i -g @openai/codex  e depois  codex login.",
           "Codex is not installed: run  npm i -g @openai/codex  and then  codex login.",
           "Codex no está instalado: ejecuta  npm i -g @openai/codex  y después  codex login.")


class Codex(sessions.Claude):
    """Codex CLI: one `codex exec` process per turn, the next one resumes its thread. Messages sent during a turn wait in
    self.queue and go together as the next turn. No permission asks: it runs sandboxed to the channel's folders."""
    RUNTIME = "codex"
    def __init__(self, ch, ep=None, model="codex:default", effort="high"):
        if not str(model).startswith("codex:") or model == "codex:default":
            model = "codex:" + ((providers.model(ch["id"]) or "default") if providers.runtime(ch["id"]) == "codex" else "default")
        super().__init__(ch, ep, model, effort)
        self.queue, self.tlock = [], threading.Lock()  # tlock: "is a turn running / start one" is one step
        self.tok, self.t0 = [0, 0], time.time()  # tokens add up over the session, as Claude's do over one process

    def say(self, text):
        lang = config.load_prefs().get("lang", "pt")
        if self.session_id and getattr(self, "lang", lang) != lang:
            text += "\n\n" + config.L("(Fale comigo em pt-BR a partir de agora.)", "(Talk to me in English from now on.)", "(Háblame en español a partir de ahora.)")
        self.lang = lang
        self.emit(ev="user", text=text)
        with self.tlock:
            if self.running: self.queue.append(text); return
            self.running = True
        self._turn(text)

    def _skills(self):
        c = self.ch
        own = os.path.join(config.SKILLS, c["skill"], "SKILL.md") if c.get("skill") else None
        return ([own] if own and os.path.isfile(own) else []) + \
               [os.path.join(config.SKILLS, n, "SKILL.md") for n in (c.get("layout") != "generic" and automation.skills("shorts-quality") or [])]  # as Claude's _prompt
        # (a new channel's own skill is missing until the end of its style chat, which writes it)

    def _roots(self):
        """Where codex may write: the channel, the deliveries, temp, and the channel's skill (the style chat writes it)."""
        r = [self.ch["cwd"], config.ENTREGAS, tempfile.gettempdir()]
        if self.ch.get("skill"):
            sk = os.path.join(config.SKILLS, self.ch["skill"])
            os.makedirs(sk, exist_ok=True)  # a writable root must exist; the style card reads SKILL.md, not the folder
            r.append(sk)
        return r

    def _turn(self, text):
        """Start one codex process for text; self.running is already True. Any failure ends the turn here, never stuck."""
        err = os.path.join(config.LOGS, "codex.stderr.log")
        self.t0 = time.time()
        try:
            first = not self.session_id
            stdin = adapt(self._prompt(), self._skills()) + "\n\n" + text if first else text
            env = providers.env(self.ch["id"], os.environ, "codex")
            os.makedirs(config.LOGS, exist_ok=True)
            pos = os.path.getsize(err) if os.path.isfile(err) else 0
            with open(err, "a", encoding="utf-8") as fe:
                p = subprocess.Popen(argv(self.session_id, self.model[6:], self._roots()),
                                     cwd=self.cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=fe,
                                     creationflags=sessions.NOWIN, text=True, encoding="utf-8", errors="replace")
        except Exception as e:  # codex missing, a key-needing provider, a bad cwd, a broken prompt
            with self.tlock: self.running = False; self.queue.clear()
            missing = isinstance(e, FileNotFoundError) and os.path.isdir(self.cwd)
            self.emit(ev="text", agent=None, text=config.L(*MISSING) if missing else str(e) or type(e).__name__)
            self.emit(ev="status", state="idle")
            return
        self.proc, self.provider = p, providers.get(self.ch["id"])
        if first: self.emit(ev="text", agent=None, text=config.L(*NOTICE))
        self.emit(ev="status", state="running", **self._prov())
        threading.Thread(target=self._read, args=(p, pos), daemon=True).start()
        try: p.stdin.write(stdin); p.stdin.close()  # `codex exec ... -` reads the prompt to EOF
        except OSError: pass

    def _read(self, proc, pos=0):
        done = False  # one result per turn, whatever codex sends
        with open(os.path.join(config.LOGS, "codex.jsonl"), "a", encoding="utf-8") as raw:
            for line in proc.stdout:
                raw.write(line); raw.flush()
                if proc is not self.proc: return  # reset while reading
                try: m = json.loads(line)
                except ValueError: continue
                if not isinstance(m, dict): continue
                try: evs = translate(m)
                except Exception as x: evs = [{"ev": "text", "agent": None, "text": f"⚠ {type(x).__name__}: {x}"}]  # never kill the reader
                for e in evs:
                    if e["ev"] == "init":
                        self.session_id = e["session_id"]; self._remember()
                        e |= self._prov()
                    if e["ev"] == "result":
                        if done: continue
                        e = self._result(**e)
                    self.emit(**e)
                    if e["ev"] == "result": done = True; sessions.record_agent(self, "codex", self.model[6:])
                if m.get("type") == "item.completed": self._adopt()
        proc.wait()
        if proc is not self.proc: return
        if not done:
            try:
                with open(os.path.join(config.LOGS, "codex.stderr.log"), "rb") as f: f.seek(pos); tail = f.read().decode("utf-8", "replace")[-1500:].strip()
            except OSError: tail = ""
            self.emit(ev="text", agent=None, text=config.L("O Codex parou sem terminar o turno.", "Codex stopped before ending the turn.", "Codex se detuvo sin terminar el turno.") + ("\n" + tail if tail else ""))
            self.emit(**self._result(ev="result", cost=0, is_error=True, tok_in=0, tok_out=0))
        with self.tlock:
            q, self.queue = "\n\n".join(self.queue), []
            self.running = bool(q)
        if q: self._turn(q)
        else: self.emit(ev="status", state="idle")

    def _result(self, tok_in=0, tok_out=0, **e):
        """A turn's result as the UI reads Claude's: running token totals, the turn's own time, no money (the ChatGPT plan)."""
        self.tok = [self.tok[0] + (tok_in or 0), self.tok[1] + (tok_out or 0)]
        return e | {"tok_in": self.tok[0], "tok_out": self.tok[1], "duration_ms": int((time.time() - self.t0) * 1000), "sub": "chatgpt"}

    def interrupt(self):
        with self.tlock: self.queue.clear()  # stop means stop: what waited does not start next
        if self.alive(): self.proc.terminate()

    def reset(self):
        with self.tlock: self.queue.clear()
        self.tok = [0, 0]
        super().reset()

    def restore(self):
        """The saved Codex thread for this episode; no history to show: Codex keeps no Claude-style transcript."""
        saved = self._saved()
        if self.ep and isinstance(saved, str): self.session_id = saved
        elif not self.ep and saved: self.session_id, self.new_at = saved[0], saved[1]

    def set_model(self, model):
        self.model = model if str(model).startswith("codex:") else "codex:" + model  # the next turn's -m
        self.emit(ev="model", model=self.model)

    def set_effort(self, effort):
        if effort in sessions.EFFORTS: self.effort = effort; self.emit(ev="effort", effort=effort)

    def answer(self, *a, **kw): pass
    def stop_agent(self, node_id): pass
    def terminal(self, text): pass
    def attach(self, sid, fork=True): return False
