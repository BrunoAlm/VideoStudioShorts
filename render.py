"""Export a layered project (project.py) to mp4: the player page frame by frame in headless Chromium, audio mixed by
ffmpeg at -14 LUFS, never overwriting an earlier export.

CLI (a brand's Claude runs frame, music, voices and voice on its own; see sessions.brand_allows):
  python render.py frame <video folder> <t> [t ...]       PNG frames in out/frames/
  python render.py export <video folder> [--scale 0.5]
  python render.py music <video folder> <words>           tracks a business may post: the library, then CC0 Freesound
  python render.py music <video folder> --use <path or freesound:<id>>   copy one into media/: prints its src and credit
  python render.py voices                                 the ElevenLabs voices of the account
  python render.py voice <video folder> [voice id] [model] narrate voice.txt once: media/voz_<n>.mp3 + media/words.json
                                                          (no id: the brand's own voice, set in Editar marca)
  python render.py cutout <video folder> <image>          the subject of a brand photo on a clear background: media/<name>_recorte.png
"""
import hashlib, http.server, json, os, re, subprocess, sys, threading
from functools import partial
from urllib.parse import unquote

import episodes, project

HERE = os.path.dirname(os.path.abspath(__file__))
PLAYER = os.path.join(HERE, "ui", "player")
LOCK = threading.Lock()  # one export at a time: Chromium and ffmpeg both load the CPU and this PC runs hot
NOWIN = 0x08000000 if sys.platform == "win32" else 0
LUFS, PEAK = -14, -1


# ---------- a local server for the player page and the project's media ----------
class _Files(http.server.SimpleHTTPRequestHandler):
    """/player/* from ui/player, /media/* from the project folder (inside it only), with Range for video seeks."""
    def __init__(self, *a, folder, **k):
        self.folder = folder
        super().__init__(*a, directory=PLAYER, **k)

    def log_message(self, *a): pass

    def do_GET(self):
        if self.headers.get("Host") != f"127.0.0.1:{self.server.server_address[1]}": return self.send_error(403)  # DNS rebinding
        path = unquote(self.path.split("?")[0])
        if path.startswith("/player/"): self.path = path[len("/player"):]; return super().do_GET()
        real = project.inside(self.folder, path[len("/media/"):]) if path.startswith("/media/") else None
        if not real or not os.path.isfile(real) or episodes.SECRET.search(os.path.basename(real)): return self.send_error(404)
        size = os.path.getsize(real)
        start, end = 0, size - 1
        m = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if m and (m.group(1) or m.group(2)):
            start = int(m.group(1)) if m.group(1) else max(0, size - int(m.group(2)))
            end = min(int(m.group(2)), size - 1) if m.group(1) and m.group(2) else size - 1
            if start > end: return self.send_error(416)
            self.send_response(206); self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else: self.send_response(200)
        self.send_header("Content-Type", self.guess_type(real)); self.send_header("Accept-Ranges", "bytes")
        self.send_header("Access-Control-Allow-Origin", "null")  # the sandboxed scene's imports and textures, as in app.py
        if real.lower().endswith((".html", ".htm", ".svg")): self.send_header("Content-Security-Policy", "sandbox allow-scripts")
        self.send_header("Content-Length", str(end - start + 1)); self.end_headers()
        try:
            with open(real, "rb") as f:
                f.seek(start); left = end - start + 1
                while left > 0 and (chunk := f.read(min(1 << 20, left))): self.wfile.write(chunk); left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError): pass


def serve(folder):
    """(server, base url) on 127.0.0.1, a free port; call server.shutdown() when done."""
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), partial(_Files, folder=folder))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


# ---------- helpers ----------
def _run(args, timeout=1800, **k):
    """ffmpeg/ffprobe without a console; a stuck filter graph is killed instead of hanging the export."""
    return subprocess.run(args, capture_output=True, creationflags=NOWIN, timeout=timeout, **k)


def has_audio(path):
    r = _run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", path], text=True)
    return bool(r.stdout.strip())


