"""What runs without a click: the queue of episodes, the mode of each channel (review, mixed, auto) and the
messages that go with them.
"""
import config, episodes, analytics, sessions
import youtube
import json, os, re, sys, threading, time
from datetime import datetime, timedelta, timezone

QUEUE = os.path.join(config.LOGS, "queue.json")  # {channel id: [topic, ...]}: episodes to start one after another
TOPIC_MAX = 2000  # characters of one queued topic (the box in ui/extras.js has the same maxlength)


def queue_get():
    try:
        with open(QUEUE, encoding="utf-8") as f: q = json.load(f)
        return q if isinstance(q, dict) else {}
    except (OSError, ValueError): return {}


QLOCK = threading.Lock()  # the queue loop pops while the UI adds or removes: one read-change-write at a time


def queue_edit(cid, fn):
    """fn(current topics) -> new topics, read and written under QLOCK. Returns the saved list."""
    with QLOCK:
        q = queue_get(); q[cid] = [str(x).strip()[:TOPIC_MAX] for x in fn(list(q.get(cid, []))) if str(x).strip()][:50]
        os.makedirs(config.LOGS, exist_ok=True)
        with open(QUEUE, "w", encoding="utf-8") as f: json.dump(q, f, ensure_ascii=False, indent=1)
        return q[cid]


def queue_set(cid, topics): return queue_edit(cid, lambda _: topics)


def queue_op(cid, body):
    """The Ideias page and the channel's queue box: {"add": topic, "first"?: bool} | {"remove": topic} | {"up": topic} | {"topics": [...]}."""
    def fn(q):
        if isinstance(body.get("topics"), list): return body["topics"]
        t = str(body.get("add") or body.get("remove") or body.get("up") or "").strip()[:TOPIC_MAX]
        if "add" in body: return ([t] + q if body.get("first") else q + [t]) if t and t not in q else q
        if "remove" in body: return [x for x in q if x != t]
        if "up" in body and t in q and (i := q.index(t)) > 0: q[i - 1], q[i] = q[i], q[i - 1]
        return q
    return queue_edit(cid, fn)


def queue_tick():
    """Start the next queued topic of a channel once nothing of that channel is working and no new episode is under way.
    Each one runs to its script gate and waits there, so a night of queue = scripts to approve in the morning."""
    for cid, topics in queue_get().items():
        c = config.CH.get(cid)
        if not topics or not c: continue
        with sessions.CONVS:
            new = sessions.convs.get(f"{cid}:new")
            if any(s.running for s in sessions.convs.values() if s.ch is c) or f"{cid}:new" in sessions.epconv() or (new and new.session_id): continue
            got = []
            queue_edit(cid, lambda q: got.extend(q[:1]) or q[1:])  # pop under the lock: a topic the UI just removed is not started
            if not got: continue
            topic = got[0]
            s = sessions.conv(cid, "new"); s.new_at = time.time()
        if mode_get(cid)["mode"] == "auto":
            s.say(config.L(f"Episódio novo da fila do Video Studio, sobre: {topic}\nModo automático: siga a skill do canal do começo até a entrega, sem parar e sem me perguntar nada.",
                    f"New episode from the Video Studio queue, about: {topic}\nAutomatic mode: follow the channel's skill from start to delivery, without stopping or asking me anything.",
                    f"Episodio nuevo de la cola de Video Studio, sobre: {topic}\nModo automático: sigue la skill del canal de principio a entrega, sin parar ni preguntarme nada."))
            continue
        s.say(config.L(f"Episódio novo da fila do Video Studio, sobre: {topic}\nSiga a skill do canal: crie a pasta do episódio, escolha você o melhor ângulo, "
                "escreva o roteiro e pare no portão do roteiro para eu aprovar. Não me pergunte nada antes disso.",
                f"New episode from the Video Studio queue, about: {topic}\nFollow the channel's skill: make the episode folder, pick the best angle yourself, "
                "write the script and stop at the script gate for my OK. Do not ask me anything before that.",
                f"Episodio nuevo de la cola de Video Studio, sobre: {topic}\nSigue la skill del canal: crea la carpeta del episodio, elige tú el mejor ángulo, "
                "escribe el guion y detente en la puerta del guion para mi OK. No me preguntes nada antes de eso."))


def queue_loop():
    n = 0
    while True:
        time.sleep(20); n += 1
        try: queue_tick()
        except Exception as e: print("queue:", e, file=sys.stderr)
        if n % 6: continue
        try: auto_post_tick()
        except Exception as e: print("auto post:", repr(e), file=sys.stderr)


# ---------- automation per channel: review (every gate waits for you), mixed (only the script waits), auto (nothing waits) ----------
MODES_FILE = os.path.join(config.LOGS, "modes.json")  # {channel id: {"mode", "times": ["HH:MM", ...], "since": epoch}}
MODES = ("review", "mixed", "auto")


