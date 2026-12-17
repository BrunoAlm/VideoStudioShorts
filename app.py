"""Video Studio: desktop shell over the video pipelines.

Run:  python app.py            (desktop window; or double-click start.cmd)
      python app.py --browser  (open in the default browser instead)

Each channel gets its own headless Claude Code session (`claude -p`, stream-json in and out)
on the user's own login. Every permission request goes to the UI; nothing runs unapproved.
Finished videos are gathered (hardlinked) into deliveries/<channel>/<slug>/.

One topic per file. This one is the HTTP server and the start; it is the only one that is run, and no other
module imports it (run as a script it is "__main__": an `import app` elsewhere would make a second copy).
  config.py      folders, the channels, prefs, API keys, the stages of an episode
  episodes.py    what an episode is on disk: stage, files, versions, deliveries, its YouTube post
  analytics.py   YouTube numbers and Claude's analysis of them
  channels.py    the channel list, new, delete, engine packs in and out, a channel's own commands
  automation.py  the queue of episodes and the mode of each channel (review, mixed, auto)
  sessions.py    Claude Code: one session per episode, its events, its transcripts, the plan limits
  routes.py      every HTTP path the UI calls, one function each (routes_brand.py: simple mode's)
  pcsetup.py     the Setup page: what this PC needs and the button for each missing piece
  editor.py      the Editor tab: timeline lanes, waveforms, notes on frames
  youtube.py     YouTube login, upload and numbers
  updater.py     the app's version (VERSION) and its update from the GitHub releases
Simple mode (business brands):
  brands.py      a brand, its kit and uploads, its videos
  strips.py      filmstrips and waveforms for the timelines (both editors)
  brandscan.py   the new-brand form's reading of a site or Instagram page
  project.py     a brand video's project.json: layers, edits, undo
  render.py      frames and the mp4 export of a project (Chromium + ffmpeg)
"""
import config, analytics, automation, sessions, routes, routes_brand, pcsetup, system
import urllib.request
import hmac, ipaddress, json, mimetypes, os, re, shutil, socket, subprocess, sys, threading, time, webbrowser
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import parse_qs, unquote, urlsplit

