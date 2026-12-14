"""Player + exporter end to end on a tiny project. Run: python test_render.py (skips without Playwright or ffmpeg)."""
import json, os, re, shutil, subprocess, sys, tempfile
import project, render


def make(d, fmt="reels"):
    os.makedirs(os.path.join(d, "media"), exist_ok=True)
    W, H = project.FORMATS[fmt]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s={W}x{H}:d=1", "-frames:v", "1", os.path.join(d, "media", "a.jpg")], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=3", "-f", "lavfi", "-i", "sine=f=500:d=3",
                    "-shortest", "-pix_fmt", "yuv420p", os.path.join(d, "media", "v.mp4")], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=1000:d=3", os.path.join(d, "media", "tone.wav")], check=True)
    p = {"format": fmt, "brand": {"name": "Loja", "colors": ["#2F6BFF"], "handle": "@loja"},
         "tracks": [{"id": "base", "kind": "visual", "clips": [
                        {"id": "c1", "type": "image", "src": "media/a.jpg", "at": 0, "dur": 1, "move": "zoom-in"},
                        {"id": "c2", "type": "video", "src": "media/v.mp4", "at": 1, "dur": 1, "in": 0.5, "volume": 0.3}]},
                    {"id": "t", "kind": "overlay", "clips": [
                        {"id": "h", "type": "block", "block": "hook", "at": 0, "dur": 1, "text": "Um texto *bem* longo para testar se cabe dentro da zona segura"},
                        {"id": "p", "type": "block", "block": "price", "at": 1, "dur": 1, "was": "R$ 10", "now": "R$ 5"},
                        {"id": "c", "type": "block", "block": "cta", "at": 1, "dur": 1, "text": "Compre agora"}]},
                    {"id": "a", "kind": "audio", "clips": [{"id": "m", "type": "audio", "src": "media/tone.wav", "at": 0, "dur": 2, "volume": 0.5}]}]}
    with open(os.path.join(d, "project.json"), "w") as f: json.dump(p, f)


def test_blocks_inside_safe_area_and_deterministic():
    from playwright.sync_api import sync_playwright
    for fmt in ("reels", "feed", "shorts"):
        d = tempfile.mkdtemp(); make(d, fmt)
        p, _ = project.load(d)
        srv, base = render.serve(d)
        try:
            with sync_playwright() as pw:
                browser, page = render._open(pw, base, p, 0.5, {})
                for t, ids in [(0.8, ["h"]), (1.8, ["p", "c"])]:
                    page.evaluate("t => show(t)", t)
                    for i in ids:
                        box = page.evaluate("id => { const r = document.querySelector(`[data-id='${id}']`).getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; }", i)
                        x0, y0, x1, y1 = project.safe_box(fmt)
                        assert box[0] >= x0 - 1 and box[1] >= y0 - 1 and box[3] <= y1 + 1, (fmt, i, box)
                        assert box[2] <= project.safe_box(fmt, y=box[3])[2] + 1, (fmt, i, box)
                page.evaluate("t => show(t)", 1.5); a = page.screenshot()
                page.evaluate("t => show(t)", 0.2); page.evaluate("t => show(t)", 1.5); b = page.screenshot()
                assert same(a, b), "same t must draw the same frame"
                browser.close()
        finally: srv.shutdown(); shutil.rmtree(d, ignore_errors=True)


def same(a, b):
    """Two screenshots show the same frame: equal bytes, or (GPU raster noise) no pixel off by more than 2 levels."""
    if a == b: return True
    try: from PIL import Image, ImageChops
    except ImportError: return False
    import io
    return max(hi for _, hi in ImageChops.difference(*(Image.open(io.BytesIO(x)).convert("RGB") for x in (a, b))).getextrema()) <= 2


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate:format=duration", "-of", "json", path], capture_output=True, text=True)
    return json.loads(r.stdout)


def lufs(path):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True)
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)[-1])


def test_export():
    d = tempfile.mkdtemp(); make(d)
    try:
        r = render.export(d, scale=0.5, progress=lambda m: None)
        info = probe(r["mp4"])
        v = next(s for s in info["streams"] if s["codec_type"] == "video")
        assert (v["width"], v["height"]) == (540, 960) and v["r_frame_rate"] == "30/1", v
        assert any(s["codec_type"] == "audio" for s in info["streams"])
        assert abs(float(info["format"]["duration"]) - 2.0) < 0.1, info["format"]
        assert abs(lufs(r["mp4"]) - render.LUFS) < 1.5
        assert r["mp4"].endswith("video_v1.mp4") and render.export(d, scale=0.25, progress=lambda m: None)["mp4"].endswith("video_v2.mp4")
    finally: shutil.rmtree(d, ignore_errors=True)


def test_server_stays_in_folder():
    import urllib.request, urllib.error
    d = tempfile.mkdtemp(); make(d)
    srv, base = render.serve(d)
    try:
        assert urllib.request.urlopen(base + "/media/media/a.jpg").status == 200
        for bad in ["/media/../project.json", "/media/%2e%2e/x", "/media/C:/Windows/win.ini", "/other"]:
            try: urllib.request.urlopen(base + bad); assert False, bad
            except urllib.error.HTTPError as e: assert e.code == 404, (bad, e.code)
    finally: srv.shutdown(); shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    try: import playwright  # noqa: F401
    except ImportError: print("skip: no playwright"); sys.exit(0)
    if not shutil.which("ffmpeg"): print("skip: no ffmpeg"); sys.exit(0)
    for name, fn in list(globals().items()):
        if name.startswith("test_"): fn()
    print("ok")
