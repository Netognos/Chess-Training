# The coach review inside the app

Loaded only when somebody makes a review (about 26 MB the first time, then from a cache of its own, also offline).

| File | What | Licence |
|---|---|---|
| `coach.zip` | `research/cu` (the coach), `knowledge/`, `book.js`, python-chess (GPL-3.0), PyYAML (MIT) | as named |
| `pyodide/` | Pyodide 314.0.8: Python for WebAssembly, unchanged from npm (https://github.com/pyodide/pyodide) | MPL-2.0; Python: PSF licence |

Make again after every change in `research/cu`, `knowledge/` or `book.js` (a test checks it): `python3 tools/build_coach.py`.
A new Pyodide: `npm install pyodide`, then `python3 tools/build_coach.py node_modules/pyodide`, and raise the name `cc-coach-1` in `sw.js` and `coachreview.js`.
