"""Send to phone: the one-file share server, on this PC only (127.0.0.1 instead of the LAN address).
Run: python test_share.py"""
import os, shutil, tempfile, time, urllib.error, urllib.request
from urllib.parse import urlsplit
import share

T = tempfile.mkdtemp(prefix="ss_share_")
F = os.path.join(T, "vídeo final.mp4")
with open(F, "wb") as f: f.write(b"\x00mp4 bytes" * 100)
open(os.path.join(T, "secret.txt"), "w").close()


def get(path):
    try:
        with urllib.request.urlopen(BASE + path, timeout=10) as r: return r.status, r.read(), r.headers
    except urllib.error.HTTPError as e: return e.code, b"", e.headers


s = share.start(F, minutes=1)
u = urlsplit(s["url"]); BASE = f"http://127.0.0.1:{u.port}"
token, name = u.path.split("/")[1:]
assert len(token) >= 21 and 50 < s["until"] - time.time() <= 60, s

code, body, h = get(u.path)
assert code == 200 and body == open(F, "rb").read(), code
assert h["Content-Type"] == "video/mp4" and h["Content-Length"] == str(len(body)) and h["Content-Disposition"].startswith("inline"), dict(h)
assert get(f"/{token[:-1]}{'A' if token[-1] != 'A' else 'B'}/{name}")[0] == 403  # wrong token
for other in (f"/{token}/secret.txt", f"/{token}/..%2Fsecret.txt", "/", f"/{token}", f"/{token}/{name}/x", "/x/y/z"):
    assert get(other)[0] == 404, other


def dead(url):
    """True when the URL no longer serves the file: connection refused, or a 403/404 if the port was reused."""
    try:
        with urllib.request.urlopen(url, timeout=3): return False
    except (urllib.error.URLError, OSError): return True


s2 = share.start(F)  # a new share replaces the first: the old URL is dead
assert dead(s["url"].replace(u.hostname, "127.0.0.1", 1))
u2 = s2["url"].replace(urlsplit(s2["url"]).hostname, "127.0.0.1", 1)
assert not dead(u2)
share.stop()
assert dead(u2)  # after stop: refused
share.stop()  # stopping twice is fine

try: share.start(os.path.join(T, "missing.mp4"))
except ValueError: pass
else: raise AssertionError("shared a missing file")

shutil.rmtree(T, ignore_errors=True)
print("test_share OK")
