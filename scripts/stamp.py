#!/usr/bin/env python3
"""stamp.py <example folder>  : one line for the top of a result file: date, library in use, checksum of the loaded sources
stamp.py test               : the parser against the lines that cdslib.library() prints
From Python: import stamp; stamp.of(folder) -> {"date", "library", "sources"}.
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


def of(folder, name="DevLib"):
    folder = Path(folder)
    for f in ".library", ".loaded":
        if not (folder / f).exists():
            raise SystemExit(f"stamp.py: {folder / f} is missing: ./build.sh load first")
    return {"date": time.strftime("%Y-%m-%d %H:%M"), "library": used((folder / ".library").read_text(), name), "sources": (folder / ".loaded").read_text()[:10]}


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
    print("stamp.py: 6 of 6")


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        test()
    elif len(sys.argv) == 2:
        print("{date}, {library}, sources {sources}, soft PLC Control Win V3 x64".format(**of(sys.argv[1])))
    else:
        raise SystemExit(__doc__)
