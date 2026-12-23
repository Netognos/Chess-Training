import chess, chess.pgn, json, sys
sys.path.insert(0,'.')
from cu.engine import EnginePool
from lab.piece_values import Evaluator, PieceValues, describe
def game_pos(pgn, ply):
    g=chess.pgn.read_game(open(pgn)); b=g.board()
    for i,m in enumerate(g.mainline_moves()):
        if i==ply: break
        b.push(m)
    return b
def main():
    out={}
    with EnginePool(workers=2, cache_path="/tmp/pvg.sqlite") as pool:
        ev=Evaluator(pool, nodes=(300_000, 900_000))
        for k,(pgn,ply) in {"game1_before_12.c5":('/home/claude/blind_run/game.pgn',22),
                            "game2_before_20.Ne5":('/home/claude/blind_run2/game.pgn',38)}.items():
            b=game_pos(pgn,ply); rep=PieceValues(ev,b).report(); out[k]=dict(fen=b.fen(),rep=rep,text=describe(rep))
            print("==",k,b.fen(),"V",rep['V_white'],"scale",rep['scale'])
            print("  scaled:",{n:v['scaled'] for n,v in rep['singles'].items() if v})
            print("  ",describe(rep))
    json.dump(out,open('/tmp/pvg.json','w'),indent=1,default=str)
if __name__=="__main__": main()
