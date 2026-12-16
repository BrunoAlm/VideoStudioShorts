"""Starter 3D engine: a narrated Short with real-time 3D scenes (three.js), captions and a free voice.

  python _engine/make.py <stage> <episode folder>      (run from the channel root)

Stages, in order: voices (list the voices), setup-kokoro / setup-piper (optional better voices), voice, stills, test, final, deliver, clean.
Also: frame <episode> <seconds>.

The script is <episode>/script_v*.md (the newest one) with three sections:
  ## TITLE         one line
  ## DESCRIPTION   the YouTube description
  ## BEATS         numbered lines, one per beat: "1. Right now you are moving at 1,670 km/h."
The pictures come from <episode>/scenes.json, one 3D scene per beat number (a beat without one gets a title card):
  {"1": {"preset": "globe", "pin": [-23.5, -46.6], "label": "You are here"},
   "2": {"preset": "globe", "axis": true, "view": "wide"},
   "3": {"preset": "orbit", "count": [0, 107000], "suffix": " km/h"},
   "4": {"preset": "objects", "items": [{"shape": "box", "color": "#ff8a3d", "pos": [0, 0.5, 0], "label": "1 kg"}]}}
Presets live in _engine/scene.html (P.globe, P.orbit, P.objects, P.title); add new ones there.
Rendering opens scene.html in Microsoft Edge without a window (Playwright) and pipes every frame to ffmpeg.

Outputs follow the Video Studio layout: out/vo.wav, out/stills/*.png, out/test_v*.mp4, out/final_v*.mp4,
entrega/<episode>.mp4 + ENTREGA.txt, and out/timeline.json (beats, words, shots, stills) for the app's Review timeline.
Every test/final video also gets a sidecar out/<same name>.json: that render's timeline plus "script", "stills" and "checks".
The voice is Windows' own speech (SAPI): free, offline, exact word times. Set SS_VOICE to a name from `voices` and SS_RATE (-10..10).
Better voices: `setup-kokoro` installs Kokoro (the most natural, English) and `setup-piper` installs Piper, both into _engine/voices/.
With no SS_TTS the voice is Kokoro if set up, else Piper if it has a model, else SAPI; SS_TTS=kokoro, piper or sapi forces one.
With Kokoro, SS_VOICE names a Kokoro voice (am_michael, the default, af_heart...); with Piper, a model file stem.
Needs: ffmpeg, Microsoft Edge, and `pip install playwright` (it drives the Edge already on Windows; no browser download).
"""
import array, functools, glob, http.server, json, os, re, shutil, subprocess, sys, threading, urllib.request, wave

W, H, FPS = 1080, 1920, 30
GAP, TAIL = 0.15, 0.6  # silence after each beat, and after the last one
HERE = os.path.dirname(os.path.abspath(__file__))
# YouTube Shorts safe zone on 1080x1920 (the like/comment buttons cover x > 880 below y 720): shaded on tests and stills
BLOCKED = [(0, 0, W, 240), (0, 1540, W, H - 1540), (0, 240, 60, 1300), (960, 240, W - 960, 1300), (880, 720, 80, 820)]
CAP_WORD, CAP_LINE = 12, 26  # caption check: longest word that fits the safe width, longest caption chunk (characters)
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
VOICES = os.path.join(HERE, "voices")  # Piper models (.onnx + .onnx.json)
KOKORO = os.path.join(VOICES, "kokoro")  # Kokoro model + voices (a subfolder, so piper_model never picks it)
KOKORO_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
KOKORO_FILES = ("kokoro-v1.0.int8.onnx", "voices-v1.0.bin")
UA = {"User-Agent": "ShortsStudio-starter3d/1.0"}
PRESETS = {"globe", "orbit", "objects", "title"}


def ff(*args, cwd=None):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True, cwd=cwd, creationflags=NOWIN)


