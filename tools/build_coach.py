"""Packs the Python coach for the browser: coach/coach.zip (research/cu, python-chess, PyYAML, the knowledge files) and
coach/pyodide/ (Python for WebAssembly). Usage: python3 tools/build_coach.py [folder of the npm package "pyodide"]"""
import hashlib
import os
import shutil
import sys
import zipfile

import chess
import yaml

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUT = os.path.join(ROOT, "coach")
SKIP = {"maia.py"}                                          # needs a model of 90 MB; the review works without it


def main():
    os.makedirs(OUT, exist_ok=True)
    put = []
    cu = os.path.join(ROOT, "research", "cu")
    put += [(os.path.join(cu, f), "research/cu/" + f) for f in sorted(os.listdir(cu)) if f.endswith(".py") and f not in SKIP]
    for pkg in (chess, yaml):
        d = os.path.dirname(pkg.__file__)
        put += [(os.path.join(d, f), f"{pkg.__name__}/{f}") for f in sorted(os.listdir(d)) if f.endswith(".py")]
    for base, _, fs in os.walk(os.path.join(ROOT, "knowledge")):
        put += [(os.path.join(base, f), os.path.relpath(os.path.join(base, f), ROOT)) for f in sorted(fs) if f.endswith((".yaml", ".json", ".json.gz"))]
    put.append((os.path.join(ROOT, "book.js"), "book.js"))
    with zipfile.ZipFile(os.path.join(OUT, "coach.zip"), "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for src, dst in put:
            i = zipfile.ZipInfo(dst, (2026, 1, 1, 0, 0, 0))      # the same files give the same zip
            i.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(i, open(src, "rb").read())
    ident = hashlib.sha256(open(os.path.join(OUT, "coach.zip"), "rb").read()).hexdigest()[:12]
    open(os.path.join(OUT, "id.js"), "w").write(f'// made by tools/build_coach.py: the version of the coach, for the image of its memory\nexport const ID = "{ident}";\n')
    if len(sys.argv) > 1:
        py = os.path.join(OUT, "pyodide")
        os.makedirs(py, exist_ok=True)
        for f in ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"):
            shutil.copy(os.path.join(sys.argv[1], f), py)
    print(len(put), "files,", os.path.getsize(os.path.join(OUT, "coach.zip")) // 1024, "kB")


if __name__ == "__main__":
    main()
