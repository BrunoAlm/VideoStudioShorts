"""Skill store: catalog shape and the extraction guards, with tarballs made in memory. No network.
Run: python test_store.py"""
import io, json, os, re, shutil, tarfile, tempfile
import skills_store as S

T = tempfile.mkdtemp(prefix="ss_store_")
TOP = "repo-0123abc"


def tgz(members):
    """members: [(name, bytes | None for a dir | ("sym", target) | ("lnk", target))] -> tar.gz bytes."""
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w:gz") as t:
        for name, data in members:
            i = tarfile.TarInfo(name)
            if data is None: i.type = tarfile.DIRTYPE; t.addfile(i)
            elif isinstance(data, tuple): i.type = tarfile.SYMTYPE if data[0] == "sym" else tarfile.LNKTYPE; i.linkname = data[1]; t.addfile(i)
            else: i.size = len(data); t.addfile(i, io.BytesIO(data))
    return b.getvalue()


GOOD = [(TOP + "/", None), (TOP + "/README.md", b"repo"), (TOP + "/skills/x/", None), (TOP + "/skills/x/SKILL.md", b"---\nname: x\n---"),
        (TOP + "/skills/x/references/a.md", b"a"), (TOP + "/skills/y/SKILL.md", b"other"), (TOP + "/.claude/skills/x", ("sym", "../../skills/x"))]


def refused(members, path="skills/x", why=""):
    dest = os.path.join(T, "dest"); shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(dest); open(os.path.join(dest, "keep.txt"), "w").close()
    try: S.extract(members if isinstance(members, bytes) else tgz(members), path, dest)
    except ValueError as e: msg = str(e)
    else: raise AssertionError(f"not refused: {why}")
    assert os.listdir(dest) == ["keep.txt"], (why, os.listdir(dest))  # dest untouched
    assert not [n for n in os.listdir(T) if n.startswith(".tmp-")], why  # no temp folder left behind
    return msg


# ---------- catalog: every entry complete, pinned and from a known licence
cat = S.catalog()
assert cat and len({e["id"] for e in cat}) == len(cat)
for e in cat:
    assert set(e) >= {"id", "name", "repo", "commit", "path", "license", "needs", "tier", "why", "notes"}, e
    assert e["tier"] in ("recommended", "optional") and e["license"] in ("MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "CC0-1.0", "ISC"), e
    assert S._entry(e["id"]) == e  # ids, repos, commits and paths pass the same checks as an install

# ---------- guards: each refuses the whole install and writes nothing
refused(GOOD + [(TOP + "/skills/x/../../../evil.py", b"x")], why="traversal")
refused(GOOD + [("/etc/evil", b"x")], why="absolute")
refused(GOOD + [("C:/evil", b"x")], why="drive")
refused(GOOD + [(TOP + "/skills/x/a\\..\\..\\evil.py", b"x")], why="backslash")
refused(GOOD + [(TOP + "/skills/x/link", ("sym", "/etc/passwd"))], why="symlink")
refused(GOOD + [(TOP + "/skills/x/hard", ("lnk", TOP + "/README.md"))], why="hardlink")
refused(GOOD + [(TOP + "/skills/x/CON", b"x")], why="device name")
refused(GOOD + [("other-top/x", b"x")], why="second top folder")
refused([(TOP + "/skills/x/README.md", b"no skill")], why="missing SKILL.md")
refused(b"not a tarball", why="garbage")
S.MAX_FILE = 10; refused(GOOD + [(TOP + "/skills/x/big.bin", b"x" * 11)], why="file too big"); S.MAX_FILE = 20 << 20
S.MAX_TOTAL = 20; refused(GOOD + [(TOP + "/skills/x/b%d" % i, b"x" * 5) for i in range(5)], why="total too big"); S.MAX_TOTAL = 30 << 20
S.MAX_FILES = 3; refused(GOOD + [(TOP + "/skills/x/f%d" % i, b"") for i in range(3)], why="too many files"); S.MAX_FILES = 2000

# ---------- a good archive: only path, prefix stripped, the symlink elsewhere in the repo ignored; a re-extract replaces
dest = os.path.join(T, "good")
assert S.extract(tgz(GOOD), "skills/x", dest) == 2
got = sorted(os.path.relpath(os.path.join(r, f), dest).replace(os.sep, "/") for r, _, fs in os.walk(dest) for f in fs)
assert got == ["SKILL.md", "references/a.md"], got
assert S.extract(tgz([(TOP + "/SKILL.md", b"root"), (TOP + "/a.txt", b"a")]), "", dest) == 2
assert sorted(os.listdir(dest)) == ["SKILL.md", "a.txt"] and not os.path.exists(dest + ".old")

# ---------- install / remove on a channel, with a fake download; the URL is codeload + pinned commit
C = {"id": "b", "cwd": os.path.join(T, "chan")}
e = S.catalog()[0]
top = e["repo"].split("/")[1] + "-" + e["commit"]
pre = f"{top}/{e['path']}/" if e["path"] else f"{top}/"
asked = []
def fake(url, timeout=None): asked.append(url); return io.BytesIO(tgz([(pre + "SKILL.md", b"s"), (top + "/zz.txt", b"z")]))
r = S.install(C, e["id"], fetch=fake)
assert asked == [f"https://codeload.github.com/{e['repo']}/tar.gz/{e['commit']}"], asked
assert r["files"] == (1 if e["path"] else 2) and r["commit"] == e["commit"]
home = os.path.join(C["cwd"], ".claude", "skills")
assert os.path.isfile(os.path.join(home, e["id"], "SKILL.md"))
assert S.installed(C)[e["id"]]["license"] == e["license"]
for bad in ("../x", "nope", ".store.json"):
    try: S.install(C, bad, fetch=fake)
    except ValueError: pass
    else: raise AssertionError(bad)
    try: S.remove(C, bad)
    except ValueError: pass
    else: raise AssertionError(bad)
other = S.catalog()[1]["id"]; os.makedirs(os.path.join(home, other))  # in the catalog but put there by hand: not ours
try: S.remove(C, other)
except ValueError: pass
else: raise AssertionError("removed a folder the store did not install")
assert os.path.isdir(os.path.join(home, other))
big = lambda url, timeout=None: io.BytesIO(b"x" * (S.MAX_ARCHIVE + 1))
try: S.install(C, other, fetch=big)
except ValueError as x: assert "30 MB" in str(x)
else: raise AssertionError("oversize download")
assert S.remove(C, e["id"]) == {} and not os.path.exists(os.path.join(home, e["id"]))

shutil.rmtree(T, ignore_errors=True)
print("test_store OK")