def next_name(out, name):
    """out/<name>_v<n>.mp4 with n one past the highest that exists."""
    ns = [int(m.group(1)) for f in os.listdir(out) if (m := re.match(re.escape(name) + r"_v(\d+)\.mp4$", f))] if os.path.isdir(out) else []
    return os.path.join(out, f"{name}_v{max(ns, default=0) + 1}.mp4")


def proxies(folder, p, progress):
    """{clip id: media url} of all-intra copies of each video clip (from its in point, at the frame size), so the
    player's per-frame seeks land on the exact frame quickly. Cached by source, cut and size."""
    W, H = p["size"]
    cache = os.path.join(folder, "out", ".cache")
    out = {}
    for c in project.clips(p).values():
        if c["type"] != "video" or c.get("hidden"): continue
        src = project.inside(folder, c["src"])
        key = hashlib.sha1(f"{src}|{os.path.getmtime(src)}|{c.get('in', 0)}|{c['dur']}|{W}x{H}".encode()).hexdigest()[:16]
        dst = os.path.join(cache, key + ".mp4")
        if not os.path.exists(dst):
            os.makedirs(cache, exist_ok=True)
            progress({"stage": "proxy", "clip": c["id"]})
            r = _run(["ffmpeg", "-v", "error", "-y", "-ss", str(c.get("in", 0)), "-t", str(c["dur"] + 0.5), "-i", src, "-an",
                      "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase:force_divisible_by=2", "-c:v", "libx264", "-preset", "veryfast",
                      "-crf", "16", "-g", "1", "-pix_fmt", "yuv420p", dst + ".tmp.mp4"])
            if r.returncode: raise RuntimeError(f"proxy {c['id']}: {r.stderr.decode(errors='replace')[-300:]}")
            os.replace(dst + ".tmp.mp4", dst)
        out[c["id"]] = "/media/out/.cache/" + key + ".mp4"
    return out


def _browser(pw):
    return pw.chromium.launch(channel="msedge") if sys.platform == "win32" else pw.chromium.launch()


def _open(pw, base, p, scale, prox):
    W, H = p["size"]
    browser = _browser(pw)
    page = browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=scale)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base + "/player/player.html")
    page.evaluate("([p, o]) => init(p, o)", [p, {"base": "/media/", "export": True, "proxy": prox}])
    if errors: raise RuntimeError("player: " + errors[0])
    return browser, page


# ---------- audio ----------
def audio_graph(folder, p):
    """(ffmpeg input args, filter_complex, output label) mixing every audible clip, or None when silent."""
    ins, parts, labels = [], [], []
    for c in project.clips(p).values():
        if c.get("hidden") or c["type"] not in ("audio", "video") or not c.get("src"): continue
        vol = c.get("volume", 1 if c["type"] == "audio" else 0)
        src = project.inside(folder, c["src"])
        if vol <= 0 or not has_audio(src): continue
        i = len(ins) // 2
        ins += ["-i", src]
        a, b = c.get("fade", [0, 0]) if c["type"] == "audio" else [0.05, 0.05]
        f = [f"atrim=start={c.get('in', 0)}:duration={c['dur']}", "asetpts=PTS-STARTPTS", "aresample=48000",
             "aformat=channel_layouts=stereo", f"volume={vol}"]
        if a: f.append(f"afade=t=in:d={a}")
        if b: f.append(f"afade=t=out:st={max(0, c['dur'] - b)}:d={b}")
        ms = int(c["at"] * 1000)
        f.append(f"adelay={ms}|{ms}")
        parts.append(f"[{i}:a]{','.join(f)}[a{i}]"); labels.append(f"[a{i}]")
    if not labels: return None
    parts.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0,apad[mix]")
    return ins, ";".join(parts), "[mix]"


