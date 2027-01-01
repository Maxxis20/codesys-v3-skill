#!/usr/bin/env python3
"""stamp.py <example folder>  : one line for the top of a result file: date, library in use with the checksum of the sources it was made from, checksum of the loaded sources
stamp.py test               : the parser against the lines that cdslib.library() prints
From Python: import stamp; stamp.of(folder) -> {"date", "library", "lib_sources_sha256", "sources"}.
stamp.py loaded <folder> <text>: stops when the text that the PLC gave (LibInfo.s<library>) names another library or other sources than .library
The folder holds .library (what project.py printed at the last load of the open project) and .loaded (checksum of the sources that were loaded)."""
import re
import sys
import time
from pathlib import Path


def used(text, name="DevLib"):
    """the version that the project uses. A project keeps the one it was made with: a newer one that is only installed stands behind it in the same line"""
    m = re.search(rf"library in use: ({re.escape(name)}, [\d.]+(?: \([^)]*\))?)", text)
    if not m:
        raise SystemExit(f"stamp.py: no line 'library in use: {name}, ...' in: {text[:200]!r}")
    return re.sub(r"(\d+\.\d+\.\d+)\.0(?= |$)", r"\1", m.group(1))          # three parts: with four, 1.0.10 reads like a network address


def made(text):
    """the checksum of the sources of that library, 16 digits: two libraries can have the same version"""
    m = re.search(r"^library sources: ([0-9a-f]{16})$", text, re.M)
    if not m:
        raise SystemExit("stamp.py: the sources of the library in use are not known: make it with build.sh lib (make_library with a sources.txt), then load again")
    return m.group(1)


def loaded(folder, text, name="DevLib"):
    lib = (Path(folder) / ".library").read_text()
    want = f"{used(lib, name)}, library sources {made(lib)}"
    if want not in text:
        raise SystemExit(f"stamp.py: the PLC runs another program or library: it says {text.strip()[:200]!r}, the last load was {want!r}")


def of(folder, name="DevLib"):
    folder = Path(folder)
    for f in ".library", ".loaded":
        if not (folder / f).exists():
            raise SystemExit(f"stamp.py: {folder / f} is missing: ./build.sh load first")
    return {"date": time.strftime("%Y-%m-%d %H:%M"), "library": used((folder / ".library").read_text(), name), "lib_sources_sha256": made((folder / ".library").read_text()), "sources": (folder / ".loaded").read_text()[:10]}


def test():
    old, new = "DevLib, 1.0.4.0 (Examples)", "DevLib, 1.0.6.0 (Examples)"
    assert used(f"library in use: {old}") == "DevLib, 1.0.4 (Examples)"
    for line, want in ((f"library in use: {new}", new), (f"library in use: {old}; NEWEST INSTALLED: {new}", old), (f"library in use: {old}\nNEWEST INSTALLED: {new}: this project keeps the older one", old),
                       (f"library in use: Standard, 3.5.22.0 (System)\nlibrary in use: {old}; NEWEST INSTALLED: {new}", old)):
        assert used(line) == want.replace('.0 (', ' ('), (line, used(line))
    try:
        used("library in use: Standard, 3.5.22.0 (System)")
    except SystemExit:
        pass
    else:
        raise AssertionError("a text without the library must stop")
    assert made(f"library in use: {new}\nlibrary sources: 0123456789abcdef\n") == "0123456789abcdef"
    for bad in f"library in use: {new}\n", "library sources: not known, file 0123456789abcdef":
        try:
            made(bad)
        except SystemExit:
            continue
        raise AssertionError("a library of unknown sources must stop")
    print("stamp.py: 9 of 9")


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        test()
    elif sys.argv[1:2] == ["loaded"] and len(sys.argv) == 4:
        loaded(*sys.argv[2:])
    elif len(sys.argv) == 2:
        print("{date}, {library}, library sources {lib_sources_sha256}, sources {sources}, soft PLC Control Win V3 x64".format(**of(sys.argv[1])))
    else:
        raise SystemExit(__doc__)
