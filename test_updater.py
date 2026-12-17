"""updater.py without the network: versions, the release link, when it may install by itself, a failed download.
Run: python test_updater.py"""
import os, tempfile, time
import config, system, updater

T = tempfile.mkdtemp(prefix="ss_upd_")
updater.TRIED = os.path.join(T, "update.json")

# the version: VERSION at the root, numbers only
assert updater.parse(updater.VERSION), updater.VERSION
assert updater.parse("v1.10.0") == (1, 10, 0) and updater.parse("<script>") is None and updater.parse("") is None
assert updater.newer("1.10.0", "1.9.3") == "1.10.0"
assert updater.newer("v2.0", "1.9.9") == "2.0"
assert updater.newer("1.4.1", "1.4.1") is None and updater.newer("1.2.9", "1.3.0") is None and updater.newer("x", "1.0") is None

# github.com/<repo>/releases/latest answers with a redirect to .../releases/tag/v<version>
assert updater.tag_of("https://github.com/BrunoAlm/VideoStudioShorts/releases/tag/v1.5.2") == "1.5.2"
assert updater.tag_of("https://github.com/BrunoAlm/VideoStudioShorts/releases") is None
assert updater.tag_of("https://github.com/x/y/releases/tag/nightly") is None

# check(): at most every CHECK_EVERY seconds; offline is an error in STATE, never raised
calls = []
def fake(v=None, err=None):
    def f(timeout=8):
        calls.append(1)
        if err: raise err
        return v
    updater.latest_release = f
fake(err=OSError("offline"))
updater.STATE.update(latest=None, checked=0, error=None, phase="idle")
updater.check(); assert updater.STATE["error"] == "offline" and len(calls) == 1
updater.check(); assert len(calls) == 1  # too soon
fake("99.0.0"); updater.check(force=True)
assert updater.STATE["latest"] == "99.0.0" and updater.STATE["error"] is None and len(calls) == 2

# only a Windows copy the setup installed updates itself
config.ROOT = T
system.PLATFORM = "linux"; assert not updater.can_install()
system.PLATFORM = "win32"; assert not updater.can_install()  # no uninstaller: not installed by the setup
open(os.path.join(T, "unins000.exe"), "wb").close(); assert updater.can_install()
os.makedirs(os.path.join(T, ".git")); assert not updater.can_install()  # a git checkout updates through git
os.rmdir(os.path.join(T, ".git"))

s = updater.status()
assert s["latest"] == "99.0.0" and s["auto"] and s["url"].endswith("/releases/tag/v99.0.0") and s["version"] == updater.VERSION
assert not updater.status(busy=True)["auto"]  # never cuts work in progress
updater.STATE["latest"] = updater.VERSION
assert updater.status()["latest"] is None and not updater.status()["auto"]
assert updater.install() == "Não há versão nova."
updater.STATE["latest"] = "99.0.0"

# a failed download: the footer says so, the app does not quit, and that version is not tried by itself again
quit_called = []
def bad(version, dest): raise OSError("404")
updater._download = bad
assert updater.install(quit_app=lambda: quit_called.append(1)) is None
for _ in range(50):
    if updater.STATE["phase"] != "downloading": break
    time.sleep(0.05)
assert updater.STATE["phase"] == "failed" and updater.STATE["error"] == "404" and not quit_called
assert not updater.status()["auto"]

# a good download: it records the try, runs the setup silently with /reopen=yes, then quits
started = []
updater.STATE["phase"] = "idle"
updater._download = lambda version, dest: open(dest, "wb").close()
updater.subprocess.Popen = lambda argv, **k: started.append(argv)
assert updater.install(quit_app=lambda: quit_called.append(1)) is None
for _ in range(100):  # the job waits 1.5 s so the page gets its answer
    if quit_called: break
    time.sleep(0.05)
assert quit_called and started and "/VERYSILENT" in started[0] and "/reopen=yes" in started[0], started
assert updater._tried()["version"] == "99.0.0"
updater.STATE["phase"] = "idle"
s = updater.status(); assert s["tried"] and not s["auto"]  # installed it and still old: no loop
print("updater ok")
