"""Send to phone: serve one file on the LAN for a few minutes, behind a random token, so a phone on the same Wi-Fi
can download it from a QR code. Off until the user clicks; one share at a time; nothing else on the PC is reachable."""
import hmac, mimetypes, os, secrets, socket, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, unquote

_lock = threading.RLock()  # start holds it across stop(): two clicks never leave two servers up
_srv = _timer = None


def lan_ip():
    """The address other devices on the network reach this PC at; a UDP connect sends nothing."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80)); return s.getsockname()[0]
    except OSError: return "127.0.0.1"


def _handler(path, token):
    name = os.path.basename(path)

    class H(BaseHTTPRequestHandler):
        timeout = 30  # a stalled phone or a slow-reading client frees its thread
        def log_message(self, *a): pass  # the token is in the request line: keep it out of the console

        def do_GET(self):
            parts = self.path.split("?")[0].split("/")
            if len(parts) != 3 or parts[0] or unquote(parts[2]) != name: return self.send_error(404)
            if not hmac.compare_digest(parts[1].encode(), token.encode()): return self.send_error(403)
            try: f = open(path, "rb")
            except OSError: return self.send_error(404)
            with f:
                self.send_response(200)
                self.send_header("Content-Type", mimetypes.guess_type(name)[0] or "application/octet-stream")
                self.send_header("Content-Length", str(os.fstat(f.fileno()).st_size))
                self.send_header("Content-Disposition", "inline; filename*=UTF-8''" + quote(name))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                try:
                    while chunk := f.read(1 << 16): self.wfile.write(chunk)
                except OSError: pass  # the phone closed the connection

    return H


def start(path, minutes=15):
    """Share one file for `minutes`, replacing any earlier share. Returns {"url", "until"} (until: epoch seconds)."""
    if not os.path.isfile(path): raise ValueError("Arquivo não encontrado.")
    global _srv, _timer
    with _lock:
        stop()
        token = secrets.token_urlsafe(16)  # 128 bits: the URL is the only key
        srv = ThreadingHTTPServer(("0.0.0.0", 0), _handler(os.path.abspath(path), token))
        srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        timer = threading.Timer(minutes * 60, stop, [srv]); timer.daemon = True; timer.start()
        _srv, _timer = srv, timer
    return {"url": f"http://{lan_ip()}:{srv.server_port}/{token}/{quote(os.path.basename(path))}", "until": time.time() + minutes * 60}


def stop(only=None):
    """End the current share, if any (the timer passes its own server: a late timer never ends a newer share)."""
    global _srv, _timer
    with _lock:
        if only is not None and only is not _srv: return
        srv, timer, _srv, _timer = _srv, _timer, None, None
    if timer: timer.cancel()
    if srv: srv.shutdown(); srv.server_close()
