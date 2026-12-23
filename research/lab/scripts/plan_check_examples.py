import chess, chess.pgn, sys, json
sys.path.insert(0,'.')
from cu.engine import EnginePool
from lab import plan_play as PP
def main():
    pos = {
     "carlsbad_mg": "r1bq1rk1/pp2bppp/2n2n2/2pp4/3P4/2NBPN2/PP3PPP/R2QK2R w KQ - 0 9",
     "carlsbad_minority": "r1bq1rk1/pp1nbppp/2p2n2/3p2B1/3P4/2NBP3/PPQ1NPPP/R3K2R w KQ - 0 10",
     "kid_chain": "r1bq1rk1/pppnn1bp/3p2p1/3Ppp2/2P1P3/2N2P2/PP2B1PP/R1BQNRK1 w - - 0 11",
     "iqp_white": "r1bq1rk1/pp2bppp/2n1pn2/8/3P4/2NB1N2/PP3PPP/R1BQ1RK1 w - - 0 9",
    }
    def game_pos(pgn, ply):
        g=chess.pgn.read_game(open(pgn)); b=g.board()
        for i,m in enumerate(g.mainline_moves()):
            if i==ply: break
            b.push(m)
        return b.fen()
    pos["game2_move20_white"]=game_pos('/home/claude/blind_run2/game.pgn',38)
    pos["game2_move20_black"]=game_pos('/home/claude/blind_run2/game.pgn',39)
    pos["game1_move12_white"]=game_pos('/home/claude/blind_run/game.pgn',22)
    out={}
    with EnginePool(workers=2, cache_path="/tmp/pp.sqlite") as pool:
        for k,f in pos.items():
            b=chess.Board(f); rep=PP.middlegame_report(pool,b,nodes=300_000); out[k]=rep
            print("==",k,rep['phase'],[n['id'] for n in rep['named']]); print(PP.render(rep)); print()
    json.dump(out,open('/tmp/pp_out.json','w'),indent=1)


if __name__ == "__main__":
    main()