# ---------- HTTP ----------
class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k): super().__init__(*a, directory=config.UI, **k)
    def log_message(self, *a): pass
    def end_headers(self):  # the UI files revalidate, so a phone never keeps an old app.js
        if not self.path.startswith(("/api", "/file", "/thumb", "/entregas/", "/events")): self.send_header("Cache-Control", "no-cache")
        super().end_headers()
    def foreign(self):
        """A request another web page made: a cross-site fetch or form (CSRF), or a DNS-rebinding name in Host.
        Only top-level visits to the page and to the YouTube login's way back may come from another site."""
        site, path = self.headers.get("Sec-Fetch-Site", ""), self.path.partition("?")[0]
        if site in ("cross-site", "same-site") and not (self.command == "GET" and self.headers.get("Sec-Fetch-Mode") == "navigate" and path in ("/", "/yt/callback"))                 and not (self.command == "GET" and (routes_brand.media_key(path) or path == "/player/scene.js")):  # a sandboxed scene's own files and its bridge
            return True
        org = self.headers.get("Origin")
        if self.command != "GET" and org is not None and urlsplit(org).netloc != self.headers.get("Host", ""): return True
        host = urlsplit("//" + self.headers.get("Host", "")).hostname or ""
        try: ipaddress.ip_address(host); return False
        except ValueError: return host != "localhost" and ipaddress.ip_address(self.client_address[0]).is_loopback
    def parse_request(self):
        if not super().parse_request(): return False
        if self.foreign(): self.send_error(403); return False
        ip = ipaddress.ip_address(self.client_address[0])
        if ip.is_loopback: return True
        if config.REMOTE and ip in config.TAILNET:
            tok = config.REMOTE["token"].encode()
            cookie = dict(c.strip().partition("=")[::2] for c in self.headers.get("Cookie", "").split(";"))
            if hmac.compare_digest(cookie.get("ss_t", "").encode(), tok): return True
            if hmac.compare_digest(parse_qs(self.path.partition("?")[2]).get("t", [""])[0].encode(), tok):  # the link sent to the phone
                self.send_response(302); self.send_header("Location", "/"); self.send_header("Content-Length", "0")
                self.send_header("Set-Cookie", f"ss_t={config.REMOTE['token']}; Max-Age=31536000; Path=/; HttpOnly; SameSite=Lax")
                self.end_headers(); return False
        self.send_error(403); return False
    def guess_type(self, p):  # ui/*.js without a charset read as cp1252 in a plain browser ("—" showed as "â€”")
        t = super().guess_type(p)
        return t + "; charset=utf-8" if t.startswith("text/") else t

    def _json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def _file(self, path, scene=False):
        """Serve a delivery with Range support, so the video player can seek. scene: a brand video's own file for the
        player. Its HTML runs sandboxed with scripts on (an opaque origin, no reach into the app), and the other files
        answer that origin ("null") so the scene's module imports and WebGL textures load."""
        size = os.path.getsize(path)
        start, end, rng = 0, size - 1, self.headers.get("Range", "")
        if rng.startswith("bytes="):
            a, _, b = rng[6:].partition("-")
            start = int(a) if a else size - int(b)
            end = min(int(b), size - 1) if a and b else size - 1
            end = min(end, start + (4 << 20) - 1)  # short answers keep the browser's 6 connections free for /events
            self.send_response(206); self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        kind = mimetypes.guess_type(path)[0] or ("text/plain" if path.endswith((".md", ".txt", ".py")) else "application/octet-stream")
        self.send_header("Content-Type", kind + ("; charset=utf-8" if kind.startswith("text/") else ""))
        self.send_header("X-Content-Type-Options", "nosniff")
        if scene: self.send_header("Access-Control-Allow-Origin", "null")
        if not kind.startswith(("video/", "audio/", "image/")) or "svg" in kind:
            self.send_header("Content-Security-Policy", "sandbox allow-scripts" if scene else "sandbox")
        self.send_header("Accept-Ranges", "bytes"); self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        try:
            with open(path, "rb") as f:
                f.seek(start); left = end - start + 1
                while left > 0 and (chunk := f.read(min(1 << 20, left))):
                    self.wfile.write(chunk); left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError): pass
        return routes.SENT

    def _reply(self, r):
        """Send what a route answered: see routes.py."""
        if r is not routes.SENT: self._json(*r) if isinstance(r, tuple) else self._json(r)

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path in routes.GET: return self._reply(routes.GET[path](self, {k: v[0] for k, v in parse_qs(query).items()}))
        if path.startswith("/entregas/"):
            real = os.path.realpath(os.path.join(config.ENTREGAS, unquote(path[len("/entregas/"):])))
            if real.startswith(os.path.realpath(config.ENTREGAS) + os.sep) and os.path.isfile(real): return self._file(real)
            return self._json({"error": "not found"}, 404)
        if path.startswith("/media/"):  # a brand video's own files, for the player: /media/<key>/<brand>/<video>/<path in the video>
            real = routes_brand.media_key(path) and routes_brand.media_path(unquote(path).split("/", 3)[3])
            return self._file(real, scene=True) if real else self._json({"error": "not found"}, 404)
        return super().do_GET()  # the UI's own files

    def do_POST(self):
        if self.path.split("?")[0] == "/api/engine_import": return self._reply(routes.post_engine_import(self))
        if self.path.split("?")[0] == "/api/brand/upload": return self._reply(routes_brand.post_brand_upload(self))
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        c = config.CH.get(body.get("ch"))
        if self.path in routes.POST: return self._reply(routes.POST[self.path](self, body, c))
        s = sessions.conv(body.get("ch"), body.get("ep") or "new")
        if not s: return self._json({"error": "unknown channel or episode"}, 400)
        if self.path not in routes.SESSION: return self._json({"error": "not found"}, 404)
        r = routes.SESSION[self.path](body, s)
        self._reply({"ok": True} if r is None else r)


def remote_setup():
    """`python app.py --remote`: makes remote.json once and prints the phone link."""
    import secrets
    if not os.path.exists(config.REMOTE_FILE):
        with open(config.REMOTE_FILE, "w", encoding="utf-8") as f:
            json.dump({"token": secrets.token_urlsafe(24), "ntfy": "ss-" + secrets.token_hex(8)}, f)
    with open(config.REMOTE_FILE, encoding="utf-8") as f: r = json.load(f)
    ts = shutil.which("tailscale") or r"C:\Program Files\Tailscale\tailscale.exe"
    try: ip = subprocess.run([ts, "ip", "-4"], capture_output=True, text=True, timeout=10).stdout.split()[0]
    except (OSError, IndexError, subprocess.SubprocessError): ip = "<IP do Tailscale>"
    print(f"Link do celular: http://{ip}:{config.PORT}/?t={r['token']}")
    print(f"Avisos de temperatura: app ntfy, assinar o topico {r['ntfy']}")


