"""Claude Code: one headless session per episode, its events to the UI, its transcripts on disk and the plan limits.
"""
import config, episodes, analytics, automation, system, providers, connectors, brandscan
import atexit, glob, json, os, queue, re, shutil, subprocess, tempfile, threading, time
from datetime import datetime
from urllib.parse import urlsplit

# ---------- events to the UI ----------
class Bus:
    """Fan-out of UI events over SSE, with history so a reload replays the session."""
    def __init__(self):
        self.history, self.clients, self.lock = [], [], threading.Lock()

    def emit(self, keep=True, **ev):
        ev["t"] = time.time()
        with self.lock:
            if keep: self.history.append(ev)
            for q in self.clients: q.put(ev)

    def forget(self, k):
        with self.lock: self.history = [e for e in self.history if e.get("k") != k]

    def rekey(self, old, new):
        with self.lock:
            self.history = [e for e in self.history if e.get("k") != new]
            for e in self.history:
                if e.get("k") == old: e["k"] = new

    def subscribe(self):
        q = queue.Queue()
        with self.lock:
            for ev in self.history: q.put(ev)
            self.clients.append(q)
        return q

    def unsubscribe(self, q):
        with self.lock: self.clients.remove(q)


bus = Bus()


def summarize(name, inp):
    """One line for the chat: a shell command shows its plain description (what it does), not the script itself."""
    keys = ("description", "command") if name in ("Bash", "PowerShell") else ("command", "file_path", "pattern", "url", "description", "skill")
    for k in keys:
        if isinstance(inp, dict) and inp.get(k): return str(inp[k])[:300]
    return json.dumps(inp, ensure_ascii=False)[:300]


# ---------- consoles for background work ----------


def tail_console(sid, task, title):
    """A console that follows a background task's output file, written by Claude Code under %TEMP%\\claude."""
    q = lambda s: s.replace("'", "''")
    pat = os.path.join(tempfile.gettempdir(), "claude", "*", sid, "tasks", task + ".output")
    ps = (f"$host.UI.RawUI.WindowTitle = '{q(title)}'; "
          f"while (-not ($f = Get-ChildItem '{q(pat)}' -ErrorAction SilentlyContinue | Select-Object -First 1)) {{ Start-Sleep 1 }}; "
          f"Get-Content -LiteralPath $f.FullName -Wait -Tail 80")
    system.new_console(["powershell", "-NoProfile", "-NoExit", "-Command", ps] if system.PLATFORM == "win32"
                       else ["bash", "-c", f'until f=$(ls {pat} 2>/dev/null | head -1); [ -n "$f" ]; do sleep 1; done; tail -n 80 -F "$f"'], title)


def task_output(sid, task, size=24000):
    f = next(iter(glob.glob(os.path.join(tempfile.gettempdir(), "claude", "*", sid, "tasks", task + ".output"))), None)
    if not f: return ""
    with open(f, "rb") as fh:
        fh.seek(max(0, os.path.getsize(f) - size))
        return fh.read().decode("utf-8", "replace")


# ---------- plan limits and Claude Code conversations on disk ----------
PROJECTS = os.path.join(os.path.expanduser("~"), ".claude", "projects")
LIMITS = os.path.join(config.LOGS, "limits.json")
EPCONV = os.path.join(config.LOGS, "episodes.json")  # "channel:slug" -> the app's own session for that episode
AGENTS = os.path.join(config.LOGS, "agents.json")  # "channel:slug" -> {"runtime", "model"}: the agent picked for that episode
_counts = {}


def episode_conv(ch, slug):
    """The outside conversation that worked most on this episode, by how often it names the episode's folders."""
    if ch.get("layout") == "generic":
        d = [os.path.basename(ch["cwd"])] + ([ch["eps"]] if ch.get("eps") else [])
        needles = ("\\\\".join(d + [slug]).encode(), "/".join(d + [slug]).encode())
    else: needles = config.my_channels.needles(ch, slug)
    best, top = None, 20  # fewer mentions is a passing reference
    for f in glob.glob(os.path.join(PROJECTS, re.sub(r"[^A-Za-z0-9]", "-", config.DESK) + "*", "*.jsonl")):
        if os.path.basename(os.path.dirname(f)) == re.sub(r"[^A-Za-z0-9]", "-", config.ROOT): continue  # the app's own dev chats
        mt, key = os.path.getmtime(f), (f, needles)
        if _counts.get(key, (None,))[0] != mt:
            with open(f, "rb") as fh: b = fh.read()
            _counts[key] = (mt, sum(b.count(n) for n in needles))
        if _counts[key][1] > top: best, top = os.path.basename(f)[:-6], _counts[key][1]
    return best


def epconv():
    try:
        with open(EPCONV, encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError): return {}


def _agents():
    try:
        with open(AGENTS, encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError): return {}


def _agents_write(m):
    os.makedirs(os.path.dirname(os.path.abspath(AGENTS)), exist_ok=True)
    with open(AGENTS + ".tmp", "w", encoding="utf-8") as f: json.dump(m, f, indent=1)
    os.replace(AGENTS + ".tmp", AGENTS)


def agent_get(key):
    """The agent picked for this conversation ("channel:slug"), or None: then the channel's provider decides."""
    return _agents().get(key)


def agents_all():
    """Every saved episode agent: "channel:slug" -> {"runtime", "model"}."""
    return _agents()