def script(ep):
    files = sorted(glob.glob(os.path.join(ep, "script_v*.md")), key=lambda f: int(re.search(r"_v(\d+)", f).group(1)))
    if not files: sys.exit("no script_v*.md in " + ep)
    txt = open(files[-1], encoding="utf-8").read()
    sec = lambda name: (re.search(rf"^## {name}[^\n]*\n(.*?)(?=^## |\Z)", txt, re.M | re.S) or [None, ""])[1].strip()
    lines = [m.group(1).strip() for m in re.finditer(r"^\s*\d+[.)]\s+(.+)$", sec("BEATS"), re.M)]
    if not lines: sys.exit("the script has no numbered lines under ## BEATS")
    beats = [re.sub(r"\s*\{[^}]*\}\s*", " ", l).strip() for l in lines]  # a {note} is never spoken or captioned
    return sec("TITLE"), sec("DESCRIPTION"), beats


def scenes(ep):
    try: return json.load(open(os.path.join(ep, "scenes.json"), encoding="utf-8"))
    except FileNotFoundError: return {}
    except ValueError as e: sys.exit(f"scenes.json is not valid JSON: {e}")


def sapi(jobs):
    """Speak each {"text", "wav"} with Windows SAPI; each job gets "ev": its word events [[char position, seconds], ...]."""
    job = os.path.join(os.path.dirname(jobs[0]["wav"]), "jobs.json")
    json.dump(jobs, open(job, "w", encoding="utf-8"))
    ps = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
          "if ($env:SS_VOICE) { $s.SelectVoice($env:SS_VOICE) }; $s.Rate = [int]$env:SS_RATE; $ev = New-Object System.Collections.ArrayList; "
          "$s.add_SpeakProgress({ param($o, $e) [void]$ev.Add(@($e.CharacterPosition, [math]::Round($e.AudioPosition.TotalSeconds, 3))) }); "
          "foreach ($j in (Get-Content -Raw -Encoding UTF8 $env:SS_JOB | ConvertFrom-Json)) { $ev.Clear(); $s.SetOutputToWaveFile($j.wav); "
          "$s.Speak($j.text); $s.SetOutputToNull(); ConvertTo-Json -Compress -InputObject @($ev) | Set-Content -Encoding UTF8 ($j.wav + '.json') }")
    env = {**os.environ, "SS_JOB": job, "SS_RATE": os.environ.get("SS_RATE", "1")}
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True, env=env, creationflags=NOWIN)
    os.remove(job)
    for j in jobs:
        try: ev = json.load(open(j["wav"] + ".json", encoding="utf-8-sig"))
        except (OSError, ValueError): ev = []
        j["ev"] = [ev] if ev and not isinstance(ev[0], list) else ev  # a single event comes back unwrapped


def piper_model():
    names = sorted(glob.glob(os.path.join(VOICES, "*.onnx")))
    pick = [m for m in names if os.path.basename(m)[:-5] == os.environ.get("SS_VOICE")]
    return (pick or names or [None])[0]


def piper(jobs, model):
    """Speak each job with Piper. It has no word events, so word times fall back to letter weights."""
    try: from piper import PiperVoice
    except ImportError: sys.exit("Piper is not installed: run  python _engine/make.py setup-piper")
    v = PiperVoice.load(model)
    for j in jobs:
        with wave.open(j["wav"], "wb") as w: v.synthesize_wav(j["text"], w)
        j["ev"] = []


def kokoro_ready():
    if not all(os.path.isfile(os.path.join(KOKORO, f)) for f in KOKORO_FILES): return False
    try: import kokoro_onnx; return True
    except ImportError: return False


def tts_choice(want, kokoro_ok, model, platform):
    """"sapi", "piper" or "kokoro": SS_TTS when set, else Kokoro, Piper, SAPI (off Windows "piper", which installs itself)."""
    if want == "sapi" and platform != "win32": return "piper"  # SAPI is Windows only
    if want == "kokoro" and not kokoro_ok: sys.exit("Kokoro is not set up: run  python _engine/make.py setup-kokoro")
    if want in ("sapi", "piper", "kokoro"): return want
    return "kokoro" if kokoro_ok else "piper" if model or platform != "win32" else "sapi"