def modes_all():
    try:
        with open(MODES_FILE, encoding="utf-8") as f: m = json.load(f)
        return m if isinstance(m, dict) else {}
    except (OSError, ValueError): return {}


def mode_get(cid):
    m = modes_all().get(cid) or {}
    return {"mode": m.get("mode") if m.get("mode") in MODES else "review", "times": m.get("times") or ["18:00"], "since": m.get("since", 0)}


def mode_set(cid, mode, times):
    if mode not in MODES: raise ValueError("bad mode")
    times = sorted({t for t in (str(x).strip() for x in times or []) if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t)})[:8] or ["18:00"]
    m = modes_all(); old = m.get(cid) or {}
    # since: only episodes delivered after automation went on post by themselves, never the old backlog
    since = old.get("since") if old.get("mode") in ("mixed", "auto") and mode != "review" else time.time()
    m[cid] = {"mode": mode, "times": times, "since": since}
    os.makedirs(config.LOGS, exist_ok=True)
    with open(MODES_FILE, "w", encoding="utf-8") as f: json.dump(m, f, indent=1)
    return mode_get(cid)


def next_slot(c, times, now=None):
    """The next free posting time of a channel (ISO 8601 UTC): its first daily time (local clock) that is 15 min away
    and after its latest scheduled or posted video. One video per time."""
    now = now or time.time()
    last = max([analytics.posted_at(s["yt"]) or 0 for s in (episodes.status(c, sl, f) for sl, f, _ in episodes.scan(c)) if s.get("yt")] + [0])
    start, day = max(now + 900, last + 60), datetime.fromtimestamp(max(now + 900, last + 60)).date()
    for d in range(60):
        for t in sorted(times):
            ts = datetime.combine(day + timedelta(days=d), datetime.strptime(t, "%H:%M").time()).timestamp()
            if ts >= start: return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return None


def auto_post_tick():
    """Mixed and auto channels: a delivered episode goes to YouTube by itself, public at the channel's next free time.
    One upload per channel at a time, so two episodes never take the same time. A failed one waits for the user (the
    error stays in UPLOADS until the app restarts)."""
    on = youtube.state()["channels"]
    for c in config.CHANNELS:
        m = mode_get(c["id"])
        if m["mode"] == "review" or c["id"] not in on or not os.path.isdir(c["cwd"]): continue
        with episodes.UP_LOCK:
            if any(u.get("running") for k, u in episodes.UPLOADS.items() if k.startswith(c["id"] + ":")): continue
            for sl, f, files in episodes.scan(c):
                k = f"{c['id']}:{sl}"
                if not files or k in episodes.UPLOADS or episodes.status(c, sl, f).get("yt"): continue
                path = episodes.newest(files)
                if os.path.getmtime(path) < m["since"]: continue
                inf = episodes.info(c, sl, f) or {}
                if not inf.get("title"): continue  # ponytail: no title in the script, no post; the episode waits for the user
                pa = next_slot(c, m["times"])
                if not pa: continue
                episodes.UPLOADS[k] = {"running": True, "pct": 0, "error": None, "title": youtube.clean(inf["title"], 100), "auto": True, "publish_at": pa}
                threading.Thread(target=episodes.yt_upload_job, args=(c, sl, path, inf["title"], inf.get("desc", ""), "public", pa, inf.get("tags", [])),
                                 daemon=True).start()
                break


AUTO_MSG = {  # added to an episode conversation's system prompt in mixed and auto channels
    "mixed": ("Este canal está no modo Misto do Video Studio: só o roteiro espera o OK do usuário. Depois desse OK, siga sozinho até a entrega, sem perguntar nada: ",
              "This channel is in Video Studio's Mixed mode: only the script waits for the user's OK. After that OK, carry on alone to the delivery without asking anything: ",
              "Este canal está en el modo Mixto de Video Studio: solo el guion espera el OK del usuario. Después de ese OK, sigue solo hasta la entrega sin preguntar nada: "),
    "auto": ("Este canal está no modo Automático do Video Studio: nenhuma etapa espera o usuário e ele não responde perguntas. Escolha você o ângulo, aprove você mesmo o roteiro e siga até a entrega: ",
             "This channel is in Video Studio's Automatic mode: no step waits for the user and nobody answers questions. Pick the angle yourself, approve the script yourself and carry on to the delivery: ",
             "Este canal está en el modo Automático de Video Studio: ninguna etapa espera al usuario y nadie responde preguntas. Elige tú el ángulo, aprueba tú mismo el guion y sigue hasta la entrega: "),
}