def mix(folder, p, dst):
    """The soundtrack as wav, at LUFS / PEAK. Two loudnorm passes: one pass guesses wrong on a short video."""
    d = str(p["duration"])
    g = audio_graph(folder, p)
    if g is None:
        r = _run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", d, "-c:a", "pcm_s16le", dst])
        if r.returncode: raise RuntimeError("audio: " + r.stderr.decode(errors="replace")[-400:])
        return
    ins, graph, label = g
    # measure, then one fixed gain and a peak limiter: loudnorm alone misses by 2 LU on a short video
    r = _run(["ffmpeg", "-hide_banner", "-nostats", *ins, "-filter_complex", f"{graph};{label}ebur128[m]",
              "-map", "[m]", "-t", d, "-f", "null", "-"])  # apad is endless: -t ends it
    got = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr.decode(errors="replace"))
    gain = min(40.0, LUFS - float(got[-1])) if got and float(got[-1]) > -70 else 0.0
    r = _run(["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex",
              f"{graph};{label}volume={gain:.2f}dB,alimiter=limit={10 ** (PEAK / 20):.4f}:level=disabled,aresample=48000[out]",
              "-map", "[out]", "-t", d, "-c:a", "pcm_s16le", dst])
    if r.returncode: raise RuntimeError("audio: " + r.stderr.decode(errors="replace")[-400:])


# ---------- export ----------
def frame(folder, times, scale=0.5):
    """PNG frames at the given times in out/frames/, for checking a project without exporting it."""
    p, errors = project.load(folder)
    p = project.playable(p)
    out = os.path.join(folder, "out", "frames")
    os.makedirs(out, exist_ok=True)
    from playwright.sync_api import sync_playwright
    srv, base = serve(folder)
    paths = []
    try:
        with sync_playwright() as pw:
            browser, page = _open(pw, base, p, scale, proxies(folder, p, lambda m: None))
            for t in times:
                page.evaluate("t => show(t)", t)
                path = os.path.join(out, f"frame_{t:06.2f}.png")
                page.screenshot(path=path); paths.append(path)
            browser.close()
    finally: srv.shutdown()
    return {"frames": paths, "errors": errors}


def export(folder, scale=1.0, name="video", progress=print):
    """Render the project to out/<name>_v<n>.mp4. Returns {"mp4", "json", "credits", "dur"}."""
    with LOCK:
        p, errors = project.load(folder)
        p = project.playable(p)
        if p["duration"] <= 0: raise ValueError("o vídeo está vazio")
        out = os.path.join(folder, "out"); os.makedirs(out, exist_ok=True)
        dst = next_name(out, name)
        tmp_v, tmp_a = dst + ".video.mp4", dst + ".audio.wav"
        fps, n = p["fps"], max(1, round(p["duration"] * p["fps"]))
        W, H = (round(x * scale / 2) * 2 for x in p["size"])
        from playwright.sync_api import sync_playwright
        srv, base = serve(folder)
        try:
            prox = proxies(folder, p, progress)
            enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "image2pipe", "-framerate", str(fps), "-c:v", "mjpeg", "-i", "-",
                                    "-vf", f"scale={W}:{H}", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                                    "-movflags", "+faststart", tmp_v], stdin=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NOWIN)
            try:
                with sync_playwright() as pw:
                    browser, page = _open(pw, base, p, scale, prox)
                    for i in range(n):
                        page.evaluate("t => show(t)", i / fps)
                        enc.stdin.write(page.screenshot(type="jpeg", quality=93))
                        if i % 15 == 0: progress({"stage": "frames", "frame": i, "of": n})
                    browser.close()
            finally:  # a dead ffmpeg must not hide the first error behind a broken pipe
                try: enc.stdin.close()
                except OSError: pass
                err = enc.stderr.read(); enc.wait()
            if enc.returncode: raise RuntimeError("video: " + err.decode(errors="replace")[-400:])
            progress({"stage": "audio"})
            mix(folder, p, tmp_a)
            r = _run(["ffmpeg", "-v", "error", "-y", "-i", tmp_v, "-i", tmp_a, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                      "-shortest", "-movflags", "+faststart", dst])
            if r.returncode: raise RuntimeError("mux: " + r.stderr.decode(errors="replace")[-400:])
        finally:
            srv.shutdown()
            for f in (tmp_v, tmp_a):
                if os.path.exists(f): os.remove(f)
        credits = list(p["credits"]) + [c["credit"] for c in project.clips(p).values() if c.get("credit") and not c.get("hidden")]
        credits = list(dict.fromkeys(credits))
        try:
            import library
            credits += [c for c in library.credits([project.inside(folder, c["src"]) for c in project.clips(p).values() if c["type"] == "audio" and c.get("src")]) if c not in credits]
        except ImportError: pass
        cred = os.path.splitext(dst)[0] + "_credits.txt"
        if credits:
            with open(cred, "w", encoding="utf-8") as f: f.write("\n".join(credits) + "\n")
        side = os.path.splitext(dst)[0] + ".json"
        with open(side, "w", encoding="utf-8") as f:
            json.dump({"project": hashlib.sha1(json.dumps(p, sort_keys=True).encode()).hexdigest()[:12], "dur": p["duration"],
                       "size": [W, H], "fps": fps, "warnings": errors, "credits": credits}, f, ensure_ascii=False, indent=1)
        progress({"stage": "done", "mp4": dst})
        return {"mp4": dst, "json": side, "credits": cred if credits else None, "dur": p["duration"]}