def kokoro_voice(name, available):
    if name in available: return name
    if name: print(f"no Kokoro voice {name!r} (see  python _engine/make.py voices): using am_michael")
    return "am_michael"


def kokoro_speed(rate):
    """SS_RATE (-10..10, as for SAPI) as a Kokoro speed: 5% a step, 0.5..1.5."""
    return 1.0 if rate is None else round(min(max(1 + int(rate) * 0.05, 0.5), 1.5), 2)


def kokoro(jobs):
    """Speak each job with Kokoro, 16-bit mono. Like Piper it has no word events: word times fall back to letter weights."""
    from kokoro_onnx import Kokoro
    k = Kokoro(*(os.path.join(KOKORO, f) for f in KOKORO_FILES))
    name, speed = kokoro_voice(os.environ.get("SS_VOICE"), k.get_voices()), kokoro_speed(os.environ.get("SS_RATE"))
    for j in jobs:
        audio, rate = k.create(j["text"], voice=name, speed=speed, lang="en-us")
        with wave.open(j["wav"], "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
            w.writeframes((audio.clip(-1, 1) * 32767).astype("<i2").tobytes())
        j["ev"] = []


def word_starts(text, ev, speech):
    """Start second of every word of text: measured from SAPI events when there are any, else spread by letter count."""
    words = [(m.start(), m.group()) for m in re.finditer(r"\S+", text)]
    if not ev:
        weight = [len(w) + 2 for _, w in words]; at = 0.0; ts = []
        for k in weight: ts.append(at); at += speech * k / sum(weight)
        return ts
    ts = []
    for k, (p, _) in enumerate(words):
        q = words[k + 1][0] if k + 1 < len(words) else 1 << 30
        hit = [t for c, t in ev if p <= c < q]
        ts.append(min(max(min(hit) if hit else 0, ts[-1] if ts else 0), speech))  # monotonic, inside the speech
    return ts


def trim(pcm, p, ev):
    """Cut the silence the voice leaves around a beat (SAPI ends every one with about 0.7 s), so GAP is the real pause.
    Returns the sound and its word events, moved by what was cut at the start."""
    if p.sampwidth != 2: return pcm, ev
    a = array.array("h", pcm); step = p.nchannels * (p.framerate // 200)  # 5 ms
    loud = [i for i in range(0, len(a), step) if max(map(abs, a[i:i + step])) > 300]  # about -40 dB
    if not loud: return pcm, ev
    lo, hi = max(loud[0] - 4 * step, 0), min(loud[-1] + 12 * step, len(a))  # keep 20 ms before and 60 ms after
    return a[lo:hi].tobytes(), [[c, max(t - lo / p.nchannels / p.framerate, 0)] for c, t in ev]


def loud(src, dst, target=-14.0):
    """dst = src at YouTube's loudness (-14 LUFS), peaks under -1.5 dB so the AAC encode stays under -1.
    SAPI and Piper speak at about -20 LUFS with peaks already at 0 dB, so plain gain (or ffmpeg's loudnorm, which stopped
    at -17.6) is not enough: a compressor evens the voice, a limiter holds the peaks, and the gain is found by measuring,
    because the limiter takes part of it back."""
    gain = 0.0
    for _ in range(4):
        chain = (f"aresample=48000,acompressor=threshold=-24dB:ratio=4:attack=2:release=60,volume={gain:.2f}dB,"
                 "alimiter=limit=0.84:level=false:attack=2:release=40,ebur128")
        r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-y", "-i", src, "-af", chain, "-c:a", "pcm_s16le", dst],
                           capture_output=True, text=True, errors="replace", creationflags=NOWIN)
        got = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
        if r.returncode or not got: sys.exit("ffmpeg failed on the voice track: " + r.stderr[-300:])
        if abs(target - float(got[-1])) < 0.3: break
        gain += target - float(got[-1])


def voice(ep):
    """out/vo.wav and out/timeline.json from the newest script."""
    _, _, beats = script(ep)
    out = os.path.join(ep, "out"); tmp = os.path.join(out, "beats")
    os.makedirs(tmp, exist_ok=True)
    jobs = [{"text": t, "wav": os.path.join(tmp, f"{i + 1:02}.wav")} for i, t in enumerate(beats)]
    want = os.environ.get("SS_TTS", "")
    model = None if want in ("sapi", "kokoro") else piper_model()
    tts = tts_choice(want, kokoro_ready() if want in ("", "kokoro") else False, model, sys.platform)
    if tts == "piper" and not model and sys.platform != "win32":  # SAPI is Windows only: macOS and Linux speak with Piper, installed on first use
        setup_piper(); model = piper_model()
    if tts == "piper" and not model: sys.exit("no Piper model in _engine/voices: run  python _engine/make.py setup-piper")
    if tts == "kokoro": kokoro(jobs)
    elif tts == "piper": piper(jobs, model)
    else: sapi(jobs)
    tl, t, frames, params = {"beats": [], "words": [], "shots": [], "sfx": [], "beds": []}, 0.0, [], None
    for i, (text, j) in enumerate(zip(beats, jobs)):
        with wave.open(j["wav"]) as w:
            params = params or w.getparams()
            # SAPI counts its word times as if the file were 16 kHz: in a 22 kHz file they run 38% late (measured on the
            # David and Zira voices at 16, 22 and 44 kHz), so the last captions of a beat came after their words
            pcm, ev = trim(w.readframes(w.getnframes()), w.getparams(), [[c, s * 16000 / w.getframerate()] for c, s in j["ev"]])
            speech = len(pcm) / (w.getsampwidth() * w.getnchannels() * w.getframerate())
        pad = GAP if i < len(beats) - 1 else TAIL
        seg = round((speech + pad) * FPS) / FPS  # whole frames, so picture and sound cut together
        frames.append(pcm + b"\0" * (round((seg - speech) * params.framerate) * params.sampwidth * params.nchannels))
        tl["beats"].append({"n": i + 1, "text": text, "t0": t, "t1": t + speech})
        words, ts = text.split(), word_starts(text, ev, speech)
        for w, t0, t1 in zip(words, ts, ts[1:] + [speech]):  # a word ends where the next one starts
            tl["words"].append({"w": w, "t0": round(t + t0, 3), "t1": round(t + t1, 3), "beat": i + 1})
        tl["shots"].append({"id": f"b{i + 1:02}", "set": "", "beat": i + 1, "t0": t, "t1": t + seg})
        t += seg
    tl["duration"] = t
    with wave.open(os.path.join(tmp, "vo.wav"), "wb") as w:
        w.setparams(params); w.writeframes(b"".join(frames))
    loud(os.path.join(tmp, "vo.wav"), os.path.join(out, "vo.wav"))
    json.dump(tl, open(os.path.join(out, "timeline.json"), "w", encoding="utf-8"), indent=1)
    shutil.rmtree(tmp)
    print(f"voice: {len(beats)} beats, {t:.1f} s -> out/vo.wav")


def chunks(tl):
    """Caption chunks of one to three words: (upper-case text, start, end)."""
    for b in tl["beats"]:
        ws = [w for w in tl["words"] if w["beat"] == b["n"]]
        chunks, cur = [], []
        for w in ws:
            cur.append(w)
            if len(cur) == 3 or re.search(r"[.,!?;:]$", w["w"]): chunks.append(cur); cur = []
        if cur: chunks.append(cur)
        for c, nxt in zip(chunks, chunks[1:] + [None]):
            end = nxt[0]["t0"] if nxt else b["t1"] + 0.1
            yield " ".join(w["w"] for w in c).upper(), c[0]["t0"], end


def timeline(ep):
    try: return json.load(open(os.path.join(ep, "out", "timeline.json"), encoding="utf-8"))
    except OSError: sys.exit("no out/timeline.json: run the voice stage first")


def checks(ep, tl):
    """Problems cheap to detect: beats without a scene, unknown presets, captions too wide or long."""
    found, sc = [], scenes(ep)
    for s in tl["shots"]:
        spec = sc.get(str(s["beat"]))
        if not spec: found.append({"t": round(s["t0"], 2), "t1": round(s["t1"], 2), "kind": "no-scene", "text": f"beat {s['beat']} has no scene in scenes.json (title card)"})
        elif spec.get("preset") not in PRESETS: found.append({"t": round(s["t0"], 2), "t1": round(s["t1"], 2), "kind": "bad-preset", "text": f"beat {s['beat']}: unknown preset {spec.get('preset')!r}"})
    for text, t0, t1 in chunks(tl):
        if max(len(w) for w in text.split()) > CAP_WORD: kind, msg = "caption-wide", f"a word may not fit the safe width: {text}"
        elif len(text) > CAP_LINE: kind, msg = "caption-long", f"caption wraps to extra lines ({len(text)} characters): {text}"
        else: continue
        found.append({"t": round(t0, 2), "t1": round(t1, 2), "kind": kind, "text": msg})
    return found


def scene_data(ep, tl, overlay):
    sc = scenes(ep)
    for s in tl["shots"]:
        spec = sc.get(str(s["beat"])) or {}
        s["set"] = spec.get("preset", "title")
        words = re.findall(r"[A-Za-z0-9,']+", tl["beats"][s["beat"] - 1]["text"])
        s["key"] = max(words, key=len).upper() if words else ""  # the title card shows the beat's longest word
    return {"shots": tl["shots"], "scenes": sc, "caps": list(chunks(tl)), "overlay": overlay, "blocked": BLOCKED}


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass


def frames(data, times, scale, kind="jpeg"):
    """Yield one encoded frame per time: scene.html in a windowless Edge, served from _engine over localhost."""
    try: from playwright.sync_api import sync_playwright
    except ImportError: sys.exit("Playwright is missing: run  python -m pip install playwright")
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=HERE))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(channel="msedge", args=["--ignore-gpu-blocklist", "--enable-gpu-rasterization", "--use-angle=d3d11"]) if sys.platform == "win32" else p.chromium.launch()  # off Windows: Playwright's own chromium
            pg = b.new_page(viewport={"width": W, "height": H}, device_scale_factor=scale)
            errors = []; pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.goto(f"http://127.0.0.1:{srv.server_port}/scene.html")
            try: pg.wait_for_function("window.ready === true", timeout=20000)
            except Exception: sys.exit("scene.html did not load: " + "; ".join(errors))
            pg.evaluate("d => init(d)", data)
            for t in times:
                pg.evaluate("t => show(t)", t)
                if errors: sys.exit("scene error: " + errors[0])
                yield pg.screenshot(type=kind, **({"quality": 92} if kind == "jpeg" else {}))
            b.close()
    finally:
        srv.shutdown()


