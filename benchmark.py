"""Controlled local head-to-head games; no claim of Lichess Elo."""
import argparse
import sys
from pathlib import Path
import chess
import chess.engine
import chess.pgn
from nemesis import stockfish_path

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--pairs",type=int,default=5)
    p.add_argument("--ms",type=int,default=500)
    p.add_argument("--pgn",default="benchmark.pgn")
    p.add_argument("--siege-strength",type=int,choices=range(101),default=100)
    p.add_argument("--max-loss",type=int,choices=range(101),default=40)
    a=p.parse_args()
    if a.pairs<1 or not 100<=a.ms<=3000:
        p.error("use at least one pair and 100–3000 ms per move")
    openings=["e4 e5 Nf3 Nc6 Bb5","e4 c5 Nf3 d6 d4 cxd4 Nxd4","d4 Nf6 c4 g6 Nc3 Bg7","d4 d5 c4 e6","c4 e5 Nc3 Nf6"]
    nem=chess.engine.SimpleEngine.popen_uci([sys.executable,str(Path(__file__).with_name("nemesis.py"))])
    sf=None
    scores={"win":0,"draw":0,"loss":0,"unfinished":0}
    try:
        sf=chess.engine.SimpleEngine.popen_uci(stockfish_path())
        sf.configure({"Threads":1,"Hash":64})
        nem.configure({"Threads":1,"Hash":64,"Depth":40,"MaxLoss":a.max_loss,"Candidates":6,"SiegeStrength":a.siege_strength})
        print("Baseline:",sf.id,"NEMESIS:",nem.id,flush=True)
        with open(a.pgn,"w",encoding="utf-8") as out:
            for pair in range(a.pairs):
                for color in (chess.WHITE,chess.BLACK):
                    b=chess.Board()
                    for san in openings[pair%len(openings)].split():
                        b.push_san(san)
                    game=chess.pgn.Game.from_board(b)
                    game.headers["White"]="NEMESIS" if color else sf.id["name"]
                    game.headers["Black"]=sf.id["name"] if color else "NEMESIS"
                    game.headers["Event"]="NEMESIS equal-time benchmark"
                    game.headers["SiegeStrength"]=str(a.siege_strength)
                    game.headers["MaxLoss"]=str(a.max_loss)
                    game.headers["MoveTimeMs"]=str(a.ms)
                    node=game.end()
                    token=object()
                    while not b.is_game_over(claim_draw=True) and b.ply()<400:
                        engine=nem if b.turn==color else sf
                        result=engine.play(b,chess.engine.Limit(time=a.ms/1000),game=token)
                        if result.move not in b.legal_moves:
                            raise RuntimeError("Engine returned no legal move")
                        b.push(result.move)
                        node=node.add_variation(result.move)
                    outcome=b.outcome(claim_draw=True)
                    game.headers["Result"]=outcome.result() if outcome else "*"
                    label="unfinished" if not outcome else "draw" if outcome.winner is None else "win" if outcome.winner==color else "loss"
                    scores[label]+=1
                    print(game,file=out,end="\n\n",flush=True)
                    print(pair+1,"white" if color else "black",label,scores,flush=True)
        print("Final:",scores)
    finally:
        if sf: sf.quit()
        nem.quit()

if __name__=="__main__":
    main()
