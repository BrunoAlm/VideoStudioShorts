"""What differs per OS (Windows, macOS, Linux): opening files, consoles, dialogs, language, install hints.
Imports nothing from the app, so every module can use it."""
import os, shlex, shutil, subprocess, sys

PLATFORM = sys.platform  # "win32", "darwin" or "linux"; tests patch it
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # 0 off Windows: POSIX Popen rejects creationflags
WINGET = {"ffmpeg": "Gyan.FFmpeg", "yt-dlp": "yt-dlp.yt-dlp", "claude": "Anthropic.ClaudeCode"}  # the rest comes from channels.PROGRAMS


def _run(argv, **kw):
    """Start a program without a shell and without waiting; a missing program is ignored, never raised."""
    try: subprocess.Popen(argv, **kw)
    except OSError as e: print("system:", argv[0], e, file=sys.stderr)


def open_path(p):
    """Open a file or folder in the OS's own viewer."""
    if PLATFORM == "win32": os.startfile(p)
    else: _run(["open" if PLATFORM == "darwin" else "xdg-open", p])


def reveal(p):
    """Show a file in the file manager, selected where the OS can (Linux only opens its folder)."""
    if PLATFORM == "win32": _run(f'explorer /select,"{os.path.normpath(p)}"')
    elif PLATFORM == "darwin": _run(["open", "-R", p])
    else: _run(["xdg-open", os.path.dirname(p)])


def kill_process(name):
    """Force-quit every process called name (no .exe)."""
    if PLATFORM == "win32": subprocess.run(["taskkill", "/IM", name + ".exe", "/F"], capture_output=True, creationflags=NOWIN)
    else: subprocess.run(["pkill", "-x", name], capture_output=True)


def new_console(argv, title="", cwd=None):
    """Run argv in a terminal window of its own. argv on Windows is a PowerShell command line already (see sessions.tail_console)."""
    if PLATFORM == "win32": return _run(argv, creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0), cwd=cwd)
    cmd = (f"cd {shlex.quote(cwd)} && " if cwd else "") + shlex.join(argv)
    if PLATFORM == "darwin":
        _run(["osascript", "-e", f'tell app "Terminal" to do script "{cmd.replace(chr(92), chr(92) * 2).replace(chr(34), chr(92) + chr(34))}"'])
        return
    term = next((t for t in ("x-terminal-emulator", "gnome-terminal", "konsole", "xterm") if shutil.which(t)), None)
    if term: _run([term, "-e", "bash", "-c", cmd + "; exec bash"] if term != "gnome-terminal" else [term, "--", "bash", "-c", cmd + "; exec bash"])


def alert(title, text):
    """A message box that works before the window exists (the app uses it when its port is taken)."""
    if PLATFORM == "win32":
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, text, title, 0x10)
    elif PLATFORM == "darwin":
        q = lambda s: s.replace("\\", "\\\\").replace('"', '\\"')
        subprocess.run(["osascript", "-e", f'display alert "{q(title)}" message "{q(text)}"'], capture_output=True)
    elif shutil.which("zenity"): subprocess.run(["zenity", "--error", "--title", title, "--text", text])
    elif shutil.which("kdialog"): subprocess.run(["kdialog", "--error", text, "--title", title])
    else: print(f"{title}: {text}", file=sys.stderr)


def ui_language():
    """"pt", "es" or "en": the OS language, the first value of the app's language picker."""
    if PLATFORM == "win32":
        try:
            import ctypes
            return {0x16: "pt", 0x0A: "es"}.get(ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF, "en")
        except (AttributeError, OSError): return "en"
    loc = next((os.environ[k] for k in ("LC_ALL", "LC_MESSAGES", "LANG") if os.environ.get(k)), "")
    return {"pt": "pt", "es": "es"}.get(loc[:2].lower(), "en")


def install_hint(program):
    """A command the user can paste to install a program, "" when unknown."""
    if PLATFORM == "win32":
        import channels  # late: channels imports this module
        wid = WINGET.get(program) or channels.PROGRAMS.get(program, {}).get("winget")
        return f"winget install -e --id {wid}" if wid else ""
    pkg = {"node": "nodejs", "npx": "nodejs", "python": "python3", "ffprobe": "ffmpeg", "claude": ""}.get(program, program)
    if program == "claude": return "npm install -g @anthropic-ai/claude-code"
    return ("brew install " if PLATFORM == "darwin" else "sudo apt install ") + pkg