def main(argv):
    if not argv or argv[0] not in ("frame", "export", "music", "voices", "voice", "cutout") or len(argv) < 2 and argv[0] != "voices":
        print(__doc__); return 2
    if argv[0] in ("music", "voices", "voice", "cutout"): return brand_tool(argv)
    folder = os.path.abspath(argv[1])
    if argv[0] == "frame":
        r = frame(folder, [float(t) for t in argv[2:]] or [0.5])
        for e in r["errors"]: print("AVISO:", e)
        print("\n".join(r["frames"]))
    else:
        scale = float(argv[argv.index("--scale") + 1]) if "--scale" in argv else 1.0
        r = export(folder, scale, progress=lambda m: print("@progress " + json.dumps(m), flush=True))
        print(r["mp4"])
    return 0


def brand_tool(argv):
    import brands, library  # the app's modules: only these commands need them
    sys.stdout.reconfigure(encoding="utf-8")  # Claude reads it: accents must survive the Windows console code page
    try:
        if argv[0] == "voices": out = brands.voices()
        else:
            folder = os.path.abspath(argv[1])
            if not os.path.isfile(os.path.join(folder, "brief.json")): raise ValueError("Não é a pasta de um vídeo: " + folder)
            if argv[0] == "voice":
                vid = argv[2] if len(argv) > 2 else (brands._read(os.path.join(os.path.dirname(folder), brands.KIT, "brand.json"), {}).get("voice") or {}).get("id")
                if not vid: raise ValueError("A marca ainda não tem voz: escolha uma em render.py voices e passe o id.")
                out = brands.voice(folder, vid, *argv[3:4])
            elif argv[0] == "cutout": out = {"src": brands.cutout(folder, " ".join(argv[2:]))}
            elif "--use" in argv:
                path = " ".join(argv[argv.index("--use") + 1:])
                if path.startswith("freesound:"):  # downloaded into the library first, with its CC0 credit
                    path = library.freesound_get({"id": int(path[10:])}, os.environ.get("FREESOUND_API_KEY"), kind="music")["path"]
                out = dict(zip(("src", "credit"), brands.copy_music(folder, path)))
            else:
                q = " ".join(argv[2:])
                out = [{k: x.get(k) for k in ("path", "name", "dur", "license", "credit", "tags")} for x in library.search(q, "music", 20, only_cleared=True)]
                if len(out) < 5 and os.environ.get("FREESOUND_API_KEY"):
                    out += [{"path": f"freesound:{x['id']}", **{k: x[k] for k in ("name", "dur", "license", "tags")}}
                            for x in library.freesound(q + " music", os.environ["FREESOUND_API_KEY"])[:15]]
                if not out:  # the free pack may not be here yet: fetch it, then any cleared track beats none
                    library.music_pack(need=4)  # a minute or two; the app fetches the rest in the background
                    out = [{k: x.get(k) for k in ("path", "name", "dur", "license", "credit", "tags")}
                           for x in library.search(q, "music", 20, only_cleared=True) or library.search("", "music", 30, only_cleared=True)]
                if not out: raise ValueError("Nenhuma música na biblioteca (sem internet?). Peça ao dono um arquivo de música.")
    except (ValueError, OSError, TypeError, KeyError) as e: print("ERRO:", e); return 1
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