def temp_alarm(topic):
    """While the phone link is on: ntfy alert when the CPU (LibreHardwareMonitor :8085) or GPU runs hot, and after
    60 s critical it stops local Blender, like ~/.claude/tools/tempwatch.ps1 (a farm chunk is freed and re-rendered)."""
    hot, last = 0, 0.0
    while True:
        time.sleep(15)
        cpu = gpu = 0.0
        try:
            j = urllib.request.urlopen("http://localhost:8085/data.json", timeout=3).read().decode("utf-8", "replace")
            if m := re.search(r'"Text":"CPU Package","Min":"[^"]*","Value":"([\d.,]+)[^"]*","Max"[^}]*?"Type":"Temperature"', j): cpu = float(m[1].replace(",", "."))
        except (OSError, ValueError): pass
        try: gpu = float(subprocess.run(["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10,
                                        creationflags=system.NOWIN).stdout.split()[0])
        except (OSError, IndexError, ValueError, subprocess.SubprocessError): pass
        hot = hot + 1 if cpu >= 97 or gpu >= 90 else 0
        if hot >= 4:
            system.kill_process("blender")
            config.ntfy(topic, f"CRITICO: CPU {cpu:.0f} °C, GPU {gpu:.0f} °C. Parei o Blender deste PC."); hot = 0
        elif (cpu >= 88 or gpu >= 83) and time.time() - last >= 600:
            config.ntfy(topic, f"PC quente: CPU {cpu:.0f} °C, GPU {gpu:.0f} °C."); last = time.time()


def just_updated():
    """The self-update ran in the last 3 minutes (updater.py writes logs/update.json when it starts the setup)."""
    try:
        with open(os.path.join(config.LOGS, "update.json"), encoding="utf-8") as f: return time.time() - json.load(f).get("at", 0) < 180
    except (OSError, ValueError, AttributeError): return False


def main():
    threading.Thread(target=automation.queue_loop, daemon=True).start()
    if any(c.get("kind") == "brand" for c in config.CHANNELS): routes_brand.music_pack()
    os.makedirs(config.ENTREGAS, exist_ok=True)
    pcsetup.fresh_path()
    if "--remote" in sys.argv: return remote_setup()
    class Srv(ThreadingHTTPServer):
        allow_reuse_address = False  # on Windows SO_REUSEADDR let a second server share the port and the window showed it
    try:
        # Windows lets a 127.0.0.1 bind sit on top of a running copy's 0.0.0.0 one, so ask the port first.
        # Just after an update the old copy may still be closing: wait for it a little before saying it is open.
        until = time.time() + (20 if just_updated() else 0)
        while True:
            try: socket.create_connection(("127.0.0.1", config.PORT), 0.5).close()
            except (ConnectionError, TimeoutError): break
            if time.time() >= until: raise OSError("port in use")
            time.sleep(0.5)
        srv = Srv(("0.0.0.0" if config.REMOTE else "127.0.0.1", config.PORT), Handler)
    except OSError:
        system.alert("Video Studio", config.L(f"O Video Studio já está aberto, ou outro programa usa a porta {config.PORT}. Feche-o e abra o Video Studio de novo.",
                                              f"Video Studio is already open, or another program uses port {config.PORT}. Close it and open Video Studio again.",
                                              f"Video Studio ya está abierto, o otro programa usa el puerto {config.PORT}. Ciérralo y abre Video Studio de nuevo."))
        sys.exit(1)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    threading.Thread(target=analytics.an_auto_loop, daemon=True).start()
    if config.REMOTE and config.REMOTE.get("ntfy"): threading.Thread(target=temp_alarm, args=(config.REMOTE["ntfy"],), daemon=True).start()
    url = f"http://127.0.0.1:{config.PORT}/"
    try: import webview
    except ImportError: webview = None  # its install failed: the browser still shows the app, instead of nothing at all
    if "--browser" in sys.argv or not webview:
        webbrowser.open(url); print("Video Studio:", url, "(Ctrl+C)")
        threading.Event().wait()
    else:
        if system.PLATFORM == "win32":  # own taskbar group, so Windows shows the app icon instead of Python's
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("GabrielVigioli.ShortsStudio")
        webview.create_window("Video Studio", url, width=1560, height=940, min_size=(1100, 680),
                              background_color="#181b22", text_select=True)
        # not private: localStorage (open tabs, last channel and page) survives closing the app
        try: webview.start(icon=os.path.join(config.UI, "icon.ico"), private_mode=False, storage_path=os.path.join(config.LOGS, "webview"))
        except Exception as e:  # Linux without a Qt/GTK web view: the browser shows the app instead of nothing at all
            print("app window:", e, file=sys.stderr); webbrowser.open(url); print("Video Studio:", url, "(Ctrl+C)")
            threading.Event().wait()


if __name__ == "__main__":
    main()
