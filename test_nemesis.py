import os
import shutil
import subprocess
import sys
import unittest
import chess
import chess.engine
from nemesis import BOOK, LINES, key, select

class TestNemesis(unittest.TestCase):
    def test_book_legal(self):
        for color, line in LINES:
            b = chess.Board()
            for san in line.split():
                move = b.parse_san(san)
                if b.turn == (color=="w"):
                    self.assertIn(move, BOOK[key(b)])
                b.push(move)
    def test_spanish(self):
        b = chess.Board()
        for san in "e4 e5 Nf3 Nc6".split():
            b.push_san(san)
        self.assertEqual(BOOK[key(b)], {b.parse_san("Bb5")})
    def test_evaluation_guard(self):
        b = chess.Board()
        infos = [
            {"pv":[b.parse_san("d4")],"score":chess.engine.PovScore(chess.engine.Cp(100),chess.WHITE)},
            {"pv":[b.parse_san("e4")],"score":chess.engine.PovScore(chess.engine.Cp(0),chess.WHITE)},
        ]
        self.assertEqual(select(b,infos,40)[0],b.parse_san("d4"))
    def test_mate_priority(self):
        b=chess.Board("7k/5Q2/6K1/8/8/8/8/8 w - - 0 1")
        mate=next(m for m in b.legal_moves if b.gives_check(m) and self.is_mate(b,m))
        other=next(m for m in b.legal_moves if m!=mate)
        infos=[{"pv":[mate],"score":chess.engine.PovScore(chess.engine.Mate(1),chess.WHITE)},
               {"pv":[other],"score":chess.engine.PovScore(chess.engine.Cp(800),chess.WHITE)}]
        self.assertEqual(select(b,infos)[0],mate)
    @staticmethod
    def is_mate(b,m):
        c=b.copy(); c.push(m); return c.is_checkmate()
    def test_uci_smoke(self):
        path=os.getenv("STOCKFISH_PATH","stockfish")
        if not (os.path.isfile(path) or shutil.which(path)):
            self.skipTest("Stockfish not installed")
        engine=chess.engine.SimpleEngine.popen_uci([sys.executable,os.path.join(os.path.dirname(__file__),"nemesis.py")])
        try:
            b=chess.Board()
            result=engine.play(b,chess.engine.Limit(time=0.3))
            self.assertIn(result.move,b.legal_moves)
        finally:
            engine.quit()

if __name__=="__main__":
    unittest.main()
