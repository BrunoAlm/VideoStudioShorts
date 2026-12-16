# Design: ChatGPT (Codex) como segundo motor de sessão + voz Kokoro

Data: 2026-12-16 · Branch: `codex-kokoro`

## Intenção e porquê

O usuário quer montar um canal de minidocumentários 3D (Shorts, 60–90 s, inglês, estilo SizedUnderstood) usando o
Video Studio como central. Antes de investir no motor de documentário, quer **comparar Claude e ChatGPT montando as
cenas no motor** (escrever roteiro, `scenes.json`, rodar voz/stills/test, corrigir pelas notas de Review) e ver qual se
sai melhor. Quer também uma **voz de boa qualidade sem assinatura do ElevenLabs**.

Fatos que moldam o design:
- Nem a assinatura do Claude nem a do ChatGPT geram arquivo de áudio. A voz será o **Kokoro** (local, grátis).
- O app já roda GPT via OpenRouter *dentro* do Claude Code (`providers.py`), mas isso cobra API e não é o GPT no seu
  próprio agente. O usuário escolheu a **rota 2**: rodar o **Codex CLI** (login do ChatGPT Plus, já feito nesta máquina,
  `codex-cli 0.170.0`) como motor de sessão alternativo ao `claude -p`.

## Objetivos

1. Instalar e rodar o Video Studio a partir deste clone (`start.cmd`), com o canal *Starter* gerando um vídeo de teste.
2. Cada conversa de episódio pode rodar em **Claude** ou em **ChatGPT (Codex)**, com a mesma skill do canal, o mesmo
   motor e os mesmos portões de aprovação.
3. O `episode.json` registra qual agente (e modelo) produziu o episódio, para comparar depois.
4. O motor *Starter* ganha a voz **Kokoro** (`SS_TTS=kokoro`), instalável por um comando, e passa a usá-la por padrão
   quando instalada.

## Não-objetivos (agora)

- O motor de documentário 3D (Remotion/Blender/biblioteca de cenas). É o próximo projeto, construído sobre este.
- Paridade total do Codex com recursos específicos do Claude Code: árvore de subagentes, console de tarefas em segundo
  plano, `attach`/fork de conversa externa, medidor de limites de 5 h/semana, `/effort`.
- Codex nas telas de Análises, Ideias e modo Marca: continuam só com Claude.
- Geração de vídeo por IA (Sora etc.).

## Anti-objetivos (seria falha mesmo funcionando)

- Quebrar ou degradar o caminho Claude existente (testes atuais devem continuar passando).
- Comparação injusta: o Codex receber instruções diferentes das do Claude (prompt do app, skill, portões).
- O Codex rodar comandos fora da pasta do canal sem que o usuário saiba.

## Abordagens consideradas

1. **GPT via OpenRouter dentro do Claude Code** (já existe): quase zero código, mas paga API, roda o GPT num agente
   que não é o dele (marcado experimental) e a comparação fica viciada. **Descartada.**
2. **Codex CLI como segundo motor de sessão** (escolhida pelo usuário): usa a assinatura ChatGPT Plus, cada IA no seu
   agente nativo. Custo: adaptar o protocolo de sessão do app.
3. **Codex via `codex app-server` (JSON-RPC persistente)**: daria aprovações interativas e streaming mais fino, mas é
   bem mais código. **Fica como evolução**, se o modo `exec` se mostrar limitado.

Voz: Kokoro foi escolhido pelo usuário (vs. OpenAI TTS pago por uso).

## Como funciona hoje (o que a mudança toca)

- `sessions.py`, classe `Claude`: processo `claude -p` persistente com `stream-json` de entrada e saída,
  `--resume <session_id>`, pedidos de permissão via `--permission-prompt-tool stdio`, eventos publicados no `bus`
  (`init`, texto, ferramentas, resultado, custo). O prompt de sistema do app vem de `_prompt()`.
- `providers.py`: escolha por canal do serviço de modelo (`logs/providers.json`); só muda variáveis de ambiente do
  `claude`.
- Skill do canal: `~/.claude/skills/<canal>-video/SKILL.md`. O Codex não lê essa pasta sozinho.
- Motor Starter: `examples/starter/engine/_engine/make.py`, `voice()` escolhe SAPI ou Piper por `SS_TTS`; Piper não
  tem tempos por palavra e cai no rateio por letras (`word_starts`). Ao instalar o canal, o motor é **copiado** para a
  pasta do canal.

## Design

### A. Motor de sessão Codex (`sessions.py`)

- Nova classe `Codex` com a mesma interface pública de `Claude` (o que `routes.py` e `automation.py` chamam: enviar
  mensagem, parar, estado `running`, `session_id`, `key`, `emit`, persistência em `_remember`/`restore`).
- Um processo por **turno**: o primeiro turno roda
  `codex exec --json -C <cwd do canal> [-m <modelo>] --sandbox workspace-write -` com o texto pelo stdin; os turnos
  seguintes rodam `codex exec resume <thread_id> --json -`. O `thread_id` vem do evento `thread.started` e é guardado
  como `session_id` (mesmo mapa `canal:episódio` usado hoje).
- Tradução dos eventos JSONL do Codex para os eventos que a UI já entende: mensagem do agente → texto do chat;
  `command_execution` → bloco de ferramenta "Bash" com comando e saída (assim a detecção de render por comando continua
  funcionando); `file_change` → bloco de edição; `turn.completed` → resultado com tokens (sem custo em US$: mostrar
  "assinatura ChatGPT"); erro → mensagem de erro no chat.
