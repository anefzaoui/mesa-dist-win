"""Pack the built DLLs for a release: one 7z per processor, checksums, and MDM's list lines.

    python mdm/package.py --version 26.3.1 --tag mdm-26.3.1-1 --repo owner/name \
        --x64 <folder> --x86 <folder> --licenses <folder> --out dist

Each <folder> holds opengl32.dll and libgallium_wgl.dll. Writes into --out:
- mesa-llvmpipe-<version>-x64.7z and -x86.7z: x64/ (or x86/) opengl32.dll and
  libgallium_wgl.dll, the paths mesa-dist-win's archive uses, and licenses/. LZMA2 only, no
  filter: Mister Download Manager unpacks it with its own small 7z reader;
- SHA256SUMS.txt: each archive's SHA-256, and each DLL's inside it (by its path there);
- mdm-mesa-lines.txt: the `mesa` lines of MDM's helper list (tools/release/ffmpeg-builds.txt)
  that name these archives, for its maintainer to review and sign. MDM changes nothing by itself.
"""

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

FILES = ["opengl32.dll", "libgallium_wgl.dll"]
# The processor names Rust uses (MDM's list), by folder.
RUST_ARCH = {"x64": "x86_64", "x86": "x86"}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def seven_zip():
    for candidate in (shutil.which("7z"), r"C:\Program Files\7-Zip\7z.exe"):
        if candidate and os.path.isfile(candidate):
            return candidate
    sys.exit("7-Zip not found")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--x64", required=True)
    ap.add_argument("--x86", required=True)
    ap.add_argument("--licenses", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    tool = seven_zip()
    sums, lines = [], []
    for arch, folder in (("x64", a.x64), ("x86", a.x86)):
        name = f"mesa-llvmpipe-{a.version}-{arch}.7z"
        archive = os.path.abspath(os.path.join(a.out, name))
        if os.path.exists(archive):
            os.remove(archive)
        with tempfile.TemporaryDirectory() as stage:
            os.makedirs(os.path.join(stage, arch))
            inner = []
            for f in FILES:
                src = os.path.join(folder, f)
                dst = os.path.join(stage, arch, f)
                shutil.copy2(src, dst)
                inner.append((f"{arch}/{f}", sha256(dst)))
            shutil.copytree(a.licenses, os.path.join(stage, "licenses"))
            members = [f"{arch}\\{f}" for f in FILES] + ["licenses"]
            subprocess.run([tool, "a", "-t7z", "-m0=LZMA2", "-mf=off", "-mx=9", "-bd", archive]
                           + members, cwd=stage, check=True, stdout=subprocess.DEVNULL)
        # Only LZMA2, as asked: MDM's reader knows LZMA, LZMA2 and BCJ2, nothing else.
        listing = subprocess.run([tool, "l", "-slt", archive], check=True, capture_output=True,
                                 text=True).stdout
        methods = {l.split("=", 1)[1].strip() for l in listing.splitlines()
                   if l.startswith("Method =") and l.split("=", 1)[1].strip()}
        if not methods or any(not m.startswith("LZMA2") for m in methods):
            sys.exit(f"{name}: methods {methods}, want LZMA2 only")
        digest, size = sha256(archive), os.path.getsize(archive)
        sums.append(f"{digest}  {name}")
        sums += [f"{h}  {p}" for p, h in inner]
        url = f"https://github.com/{a.repo}/releases/download/{a.tag}/{name}"
        lines.append(" ".join(["mesa", "windows", RUST_ARCH[arch], a.version, digest, str(size), url]
                              + [f"{p}={h}" for p, h in inner]))
        print(f"{name}: {size} bytes, {digest}")
    with open(os.path.join(a.out, "SHA256SUMS.txt"), "w", encoding="ascii", newline="\n") as f:
        f.write("\n".join(sums) + "\n")
    with open(os.path.join(a.out, "mdm-mesa-lines.txt"), "w", encoding="ascii", newline="\n") as f:
        f.write("# The `mesa` lines of Mister Download Manager's helper list for this release\n"
                "# (tools/release/ffmpeg-builds.txt). MDM takes them only once its maintainer\n"
                "# has put them in that list and signed it.\n")
        f.write("\n".join(lines) + "\n")
    print(open(os.path.join(a.out, "SHA256SUMS.txt"), encoding="ascii").read())


if __name__ == "__main__":
    main()
