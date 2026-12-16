# Codex como segundo agente + voz Kokoro — Plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Permitir que cada episódio do Video Studio rode em Claude Code ou em ChatGPT (Codex CLI, login do ChatGPT Plus),
com as mesmas regras, e dar ao motor Starter a voz local Kokoro.

**Architecture:** Novo módulo `codex.py` com um tradutor puro dos eventos `codex exec --json` para os eventos que a UI já
recebe do `bus`, um montador de argv, um adaptador de prompt e a classe `Codex(sessions.Claude)` que roda um processo
`codex exec`/`codex exec resume` por turno. `sessions.conv()` escolhe a classe pelo agente salvo do episódio
(`logs/agents.json`) ou pelo provedor do canal. Kokoro entra em `examples/starter/engine/_engine/make.py` via `kokoro-onnx`.

**Tech Stack:** Python 3.12+ (stdlib, pywebview), Codex CLI 0.170 (`codex exec --json`), `kokoro-onnx`, ffmpeg.
Testes são scripts com `assert`, rodados com `python test_x.py` (o `installer/smoke.py` roda todo `test_*.py` da raiz).

**Spec:** `docs/superpowers/specs/2026-12-16-codex-kokoro-design.md`

## Global Constraints

- Windows 11 é a plataforma principal; nada pode quebrar macOS/Linux (sem caminhos fixos `C:\`, sem PowerShell obrigatório fora do que já existe).
- O caminho Claude não muda de comportamento: `test_sessions.py`, `test_providers.py`, `check.py` e todos os `test_*.py` continuam passando.
- Textos para o usuário nas três línguas via `config.L(pt, en, es)`.
- Codex sem `danger-full-access` por padrão: `sandbox_mode="workspace-write"`, rede liberada, raízes graváveis = pasta do canal + `config.ENTREGAS` + `tempfile.gettempdir()`.
- Aviso fixo no chat de toda conversa Codex: pt "ChatGPT (Codex) roda sem aprovação por comando: ele pode criar, mudar e apagar arquivos na pasta do canal sem perguntar. As aprovações de roteiro e teste continuam valendo." (en/es equivalentes).
- `episode.json` ganha `"agent": {"runtime": "claude"|"codex", "model": "<modelo>"}`.
- Kokoro: ordem padrão sem `SS_TTS` = kokoro (instalado) → piper (modelo presente) → sapi; voz padrão `am_michael`.
- Commits só quando o usuário pedir; trabalho no branch `codex-kokoro`. Os passos "Commit" abaixo valem só se o usuário tiver autorizado commits.

## Review Focus

1. Mensagem enviada enquanto um turno do Codex ainda roda (nota de Review, texto do usuário): deve entrar na fila e sair no próximo turno, nunca abrir dois processos `codex` na mesma conversa. → teste em Task 3.
2. Codex não instalado ou deslogado: a conversa deve mostrar no chat uma mensagem clara e não travar em "running". → teste em Task 3.
3. Item `error` não fatal do Codex (ex.: aviso de configuração do usuário em `~/.codex/config.toml`, como na fixture): aparece como nota no chat e o turno continua. → teste em Task 2.
4. Episódio novo (`ch:new`) que cria a pasta e é adotado: o agente salvo deve seguir para `ch:<slug>`, senão a reabertura volta para o Claude. → teste em Task 4.
5. `SS_VOICE` com nome de voz do Windows/Piper chegando ao Kokoro: usar `am_michael` com aviso, não quebrar. → teste em Task 6.

---

### Task 0: Instalação local e linha de base

**Files:** nenhum código.

- [ ] **Step 1:** Verificar pré-requisitos: `python --version` (≥ 3.12), `ffmpeg -version`, `claude --version`, `codex login status` (esperado: "Logged in using ChatGPT").
- [ ] **Step 2:** `python -m pip install -r requirements.txt`.
- [ ] **Step 3:** Rodar a linha de base: `python check.py` e cada `python test_*.py`. Esperado: todos terminam com código 0. Anotar qualquer falha pré-existente antes de mexer no código.
- [ ] **Step 4:** Abrir o app com `start.cmd`, conferir a página Setup e instalar o canal *Starter* ("Start from an example channel"). Pedir ao usuário para gerar um teste curto com Claude (é o uso real do app, gasta o plano dele). Esperado: `out/test_v1.mp4` no episódio.
- [ ] **Step 5:** Pôr a pasta do canal Starter (`videos/starter/`) sob git local (`git init`, commit inicial) para desfazer estragos do Codex (decisão A do spec).

### Task 1: Provedor "codex" em `providers.py`

**Files:**
- Modify: `providers.py` (`PROVIDERS`, `env`, nova `runtime`)
- Test: `test_providers.py`

**Interfaces:**
- Produces: `PROVIDERS["codex"]` com `"runtime": "codex"`, `"key": ""`, `"base_url": ""`, `"experimental": True`, `"models": ["default"]`, `"free": True`, `"label": "ChatGPT (Codex)"`; `providers.runtime(ch_id: str) -> str` ("claude" | "codex"); `providers.env(ch_id, base)` para codex devolve `base` sem `KEYS` e sem `ROUTE`, sem exigir chave.

- [ ] **Step 1: Teste que falha** (acrescentar a `test_providers.py`):

```python
providers.set("c1", "codex")
assert providers.get("c1") == "codex" and providers.runtime("c1") == "codex" and providers.model("c1") == "default"
assert providers.runtime("nunca_visto") == "claude"
e = providers.env("c1", {"PATH": "x", "OPENROUTER_API_KEY": "k", "ANTHROPIC_BASE_URL": "u"})
assert e == {"PATH": "x"}  # nenhuma chave nem rota Anthropic vaza para o codex
providers.set("c1", "codex", "gpt-5.5")  # free: qualquer id
assert providers.model("c1") == "gpt-5.5"
```

- [ ] **Step 2:** `python test_providers.py` → falha (`unknown provider`).
- [ ] **Step 3:** Implementar. `runtime()` lê `PROVIDERS[get(ch)].get("runtime", "claude")`. Em `env()`, tratar `runtime == "codex"` antes do ramo que exige chave.
- [ ] **Step 4:** `python test_providers.py` e `python test_sessions.py` → passam.
- [ ] **Step 5: Commit** `feat(providers): provedor ChatGPT (Codex)`.

### Task 2: Tradutor de eventos, argv e prompt do Codex (`codex.py`, partes puras)

**Files:**
- Create: `codex.py`
- Create: `test_codex.py`
- Fixture já gravada de uma sessão real: `tests_fixtures/codex_exec.jsonl` (thread.started, turn.started, agent_message, 2× command_execution started/completed, turn.completed, e um item `error` de aviso de configuração).

**Interfaces:**
- Produces:
  - `codex_exe() -> str` (`shutil.which("codex") or "codex"`; no Windows preferir o `codex.cmd`/`.exe` que `which` achar).
  - `translate(m: dict) -> list[dict]`: cada dict é o kwargs de `emit` (`ev=...`). Mapa:
    - `thread.started` → `{"ev": "init", "session_id": m["thread_id"], "auth": "chatgpt"}`
    - `turn.started`, itens `reasoning`/`todo_list` → `[]`
    - `item.started` `command_execution` → `{"ev": "tool", "agent": None, "id": item.id, "name": "Bash", "summary": command[:300]}`
    - `item.completed` `command_execution` → `{"ev": "tool_done", "id": item.id, "is_error": exit_code not in (0, None)}`
    - `item.completed` `file_change` → `tool` (name `"Edit"`, summary = caminhos separados por vírgula) seguido de `tool_done`
    - `item.completed` `agent_message` → `{"ev": "text", "agent": None, "text": text}`
    - `item.completed` `error` → `{"ev": "text", "agent": None, "text": "⚠ " + message}`
    - `turn.completed` → `{"ev": "result", "cost": 0, "is_error": False, "tok_in": input_tokens, "tok_out": output_tokens, "duration_ms": None}`
    - `turn.failed` ou topo `error` → `text` com a mensagem + `result` com `is_error: True`
  - `argv(sid: str | None, model: str, roots: list[str]) -> list[str]`: novo = `[codex_exe(), "exec", ...]`; com sid = `[codex_exe(), "exec", "resume", sid, ...]`. Flags comuns: `--json`, `--skip-git-repo-check`, `-c sandbox_mode="workspace-write"`, `-c sandbox_workspace_write.network_access=true`, `-c sandbox_workspace_write.writable_roots=[...]` (lista TOML com aspas e barras escapadas), `-m <model>` só se `model != "default"`, e por último `-` (prompt pelo stdin). `resume` não aceita `--sandbox`/`-C`: por isso tudo vai por `-c` e o cwd vai no `Popen`.
  - `adapt(prompt: str, skill_files: list[str]) -> str`: troca a frase final do `_prompt()` " Rode renders e TTS longos em segundo plano (run_in_background), assim o app mostra o progresso num console." por " Rode renders e TTS longos em primeiro plano: o turno pode levar minutos."; troca `"by": "claude"` por `"by": "codex"`; acrescenta, para cada arquivo, " A skill está em <caminho>: leia o arquivo inteiro antes de começar e siga-o."
  - `NOTICE` = a tupla (pt, en, es) do aviso fixo dos Global Constraints.

- [ ] **Step 1: Testes que falham** em `test_codex.py`:

```python
evs = [e for line in open("tests_fixtures/codex_exec.jsonl", encoding="utf-8") for e in codex.translate(json.loads(line))]
assert evs[0] == {"ev": "init", "session_id": "01a28041-bcf6-7d83-ba74-ba5df3d96d14", "auth": "chatgpt"}
assert [e["ev"] for e in evs if e["ev"] in ("tool", "tool_done")] == ["tool", "tool_done", "tool", "tool_done"]
assert any(e["ev"] == "text" and e["text"] == "done" for e in evs)
r = next(e for e in evs if e["ev"] == "result"); assert r["tok_in"] == 68256 and r["tok_out"] == 132 and not r["is_error"]
assert any(e["ev"] == "text" and e["text"].startswith("⚠ Codex is ignoring") for e in evs)  # Review Focus 3
assert codex.translate({"type": "turn.failed", "error": {"message": "boom"}})[-1]["is_error"] is True
a = codex.argv(None, "default", ["C:\\v\\demo", "C:\\d"])
assert a[1:3] == ["exec", "--json"] and "-m" not in a and a[-1] == "-" and 'sandbox_mode="workspace-write"' in a
assert codex.argv("abc", "gpt-5.5", [])[1:4] == ["exec", "resume", "abc"] and "gpt-5.5" in codex.argv("abc", "gpt-5.5", [])
p = codex.adapt('x "by": "claude" y Rode renders e TTS longos em segundo plano (run_in_background), assim o app mostra o progresso num console.', ["S\\SKILL.md"])
assert "run_in_background" not in p and '"by": "codex"' in p and "S\\SKILL.md" in p
```

- [ ] **Step 2:** `python test_codex.py` → falha (`No module named codex`).
- [ ] **Step 3:** Implementar as quatro funções e `NOTICE` em `codex.py` (sem importar `sessions` no topo, para não criar ciclo nesta parte).
- [ ] **Step 4:** `python test_codex.py` → passa.
- [ ] **Step 5: Commit** `feat(codex): tradutor de eventos, argv e prompt`.

### Task 3: Classe `Codex` (um processo por turno)

**Files:**
- Modify: `codex.py` (classe `Codex(sessions.Claude)`; importar `sessions` dentro do módulo depois das funções puras)
- Modify: `sessions.py` (extrair `record_agent(s)` e chamá-lo no `result` do Claude)
- Test: `test_codex.py`

**Interfaces:**
- Consumes: `translate`, `argv`, `adapt`, `NOTICE` (Task 2); `providers.env`, `providers.model` (Task 1); de `sessions.Claude`: `emit`, `key`, `_prompt`, `_adopt`, `_remember`.
- Produces:
  - `Codex(ch, ep=None, model="codex:default", effort="high")`; `self.model` sempre no formato `"codex:<modelo>"` (é o valor do seletor da UI).
  - `say(text)`, `interrupt()`, `reset()`, `alive()`, `running`, `session_id`, `restore()`, `set_model(model)`; `answer`, `stop_agent`, `terminal` = no-op; `set_effort` só emite `effort`; `attach()` retorna `False`.
  - `sessions.record_agent(s, runtime: str, model: str) -> None`: se `s.ep` existe e não começa com `_`, grava `"agent"` no `episode.json` via `episodes.ep_update(s.ch, s.ep, fn)`.

Comportamento:
- `say(text)`: se há turno rodando, anexa a `self.queue` e emite `user`; senão monta o stdin (no primeiro turno sem `session_id`: `adapt(self._prompt(), skill_files)` + `"\n\n"` + texto, e emite o `NOTICE` como `text`), roda `Popen(argv(...), cwd=self.cwd, env=providers.env(...), stdin=PIPE, stdout=PIPE, stderr=<logs/codex.stderr.log>, creationflags=NOWIN, text=True, encoding="utf-8")`, escreve o stdin e fecha, e inicia a thread de leitura.
- Leitura: cada linha vai para `logs/codex.jsonl`; os eventos de `translate` são emitidos; `init` grava `session_id` e chama `_remember()`; depois de cada `item.completed` chama `_adopt()`; no `result` chama `record_agent(self, "codex", <modelo>)`. Quando o processo termina: `running = False`, `status idle`; se a fila não está vazia, junta com `"\n\n"` e chama `say`. Se o processo sair sem `turn.completed`, emite um `text` de erro com o fim do stderr e `result` com `is_error: True`.
- `restore()`: pega o `session_id` salvo em `epconv()[self.key]` (o mesmo mapa do Claude, gravado por `_remember`) e não reexibe histórico, porque o Codex não tem transcript no formato do Claude. É uma limitação da v1: depois de reiniciar o app, o chat abre vazio, mas o próximo turno continua a conversa.
- `FileNotFoundError` no `Popen` (codex ausente) → `text` pt "O Codex não está instalado: rode  npm i -g @openai/codex  e depois  codex login." (en/es) e `running` fica `False`.
- `skill_files`: `os.path.join(config.SKILLS, ch["skill"], "SKILL.md")` mais o da `shorts-quality` quando `automation.skills("shorts-quality")`.
- Raízes graváveis: `[self.ch["cwd"], config.ENTREGAS, tempfile.gettempdir()]`.

- [ ] **Step 1: Testes que falham** (Popen falso que guarda o argv/stdin e devolve a fixture como stdout, como em `test_sessions.py`):

```python
s = codex.Codex(C, "fox"); s.say("oi"); wait_idle(s)
assert started[0].cmd[1:3] == ["exec", "--json"] and "oi" in started[0].stdin_text and "SKILL.md" in started[0].stdin_text
assert s.session_id == "01a28041-bcf6-7d83-ba74-ba5df3d96d14"
s.say("de novo"); wait_idle(s)
assert started[1].cmd[1:4] == ["exec", "resume", s.session_id] and "SKILL.md" not in started[1].stdin_text
# Review Focus 1: fila durante o turno
slow.hold = True; s.say("a"); s.say("b"); s.say("c"); slow.release(); wait_idle(s)
assert len(started) == 4 and "b\n\nc" in started[3].stdin_text
# Review Focus 2: codex ausente
sessions_popen_raises(FileNotFoundError); t = codex.Codex(C, "fox"); t.say("x")
assert not t.running and any("npm i -g @openai/codex" in e.get("text", "") for e in emitted(t))
assert json.load(open(os.path.join(EP, "episode.json")))["agent"] == {"runtime": "codex", "model": "default"}
```

- [ ] **Step 2:** `python test_codex.py` → falha.
- [ ] **Step 3:** Implementar `Codex` e `record_agent`; no `Claude._read`, ramo `result`, chamar `record_agent(self, "claude", self.model)`.
- [ ] **Step 4:** `python test_codex.py` e `python test_sessions.py` → passam.
- [ ] **Step 5: Commit** `feat(codex): sessão Codex por turno com fila`.

### Task 4: Escolha do agente por episódio e por canal

**Files:**
- Modify: `sessions.py` (`AGENTS = os.path.join(config.LOGS, "agents.json")`, `agent_get`, `agent_set`, `conv()`, `Claude._adopt`)
- Modify: `routes.py` (`s_model`)
- Modify: `ui/index.html` (seletor `#model`), `ui/app.js` (`shortModel`, `onchange`, esconder `#effort` quando o modelo começa com `codex:`), `ui/lang/en.js`, `ui/lang/es.js`
- Test: `test_codex.py`

**Interfaces:**
- Consumes: `Codex` (Task 3), `providers.runtime` (Task 1).
- Produces: `sessions.agent_get(key: str) -> dict | None`, `sessions.agent_set(key: str, runtime: str, model: str) -> None`; `conv(ch, ep)` cria `Codex` quando `agent_get(k)["runtime"] == "codex"` ou, sem registro, quando `providers.runtime(ch) == "codex"`; a classe `Codex` é importada dentro de `conv()` (evita ciclo).

Comportamento:
- `s_model(body, s)`: `model` começando com `codex:` em sessão `Claude`, ou sem `codex:` em sessão `Codex`, é troca de agente: sob `sessions.CONVS`, `s.reset()`, cria a outra classe com o mesmo `ch`/`ep`, troca `convs[s.key]`, `agent_set(...)`, remove `epconv()[s.key]`, emite `text` pt "Conversa nova com <agente>: os históricos de Claude e ChatGPT não se misturam." (en/es) e `model`. Mesmo agente: `s.set_model(model)` como hoje.
- `_adopt`: ao renomear `ch:new` → `ch:<slug>`, mover também a entrada de `agents.json`.
- Seletor: `<optgroup label="ChatGPT (Codex)"><option value="codex:default">GPT (padrão do Codex)</option><option value="codex:gpt-5.5">GPT-5.5</option></optgroup>` depois das opções Claude.

- [ ] **Step 1: Testes que falham:**

```python
sessions.agent_set("demo:fox", "codex", "default")
assert type(sessions.conv("demo", "fox")).__name__ == "Codex"
n = sessions.conv("demo", "new"); sessions.agent_set("demo:new", "codex", "default")
os.makedirs(os.path.join(C["cwd"], "wolf")); n._adopt()
assert sessions.agent_get("demo:wolf")["runtime"] == "codex" and sessions.agent_get("demo:new") is None  # Review Focus 4
s = sessions.conv("demo", "fox"); routes.s_model({"model": "opus"}, s)
assert type(sessions.convs["demo:fox"]).__name__ == "Claude" and sessions.agent_get("demo:fox")["runtime"] == "claude"
```

- [ ] **Step 2:** `python test_codex.py` → falha.
- [ ] **Step 3:** Implementar sessões, rota e UI.
- [ ] **Step 4:** Rodar `python test_codex.py`, `python test_sessions.py` e `python test_routes.py` → passam. No app, trocar o seletor num episódio do Starter e ver o aviso no chat.
- [ ] **Step 5: Commit** `feat: escolher Claude ou ChatGPT (Codex) por episódio`.

### Task 5: Codex na página Setup

**Files:**
- Modify: `pcsetup.py` (`codex_login()`, linha `codex` em `setup_state`), `ui/app.js` (rótulo e dica da linha; seguir como as linhas `claude`/`login` são rotuladas), `ui/lang/en.js`, `ui/lang/es.js`
- Test: `check.py` continua passando sem mudança (o demo não usa Codex, então a lista de tools fica `["claude", "login", "ffmpeg", "ytdlp"]`); novo assert em `test_codex.py`.

**Interfaces:**
- Produces: `pcsetup.codex_login() -> tuple[bool, str]` (roda `codex login status`, cache de 30 s como `claude_login`, `True` quando a saída contém "Logged in"); a linha `{"id": "codex", "ok": have("codex") and codex_login()[0], "fix": "", "need": True, "hint": "npm i -g @openai/codex && codex login"}` só aparece quando algum canal tem `providers.runtime == "codex"` ou `agents.json` tem algum `codex`.

- [ ] **Step 1: Teste que falha:** com `providers.set("demo", "codex")` e `pcsetup.codex_login = lambda: (True, "")`, `"codex" in [t["id"] for t in pcsetup.setup_state()["tools"]]`; com o provedor de volta a `claude` e `agents.json` vazio, não aparece.
- [ ] **Step 2:** Rodar → falha.
- [ ] **Step 3:** Implementar.
- [ ] **Step 4:** `python test_codex.py` e `python check.py` → passam.
- [ ] **Step 5: Commit** `feat(setup): checar Codex quando usado`.

### Task 6: Voz Kokoro no motor Starter

**Files:**
- Modify: `examples/starter/engine/_engine/make.py` (`setup-kokoro`, `kokoro()`, escolha em `voice()`, `voices`)
- Modify: `examples/starter/skill/SKILL.md` (passo 3, Voice), `examples/starter/README.md`
- Create: `test_kokoro.py` (carrega `make.py` com `importlib.util.spec_from_file_location`; confirmar antes que `make.py` só roda `main()` sob `if __name__ == "__main__"`)

**Interfaces:**
- Produces (em `make.py`):
  - `KOKORO = os.path.join(VOICES, "kokoro")`, com `kokoro-v1.0.int8.onnx` e `voices-v1.0.bin` (release `model-files-v1.0` de `thewh1teagle/kokoro-onnx`; conferir as URLs antes, e usar o modelo int8, cerca de 90 MB).
  - `kokoro_ready() -> bool` (os dois arquivos existem e `import kokoro_onnx` funciona).
  - `tts_choice(want: str, kokoro_ok: bool, piper_model: str | None, platform: str) -> str`: `"sapi"`, `"piper"` ou `"kokoro"`; `want` explícito manda (`kokoro` sem `kokoro_ok` → `sys.exit` com "run  python _engine/make.py setup-kokoro"); sem `want`: kokoro → piper → sapi (fora do Windows sem nada: `"piper"`, que instala sozinho como hoje).
  - `kokoro_voice(name: str | None, available: list[str]) -> str`: `name` se estiver em `available`; senão `"am_michael"` e imprime um aviso.
  - `kokoro_speed(rate: str | None) -> float`: `None` → `1.0`; senão `1 + int(rate) * 0.05`, limitado a `0.5..1.5`.
  - `kokoro(jobs)`: `Kokoro(model, voices).create(text, voice=..., speed=..., lang="en-us")` → WAV mono 16 bits pelo módulo `wave` (numpy → int16), `j["ev"] = []` (tempos por letra, como o Piper).
  - `setup-kokoro`: `pip install kokoro-onnx` e baixa os dois arquivos para `KOKORO`.

- [ ] **Step 1: Testes que falham** em `test_kokoro.py`:

```python
assert m.tts_choice("", True, "x.onnx", "win32") == "kokoro"
assert m.tts_choice("", False, "x.onnx", "win32") == "piper"
assert m.tts_choice("", False, None, "win32") == "sapi"
assert m.tts_choice("sapi", True, "x.onnx", "win32") == "sapi"
assert m.kokoro_voice("Microsoft David Desktop", ["am_michael", "af_heart"]) == "am_michael"  # Review Focus 5
assert m.kokoro_voice("af_heart", ["am_michael", "af_heart"]) == "af_heart"
assert m.kokoro_speed(None) == 1.0 and m.kokoro_speed("2") == 1.1 and m.kokoro_speed("-20") == 0.5
```

- [ ] **Step 2:** `python test_kokoro.py` → falha.
- [ ] **Step 3:** Implementar e ligar `tts_choice` em `voice()`; atualizar `SKILL.md`: Kokoro é a voz recomendada para inglês, `setup-kokoro` uma vez, `SS_VOICE` com `am_michael`/`af_heart`/etc. (`voices` lista).
- [ ] **Step 4:** `python test_kokoro.py` e `python test_engine.py` → passam. Real: `python _engine/make.py setup-kokoro` na pasta do canal Starter instalado (fora do Codex) e `python _engine/make.py voice <slug>` num episódio. Esperado: `out/vo.wav` com voz Kokoro.
- [ ] **Step 5:** Copiar o `make.py` novo para o canal já instalado (`videos/starter/_engine/make.py`) e a `SKILL.md` para `~/.claude/skills/starter-video/`, já que canais instalados não se atualizam sozinhos.
- [ ] **Step 6: Commit** `feat(starter): voz Kokoro`.

### Task 7: Verificação ponta a ponta (comparação)

**Files:** nenhum código, salvo correções que aparecerem.

- [ ] **Step 1:** Rodar todos os testes: `python check.py` e cada `python test_*.py` → código 0.
- [ ] **Step 2:** No app, no canal Starter: episódio A com Claude (Opus) e episódio B com "GPT (padrão do Codex)", com o mesmo tema. Os dois devem passar por roteiro (portão), voz Kokoro, stills, teste (portão), final e entrega. Conferir em cada `episode.json` o `"agent"` certo, e no B o aviso fixo e os comandos aparecendo como ferramentas no chat.
- [ ] **Step 3:** Se o render do Codex falhar por causa do sandbox do Windows, registrar o erro em `docs/superpowers/specs/2026-12-16-codex-kokoro-design.md` (seção "Deixado para quem constrói") e trazer ao usuário a opção `danger-full-access` como preferência explícita. Não ativar sozinho.
- [ ] **Step 4:** Relatar ao usuário os dois vídeos lado a lado (Review → Compare) e o que cada agente errou ou acertou.
