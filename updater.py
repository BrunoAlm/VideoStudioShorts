"""The app's version, and its update from the GitHub releases of the fork.

VERSION (a file next to this one) is the one place the version lives: the installer (ShortsStudio.iss) reads it too,
and a release is tagged v<VERSION> with VideoStudioSetup.exe attached.

github.com/<repo>/releases/latest redirects to .../releases/tag/v<version>, so the redirect target is all we need
(no API, no rate limit), like LocalClip's desktop app. On Windows, in a copy the setup installed, the update downloads
that release's VideoStudioSetup.exe, runs it silently with /reopen=yes and quits: the setup ends what is left of the app
(its Claude and Codex sessions too), copies the new files, installs what changed, and only then opens the app again. Anywhere else (macOS, Linux, a git checkout)
the footer only says a new version exists and links to it.
"""
import atexit, json, os, re, subprocess, sys, tempfile, threading, time, urllib.error, urllib.request
import config, system

REPO = "BrunoAlm/VideoStudioShorts"
RELEASES = f"https://github.com/{REPO}/releases"
SETUP_NAME = "VideoStudioSetup.exe"
CHECK_EVERY = 30 * 60  # seconds between two looks at GitHub while the app is open
TRIED = os.path.join(config.LOGS, "update.json")  # {"version": the last one it tried to install, "at": time}


def _read_version():
    try:
        with open(os.path.join(config.ROOT, "VERSION"), encoding="utf-8") as f: return f.read().strip() or "0.0.0"
    except OSError: return "0.0.0"


VERSION = _read_version()
STATE = {"latest": None, "checked": 0.0, "error": None, "phase": "idle"}  # phase: idle, downloading, installing, failed
LOCK = threading.Lock()


def parse(v):
    """"1.4.1" -> (1, 4, 1); None for anything that is not dot-separated numbers."""
    v = str(v or "").strip().lstrip("v")
    return tuple(int(n) for n in v.split(".")) if re.fullmatch(r"\d+(\.\d+){0,3}", v) else None


def newer(latest, current=None):
    """latest if it is a newer version than current (this app's), else None."""
    a, b = parse(latest), parse(current or VERSION)
    return latest.strip().lstrip("v") if a and b and a > b else None


def tag_of(url):
    """The version in a .../releases/tag/v<version> link, else None."""
    m = re.search(r"/releases/tag/v?([\d.]+)/?$", str(url or ""))
    return m[1] if m and parse(m[1]) else None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k): return None  # the 302 comes back as an HTTPError with its Location


def latest_release(timeout=8):
    """The latest release's version on GitHub (str), or raises OSError."""
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(RELEASES + "/latest", method="HEAD", headers={"User-Agent": "VideoStudio-updater"})
    try:
        with opener.open(req, timeout=timeout) as r: loc = r.geturl()
    except urllib.error.HTTPError as e:
        if e.code not in (301, 302, 303, 307, 308): raise OSError(f"GitHub {e.code}") from None
        loc = e.headers.get("Location", "")
    v = tag_of(loc)
    if not v: raise OSError("no release yet")
    return v


def check(force=False):
    """Look at GitHub at most every CHECK_EVERY seconds (force: now). Never raises; the error goes to STATE."""
    with LOCK:
        if not force and time.time() - STATE["checked"] < CHECK_EVERY: return
        STATE["checked"] = time.time()
    try: STATE["latest"], STATE["error"] = latest_release(), None
    except (OSError, ValueError) as e: STATE["error"] = str(e) or "offline"


def can_install():
    """Only a copy the Windows setup installed updates itself: it has the setup's uninstaller and no .git folder."""
    return system.PLATFORM == "win32" and os.path.exists(os.path.join(config.ROOT, "unins000.exe")) \
        and not os.path.exists(os.path.join(config.ROOT, ".git"))


def _tried():
    try:
        with open(TRIED, encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError): return {}


def status(busy=False):
    """What the footer shows. auto: the UI may start the install by itself (a new version, this copy can install it,
    nothing is working, and it has not tried this same version already: a failed install never loops)."""
    latest = newer(STATE["latest"]) if STATE["latest"] else None
    retry = bool(latest) and _tried().get("version") == latest
    return {"version": VERSION, "latest": latest, "url": f"{RELEASES}/tag/v{latest}" if latest else RELEASES,
            "can_install": can_install(), "busy": bool(busy), "phase": STATE["phase"], "error": STATE["error"],
            "auto": bool(latest) and can_install() and not busy and not retry and STATE["phase"] == "idle", "tried": retry}


def _download(version, dest):
    """The release's setup into dest; raises OSError. Checks it is a Windows program, not an error page."""
    url = f"{RELEASES}/download/v{version}/{SETUP_NAME}"
    req = urllib.request.Request(url, headers={"User-Agent": "VideoStudio-updater"})
    with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
        while chunk := r.read(1 << 20): f.write(chunk)
    with open(dest, "rb") as f:
        if f.read(2) != b"MZ" or os.path.getsize(dest) < 1 << 20: raise OSError("the download is not the setup")


def _quit():
    """Quit for the setup: the exit handlers end Claude and Codex sessions first (os._exit alone skips them).
    The setup then ends whatever is still left of this app's process tree (installer/stopapp.ps1)."""
    try: atexit._run_exitfuncs()
    except Exception as e: print("update quit:", e, file=sys.stderr)
    os._exit(0)


def install(quit_app=_quit):
    """Download the newest setup and run it silently; the app then quits and the setup opens it again.
    Returns an error string, or None once the download started (it goes on in a thread)."""
    latest = newer(STATE["latest"]) if STATE["latest"] else None
    if not latest: return "Não há versão nova."
    if not can_install(): return "Esta cópia não se atualiza sozinha: baixe a versão nova na página de releases."
    with LOCK:
        if STATE["phase"] in ("downloading", "installing"): return None
        STATE["phase"], STATE["error"] = "downloading", None

    def job():
        setup = os.path.join(tempfile.gettempdir(), f"VideoStudioSetup-{latest}.exe")
        try:
            _download(latest, setup)
            os.makedirs(config.LOGS, exist_ok=True)
            with open(TRIED, "w", encoding="utf-8") as f: json.dump({"version": latest, "at": time.time()}, f)
            STATE["phase"] = "installing"
            # not through PowerShell: a hidden script that downloads and silently runs an exe is what antivirus calls a trojan
            subprocess.Popen([setup, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/reopen=yes", f"/LOG={os.path.join(config.LOGS, 'update.log')}"],
                             creationflags=getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0), close_fds=True)
            time.sleep(1.5)  # the page gets its answer and shows "updating" before the window goes
            quit_app()
        except Exception as e:  # shown in the footer; the app stays up
            print("update:", e, file=sys.stderr)
            STATE["phase"], STATE["error"] = "failed", str(e)
    threading.Thread(target=job, daemon=True).start()
    return None