def agent_set(key, runtime, model):
    with CONVS: m = _agents(); m[key] = {"runtime": runtime, "model": model}; _agents_write(m)


def load_limits():
    """Newest of: what a session in the app last saw, and what any Claude Code window cached in ~/.claude.json."""
    best = None
    try:
        with open(LIMITS, encoding="utf-8") as f: best = json.load(f)
    except (OSError, ValueError): pass
    try:
        with open(os.path.expanduser("~/.claude.json"), encoding="utf-8") as f: c = json.load(f).get("cachedUsageUtilization") or {}
        u = c.get("utilization") or {}
        w = {k: {"utilization": u[k]["utilization"] / 100,
                 "resetsAt": datetime.fromisoformat(u[k]["resets_at"]).timestamp()} for k in ("five_hour", "seven_day") if u.get(k)}
        if w and c.get("fetchedAtMs", 0) / 1000 > (best or {}).get("seen", 0): best = w | {"seen": c["fetchedAtMs"] / 1000}
    except (OSError, ValueError, KeyError, TypeError): pass
    return best


def _texts(m):
    """Readable text of a transcript line: user prompts and assistant replies, not tool traffic or reminders."""
    if m.get("type") not in ("user", "assistant") or m.get("isMeta") or m.get("isSidechain") or m.get("isCompactSummary"): return []
    c = m.get("message", {}).get("content")
    parts = [c] if isinstance(c, str) else [b.get("text", "") for b in c or [] if b.get("type") == "text"]
    return [t.strip() for t in parts if t.strip() and not t.lstrip().startswith("<")]


def conversations(limit=25):
    """Recent Claude Code conversations (terminal, desktop app, this app), newest first."""
    out = []
    for f in sorted(glob.glob(os.path.join(PROJECTS, "*", "*.jsonl")), key=os.path.getmtime, reverse=True)[:limit]:
        cwd = title = None
        with open(f, encoding="utf-8", errors="replace") as fh:
            for i, line in enumerate(fh):
                if i > 400 or (cwd and title): break
                try: m = json.loads(line)
                except ValueError: continue
                cwd = cwd or m.get("cwd")
                if not title and m.get("type") == "user": title = (_texts(m) or [None])[0]
        if cwd and title and "\\AppData\\Local\\Temp\\" not in cwd:
            out.append({"id": os.path.basename(f)[:-6], "cwd": cwd, "title": title[:120],
                        "at": os.path.getmtime(f), "mb": round(os.path.getsize(f) / 1e6, 1)})
    return out


def transcript(sid):
    """Path of a Claude Code conversation on disk (~/.claude/projects/<cwd slug>/<sid>.jsonl), or None."""
    return next(iter(glob.glob(os.path.join(PROJECTS, "*", glob.escape(sid) + ".jsonl"))), None)


def should_handoff(last_at, now, size, has_file):
    """Start fresh from HANDOFF.md instead of --resume: idle over 1 h (the prompt cache is cold) and over 3 MB on disk
    (re-reading it all is the expensive part), and only when there is a HANDOFF.md to start from."""
    return now - last_at > 3600 and size > 3_000_000 and has_file


HANDOFF_MSG = ("<handoff>Conversa nova: a anterior ficou grande e parada. Antes de tudo, leia HANDOFF.md e episode.json "
               "na pasta do episódio e siga de onde parou.</handoff>")  # its own text block starting with "<": _texts hides it


def history(sid, keep=30):
    """The last messages of a conversation, to show in the chat when it is opened."""
    f = transcript(sid)
    if not f: return None, []
    msgs, cwd = [], None
    with open(f, "rb") as fh:
        fh.seek(max(0, os.path.getsize(f) - (30 << 20)))
        for line in fh:
            try: m = json.loads(line.decode("utf-8", "replace"))
            except ValueError: continue
            cwd = m.get("cwd") or cwd
            msgs += [(m["type"], t) for t in _texts(m)]
    return cwd, msgs[-keep:]


def record_agent(s, runtime, model):
    """episode.json "agent": which CLI and model last worked on the episode. Runs in a reader thread, so it never raises,
    never creates the file and never touches one that does not parse (an agent mid-edit); written only when it changes."""
    if not s.ep or s.ep.startswith("_"): return
    try:
        path = os.path.join(next(f for e, f, _ in episodes.scan(s.ch) if e == s.ep), "episode.json")
        with open(path, encoding="utf-8") as f: ep = json.load(f)
        a = {"runtime": runtime, "model": model}
        if not isinstance(ep, dict) or ep.get("agent") == a: return
        ep["agent"] = a
        with open(path + ".tmp", "w", encoding="utf-8") as f: json.dump(ep, f, ensure_ascii=False, indent=2)
        os.replace(path + ".tmp", path)
    except Exception: pass  # no folder, no file, bad JSON, locked file


# ---------- one Claude Code session per episode ----------
def claude_exe():
    """The real claude.exe: the npm claude.cmd shim goes through cmd.exe, which flashes a console
    and reads the < > in the system prompt as redirections."""
    w = shutil.which("claude") or "claude"
    exe = os.path.join(os.path.dirname(w), "node_modules", "@anthropic-ai", "claude-code", "bin", "claude.exe")
    return exe if w.lower().endswith(".cmd") and os.path.isfile(exe) else w


