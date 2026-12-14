"""Self-check for system.py (the per-OS branches).  Run: python test_system.py"""
import os, sys
import system


def calls(plat, f, *a, env=None, **kw):
    """Argv lists system._run gets for f(*a) as if on plat."""
    got, old = [], (system.PLATFORM, system._run, dict(os.environ))
    system.PLATFORM, system._run = plat, lambda argv, **k: got.append(argv)
    for k in ("LC_ALL", "LC_MESSAGES", "LANG"): os.environ.pop(k, None)
    os.environ.update(env or {})
    try: r = f(*a, **kw)
    finally:
        system.PLATFORM, system._run = old[0], old[1]
        os.environ.clear(); os.environ.update(old[2])
    return got, r


def test_reveal_open():
    assert calls("win32", system.reveal, "a/b.mp4")[0] == [f'explorer /select,"{os.path.normpath("a/b.mp4")}"']
    assert calls("darwin", system.reveal, "/a/b.mp4")[0] == [["open", "-R", "/a/b.mp4"]]
    assert calls("linux", system.reveal, "/a/b.mp4")[0] == [["xdg-open", "/a"]]
    assert calls("darwin", system.open_path, "/a")[0] == [["open", "/a"]]
    assert calls("linux", system.open_path, "/a")[0] == [["xdg-open", "/a"]]
    seen, old = [], getattr(os, "startfile", None)
    os.startfile = seen.append
    try: calls("win32", system.open_path, "C:/a")
    finally:
        if old: os.startfile = old
        else: del os.startfile
    assert seen == ["C:/a"]


def test_kill():
    got, old = [], system.subprocess.run
    system.subprocess.run = lambda argv, **k: got.append((argv, k.get("creationflags", None)))
    try:
        system.PLATFORM = "win32"; system.kill_process("blender")
        system.PLATFORM = "linux"; system.kill_process("blender")
    finally: system.subprocess.run = old; system.PLATFORM = sys.platform
    assert got[0] == (["taskkill", "/IM", "blender.exe", "/F"], system.NOWIN)
    assert got[1] == (["pkill", "-x", "blender"], None)


def test_console():
    g = calls("darwin", system.new_console, ["claude", "it's"], "t", cwd="/x y")[0][0]
    assert g[:2] == ["osascript", "-e"] and "Terminal" in g[2] and "cd '/x y' && claude" in g[2], g
    g = calls("win32", system.new_console, ["powershell", "-NoExit"], "t")[0][0]
    assert g == ["powershell", "-NoExit"]
    real = system.shutil.which
    system.shutil.which = lambda t: "/bin/" + t if t == "konsole" else None
    try: g = calls("linux", system.new_console, ["ls", "a b"], "t")[0][0]
    finally: system.shutil.which = real
    assert g[:3] == ["konsole", "-e", "bash"] and "ls 'a b'" in g[4], g
    system.shutil.which = lambda t: None
    try: assert calls("linux", system.new_console, ["ls"], "t")[0] == []  # no terminal: nothing, no error
    finally: system.shutil.which = real


def test_language():
    lang = lambda **env: calls("linux", system.ui_language, env=env)[1]
    assert lang(LANG="pt_BR.UTF-8") == "pt" and lang(LANG="es_ES.UTF-8") == "es"
    assert lang(LANG="en_US.UTF-8") == "en" and lang() == "en"
    assert lang(LANG="en_US", LC_ALL="pt_PT") == "pt"  # LC_ALL wins


def test_hint():
    h = lambda plat, p: calls(plat, system.install_hint, p)[1]
    assert h("win32", "ffmpeg") == "winget install -e --id Gyan.FFmpeg"
    assert h("win32", "blender") == "winget install -e --id BlenderFoundation.Blender"
    assert h("win32", "nope") == ""
    assert h("darwin", "ffmpeg") == "brew install ffmpeg" and h("linux", "ffmpeg") == "sudo apt install ffmpeg"
    assert h("darwin", "ffprobe") == "brew install ffmpeg" and h("linux", "node") == "sudo apt install nodejs"
    assert "claude-code" in h("linux", "claude")


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"): f()
    print("ok")
