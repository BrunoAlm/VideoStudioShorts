"""Timeline pictures: a filmstrip of a video file and the loudness of a sound, made once per file and kept in a .cache/
folder (the brand editor and the channel editor both draw them)."""
import array, hashlib, json, math, os, shutil, subprocess

import library, project

NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
STRIP_N, PEAKS_PER_S = 10, 20


def _cache(d, real, ext):
    """.cache/<hash of path, size and time>.<ext> inside the video: a replaced file gets a new picture."""
    st = os.stat(real)
    key = hashlib.sha1(f"{real}|{st.st_size}|{st.st_mtime}".encode()).hexdigest()[:16]
    os.makedirs(os.path.join(d, ".cache"), exist_ok=True)
    return os.path.join(d, ".cache", f"{key}.{ext}")


def strip_file(real, cache, n=STRIP_N):
    """A filmstrip of the video file real (n frames side by side, 90 px high), made once under cache/.cache; its path or None."""
    exe = shutil.which("ffmpeg")
    if not real or not os.path.isfile(real) or not exe: return None
    out = _cache(cache, real, "strip.jpg" if n == STRIP_N else f"strip{n}.jpg")
    if not os.path.isfile(out):
        dur = library.probe(real)
        fps = n / max(dur or 10.0, 0.5)
        try:
            subprocess.run([exe, "-v", "error", "-y", "-i", real, "-vf", f"fps={fps:.5f},scale=-2:90,tile={n}x1",
                            "-frames:v", "1", "-q:v", "5", out], capture_output=True, timeout=120, creationflags=NOWIN)
        except (OSError, subprocess.SubprocessError): return None
    return out if os.path.isfile(out) else None


def strip(d, rel):
    """A filmstrip of a video file of a brand video, as a rel path inside the video, or None."""
    out = strip_file(project.inside(d, rel), d)
    return os.path.relpath(out, d).replace(os.sep, "/") if out else None


def peaks(d, rel):
    """Loudness of an audio or video file, PEAKS_PER_S values a second from 0 to 1, or [] when it has no sound."""
    real = project.inside(d, rel)
    exe = shutil.which("ffmpeg")
    if not real or not os.path.isfile(real) or not exe: return []
    out = _cache(d, real, "rms.json")
    try: return json.load(open(out, encoding="utf-8"))
    except (OSError, ValueError): pass
    rate = 8000
    n = rate // PEAKS_PER_S
    vals = []
    try:
        pr = subprocess.Popen([exe, "-v", "error", "-i", real, "-vn", "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"],
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=NOWIN)
        while True:
            chunk = pr.stdout.read(n * 2)
            if len(chunk) < 2: break
            a = array.array("h"); a.frombytes(chunk[:len(chunk) // 2 * 2])
            vals.append(math.sqrt(sum(x * x for x in a) / len(a)))  # loudness (RMS): a peak reads flat on mastered music
        pr.wait(timeout=30)
    except (OSError, subprocess.SubprocessError): return []
    top = max(vals, default=0)
    vals = [round(v / top, 2) for v in vals] if top else []
    with open(out, "w", encoding="utf-8") as f: json.dump(vals, f)
    return vals
