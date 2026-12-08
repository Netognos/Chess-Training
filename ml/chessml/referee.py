"""Interactive referee for multi-move puzzles. Holds the solutions IN MEMORY only (the key file is locked away after
start), so a solver can play a puzzle move by move and receive the opponent's real reply.

Server:  python -m chessml.referee serve --key KEY.json --port 8765 --log LOG.json
Client:  python -m chessml.referee play --cond none --q Q01 --move Nf3      (prints the reply / result)
         python -m chessml.referee state --cond none --q Q01                (position, moves so far, status)
Rules (Lichess convention): every solver move must be the solution move; on the LAST solver move any mating move is
also accepted. A wrong move ends the puzzle. The log records every attempt.
"""
from __future__ import annotations

import argparse
import json
import threading
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import chess

STATE: dict = {}
KEY: dict = {}
LOCK = threading.Lock()
LOGPATH = None


def _state(cond, q):
    k = (cond, q)
    if k not in STATE:
        p = KEY[q]
        b = chess.Board(p["fen_before"])
        b.push_uci(p["moves"][0])
        STATE[k] = dict(board=b, ply=1, status="playing", played=[], replies=[])
    return STATE[k]


def _save():
    if LOGPATH:
        out = {f"{c}|{q}": dict(status=s["status"], played=s["played"], replies=s["replies"], ply=s["ply"])
               for (c, q), s in STATE.items()}
        json.dump(out, open(LOGPATH, "w"), indent=1)


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        qs = dict(urllib.parse.parse_qsl(u.query))
        cond, q = qs.get("cond", ""), qs.get("q", "")
        if q not in KEY:
            return self._send(dict(error="unknown puzzle"))
        with LOCK:
            s = _state(cond, q)
            if u.path == "/state":
                return self._send(dict(fen=s["board"].fen(), status=s["status"], played=s["played"], replies=s["replies"]))
            if u.path != "/play":
                return self._send(dict(error="unknown endpoint"))
            if s["status"] != "playing":
                return self._send(dict(status=s["status"], message="this puzzle is finished"))
            b, moves = s["board"], KEY[q]["moves"]
            try:
                mv = b.parse_san(qs.get("move", ""))
            except Exception:  # noqa: BLE001
                return self._send(dict(error="illegal or unparsable move (not counted)", fen=b.fen()))
            sol = chess.Move.from_uci(moves[s["ply"]])
            last = s["ply"] + 1 >= len(moves)
            ok = mv == sol
            if not ok and last:
                y = b.copy()
                y.push(mv)
                ok = y.is_checkmate()
            s["played"].append(b.san(mv))
            if not ok:
                s["status"] = "failed"
                _save()
                return self._send(dict(status="failed", message="wrong move; the puzzle is over"))
            b.push(mv)
            s["ply"] += 1
            if s["ply"] >= len(moves):
                s["status"] = "solved"
                _save()
                return self._send(dict(status="solved", message="correct; puzzle solved"))
            rep = chess.Move.from_uci(moves[s["ply"]])
            rsan = b.san(rep)
            b.push(rep)
            s["ply"] += 1
            s["replies"].append(rsan)
            _save()
            return self._send(dict(status="playing", message="correct", opponent_reply=rsan, fen=b.fen()))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sv = sub.add_parser("serve")
    sv.add_argument("--key", required=True)
    sv.add_argument("--port", type=int, default=8765)
    sv.add_argument("--log", required=True)
    for name in ("play", "state"):
        p = sub.add_parser(name)
        p.add_argument("--cond", required=True)
        p.add_argument("--q", required=True)
        p.add_argument("--port", type=int, default=8765)
        if name == "play":
            p.add_argument("--move", required=True)
    a = ap.parse_args()
    if a.cmd == "serve":
        global LOGPATH
        KEY.update(json.load(open(a.key)))
        LOGPATH = a.log
        print(f"referee: {len(KEY)} puzzles on 127.0.0.1:{a.port}", flush=True)
        ThreadingHTTPServer(("127.0.0.1", a.port), H).serve_forever()
    else:
        qs = urllib.parse.urlencode(dict(cond=a.cond, q=a.q, **({"move": a.move} if a.cmd == "play" else {})))
        print(urllib.request.urlopen(f"http://127.0.0.1:{a.port}/{a.cmd}?{qs}").read().decode())


if __name__ == "__main__":
    main()