def auto_rules():
    """The mixed/auto rules in the UI language (L reads the prefs at call time)."""
    return config.L(
        "nas portas que seriam do usuário, aprove você mesmo depois das checagens da skill e grave em episode.json \"gates\": {\"<etapa>\": {\"by\": \"claude\", \"at\": \"AAAA-MM-DD HH:MM\"}}; "
        "um defeito visível que as checagens acham você corrige antes de aprovar. Entregue o final em entrega\\ com ## TITLE, ## DESCRIPTION e ## TAGS (separadas por vírgula) no roteiro; "
        "vídeo horizontal leva thumbnail 1280x720 em entrega\\thumb.jpg. O app posta no YouTube sozinho, agendado. Não faça a limpeza nem a retro: escreva as melhorias propostas em "
        "retro_pendente.md na pasta do episódio e grave a porta retro como by claude. Não mude skills nem engine.",
        "at the gates that would be the user's, approve yourself after the skill's checks and record in episode.json \"gates\": {\"<stage>\": {\"by\": \"claude\", \"at\": \"YYYY-MM-DD HH:MM\"}}; "
        "fix a visible defect the checks find before approving. Deliver the final in entrega\\ with ## TITLE, ## DESCRIPTION and ## TAGS (comma separated) in the script; "
        "a horizontal video gets a 1280x720 thumbnail at entrega\\thumb.jpg. The app posts to YouTube by itself, scheduled. Skip cleanup and the retro: write the proposed improvements to "
        "retro_pendente.md in the episode folder and record the retro gate as by claude. Do not change skills or the engine.",
        "en las puertas que serían del usuario, aprueba tú mismo después de las comprobaciones de la skill y graba en episode.json \"gates\": {\"<etapa>\": {\"by\": \"claude\", \"at\": \"AAAA-MM-DD HH:MM\"}}; "
        "corrige un defecto visible que encuentren las comprobaciones antes de aprobar. Entrega el final en entrega\\ con ## TITLE, ## DESCRIPTION y ## TAGS (separadas por comas) en el guion; "
        "un video horizontal lleva miniatura 1280x720 en entrega\\thumb.jpg. La app publica en YouTube sola, programado. No hagas la limpieza ni la retro: escribe las mejoras propuestas en "
        "retro_pendente.md en la carpeta del episodio y graba la puerta retro como by claude. No cambies skills ni el motor.")


def auto_msg(cid):
    """The system prompt lines of a mixed or auto channel, "" in review."""
    m = mode_get(cid)["mode"]
    if m == "review": return ""
    pt, en, es = AUTO_MSG[m]
    return " " + config.L(pt, en, es) + auto_rules()


def skills(*names):
    """The names whose skill is installed on this PC; the author's skills are not part of this repo."""
    return [n for n in names if os.path.isfile(os.path.join(config.SKILLS, n, "SKILL.md"))]


