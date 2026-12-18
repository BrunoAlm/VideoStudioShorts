"""Which model service a channel's Claude Code sessions talk to: the user's Claude login (default), DeepSeek, ChatGPT,
Gemini or OpenRouter. Claude Code speaks only the Anthropic API: ChatGPT and Gemini reach it through OpenRouter's
Anthropic-compatible endpoint, with an OpenRouter key (OpenAI and Google offer no such endpoint of their own).

The non-Claude ones go through their Anthropic-compatible endpoints, set only in that session's environment (never in
os.environ), so a DeepSeek key never routes another channel's Claude login. Choices: logs/providers.json, {ch: {provider, model}}.
"""
import config
import json, os, re

PROVIDERS = {
    "claude": {"label": "Claude", "base_url": "", "key": "", "experimental": False,
               "models": ["opus", "sonnet", "haiku", "claude-fable-5-2"], "names": {"claude-fable-5-2": "Fable"}},
    # api-docs.deepseek.com/guides/anthropic_api: deepseek-v4-pro and deepseek-flash; unknown non-claude names get a 400
    "deepseek": {"label": "DeepSeek", "base_url": "https://api.deepseek.com/anthropic", "key": "DEEPSEEK_API_KEY", "experimental": True,
                 "models": ["deepseek-v4-pro", "deepseek-flash"]},
    # no /v1: Claude Code appends /v1/messages itself. Any OpenRouter id may be typed; these are suggestions.
    "openrouter": {"label": "OpenRouter", "base_url": "https://openrouter.ai/api", "key": "OPENROUTER_API_KEY", "experimental": True,
                   "models": ["openai/gpt-5.5", "google/gemini-3.1-pro-preview"], "free": True},
    # the same OpenRouter route under the names people know; any id of that maker may be typed
    "chatgpt": {"label": "ChatGPT", "base_url": "https://openrouter.ai/api", "key": "OPENROUTER_API_KEY", "experimental": True,
                "models": ["openai/gpt-5.5"], "prefix": "openai/"},
    "gemini": {"label": "Gemini", "base_url": "https://openrouter.ai/api", "key": "OPENROUTER_API_KEY", "experimental": True,
               "models": ["google/gemini-3.1-pro-preview"], "prefix": "google/"},
    # the Codex CLI (own ChatGPT login, no key, no Anthropic route): a different runtime, not a route for Claude Code
    "codex": {"label": "ChatGPT (Codex)", "runtime": "codex", "base_url": "", "key": "", "experimental": True,
              "models": ["default"], "free": True},
}
KEYS = {p["key"] for p in PROVIDERS.values() if p["key"]}
MODEL_ID = re.compile(r"[\w.\-/:\[\]]{1,100}")
ROUTE = ("ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN")
# every model slot Claude Code picks from (subagents, "haiku" helpers): all on the chosen model, or they would ask the
# endpoint for a Claude model it bills differently or does not have
SLOTS = ("ANTHROPIC_DEFAULT_OPUS_MODEL", "ANTHROPIC_DEFAULT_SONNET_MODEL", "ANTHROPIC_DEFAULT_HAIKU_MODEL", "CLAUDE_CODE_SUBAGENT_MODEL")


def _file(): return os.path.join(config.LOGS, "providers.json")


def _load():
    try:
        with open(_file(), encoding="utf-8") as f: m = json.load(f)
    except (OSError, ValueError): return {}
    return m if isinstance(m, dict) else {}


def get(ch_id):
    p = (_load().get(ch_id) or {}).get("provider")
    return p if p in PROVIDERS else "claude"


def model(ch_id):
    """The model chosen with the provider; None for claude (the chat's own model select rules there)."""
    return None if get(ch_id) == "claude" else _load()[ch_id].get("model") or PROVIDERS[get(ch_id)]["models"][0]


def runtime(ch_id):
    """Which agent CLI runs the channel's chats: "claude" or "codex"."""
    return PROVIDERS[get(ch_id)].get("runtime", "claude")


def set(ch_id, provider, model=None):
    if provider not in PROVIDERS: raise ValueError("unknown provider")
    P = PROVIDERS[provider]
    if provider == "claude": model = None
    elif not model: model = P["models"][0]
    elif not MODEL_ID.fullmatch(str(model)) or (model not in P["models"] and not P.get("free")
                                                 and not (P.get("prefix") and str(model).startswith(P["prefix"]))): raise ValueError("unknown model")
    m = _load()
    if provider == "claude": m.pop(ch_id, None)
    else: m[ch_id] = {"provider": provider, "model": model}
    os.makedirs(config.LOGS, exist_ok=True)
    with open(_file() + ".tmp", "w", encoding="utf-8") as f: json.dump(m, f, indent=1)
    os.replace(_file() + ".tmp", _file())
    return {"provider": provider, "model": model, "experimental": P["experimental"]}


def env(ch_id, base, rt=None):
    """A copy of base for one session of runtime rt (default: the channel's). Provider keys are dropped from every
    session (a key only reaches its own provider, as the auth token). A claude channel keeps the user's own routing (a company proxy), unless it points at
    one of the providers here: then the Claude login would go to DeepSeek or OpenRouter, so it is dropped.
    A Codex session has its own ChatGPT login: no key, no Anthropic route or model slots, whatever the channel's provider."""
    e = {k: v for k, v in base.items() if k not in KEYS}
    if (rt or runtime(ch_id)) == "codex": return {k: v for k, v in e.items() if not k.startswith("ANTHROPIC_") and k not in SLOTS}
    p = get(ch_id) if runtime(ch_id) == "claude" else "claude"  # a Claude chat on a codex channel: the user's own Claude
    if p == "claude":
        ours = {P["base_url"].rstrip("/") for P in PROVIDERS.values() if P.get("base_url")}
        return {k: v for k, v in e.items() if k not in ROUTE} if (e.get("ANTHROPIC_BASE_URL") or "").rstrip("/") in ours else e
    e = {k: v for k, v in e.items() if k not in ROUTE}
    P = PROVIDERS[p]
    key = base.get(P["key"]) or config.load_keys().get(P["key"])
    if not key: raise RuntimeError(config.L(f"Falta a chave {P['key']}. Sem ela, a conversa não começa.",
                                            f"The {P['key']} key is missing. Without it the conversation cannot start.",
                                            f"Falta la clave {P['key']}. Sin ella, la conversación no empieza."))
    m = model(ch_id)
    return e | {"ANTHROPIC_BASE_URL": P["base_url"], "ANTHROPIC_AUTH_TOKEN": key,
                "ANTHROPIC_API_KEY": ""} | {s: m for s in SLOTS}  # "" and not unset: else Claude Code tries its own login


def channel_settings():
    return {c: {**v, "experimental": PROVIDERS[v["provider"]]["experimental"]} for c, v in _load().items() if v.get("provider") in PROVIDERS}


def state():
    """For the page: the providers, each channel's choice and which keys are set. Never a key's value."""
    have = config.load_keys()
    return {"providers": {i: {k: v for k, v in P.items() if k != "base_url"} | {"key_set": bool(P["key"] and (have.get(P["key"]) or os.environ.get(P["key"])))}
                          for i, P in PROVIDERS.items()},
            "channels": channel_settings()}
