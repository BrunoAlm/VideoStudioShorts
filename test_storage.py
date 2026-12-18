"""The generation folders of channels and brands, using only temporary paths and no AI calls."""
import json, os, tempfile, threading, urllib.error, urllib.request, zipfile
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote

import app, brands, channels, config, episodes, sessions, youtube


def same_path(a, b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


with tempfile.TemporaryDirectory(prefix="ss_storage_") as tmp:
    base = Path(tmp)
    config.VIDEOS, config.SKILLS, config.LOGS, config.ENTREGAS = (
        str(base / n) for n in ("videos", "skills", "logs", "deliveries"))
    config.PREFS, config.CHJSON, youtube.FILE = (str(base / n) for n in ("prefs.json", "channels.json", "youtube.json"))
    sessions.EPCONV, sessions.AGENTS, episodes.LAYOUT = (os.path.join(config.LOGS, n) for n in ("episodes.json", "agents.json", "layout.json"))
    Path(config.LOGS).mkdir()
    config.CHANNELS.clear(); config.CH.clear(); sessions.convs.clear()

    srv = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}"

    def call(status, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url + path, data, {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=15) as r: code, raw = r.status, r.read()
        except urllib.error.HTTPError as e:
            code, raw = e.code, e.read()
        assert code == status, (path, body, code, raw)
        try: return json.loads(raw)
        except ValueError: return raw

    def reload_channels():
        config.CHANNELS.clear(); config.CH.clear(); config.load_user_channels()

    def move(c, root, status=200):
        return call(status, "/api/channel_storage", {"ch": c, "root": str(root)})

    # A legacy channel without storage_root still loads, but an old, untrusted cwd outside videos does not.
    legacy, err = channels.new_channel("Legacy", "", "A style"); assert not err, err
    old = Path(legacy["cwd"])
    ep = old / "fox"; ep.mkdir(); (ep / "script_v1.md").write_text("original", encoding="utf-8")
    legacy_record = dict(legacy); legacy_record.pop("storage_root", None)
    invalid = dict(legacy_record, id="invalid", cwd=str(base / "outside"))
    forged = dict(invalid, id="forged", storage_root=str(base / "unrelated"))
    Path(config.CHJSON).write_text(json.dumps([legacy_record, invalid, forged]), encoding="utf-8")
    reload_channels(); assert set(config.CH) == {"legacy"}
    initial = call(200, "/api/storage")
    assert same_path(initial["root"], config.VIDEOS) and same_path(initial["defaultRoot"], config.VIDEOS)
    assert same_path(initial["channels"]["legacy"], old)

    # The preference persists and applies to all new projects, with previous projects still in their original location.
    generation, other = base / "new generation", base / "other generation"
    assert same_path(call(200, "/api/storage", {"root": str(generation)})["root"], generation)
    assert generation.is_dir() and same_path(config.CH["legacy"]["cwd"], old)
    call(200, "/api/prefs", {"lang": "en"})
    assert same_path(call(200, "/api/storage")["root"], generation)
    channel, err = channels.new_channel("Channel", "", "A style"); assert not err, err
    brand, err = brands.new("Brand"); assert not err, err
    assert same_path(channel["cwd"], generation / "channel") and same_path(brand["cwd"], generation / "brand")
    slug, err = brands.video_new(brand, {"topic": "Saturday sale"}); assert not err, err
    assert (generation / "brand" / slug / "brief.json").is_file()

    # Engine imports use the same preference. An overwrite after changing it does not move an existing project.
    pack = base / "engine.zip"
    manifest = {"id": "packed", "name": "Packed", "skill": "packed-video", "version": "1.0"}
    def write_engine(source):
        with zipfile.ZipFile(pack, "w") as z:
            z.writestr("engine.json", json.dumps(manifest)); z.writestr("skill/SKILL.md", "# Test skill")
            z.writestr("engine/_engine/make.py", source)
    write_engine("print(1)")
    result, err = channels.import_engine(pack); assert not err, err
    packed_folder = generation / "packed"
    assert same_path(config.CH[result["id"]]["cwd"], packed_folder)
    (packed_folder / "episode").mkdir(); (packed_folder / "episode" / "script_v1.md").write_text("keep")
    assert same_path(call(200, "/api/storage", {"root": str(other)})["root"], other)
    manifest["version"] = "1.1"; write_engine("print(2)")
    _, err = channels.import_engine(pack, overwrite=True); assert not err, err
    assert same_path(config.CH["packed"]["cwd"], packed_folder)
    assert (packed_folder / "_engine" / "make.py").read_text() == "print(2)"
    assert (packed_folder / "episode" / "script_v1.md").read_text() == "keep"
    assert not (other / "packed").exists()

    # A collision, an invalid path, or a working conversation cannot alter the persistent path or destroy data.
    call(400, "/api/storage", {"root": "relative"})
    call(400, "/api/storage", {"root": str(pack)})
    call(400, "/api/storage", {"root": str(old / "nested")})
    move("legacy", old / "nested", 400)
    assert same_path(call(200, "/api/storage")["root"], other)
    collision = other / "legacy"; collision.mkdir(); (collision / "keep.txt").write_text("other project")
    move("legacy", other, 409)
    assert (ep / "script_v1.md").read_text() == "original" and (collision / "keep.txt").read_text() == "other project"
    destination = base / "relocated"
    sessions.convs["legacy:fox"] = type("Busy", (), {
        "ch": config.CH["legacy"], "running": True, "shells": {}, "pending": {}, "alive": lambda self: True})()
    move("legacy", destination, 409)
    sessions.convs.clear()
    assert same_path(config.CH["legacy"]["cwd"], old) and (ep / "script_v1.md").is_file()
    assert not (destination / "legacy").exists()
    move("missing", destination, 404)

    # Explicit relocation moves the whole directory for both channel and brand, keeping their existing IDs and content.
    updated = move("legacy", destination)
    moved = destination / "legacy"
    assert same_path(updated["path"], moved) and same_path(config.CH["legacy"]["cwd"], moved)
    assert not old.exists() and (moved / "fox" / "script_v1.md").read_text() == "original"
    assert call(200, "/file?p=" + quote(str(moved / "fox" / "script_v1.md"))) == b"original"
    assert call(200, "/api/assets?ch=legacy&slug=fox")["script"]["tries"][0]["name"] == "script_v1.md"
    move("legacy", destination)  # selecting its current folder is harmless
    brand_old = generation / "brand"
    moved_brand = destination / "brand"
    assert same_path(move("brand", destination)["path"], moved_brand)
    assert not brand_old.exists() and (moved_brand / "_marca" / "brand.json").is_file()
    assert (moved_brand / slug / "brief.json").is_file()
    assert call(200, f"/api/project?ch=brand&slug={slug}")["project"]
    new_slug, err = brands.video_new(config.CH["brand"], {"topic": "Sunday sale"}); assert not err, err
    assert (moved_brand / new_slug / "brief.json").is_file()

    # Reopening the app restores old and new roots, and file serving remains limited to actual project folders.
    (destination / "private.txt").write_text("outside any project")
    call(404, "/file?p=" + quote(str(destination / "private.txt")))
    reload_channels()
    assert set(config.CH) == {"legacy", "channel", "brand", "packed"}
    assert same_path(config.CH["legacy"]["cwd"], moved) and same_path(config.CH["brand"]["cwd"], moved_brand)
    assert same_path(config.CH["packed"]["cwd"], packed_folder) and same_path(config.CH["channel"]["cwd"], generation / "channel")
    assert same_path(call(200, "/api/storage")["root"], other)
    assert {v["slug"] for v in brands.videos(config.CH["brand"])} == {slug, new_slug}
    # A saved Claude conversation's working folder follows the relocated project instead of the old path.
    sessions.history = lambda sid: (str(old / "fox"), [("user", "hello")])
    conversation = sessions.Claude(config.CH["legacy"], "fox")
    assert conversation.attach("saved") and same_path(conversation.cwd, moved / "fox")
    new, err = channels.new_channel("Later Channel", "", "A style"); assert not err, err
    assert same_path(new["cwd"], other / "later_channel")
    srv.shutdown(); srv.server_close()

print("STORAGE_OK")