def style_msg(c):
    """First message of a new channel's style conversation; its cwd is the channel root."""
    models, rules = skills(*getattr(config.my_channels, "MODEL_SKILLS", ())), skills("shorts-quality", "render-farm")
    skill = os.path.join(config.SKILLS, c['skill'], 'SKILL.md')
    lay = ("<slug>\\script_v*.md (## TITLE, ## DESCRIPTION), <slug>\\episode.json, out\\vo*.wav, out\\stills\\*.png, "
           "out\\test_v*.mp4, out\\final_v*.mp4, out\\timeline.json (beats, words, shots for the Review timeline), entrega\\*.mp4, entrega\\ENTREGA.txt; "
           "for the Review tab: next to each out\\test_vN.mp4 / final_vN.mp4 a sidecar out\\test_vN.json (that render's beats, words, shots, "
           "sfx, stills with t and shot, checks; the format is in the example engine's README), and engine.json in this folder with "
           "\"commands\" (frame <ep> <t> printing the png path last, test, stills) and \"needs\" ({\"programs\": [...], \"env\": [API key names, never their values]}), as in the example engine.json")
    pt = (f'Você está criando um canal novo no Video Studio: "{c["name"]}". Esta pasta é a raiz do canal; cada episódio vai depois em <slug>\\.\n'
          "1. Leia _style\\brief.md e _style\\refs.txt.\n"
          "2. Se houver referências: links do YouTube, baixe com yt-dlp em _style\\refs\\ (link de canal: os ~8 Shorts mais vistos, ou os mais novos; diga quais). "
          "Caminhos locais (mp4 ou pasta): leia no lugar, nunca copie. Antes de downloads grandes ou de qualquer coisa que gaste créditos, me pergunte.\n"
          "3. Para cada referência, com ffmpeg/ffprobe: folha de contato, duração dos planos e cortes, palavras por segundo "
          "(não há whisper: use as legendas automáticas, yt-dlp --write-auto-subs --skip-download; sem legenda, me pergunte), "
          "o gancho dos primeiros 2 s, câmera, paleta, personagens, densidade de SFX e música, títulos. "
          "Sem referências, monte o estilo a partir do prompt.\n"
          "4. Escreva _style\\STYLE.md: o que faz funcionar; números (duração do plano, palavras/s, duração do vídeo); visual; som; "
          "fórmula da história; fórmula do título; quadros de exemplo (png em _style\\, o app mostra); e uma seção \"Não copiar\" "
          "(nomes, personagens, arte, música; a nossa marca própria no lugar).\n"
          f"5. Me peça no chat para aprovar o STYLE.md. Só depois do meu OK escreva a skill {skill}"
          + (f", no modelo das skills {' e '.join(models)} (leia)" if models else f", no modelo do engine de exemplo em {config.EXAMPLE} (leia o README, a skill e _engine\\make.py)")
          + (f", copiando para dentro dela as regras de {' e '.join(rules)} que valem para o canal (o canal tem que funcionar num PC sem essas skills; nada de caminhos deste PC)" if rules else ", sem caminhos deste PC")
          + f", com o layout de pastas que o app lê: {lay}.")
    en = (f'You are creating a new channel in Video Studio: "{c["name"]}". This folder is the channel root; each episode goes in <slug>\\ later.\n'
          "1. Read _style\\brief.md and _style\\refs.txt.\n"
          "2. If there are references: YouTube links, download them with yt-dlp into _style\\refs\\ (a channel link: its ~8 most viewed Shorts, or the newest; say which). "
          "Local paths (mp4 or folder): read them in place, never copy. Before big downloads or anything that spends credits, ask me.\n"
          "3. For each reference, with ffmpeg/ffprobe: contact sheet, shot lengths and cuts, words per second "
          "(there is no whisper: use the auto captions, yt-dlp --write-auto-subs --skip-download; no captions, ask me), "
          "the hook of the first 2 s, camera, palette, characters, SFX and music density, titles. "
          "No references: build the style from the prompt.\n"
          "4. Write _style\\STYLE.md: what makes it work; numbers (shot length, words/s, video length); look; sound; "
          "story formula; title formula; example frames (png in _style\\, the app shows them); and a \"Do not copy\" section "
          "(names, characters, art, music; our own brand instead).\n"
          f"5. Ask me in the chat to approve STYLE.md. Only after my OK, write the skill {skill}"
          + (f", modeled on the skills {' and '.join(models)} (read them)" if models else f", modeled on the example engine in {config.EXAMPLE} (read its README, skill and _engine\\make.py)")
          + (f", copying into it the rules of {' and '.join(rules)} that apply to the channel (the channel must work on a PC without those skills; no paths of this PC)" if rules else ", with no paths of this PC")
          + f", with the folder layout the app reads: {lay}.")
    es = (f'Estás creando un canal nuevo en Video Studio: "{c["name"]}". Esta carpeta es la raíz del canal; cada episodio va después en <slug>\\.\n'
          "1. Lee _style\\brief.md y _style\\refs.txt.\n"
          "2. Si hay referencias: enlaces de YouTube, descárgalos con yt-dlp en _style\\refs\\ (enlace de canal: sus ~8 Shorts más vistos, o los más nuevos; di cuáles). "
          "Rutas locales (mp4 o carpeta): léelas en su lugar, nunca copies. Antes de descargas grandes o de cualquier cosa que gaste créditos, pregúntame.\n"
          "3. Para cada referencia, con ffmpeg/ffprobe: hoja de contacto, duración de los planos y cortes, palabras por segundo "
          "(no hay whisper: usa los subtítulos automáticos, yt-dlp --write-auto-subs --skip-download; sin subtítulos, pregúntame), "
          "el gancho de los primeros 2 s, cámara, paleta, personajes, densidad de SFX y música, títulos. "
          "Sin referencias, arma el estilo a partir del prompt.\n"
          "4. Escribe _style\\STYLE.md: lo que lo hace funcionar; números (duración del plano, palabras/s, duración del video); imagen; sonido; "
          "fórmula de la historia; fórmula del título; fotogramas de ejemplo (png en _style\\, la app los muestra); y una sección \"No copiar\" "
          "(nombres, personajes, arte, música; nuestra marca propia en su lugar).\n"
          f"5. Pídeme en el chat que apruebe el STYLE.md. Solo después de mi OK escribe la skill {skill}"
          + (f", siguiendo el modelo de las skills {' y '.join(models)} (léelas)" if models else f", siguiendo el motor de ejemplo en {config.EXAMPLE} (lee su README, la skill y _engine\\make.py)")
          + (f", copiando dentro de ella las reglas de {' y '.join(rules)} que valen para el canal (el canal tiene que funcionar en un PC sin esas skills; nada de rutas de este PC)" if rules else ", sin rutas de este PC")
          + f", con la estructura de carpetas que lee la app: {lay}.")
    return config.L(pt, en, es)
