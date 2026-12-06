"""Look for a newer Mesa (or LLVM of the same major) than mdm/pins.json pins, and pin it.

    python mdm/bump.py mesa     # newest Mesa release on archive.mesa3d.org
    python mdm/bump.py llvm     # newest LLVM release of the pinned major, on GitHub

Mesa: the newest mesa-X.Y.Z.tar.xz (no release candidate) above the pin, whose SHA-256 Mesa has
published in its release notes (docs/relnotes/X.Y.Z.rst on Mesa's main branch; a release's notes
say "TBD" until then, and nothing is pinned before). The tarball is downloaded and must have that
SHA-256. LLVM: the newest llvmorg-X.Y.Z release of the pinned major (a new major waits for a
person: Mesa may not build with it yet), its llvm-project-X.Y.Z.src.tar.xz downloaded and checked
against the SHA-256 GitHub publishes for it.

Writes the new pin into mdm/pins.json and prints `version=<new>` for the workflow
(GITHUB_OUTPUT), or nothing when there is nothing newer. Never commits or pushes anything.
"""

import hashlib
import json
import os
import re
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PINS = os.path.join(HERE, "pins.json")
AGENT = {"User-Agent": "mdm-mesa-bump"}


def fetch(url, headers=None):
    req = urllib.request.Request(url, headers={**AGENT, **(headers or {})})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def sha256_of(url):
    h = hashlib.sha256()
    req = urllib.request.Request(url, headers=AGENT)
    with urllib.request.urlopen(req, timeout=600) as r:
        for block in iter(lambda: r.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def version_tuple(v):
    return tuple(int(p) for p in v.split("."))


def output(key, value):
    print(f"{key}={value}")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"{key}={value}\n")


def newer_mesa(pins):
    index = fetch("https://archive.mesa3d.org/").decode("utf-8", "replace")
    found = set(re.findall(r'href="mesa-(\d+\.\d+\.\d+)\.tar\.xz"', index))
    current = version_tuple(pins["mesa"]["version"])
    for v in sorted(found, key=version_tuple, reverse=True):
        if version_tuple(v) <= current:
            return None
        notes_url = f"https://gitlab.freedesktop.org/mesa/mesa/-/raw/main/docs/relnotes/{v}.rst"
        try:
            notes = fetch(notes_url).decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001 - no notes yet: wait for them
            print(f"Mesa {v}: no release notes yet ({e}); waiting", file=sys.stderr)
            continue
        m = re.search(r"SHA256:\s*([0-9a-f]{64})\s+mesa-" + re.escape(v) + r"\.tar\.xz", notes)
        if not m:
            print(f"Mesa {v}: its notes publish no SHA-256 yet; waiting", file=sys.stderr)
            continue
        url = f"https://archive.mesa3d.org/mesa-{v}.tar.xz"
        got = sha256_of(url)
        if got != m.group(1):
            sys.exit(f"Mesa {v}: the tarball's SHA-256 {got} isn't the published {m.group(1)}")
        pins["mesa"] = {"version": v, "url": url, "sha256": got, "checksum_from": notes_url}
        return v
    return None


def newer_llvm(pins):
    major = pins["llvm"]["version"].split(".")[0]
    headers = {"Accept": "application/vnd.github+json"}
    token = os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    releases = json.loads(fetch("https://api.github.com/repos/llvm/llvm-project/releases?per_page=50", headers))
    best = None
    for r in releases:
        m = re.fullmatch(r"llvmorg-(\d+\.\d+\.\d+)", r["tag_name"])
        if not m or r["prerelease"] or r["draft"]:
            continue
        v = m.group(1)
        if v.split(".")[0] != major:
            if int(v.split(".")[0]) > int(major):
                print(f"LLVM {v}: a new major, left for a person", file=sys.stderr)
            continue
        if version_tuple(v) > version_tuple(pins["llvm"]["version"]) and (
                best is None or version_tuple(v) > version_tuple(best[0])):
            best = (v, r)
    if not best:
        return None
    v, r = best
    name = f"llvm-project-{v}.src.tar.xz"
    asset = next((a for a in r["assets"] if a["name"] == name), None)
    if not asset or not (asset.get("digest") or "").startswith("sha256:"):
        print(f"LLVM {v}: no {name} with a published SHA-256 yet; waiting", file=sys.stderr)
        return None
    want = asset["digest"].split(":", 1)[1]
    got = sha256_of(asset["browser_download_url"])
    if got != want:
        sys.exit(f"LLVM {v}: the tarball's SHA-256 {got} isn't GitHub's {want}")
    pins["llvm"] = {"version": v, "url": asset["browser_download_url"], "sha256": got,
                    "checksum_from": f"https://api.github.com/repos/llvm/llvm-project/releases/tags/llvmorg-{v}"}
    return v


def main(argv):
    if len(argv) != 2 or argv[1] not in ("mesa", "llvm"):
        sys.exit(__doc__)
    with open(PINS, encoding="utf-8") as f:
        pins = json.load(f)
    v = (newer_mesa if argv[1] == "mesa" else newer_llvm)(pins)
    if not v:
        print(f"{argv[1]}: nothing newer than the pin", file=sys.stderr)
        return 0
    with open(PINS, "w", encoding="utf-8", newline="\n") as f:
        json.dump(pins, f, indent=2)
        f.write("\n")
    output("version", v)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
