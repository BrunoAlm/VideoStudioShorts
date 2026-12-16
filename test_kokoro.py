"""Starter engine's voice choice and Kokoro helpers (examples/starter/engine/_engine/make.py), no model needed. python test_kokoro.py"""
import importlib.util, os
spec = importlib.util.spec_from_file_location("starter_make", os.path.join(os.path.dirname(os.path.abspath(__file__)), "examples", "starter", "engine", "_engine", "make.py"))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
assert m.tts_choice("", True, "x.onnx", "win32") == "kokoro"
assert m.tts_choice("", False, "x.onnx", "win32") == "piper"
assert m.tts_choice("", False, None, "win32") == "sapi"
assert m.tts_choice("sapi", True, "x.onnx", "win32") == "sapi"
assert m.tts_choice("piper", True, "x.onnx", "win32") == "piper"
assert m.tts_choice("kokoro", True, None, "linux") == "kokoro"
assert m.tts_choice("sapi", False, None, "darwin") == "piper"  # as before: SAPI is Windows only
assert m.tts_choice("", False, None, "linux") == "piper" and m.tts_choice("", False, None, "darwin") == "piper"  # off Windows: Piper installs itself
try: m.tts_choice("kokoro", False, "x.onnx", "win32"); assert False
except SystemExit as e: assert "setup-kokoro" in str(e)
assert m.kokoro_voice("Microsoft David Desktop", ["am_michael", "af_heart"]) == "am_michael"  # a SAPI name left in SS_VOICE
assert m.kokoro_voice("af_heart", ["am_michael", "af_heart"]) == "af_heart"
assert m.kokoro_voice(None, ["am_michael", "af_heart"]) == "am_michael"
assert m.kokoro_speed(None) == 1.0 and m.kokoro_speed("2") == 1.1 and m.kokoro_speed("-20") == 0.5
assert m.kokoro_speed("10") == 1.5 and m.kokoro_speed("-10") == 0.5 and m.kokoro_speed("1") == 1.05
assert m.KOKORO == os.path.join(m.VOICES, "kokoro")  # a subfolder: piper_model() globs voices/*.onnx only, so Kokoro is never taken for Piper
print("KOKORO_OK")
