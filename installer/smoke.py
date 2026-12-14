"""Fresh-PC smoke test: the app as the installer ships it, in a temp folder, with an empty home folder.

Copies the tracked files (minus the author's own channel list, as the installer does), points USERPROFILE/HOME at an
empty folder so no skill, key or login of this PC leaks in, then runs check.py, every test_*.py and boots the server once.
Run: python installer/smoke.py    (needs ffmpeg on PATH; Claude does not have to be logged in)
The installer build runs it first and stops when it fails (installer/ShortsStudio.iss).
"""
import json, os, re, shutil, subprocess, sys, tempfile, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP = {"my_channels.py"}  # installer/ShortsStudio.iss Excludes: the author's series stay on the author's PC

BOOT = r"""
import json, threading, urllib.request
from http.server import ThreadingHTTPServer
import app
srv = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
get = lambda p: urllib.request.urlopen(f"http://127.0.0.1:{srv.server_port}{p}").read().decode()
assert all(f'id="{v}"' in get("/") for v in ("setup", "ideas", "simple")), "index.html without the new pages"
st = json.loads(get("/api/state")); assert st["channels"] == [], [c["id"] for c in st["channels"]]  # a new PC: no channels yet
s = json.loads(get("/api/setup")); assert {t["id"] for t in s["tools"]} == {"claude", "login", "ffmpeg", "ytdlp"} and s["channels"] == []
print("BOOT_OK", "setup ok" if s["ok"] else "setup page opens: " + ", ".join(t["id"] for t in s["tools"] if t["need"] and not t["ok"]))
"""


def main():
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
    with tempfile.TemporaryDirectory(prefix="ss_smoke_") as tmp:
        app_dir, home = os.path.join(tmp, "app"), os.path.join(tmp, "home")
        for d in ("Local", "Roaming"): os.makedirs(os.path.join(home, "AppData", d))  # a real profile has these: Edge (Starter 3D) will not start without them
        for f in files:
            if f in SKIP or f.startswith(("videos/", "docs/")): continue
            os.makedirs(os.path.dirname(os.path.join(app_dir, f)), exist_ok=True)
            shutil.copy2(os.path.join(ROOT, f), os.path.join(app_dir, f))
        env = {**os.environ, "USERPROFILE": home, "HOME": home, "SS_PORT": "0", "PYTHONDONTWRITEBYTECODE": "1"}
        for k in [k for k in env if k.endswith("_API_KEY")]: env.pop(k)  # keys of this PC are not on a new one
        tests = sorted(f for f in files if re.fullmatch(r"test_\w+\.py", f))  # every test at the top level, a new one included
        for step in (["check.py"], *([t] for t in tests), ["-c", BOOT]):
            p = subprocess.run([sys.executable, *step], cwd=app_dir, env=env, capture_output=True, text=True, errors="replace")
            out = (p.stdout + p.stderr).strip()
            print(f"--- {step[0]}: {'ok' if p.returncode == 0 else 'FAILED'}\n" + "\n".join(out.splitlines()[-4:]))
            if p.returncode: sys.exit(1)
    print("SMOKE_OK")


if __name__ == "__main__":
    main()