- Instruções equivalentes às do Claude: no primeiro turno, o texto enviado começa com o mesmo `_prompt()` do app e
  com a ordem de ler `~/.claude/skills/<skill>/SKILL.md` antes de tudo. Assim o Codex segue a mesma skill e os mesmos
  portões.
- Permissões: o modo `exec` não tem pedido interativo. Usa-se `workspace-write` com rede liberada
  (`-c sandbox_workspace_write.network_access=true`). Áreas graváveis: a pasta do canal **mais** a pasta de entregas
  (`config.ENTREGAS`) e a pasta temporária do sistema (Chromium/ffmpeg), via `writable_roots`. *(Chamada minha.)*
  Instalações (`setup-kokoro`, `setup-piper`, `pip`) não ficam a cargo do agente: são feitas na instalação local (parte
  D) ou por um botão da página Setup, fora do sandbox. Se ainda assim o render do Starter não rodar no sandbox do
  Windows, o builder documenta o porquê; `danger-full-access` só como opção explícita nas preferências, nunca por
  padrão. O chat mostra uma linha fixa dizendo em que modo de permissão o Codex está.
- Prompt por agente: o Codex recebe o **mesmo conteúdo** do `_prompt()` e do `automation.AUTO_MSG`, com as frases que
  só valem para o Claude Code reescritas para o equivalente no Codex: "use a ferramenta Skill" vira "leia o SKILL.md";
  "run_in_background" vira "rode em primeiro plano; o turno pode levar minutos"; `"by": "claude"` vira
  `"by": "codex"`. *(Chamada minha: a comparação é justa quando as regras são as mesmas, não o texto literal.)*
  Comandos longos rodam dentro do turno; o chat mostra o comando como "em execução" até o item terminar (sem console
  de progresso no v1).
- Aprovação por comando (decisão do usuário: opção A): o Codex **não** tem a aprovação por comando que o Claude tem no
  modo Review nem a retenção de exclusões/`push` do `_auto_perm`. Aceito na v1. Os portões de etapa (roteiro, teste)
  valem igual. O chat mostra um aviso fixo ("ChatGPT (Codex) roda sem aprovação por comando") e a instalação local põe
  a pasta do canal sob git para desfazer estragos. `codex app-server` com aprovações reais fica para depois.
- Mensagens que chegam durante um turno (notas de Review, texto do usuário) entram numa fila e são enviadas no
  próximo `resume`.
- O agente usado fica salvo junto com o `session_id` por episódio, para que `restore()` nunca trate um id do Codex como
  conversa do Claude.
- Parar: mata o processo do turno atual.

### B. Escolha do agente

- Novo item em `PROVIDERS` (`providers.py`): `"codex": {"label": "ChatGPT (Codex)", "runtime": "codex", ...}`, sem chave
  (usa o login do Codex). Modelos sugeridos: o padrão do Codex (sem `-m`) mais nomes digitáveis.
- **Escolha por canal** (mecanismo existente) **e por episódio**: o seletor de modelo do chat ganha as opções do Codex,
  para que no mesmo canal um episódio rode em Claude e outro em ChatGPT. *(Chamada minha: comparar no mesmo canal, com o
  mesmo motor, é o que torna a comparação justa; criar dois canais duplicaria o motor.)* Trocar de agente no meio de uma
  conversa começa uma conversa nova do episódio (os históricos não são compatíveis), com aviso.
- Onde a sessão é criada (`routes.py`/`automation.py`), instancia `Codex` ou `Claude` conforme a escolha.
- `episode.json` ganha `"agent": {"runtime": "claude"|"codex", "model": "..."}` atualizado a cada turno.
- A página **Setup** verifica `codex` instalado e logado (`codex login status`) apenas quando algum canal/episódio usa
  Codex.

### C. Voz Kokoro (`examples/starter/engine/_engine/make.py` e `SKILL.md`)

- `python _engine/make.py setup-kokoro`: `pip install kokoro-onnx` e baixa o modelo e o arquivo de vozes para
  `_engine/voices/kokoro/`.
- `voice()`: `SS_TTS` explícito manda; sem ele, a ordem é Kokoro (se instalado) → Piper → SAPI.
- `SS_VOICE` escolhe a voz Kokoro (ex.: `am_michael`, `af_heart`); `SS_RATE` (-10..10) vira velocidade; `voices` lista
  as vozes Kokoro também.
- Tempos por palavra: rateio por letras, como o Piper (mesmo `word_starts`).
- `SKILL.md` do Starter passa a oferecer Kokoro como voz recomendada para inglês.
- Canais já instalados não recebem a mudança sozinhos: documentar como reinstalar o Starter ou copiar o `make.py`.

### D. Instalação local

- Rodar a partir deste clone com `start.cmd` (Python ≥ 3.12, `pywebview`, ffmpeg, Claude Code logado). Verificar com a
  página Setup e gerar um teste do Starter com Claude antes de mexer no código.
- O trabalho fica no branch `codex-kokoro` deste clone (já criado). Commits só quando o usuário pedir.

## Restrições

- Windows 11 é a plataforma principal; não quebrar macOS/Linux.
- Estilo do código do repositório (Python enxuto, mensagens nas três línguas via `config.L`).
- Os testes existentes (`test_*.py`) continuam passando; novos testes para a tradução de eventos do Codex (com JSONL
  gravado) e para a escolha de voz.

## Deixado para quem constrói

- Formato exato dos eventos `--json` do `codex exec` nesta versão (gravar uma sessão real e escrever o tradutor contra
  ela).
- Qual configuração de sandbox deixa o render do Starter funcionar no Windows.
- Nome do pacote e URLs exatas do modelo Kokoro (versão int8 vs. completa).
- Detalhes de UI do seletor (rótulos, ícone), desde que fique claro qual agente cada episódio usa.