EFFORTS = ("low", "medium", "high", "xhigh", "max")
NOWIN = system.NOWIN
class Claude:
    """Headless Claude Code. Restarts with --resume when the process ends."""
    RUNTIME = "claude"
    def __init__(self, ch, ep=None, model="opus", effort="high"):
        self.ch, self.cwd, self.model, self.effort = ch, ch["cwd"], model, effort
        self.proc, self.session_id, self.wlock, self.n = None, None, threading.Lock(), 0
        self.pending = {}  # permission request id -> tool input, needed for the allow reply
        self.tasks = {}    # subagent task_id -> its Agent tool_use id (the node id in the UI)
        self.agents = set()
        self.fork = False  # resume an outside conversation as a copy, so its own window keeps working
        self.ep = ep       # the episode this conversation is about; None: a new one, until it makes its folder
        self.running = False
        self.quiet = 0     # replies to our own /effort commands, kept out of the chat
        self.new_at = None if ep else time.time()  # the first episode folder made after this is adopted
        self.shells = {}   # background task node id -> (session id, task id, description)
        self.cmds = {}     # tool_use id -> its shell command, to tell renders apart

    @property
    def key(self): return f"{self.ch['id']}:{self.ep or 'new'}"

    def emit(self, keep=True, **ev): bus.emit(keep, ch=self.ch["id"], k=self.key, **ev)

    def _prompt(self):
        talk = lambda: config.LANGS.get(config.load_prefs().get("lang"), "pt-BR")
        c = self.ch
        if self.ep == "_analytics":
            return (f"Você está no Video Studio analisando os números do canal {c['name']} (skill {c['skill']}) para sugerir mudanças. "
                    f"Fale com o usuário em {talk()}. O YouTube é a plataforma principal. Dados: _analytics\\youtube.md (resumo) e "
                    f"_analytics\\youtube.json (tudo, com descrições e a curva de retenção). Os episódios ficam nas pastas <slug> do canal; em youtube.json, o campo folder dá a pasta de cada vídeo (também de outros canais do app). "
                    f"Uma análise nova vai em _analytics\\ANALISE.json, no formato que a mensagem pede. Não mude a skill nem a engine sem o OK do usuário.")
        if self.ep == "_numbers":
            return (f"Você está no Video Studio, na aba Analytics do canal {c['name']} (skill {c['skill']}): o usuário olha o painel de números e tira dúvidas aqui. "
                    f"Fale com o usuário em {talk()}. Dados: _analytics\\youtube.md (resumo), _analytics\\youtube.json (tudo, com a curva de retenção) e "
                    f"_analytics\\videos\\<id>\\video.json (números de cada vídeo já aberto no app). Responda com os números. A análise completa do canal fica na aba Análises: "
                    f"não grave ANALISE.json aqui. Não mude a skill nem a engine sem o OK do usuário.")
        if m := analytics.AN_CMP.fullmatch(self.ep or ""):
            ids = m[1].split(".")
            return (f"Você está no Video Studio comparando {len(ids)} vídeos do canal {c['name']} (skill {c['skill']}), numerados pelo app nesta ordem: "
                    f"{', '.join(f'{i + 1} = {v}' for i, v in enumerate(ids))} (ids do YouTube). Fale com o usuário em {talk()}. "
                    f"Dados: a entrada de cada vídeo em _analytics\\youtube.json (o campo folder dá a pasta do episódio, com roteiro e timeline) e "
                    f"_analytics\\videos\\<id>\\video.json (views por dia, tráfego, curva de retenção). Explique as diferenças pelos números, pelo roteiro e pelos planos. "
                    f"Uma análise nova vai em _analytics\\cmp\\{m[1]}\\ANALISE.json, no formato que a mensagem pede. Não mude a skill nem a engine sem o OK do usuário.")
        if m := analytics.AN_EP.fullmatch(self.ep or ""):
            return (f"Você está no Video Studio analisando um vídeo do canal {c['name']} (skill {c['skill']}): o vídeo {m[1]} no YouTube. "
                    f"Fale com o usuário em {talk()}. Dados: a entrada do vídeo em _analytics\\youtube.json (e os outros vídeos, para a média do canal) e "
                    f"_analytics\\videos\\{m[1]}\\video.json (views por dia, tráfego, curva de retenção). O campo folder em youtube.json dá a pasta do episódio (roteiro, timeline). "
                    f"Uma análise nova vai em _analytics\\videos\\{m[1]}\\ANALISE.json, no formato que a mensagem pede. Não mude a skill nem a engine sem o OK do usuário.")
        if self.ep == "_style":
            return (f"Você está no Video Studio criando o estilo do canal novo {c['name']}. Fale com o usuário em {talk()}. "
                    f"A skill {c['skill']} ainda não existe: escreva-a só depois que o usuário aprovar _style\\STYLE.md.")
        if c.get("kind") == "brand" and self.ep == "_marca":  # the brand page's own chat: the kit, not a video
            return (f"Você está no Video Studio, no modo simples, na página da marca {c['name']}. Fale com o usuário em {talk()}, em frases curtas e sem termos técnicos: "
                    f"ele é dono de um negócio. Aqui ele ajusta a marca: nome, o que a empresa faz, @ do Instagram, WhatsApp, site, jeito de falar, "
                    f"as 3 cores (principal, escura, clara, em #RRGGBB), a letra (uma de: Montserrat, Poppins, Bebas Neue, Playfair Display, Inter) e o logo. "
                    f"Tudo fica em _marca/brand.json; o app relê o arquivo quando você termina. Mude só o que ele pedir e diga em uma frase o que mudou. "
                    f"Um logo novo é um arquivo _marca/logo.png (ou .jpg/.webp), ou uma foto de _marca/media (\"media/<arquivo>\"), no campo \"logo\" em brand.json. "
                    f"Os links e pastas de onde a marca veio estão em _marca/fontes.json: pode ler esses links e os arquivos dessas pastas. "
                    f"Para fazer um vídeo, ele clica em Novo vídeo: cada vídeo tem o próprio chat.")
        if c.get("kind") == "brand":  # simple mode: a business making videos for Instagram, not a YouTube channel
            return (f"Você está no Video Studio, no modo simples, fazendo vídeos da marca {c['name']} para Instagram (Reels, Stories, feed). "
                    f"Use a skill brand-video. Fale com o usuário em {talk()}, em frases curtas e sem termos técnicos: ele é dono de um negócio, não editor de vídeo. "
                    f"Kit da marca em _marca/brand.json; cada vídeo é uma pasta com brief.json, media/ e project.json. "
                    f"Você escreve project.json; o app grava as edições do usuário em edits.json: nunca mexa nesse arquivo nem apague nada de media/. "
                    f"Confira o vídeo com python \"{os.path.join(config.ROOT, 'render.py')}\" frame <pasta do vídeo> <segundos> antes de dizer que está pronto. "
                    f"O mesmo render.py busca música (music), faz a narração ElevenLabs (voices, voice) e recorta fotos (cutout): veja a skill. "
                    f"O usuário exporta o mp4 pelo botão Exportar do app: não exporte por conta própria. "
                    f"Escreva a legenda do post (texto + hashtags) em post.txt na pasta do vídeo. "
                    f"Cite momentos como [t=3.5]: viram links no app."
                    + (f" Vídeo atual: {self.ep}." if self.ep else ""))
        sq = c.get("layout") != "generic" and automation.skills("shorts-quality")  # an app channel's skill carries its own rules: same on every PC
        p = (f"Você está no Video Studio, no canal {c['name']}. Use a skill {c['skill']}{' e a shorts-quality' if sq else ''}. "
             f"Fale com o usuário em {talk()}. Ao entregar um episódio, copie o final para "
             f"{os.path.join(config.ENTREGAS, c['name'])}\\<slug>\\ sem sobrescrever nada. "
             f"Quando o usuário aprovar uma etapa no chat, grave na pasta do episódio, em episode.json, "
             f'"gates": {{"<etapa>": {{"by": "user", "at": "AAAA-MM-DD HH:MM"}}}}. '
             f"Etapas: {', '.join(i for i, *_ in config.STAGES)}. O app mostra o estado a partir dos arquivos; "
             f"não gaste tokens listando pastas que a mensagem já descreve. "
             f"A cada etapa aprovada, atualize HANDOFF.md na pasta do episódio (curto: estado, próximo passo, decisões, dúvidas abertas): "
             f"uma conversa nova recomeça dele. Cite momentos de um vídeo como [t=12.4] ou [t=12.4-15] (segundos): viram links no app. "
             f"Stills para o usuário avaliar: um PNG por quadro, inteiro (no tamanho do vídeo, 1080x1920 ou 1920x1080, ou o do teste), em out\\stills\\still_<frame>.png; "
             f"nunca uma folha de contato com vários quadros lado a lado: o usuário não consegue avaliar. "
             f"Folhas de contato são só para a sua própria revisão e ficam fora de out\\stills (por exemplo out\\review). "
             f"Numa revisão de stills, apague os PNGs antigos dos quadros refeitos antes de gravar os novos: "
             f"a pasta de stills só guarda a rodada atual, nunca os velhos ao lado dos novos. "
             f"A thumbnail escolhida do episódio fica em entrega\\thumb.jpg (ou .png, até 2 MB) e as tags em ## TAGS no roteiro: o app manda as duas ao postar.")
        return (p + (f" Estilo deste canal: {c['style']}." if c.get("style") else "") + automation.auto_msg(c["id"])
                + (f" Episódio atual: {self.ep}." if self.ep else " O usuário quer um episódio novo.")
                + (" Números do canal no YouTube: _analytics\\youtube.md; conclusões da última análise: _analytics\\ANALISE.json."
                   " Leia antes de propor temas, títulos ou roteiros. O checklist do episódio (episode.json, todo) vem do next dessa análise: siga-o." if os.path.isfile(os.path.join(c["cwd"], "_analytics", "youtube.md")) else "")
                + " Outras conversas do app podem estar trabalhando em outros episódios ao mesmo tempo: GPU um job por vez,"
                  " confira Get-Process blender e python antes de usar. Rode renders e TTS longos em segundo plano"
                  " (run_in_background), assim o app mostra o progresso num console.")

    def _resume_plan(self):
        """(argv to add, text to put before the first message). --resume the saved conversation; but when it is cold and
        big and the episode keeps a HANDOFF.md, a fresh one told to read it. The old id stays in episodes.json "prev"."""
        if not self.session_id: return [], ""
        folder = self.ep and not self.fork and next((f for s, f, _ in episodes.scan(self.ch) if s == self.ep), None)
        f = folder and transcript(self.session_id)
        if f and should_handoff(os.path.getmtime(f), time.time(), os.path.getsize(f), os.path.isfile(os.path.join(folder, "HANDOFF.md"))):
            old, self.session_id = self.session_id, None
            m = epconv(); m.setdefault("prev", {}).setdefault(self.key, []).append(old)
            with open(EPCONV, "w", encoding="utf-8") as fh: json.dump(m, fh, indent=1)
            self.emit(ev="handoff", prev=old)
            return [], HANDOFF_MSG
        return ["--resume", self.session_id] + (["--fork-session"] if self.fork else []), ""

    def _start(self):
        """Launch claude for this channel's provider and connectors; returns the text to put before the first message."""
        cid = self.ch["id"]
        env = providers.env(cid, os.environ, self.RUNTIME)  # first: a missing key raises before anything changes
        extra, pre = self._resume_plan()
        mcp = connectors.config_file(cid)
        self.provider, self.fork = providers.get(cid), False
        own = providers.runtime(cid) == self.RUNTIME  # a Claude chat on a codex channel: not the channel's codex model
        cmd = [claude_exe(), "-p", "--verbose", "--include-partial-messages",
               "--input-format", "stream-json", "--output-format", "stream-json",
               "--permission-prompt-tool", "stdio", "--forward-subagent-text",
               "--model", (providers.model(cid) if own else None) or self.model, "--effort", self.effort, "--append-system-prompt", self._prompt()]
        cmd += (["--mcp-config", mcp] if mcp else []) + extra
        self.base = None if self.session_id else (0, 0, 0)  # a resumed process reports the old conversation's totals too
        os.makedirs(config.LOGS, exist_ok=True)
        self.proc = subprocess.Popen(cmd, cwd=self.cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=open(os.path.join(config.LOGS, "claude.stderr.log"), "a"),
                                     text=True, encoding="utf-8", bufsize=1,
                                     creationflags=NOWIN)
        threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()
        self._control({"subtype": "initialize"})
        self.emit(ev="status", state="starting", **self._prov())
        return pre

    def _prov(self):
        p = getattr(self, "provider", None) or providers.get(self.ch["id"])
        if providers.PROVIDERS[p].get("runtime", "claude") != self.RUNTIME: p = self.RUNTIME  # this chat's agent, not the channel's
        return {"provider": p, "experimental": providers.PROVIDERS[p]["experimental"]}

    def alive(self): return self.proc and self.proc.poll() is None

    def _send(self, msg):
        with self.wlock:
            self.proc.stdin.write(json.dumps(msg) + "\n"); self.proc.stdin.flush()

    def _control(self, request):
        if self.alive():
            self.n += 1
            self._send({"type": "control_request", "request_id": f"ss{self.n}", "request": request})

    def say(self, text):
        lang = config.load_prefs().get("lang", "pt")
        if self.alive() and getattr(self, "lang", lang) != lang:
            text += "\n\n" + config.L("(Fale comigo em pt-BR a partir de agora.)", "(Talk to me in English from now on.)", "(Háblame en español a partir de ahora.)")
        self.lang = lang
        pre = ""
        if not self.alive():
            try: pre = self._start()
            except RuntimeError as e:  # the channel's provider has no key: say so in the chat, start nothing
                self.emit(ev="user", text=text); self.emit(ev="text", agent=None, text=str(e)); return
        self.running = True
        self.emit(ev="user", text=text)
        self.emit(ev="status", state="running")
        content = [{"type": "text", "text": pre}, {"type": "text", "text": text}] if pre else text
        self._send({"type": "user", "message": {"role": "user", "content": content}})

    def answer(self, rid, allow, answers=None):
        inp = self.pending.pop(rid, None)
        if inp is None: return
        if answers: inp = inp | {"answers": answers}  # AskUserQuestion: {question text: chosen label(s)}
        r = {"behavior": "allow", "updatedInput": inp} if allow else \
            {"behavior": "deny", "message": "O usuário negou no Video Studio."}
        self._send({"type": "control_response", "response": {"subtype": "success", "request_id": rid, "response": r}})
        self.emit(ev="perm_done", rid=rid, allow=allow, answers=answers)

    BRAND_READ = {"Read", "Glob", "Grep", "TodoWrite", "Skill"}
    BRAND_WRITE = {"Write", "Edit", "MultiEdit"}
    # the only commands a brand runs alone: the app's own render.py (not one Claude wrote) on a folder of this brand
    BRAND_SHELL = re.compile(r'python3? "?([^"&|;<>`$\r\n]*render\.py)"? (frame|music|voice|voices|cutout)((?: [^&|;<>`$()\r\n]*)?)')

    def brand_allows(self, tool, inp):
        """A brand (simple mode) answers by an allow-list, not mixed mode's block-list: reading, writing the video's own
        files and render.py frame. Anything else (other commands, web, connectors) waits for the owner's OK."""
        if tool in self.BRAND_READ: return True
        if tool == "WebFetch": return self.brand_source(inp.get("url"))
        if tool in self.BRAND_WRITE:
            p, root = str(inp.get("file_path") or ""), os.path.realpath(self.ch["cwd"])
            real = os.path.realpath(p) if os.path.isabs(p) else ""
            return (real.startswith(root + os.sep) and os.path.basename(real) != "edits.json"
                    and os.sep + "media" + os.sep not in real[len(root):])
        m = tool == "Bash" and self.BRAND_SHELL.fullmatch(str(inp.get("command") or "").strip())
        if not m or os.path.realpath(m[1]) != os.path.realpath(os.path.join(config.ROOT, "render.py")) or not os.path.isabs(m[1]): return False
        if m[2] == "voices": return not m[3].strip()
        folder = (re.match(r'\s*("[^"]*"|\S+)', m[3]) or [""])[0].strip().strip('"')
        return os.path.isabs(folder) and os.path.realpath(folder).startswith(os.path.realpath(self.ch["cwd"]) + os.sep)

    def brand_source(self, url):
        """A page the brand was made from (Nova marca's links, in _marca/fontes.json), or one on the same site."""
        host = lambda u: (urlsplit(brandscan.normalize(u) or "").hostname or "").removeprefix("www.")
        try: links = json.load(open(os.path.join(self.ch["cwd"], "_marca", "fontes.json"), encoding="utf-8")).get("links", [])
        except (OSError, ValueError, AttributeError): return False
        h = host(str(url or ""))
        return bool(h) and h in {host(l) for l in links}

    RISKY = re.compile(r"\b(rm|rmdir|del|erase|Remove-Item|Clear-Content|shutdown|Stop-Computer|Restart-Computer)\b|git\s+(push|reset|clean)|--force", re.I)

    def _auto_perm(self, rid, tool, inp):
        """Mixed and auto channels answer Claude's permission asks themselves, except deletes, pushes and shutdowns: those
        still wait for the user, and the phone is told. Auto also sends questions back to Claude. True = answered."""
        if self.ch.get("kind") == "brand":
            if not self.brand_allows(tool, inp): return False
            self.answer(rid, True)
            return True
        mode = automation.mode_get(self.ch["id"])["mode"]
        if mode == "review" or (self.ep or "").startswith("_"): return False
        if tool == "AskUserQuestion":
            if mode != "auto": return False
            self.pending.pop(rid, None)
            self._send({"type": "control_response", "response": {"subtype": "success", "request_id": rid, "response": {
                "behavior": "deny", "message": config.L("Modo automático: ninguém responde perguntas. Decida você pela skill e siga.",
                                                 "Automatic mode: nobody answers questions. Decide yourself by the skill and carry on.",
                                                 "Modo automático: nadie responde preguntas. Decide tú por la skill y sigue.")}}})
            return True
        if not connectors.ALWAYS_ASK.match(tool or "") and not self.RISKY.search(json.dumps(inp, ensure_ascii=False)):
            self.answer(rid, True)
            self.emit(ev="text", agent=None, text=config.L("Permitido pelo modo automático: ", "Allowed by automatic mode: ", "Permitido por el modo automático: ") + summarize(tool, inp))
            return True
        if config.REMOTE and config.REMOTE.get("ntfy"):
            config.ntfy(config.REMOTE["ntfy"], config.L(f"{self.ch['name']} espera você: ", f"{self.ch['name']} waits for you: ", f"{self.ch['name']} te espera: ") + summarize(tool, inp)[:200], "default")
        return False

    def interrupt(self): self._control({"subtype": "interrupt"})

    def stop_agent(self, node_id):
        task = next((k for k, v in self.tasks.items() if v == node_id), None)
        if task: self._control({"subtype": "stop_task", "task_id": task})

    def set_model(self, model):
        self._control({"subtype": "set_model", "model": model})
        return self._select_model(model)

    def model_state(self):
        return {"model": self.model, **self._prov()}

    def emit_model(self):
        state = self.model_state()
        self.emit(ev="model", **state)
        return {"ok": True, **state}

    def _select_model(self, model):
        """Save the chat's explicit choice for the next app launch, and share it with every client."""
        agent_set(self.key, self.RUNTIME, model[6:] if self.RUNTIME == "codex" else model)
        self.model = model
        return self.emit_model()

    def set_effort(self, effort):
        """Takes effect on the running process through /effort, and on the next start through --effort."""
        if effort not in EFFORTS: return
        self.effort = effort
        if self.alive():
            self.quiet += 1
            self._send({"type": "user", "message": {"role": "user", "content": f"/effort {effort}"}})
        self.emit(ev="effort", effort=effort)

    def terminal(self, text):
        """Interactive Claude Code in its own window, on a copy of this conversation, running the command.
        A copy, so the terminal and the app never write to the same conversation at once."""
        cmd = [claude_exe()] + (["--resume", self.session_id, "--fork-session"] if self.session_id else []) + [text]
        system.new_console(cmd, "Claude Code", cwd=self.cwd)

    def _adopt(self):
        if self.ep or not self.new_at: return
        made = [(os.path.getctime(f), s) for s, f, _ in episodes.scan(self.ch) if os.path.getctime(f) >= self.new_at]
        if not made: return
        with CONVS:  # the new episode's conversation becomes that episode's
            old, slug = self.key, min(made)[1]
            other = convs.pop(f"{self.ch['id']}:{slug}", None)
            if other and other.alive(): other.proc.terminate()
            self.ep, self.new_at = slug, None
            convs[self.key] = convs.pop(old)
            bus.rekey(old, self.key)
            m = _agents()
            if old in m: m[self.key] = m.pop(old); _agents_write(m)
            self._remember()
            self.emit(ev="episode", slug=slug, old=old)

    def reset(self):
        """Start a fresh conversation for this channel."""
        if self.alive(): self.proc.terminate()
        self.proc, self.session_id, self.cwd, self.fork, self.running = None, None, self.ch["cwd"], False, False
        self.pending.clear(); self.tasks.clear(); self.agents.clear(); self.shells.clear()
        bus.forget(self.key)
        self.emit(ev="reset")

    def attach(self, sid, fork=True):
        """Continue a conversation started elsewhere (terminal, desktop app) in this channel."""
        cwd, msgs = history(sid)
        if not cwd: return False
        cwd = config.remap_storage_path(self.ch, cwd)  # saved before the project's folder was moved
        self.reset()
        self.session_id, self.cwd, self.fork = sid, cwd, fork
        self.emit(ev="attached", cwd=cwd)
        for kind, text in msgs: self.emit(ev="user" if kind == "user" else "text", agent=None, text=text, hist=True)
        return True

    def restore(self):
        """On first open: the app's own conversation for this episode, else a copy of the outside one that made it.
        The new episode's is saved as "<channel>:new" until it makes its folder."""
        saved = self._saved()
        if not self.ep:
            if saved and self.attach(saved[0], fork=False): self.new_at = saved[1]
            return
        found = saved or episode_conv(self.ch, self.ep)
        if found and self.attach(found, fork=not saved): self._remember()

    def _saved(self):
        """This conversation's saved session id, unless another runtime made it: a Claude id is no Codex thread."""
        a = agent_get(self.key)
        return None if a and a.get("runtime") != self.RUNTIME else epconv().get(self.key)

    def _remember(self):
        if not self.session_id or self.fork: return
        m, new = epconv(), f"{self.ch['id']}:new"
        if self.ep:
            m[f"{self.ch['id']}:{self.ep}"] = self.session_id
            if (m.get(new) or [None])[0] == self.session_id: del m[new]  # adopted: it has a folder now
        elif self.new_at: m[new] = [self.session_id, self.new_at]
        else: return
        with open(EPCONV, "w", encoding="utf-8") as f: json.dump(m, f, indent=1)
        # the id is this runtime's: pin it, so a later change of the channel's provider never resumes it in the other CLI.
        # No model: the chat keeps picking it as before (the last chat's, or the channel's)
        with CONVS:
            if agent_get(self.key) is None: agent_set(self.key, self.RUNTIME, None)

    def _read(self, proc):
        raw = open(os.path.join(config.LOGS, "claude.jsonl"), "a", encoding="utf-8")
        for line in proc.stdout:
            raw.write(line); raw.flush()
            try: m = json.loads(line)
            except ValueError: continue
            if proc is not self.proc: break  # reset while reading
            t, sub, parent = m.get("type"), m.get("subtype"), m.get("parent_tool_use_id")
            if self.quiet:
                if t == "result": self.quiet -= 1
                if t in ("assistant", "result", "stream_event"): continue
            if t == "stream_event":
                d = (m.get("event") or {}).get("delta") or {}
                if not parent and d.get("type") == "text_delta": self.emit(False, ev="delta", text=d.get("text", ""))
                continue
            if t == "system" and sub == "thinking_tokens":
                if not parent: self.emit(False, ev="thinking", tokens=m.get("estimated_tokens"))
                continue
            if t == "system" and sub == "init":
                self.session_id = m.get("session_id")
                self._remember()
                self.emit(ev="init", session_id=self.session_id, model=m.get("model"), auth=m.get("apiKeySource"), **self._prov())
            elif t == "system" and sub in ("task_started", "task_progress"):
                self.tasks[m["task_id"]] = m.get("tool_use_id")
                if sub == "task_started" and m.get("task_type") != "local_agent" and m.get("is_backgrounded"):
                    tid, desc = m.get("tool_use_id"), m.get("description", "")
                    self.shells[tid] = (m.get("session_id") or self.session_id, m["task_id"], desc)
                    self.emit(ev="shell_start", id=tid, desc=desc, parent=self.tasks.get(m.get("parent_task_id")),
                              cmd=self.cmds.get(tid, ""))
                u = m.get("usage") or {}
                self.emit(ev="agent_progress", id=m.get("tool_use_id"), desc=m.get("description", ""),
                          tokens=u.get("total_tokens"))
            elif t == "system" and sub == "task_notification":  # subagent really ended
                self.emit(ev="agent_end", id=m.get("tool_use_id") or self.tasks.get(m["task_id"]),
                          status=m.get("status"), summary=m.get("summary", ""))
            elif t == "assistant":
                if parent in self.agents and m["message"].get("model"):  # the model the subagent really runs on
                    self.emit(False, ev="agent_model", id=parent, model=m["message"]["model"])
                for c in m["message"]["content"]:
                    if c["type"] == "text" and c["text"].strip():
                        self.emit(ev="text", agent=parent, text=c["text"])
                    elif c["type"] == "tool_use":
                        inp = c.get("input", {})
                        if c["name"] in ("Agent", "Task"):
                            self.agents.add(c["id"])
                            self.emit(ev="agent_start", id=c["id"], parent=parent,
                                      desc=inp.get("description", "agente"),
                                      kind=inp.get("subagent_type", "general-purpose"), model=inp.get("model", ""),
                                      effort=inp.get("effort") or self.effort)  # no effort given: the subagent inherits ours
                        else:
                            self.cmds[c["id"]] = str(inp.get("command", ""))
                            self.emit(ev="tool", agent=parent, id=c["id"], name=c["name"], summary=summarize(c["name"], inp))
            elif t == "user" and isinstance(m.get("message", {}).get("content"), list):
                for c in m["message"]["content"]:
                    if c.get("type") != "tool_result": continue
                    # an Agent tool_result only means "launched"; task_notification marks its end
                    if c["tool_use_id"] not in self.agents:
                        self.emit(ev="tool_done", id=c["tool_use_id"], is_error=bool(c.get("is_error")))
                    elif c.get("is_error"):
                        self.emit(ev="agent_end", id=c["tool_use_id"], status="failed", summary="")
                self._adopt()  # the folder a tool just made is this episode's now, not at the end of a long first turn
            elif t == "rate_limit_event":
                w = (m.get("rate_limit_info") or {}).get("unifiedWindows")
                if w:
                    with open(LIMITS, "w", encoding="utf-8") as f: json.dump(w | {"seen": time.time()}, f)
                    self.emit(ev="limits", limits=w | {"seen": time.time()})
            elif t == "control_response" and m["response"].get("subtype") == "error":
                self.emit(ev="text", agent=None, text="Erro de controle: " + str(m["response"].get("error")))
            elif t == "control_request":
                r = m["request"]
                if r.get("subtype") == "can_use_tool":
                    self.pending[m["request_id"]] = r.get("input", {})
                    if self._auto_perm(m["request_id"], r.get("tool_name"), r.get("input", {})): continue
                    self.emit(ev="perm", rid=m["request_id"], tool=r.get("tool_name"),
                              summary=summarize(r.get("tool_name"), r.get("input", {})),
                              input=r.get("input", {}), agent=self.tasks.get(r.get("agent_id")))
                else:  # nothing else is registered by this host
                    self._send({"type": "control_response", "response": {
                        "subtype": "error", "request_id": m["request_id"], "error": "unsupported"}})
            elif t == "result":
                # modelUsage adds up over one claude process, subagents included, like total_cost_usd
                mu = (m.get("modelUsage") or {}).values()
                tot = (m.get("total_cost_usd") or 0,
                       sum(u.get("inputTokens", 0) + u.get("cacheReadInputTokens", 0) + u.get("cacheCreationInputTokens", 0) for u in mu),
                       sum(u.get("outputTokens", 0) for u in mu))
                # ponytail: the first turn after a resume counts as 0, its own share cannot be told apart from the old totals
                if self.base is None: self.base = tot
                cost, tok_in, tok_out = (a - b for a, b in zip(tot, self.base))
                self.emit(ev="result", cost=cost, duration_ms=m.get("duration_ms"), is_error=m.get("is_error"),
                          tok_in=tok_in, tok_out=tok_out)
                self.running = False
                self.emit(ev="status", state="idle")
                self._adopt()
                record_agent(self, "claude", self.model)
        if proc is self.proc: self.emit(ev="status", state="stopped")


