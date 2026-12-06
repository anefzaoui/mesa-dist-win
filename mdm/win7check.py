"""Windows 7 SP1 import check for the built DLLs, with Mister Download Manager's own checker.

    python mdm/win7check.py <MDM's tools/win7 folder> <dll>...

MDM checks its own Windows 7 programs with tools/win7/imports.py and the list beside it,
win7-imports.tsv (every function imported, with the first Windows that has it, from Microsoft's
docs). The workflow checks that folder out of MDM's repository at the commit pinned in
mdm/pins.json, and this script runs the same check on Mesa's DLLs with two additions:

- mdm/mesa-imports.tsv: rows, in the same format, for the functions Mesa and LLVM import that
  MDM's own programs don't (so they aren't in MDM's list);
- the DLLs checked together load each other (opengl32.dll imports libgallium_wgl.dll): such an
  import is accepted when the other DLL really exports that function.

It fails, as MDM's check does, on any import Windows 7 SP1 lacks or the lists don't know, on a
header asking for a Windows newer than 7, and on the names of Windows 8's ProcessPrng.
"""

import importlib.util
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EXTRA = os.path.join(HERE, "mesa-imports.tsv")


def load_checker(folder):
    spec = importlib.util.spec_from_file_location("mdm_win7_imports", os.path.join(folder, "imports.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def exports(path):
    """The names a PE file exports."""
    with open(path, "rb") as f:
        data = f.read()
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    opt = pe + 24
    count = struct.unpack_from("<H", data, pe + 6)[0]
    optional_size = struct.unpack_from("<H", data, pe + 20)[0]
    magic = struct.unpack_from("<H", data, opt)[0]
    dirs = opt + (112 if magic == 0x20B else 96)
    sections = []
    for i in range(count):
        s = opt + optional_size + i * 40
        vsize, vaddr, rawsize, rawptr = struct.unpack_from("<IIII", data, s + 8)
        sections.append((vaddr, max(vsize, rawsize), rawptr))

    def off(rva):
        for vaddr, size, rawptr in sections:
            if vaddr <= rva < vaddr + size:
                return rva - vaddr + rawptr
        raise ValueError(f"{path}: address {rva:#x} in no section")

    rva, size = struct.unpack_from("<II", data, dirs)
    if not rva or not size:
        return set()
    o = off(rva)
    # IMAGE_EXPORT_DIRECTORY: NumberOfNames at 24, AddressOfNames at 32.
    names_count = struct.unpack_from("<I", data, o + 24)[0]
    names_rva = struct.unpack_from("<I", data, o + 32)[0]
    out = set()
    for i in range(names_count):
        name_rva = struct.unpack_from("<I", data, off(names_rva) + 4 * i)[0]
        n = off(name_rva)
        out.add(data[n : data.index(b"\0", n)].decode("ascii"))
    return out


def main(argv):
    if len(argv) < 3:
        print(__doc__.strip())
        return 2
    checker = load_checker(argv[1])
    paths = argv[2:]
    known = checker.load_list(os.path.join(argv[1], "win7-imports.tsv"))
    for key, row in checker.load_list(EXTRA).items():
        if key in known:
            print(f"mesa-imports.tsv: {key[0]}!{key[1]} is in MDM's list already: drop its row")
            return 1
        known[key] = row
    # The DLLs checked together: each one's exports are Windows 7's as much as it is.
    for path in paths:
        name = os.path.basename(path).lower()
        known[(name, "*")] = ((6, 1), "6.1", "built here, shipped beside the others")
        for fn in exports(path):
            known[(name, fn)] = ((6, 1), "6.1", "exported by the DLL built here")
    problems = checker.check(paths, known)
    for path, name, why in problems:
        print(f"{os.path.basename(path)}: {name}: {why}")
    if problems:
        print(f"{len(problems)} import(s) Windows 7 SP1 lacks or the lists don't know.")
        return 1
    print(f"Windows 7 SP1 has every import of {len(paths)} DLL(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
