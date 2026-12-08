import os
import shutil
import subprocess
import sys
import unittest
import chess
import chess.engine
from nemesis import BOOK, LINES, key, select, stockfish_path, complete_candidates, pawn_pressure, rook_invasion, siege_features, siege_bonus, tactical_pressure, reply_difficulty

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
    def test_supported_pawn_wedge(self):
        b=chess.Board("4k3/8/8/4P3/3P4/8/8/6K1 w - - 0 1")
        self.assertTrue(b.is_valid())
        self.assertGreater(pawn_pressure(b,chess.WHITE),0)
        self.assertEqual(pawn_pressure(b,chess.WHITE),pawn_pressure(b.mirror(),chess.BLACK))
    def test_rook_invasion(self):
        b=chess.Board("4k3/8/8/8/8/8/R7/6K1 w - - 0 1")
        move=b.parse_san("Ra7")
        after=b.copy(); after.push(move)
        self.assertGreater(rook_invasion(after,chess.WHITE),rook_invasion(b,chess.WHITE))
        self.assertEqual(rook_invasion(after,chess.WHITE),rook_invasion(after.mirror(),chess.BLACK))
        self.assertGreater(siege_features(b,move)["rooks"],0)
    def test_check_not_counted_as_suffocation(self):
        b=chess.Board("4k3/8/8/8/8/8/R7/6K1 w - - 0 1")
        self.assertEqual(siege_features(b,b.parse_san("Ra8+"))["restriction"],0)
    def test_siege_gate_and_zero_loss(self):
        b=chess.Board()
        moves=[b.parse_san("Nf3"),b.parse_san("e4")]
        infos=[{"pv":[m],"score":chess.engine.PovScore(chess.engine.Cp(cp),chess.WHITE)}
               for m,cp in zip(moves,[50,49])]
        for strength in [0,50,100]:
            self.assertEqual(select(b,infos,0,strength)[0],moves[0])
            self.assertLessEqual(abs(siege_bonus(b,moves[1],"observer")),45)
    def test_precision_uses_best_move(self):
        b=chess.Board("4k3/8/8/8/8/8/R7/6K1 w - - 0 1")
        moves=[b.parse_san("Ra3"),b.parse_san("Ra7")]
        infos=[{"pv":[m],"score":chess.engine.PovScore(chess.engine.Cp(cp),chess.WHITE)}
               for m,cp in zip(moves,[300,299])]
        self.assertEqual(select(b,infos,40,100),(moves[0],"precision"))
    def test_reply_difficulty(self):
        self.assertEqual(reply_difficulty([50,49,48,47]),0)
        self.assertGreater(reply_difficulty([50,-50,-70,-90]),reply_difficulty([50,49,48,47]))
        self.assertLessEqual(reply_difficulty([1000,-1000,-2000,-3000]),20)
        self.assertEqual(reply_difficulty([50]),0)
    def test_deception_does_not_bypass_guard(self):
        b=chess.Board()
        a,z=b.parse_san("Nf3"),b.parse_san("e4")
        infos=[{"pv":[m],"score":chess.engine.PovScore(chess.engine.Cp(cp),b.turn)}
               for m,cp in [(a,100),(z,50)]]
        self.assertEqual(select(b,infos,40,100,{z:20})[0],a)
        self.assertEqual(select(b,infos,0,100,{z:20})[0],a)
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
    def test_complete_iterations(self):
        a={"pv":[chess.Move.from_uci("e2e4")]}
        b={"pv":[chess.Move.from_uci("d2d4")]}
        self.assertEqual(complete_candidates({10:{1:a,2:b},11:{1:b}},2),[a,b])
        self.assertEqual(complete_candidates({11:{1:a}},2),[a])
        self.assertEqual(complete_candidates({10:{1:a,2:a},11:{1:b}},2),[b])
    def test_uci_smoke(self):
        try:
            path=stockfish_path()
        except FileNotFoundError:
            if os.getenv("REQUIRE_STOCKFISH") == "1":
                raise
            self.skipTest("Stockfish not installed")
        self.assertTrue(os.path.isfile(path) or shutil.which(path))
        engine=chess.engine.SimpleEngine.popen_uci([sys.executable,os.path.join(os.path.dirname(__file__),"nemesis.py")])
        try:
            b=chess.Board()
            result=engine.play(b,chess.engine.Limit(time=0.3))
            self.assertIn(result.move,b.legal_moves)
        finally:
            engine.quit()

if __name__=="__main__":
    unittest.main()