def duration_of(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path], capture_output=True, text=True, creationflags=NOWIN)
    return round(float(r.stdout.strip()), 3)


def render(ep, dst, scale, overlay):
    """The whole video: frames from scene.html piped into ffmpeg with the voice, then the sidecar json."""
    out = os.path.join(ep, "out"); tl = timeline(ep)
    data = scene_data(ep, tl, overlay)
    n = round(tl["duration"] * FPS)
    sz = f"{round(W * scale / 2) * 2}:{round(H * scale / 2) * 2}"
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", str(FPS), "-i", "-",
                            "-i", os.path.join(out, "vo.wav"), "-vf", f"scale={sz}:flags=lanczos,format=yuv420p", "-c:v", "libx264",
                            "-preset", "veryfast" if scale < 1 else "medium", "-crf", "18", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                            "-t", f"{tl['duration']:.3f}", "-movflags", "+faststart", dst], stdin=subprocess.PIPE, creationflags=NOWIN)
    for k, jpg in enumerate(frames(data, [i / FPS for i in range(n)], scale)):
        enc.stdin.write(jpg)
        if k % (FPS * 5) == 0: print(f"  frame {k}/{n}", flush=True)
    enc.stdin.close()
    if enc.wait(): sys.exit("ffmpeg failed")
    json.dump(tl, open(os.path.join(out, "timeline.json"), "w", encoding="utf-8"), indent=1)  # shots now name their preset
    files = sorted(glob.glob(os.path.join(ep, "script_v*.md")), key=lambda f: int(re.search(r"_v(\d+)", f).group(1)))
    side = {**tl, "duration": duration_of(dst), "script": os.path.basename(files[-1]), "stills": tl.get("stills", []), "checks": checks(ep, tl)}
    json.dump(side, open(os.path.splitext(dst)[0] + ".json", "w", encoding="utf-8"), indent=1)
    return dst


