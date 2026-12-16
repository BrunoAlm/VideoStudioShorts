"""Self-check for providers.py (which model service each channel's sessions use).  Run: python test_providers.py"""
import json, os, tempfile
import config, providers

config.LOGS = tempfile.mkdtemp(prefix="ss_prov_")
config.KEYS = os.path.join(config.LOGS, "keys.json")  # never the user's keys
before = dict(os.environ)

assert providers.get("a") == "claude" and providers.model("a") is None
assert providers.set("a", "deepseek", None) == {"provider": "deepseek", "model": "deepseek-v4-pro", "experimental": True}
providers.set("b", "claude", "opus")
BASE = {"PATH": "x", "DEEPSEEK_API_KEY": "sk-ds", "OPENROUTER_API_KEY": "sk-or", "ANTHROPIC_API_KEY": "sk-ant",
        "ANTHROPIC_BASE_URL": "https://stray.example", "ANTHROPIC_AUTH_TOKEN": "stray"}
a = providers.env("a", BASE)
assert a["ANTHROPIC_BASE_URL"] == "https://api.deepseek.com/anthropic" and a["ANTHROPIC_AUTH_TOKEN"] == "sk-ds" and a["ANTHROPIC_API_KEY"] == ""
assert a["ANTHROPIC_DEFAULT_HAIKU_MODEL"] == "deepseek-v4-pro" and a["PATH"] == "x"
assert "OPENROUTER_API_KEY" not in a and "DEEPSEEK_API_KEY" not in a  # a key only reaches its own provider, as the token
b = providers.env("b", BASE)  # a Claude channel keeps the user's own proxy, never gets a provider key
assert b["ANTHROPIC_BASE_URL"] == "https://stray.example" and not {"DEEPSEEK_API_KEY", "OPENROUTER_API_KEY"} & set(b) and b["ANTHROPIC_API_KEY"] == "sk-ant"
b = providers.env("b", BASE | {"ANTHROPIC_BASE_URL": "https://api.deepseek.com/anthropic/"})  # pointed at a provider: the login never goes there
assert not {"ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN"} & set(b)
assert dict(os.environ) == before and BASE["ANTHROPIC_BASE_URL"] == "https://stray.example"  # nothing mutated

providers.set("c", "openrouter", "openai/gpt-5.5")
try: providers.env("c", {"PATH": "x"}); raise AssertionError("no key")
except RuntimeError as e: assert "OPENROUTER_API_KEY" in str(e)
assert providers.set("g", "gemini", None)["model"] == "google/gemini-3.1-pro-preview"
assert providers.set("g", "chatgpt", "openai/gpt-5.5-mini")["model"] == "openai/gpt-5.5-mini"  # any id of that maker
for bad in (("a", "grok", None), ("a", "deepseek", "gpt-4"), ("a", "openrouter", "x y; rm"), ("a", "chatgpt", "google/gemini-3.1-pro-preview")):
    try: providers.set(*bad); raise AssertionError(bad)
    except ValueError: pass
assert providers.get("a") == "deepseek"  # a refused set changes nothing

with open(config.KEYS, "w") as f: json.dump({"DEEPSEEK_API_KEY": "sk-secret-value"}, f)
st = providers.state()
assert "sk-secret-value" not in json.dumps(st) and st["providers"]["deepseek"]["key_set"] is True
assert st["channels"]["a"] == {"provider": "deepseek", "model": "deepseek-v4-pro", "experimental": True} and "b" not in st["channels"]
assert "Fable" in json.dumps(st) and not os.path.exists(os.path.join(config.LOGS, "providers.json.tmp"))

providers.set("a", "claude")
assert providers.get("a") == "claude" and "a" not in providers.state()["channels"]
providers.set("c1", "codex")
assert providers.get("c1") == "codex" and providers.runtime("c1") == "codex" and providers.model("c1") == "default"
assert providers.runtime("nunca_visto") == "claude"
e = providers.env("c1", {"PATH": "x", "OPENROUTER_API_KEY": "k", "ANTHROPIC_BASE_URL": "u"})
assert e == {"PATH": "x"}  # nenhuma chave nem rota Anthropic vaza para o codex
providers.set("c1", "codex", "gpt-5.5")  # free: qualquer id
assert providers.model("c1") == "gpt-5.5"
print("PROVIDERS_OK")
