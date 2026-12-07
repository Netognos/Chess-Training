"""Wall readings after every move of a game (raw values), for the annotated report."""
import json
import sys

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__))))
import chess  # noqa: E402
import chess.pgn  # noqa: E402

from nnue_explain.wall import FSF, piece_values_fsf  # noqa: E402

fsf = FSF(sys.argv[1])
game = chess.pgn.read_game(open(sys.argv[2]))
b = game.board()
with open(sys.argv[3], "w") as fh:
    for ply, mv in enumerate(game.mainline_moves()):
        b.push(mv)
        if b.is_game_over() or len(b.piece_map()) <= 4:
            fh.write(json.dumps(dict(ply=ply, walls=[])) + "\n")
            continue
        fh.write(json.dumps(dict(ply=ply, walls=piece_values_fsf(fsf, b.fen(), nodes=120_000))) + "\n")
        fh.flush()
fsf.close()
