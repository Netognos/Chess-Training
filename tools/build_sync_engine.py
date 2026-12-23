"""Makes vendor/stockfish/stockfish-19-sync.js from the normal browser engine: same .wasm, two changes in the script.
1. The search never pauses to listen for "stop" (its sleep does nothing), so a "go" command returns when it is finished and
   Python in the same worker (coachworker.js) can wait for the answer.
2. The file only hands over the engine's factory (globalThis.StockfishFactory) instead of starting itself."""
import os

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "vendor", "stockfish")
s = open(os.path.join(D, "stockfish-19-lite-single.js"), encoding="utf-8").read()
for a, b in (("s:function(e){return(e=>function(e){if(!v){if(0===_e)", "s:function(e){return 0;return(e=>function(e){if(!v){if(0===_e)"),
             ("!function(){function e(){var e,t=(e=globalThis.document", "!function(){globalThis.StockfishFactory=()=>e();return;function e(){var e,t=(e=globalThis.document")):
    assert s.count(a) == 1, a
    s = s.replace(a, b)
i = s.index("*/")
s = s[:i] + " Changed for Chess Coach by tools/build_sync_engine.py: runs without pausing, started by coachworker.js. GPLv3 like the original.\n " + s[i:]
open(os.path.join(D, "stockfish-19-sync.js"), "w", encoding="utf-8").write(s)