def get(url, headers=None):
    return urllib.request.urlopen(urllib.request.Request(url, headers={**UA, **(headers or {})}), timeout=60).read()


def setup_piper(name="en_US-lessac-medium"):
    """pip install piper-tts and download one voice into _engine/voices/ (about 60 MB)."""
    subprocess.run([sys.executable, "-m", "pip", "install", "piper-tts"], check=True)
    lang, speaker, quality = name.split("-")
    base = f"https://huggingface.co/rhasspy/piper-voices/resolve/main/{lang.split('_')[0]}/{lang}/{speaker}/{quality}/{name}"
    os.makedirs(VOICES, exist_ok=True)
    for ext in (".onnx", ".onnx.json"):
        open(os.path.join(VOICES, name + ext), "wb").write(get(base + ext + "?download=true"))
    print("piper voice ready:", name)


def setup_kokoro():
    """pip install kokoro-onnx and download its model (int8) and voices into _engine/voices/kokoro/ (about 120 MB)."""
    subprocess.run([sys.executable, "-m", "pip", "install", "kokoro-onnx"], check=True)
    os.makedirs(KOKORO, exist_ok=True)
    for f in KOKORO_FILES:
        dst = os.path.join(KOKORO, f)
        if os.path.isfile(dst) and os.path.getsize(dst) > 1000000: continue
        open(dst + ".part", "wb").write(get(KOKORO_URL + f)); os.replace(dst + ".part", dst)  # never a half file under the real name
    print("kokoro ready: voice am_michael (SS_VOICE picks another, see  python _engine/make.py voices)")