convs = {}                  # "channel:slug" or "channel:new" -> Claude, made on first use
CONVS = threading.RLock()   # one conversation made or switched at a time


def claude_only(c, ep):
    """Analyses, Ideas, the brand chat and every chat of a brand: Claude only, whatever the channel's provider.
    The style chat of a channel made in the app is not: the channel's agent studies its style and writes its skill."""
    return c.get("kind") == "brand" or ((ep or "").startswith("_") and ep != "_style")


def conv(ch, ep):
    """The conversation of one episode of one channel ("new": the episode without a folder yet)."""
    c = config.CH.get(ch)
    style = c and ep in ("_style", "_analytics", "_marca") and os.path.isdir(os.path.join(c["cwd"], ep))  # style study; numbers analysis
    style = style or (c and (ep == "_numbers" or analytics.AN_EP.fullmatch(ep or "") or analytics.AN_CMP.fullmatch(ep or "")) and os.path.isdir(analytics.an_dir(c)))  # Analytics, one video, a comparison
    if not c or not (ep == "new" or style or any(e[0] == ep for e in episodes.scan(c))): return None
    with CONVS:
        k = f"{ch}:{ep}"
        if k not in convs and f"{ch}:new" in convs: convs[f"{ch}:new"]._adopt()  # opened from the grid: the new episode's chat if it made this folder
        if k not in convs:
            import codex  # codex imports sessions
            a = agent_get(k)
            cls = Claude if claude_only(c, ep) else codex.Codex if (a["runtime"] if a else providers.runtime(ch)) == "codex" else Claude
            prev = next((s for s in reversed(convs.values()) if s.ch is c and type(s) is cls), None)  # same model and effort as the last one
            m = [prev.model, prev.effort] if prev else []
            if a and a.get("model") and a.get("runtime") == cls.RUNTIME: m[:1] = [("codex:" if cls is not Claude else "") + a["model"]]  # the episode's own model wins
            convs[k] = s = cls(c, None if ep == "new" else ep, *m)
            s.restore()
            s.emit_model()  # the select and the provider show it, also after a reload
        return convs[k]


atexit.register(lambda: [s.proc.terminate() for s in convs.values() if s.alive()])