def next_name(folder, stem):
    n = 1 + max([int(m.group(1)) for f in glob.glob(os.path.join(folder, stem + "_v*.mp4")) if (m := re.search(r"_v(\d+)\.mp4$", f))] + [0])
    return os.path.join(folder, f"{stem}_v{n}.mp4")


def stills(ep):
    """One still per beat (its midpoint), half size, safe zone shaded."""
    out = os.path.join(ep, "out"); st = os.path.join(out, "stills"); tl = timeline(ep)
    shutil.rmtree(st, ignore_errors=True); os.makedirs(st)
    ts = [round((b["t0"] + b["t1"]) / 2, 3) for b in tl["beats"]]
    tl["stills"] = []
    for b, s, t, png in zip(tl["beats"], tl["shots"], ts, frames(scene_data(ep, tl, True), ts, 0.5, "png")):
        open(os.path.join(st, f"{b['n']:02}.png"), "wb").write(png)
        tl["stills"].append({"file": f"stills/{b['n']:02}.png", "shot": s["id"], "t": t})
    json.dump(tl, open(os.path.join(out, "timeline.json"), "w", encoding="utf-8"), indent=1)
    print(f"stills: {len(ts)} in out/stills (shaded = outside the safe zone)")


def frame(ep, t):
    """One full-quality frame at t seconds -> out/stills/frame_<t>.png (same scene code as the video)."""
    tl = timeline(ep)
    if not 0 <= t < tl["duration"]: sys.exit(f"t={t} is outside the video (0 to {tl['duration']:.2f} s)")
    st = os.path.join(ep, "out", "stills"); os.makedirs(st, exist_ok=True)
    dst = os.path.join(st, "frame_" + f"{t:.2f}".replace(".", "_") + ".png")
    open(dst, "wb").write(next(frames(scene_data(ep, tl, False), [t], 1, "png")))
    print(dst)


def deliver(ep):
    title, desc, _ = script(ep)
    finals = sorted(glob.glob(os.path.join(ep, "out", "final_v*.mp4")), key=os.path.getmtime)
    if not finals: sys.exit("no final yet")
    e = os.path.join(ep, "entrega"); os.makedirs(e, exist_ok=True)
    dst = os.path.join(e, os.path.basename(os.path.normpath(ep)) + ".mp4")
    if os.path.exists(dst): dst = next_name(e, os.path.basename(os.path.normpath(ep)))
    shutil.copy2(finals[-1], dst)
    open(os.path.join(e, "ENTREGA.txt"), "w", encoding="utf-8").write(f"## TITLE\n{title}\n\n## DESCRIPTION\n{desc}\n")
    print("delivered:", dst)


def clean(ep):
    out = os.path.join(ep, "out")
    finals = sorted(glob.glob(os.path.join(out, "final_v*.mp4")), key=os.path.getmtime)
    for f in glob.glob(os.path.join(out, "test_v*.mp4")) + finals[:-1] + glob.glob(os.path.join(out, "_*")):
        for g in (f, os.path.splitext(f)[0] + ".json"):  # a video's sidecar goes with it
            if os.path.exists(g): os.remove(g); print("removed", g)
    shutil.rmtree(os.path.join(out, "stills"), ignore_errors=True)


def main():
    stage, ep = (sys.argv[1:] + [None, None])[:2]
    if stage == "voices":
        ps = ("Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).GetInstalledVoices() | "
              "ForEach-Object { $_.VoiceInfo.Name + ' (' + $_.VoiceInfo.Culture + ')' }")
        if sys.platform == "win32": subprocess.run(["powershell", "-NoProfile", "-Command", ps])
        if kokoro_ready():
            from kokoro_onnx import Kokoro
            print("Kokoro voices:", ", ".join(Kokoro(*(os.path.join(KOKORO, f) for f in KOKORO_FILES)).get_voices()))
        else: print("Kokoro voices: none (run setup-kokoro)")
        return print("Piper models:", ", ".join(os.path.basename(m)[:-5] for m in glob.glob(os.path.join(VOICES, "*.onnx"))) or "none (run setup-piper)")
    if stage == "setup-piper": return setup_piper(*sys.argv[2:3])
    if stage == "setup-kokoro": return setup_kokoro()
    if stage == "frame":
        try: t = float(sys.argv[3])
        except (IndexError, ValueError): sys.exit("usage: make.py frame <episode> <seconds>")
        if not ep or not os.path.isdir(ep): sys.exit("no such episode folder: " + str(ep))
        return frame(os.path.abspath(ep), t)
    if stage not in ("voice", "stills", "test", "final", "deliver", "clean") or not ep or not os.path.isdir(ep):
        sys.exit(__doc__)
    ep = os.path.abspath(ep)
    out = os.path.join(ep, "out"); os.makedirs(out, exist_ok=True)
    if stage == "voice": voice(ep)
    elif stage == "stills": stills(ep)
    elif stage == "test": print("test:", render(ep, next_name(out, "test"), 0.5, True))
    elif stage == "final": print("final:", render(ep, next_name(out, "final"), 1, False))
    elif stage == "deliver": deliver(ep)
    else: clean(ep)


if __name__ == "__main__":
    main()
