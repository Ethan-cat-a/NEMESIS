#!/usr/bin/env python3
"""NEMESIS 3.1 Siege prototype: Stockfish-backed UCI engine, not a neural-net fork."""
import os
import sys
import threading
import shutil
import time
import chess
import chess.engine

VERSION = "3.2.0-alpha"
# Curated seed repertoire. Each entry is a legal SAN line, favoring one side.
LINES = [
    ("w", "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 d6 c3 O-O h3"),
    ("w", "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Qe2 b5 Bb3 O-O c3"),
    ("w", "e4 e5 Nf3 Nc6 Bb5 Nf6 O-O Nxe4 d4 Nd6 Bxc6 dxc6 dxe5 Nf5 Qxd8+ Kxd8"),
    ("w", "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 O-O a4"),
    ("w", "e4 e5 Nf3 Nc6 Bb5 f5 Nc3 fxe4 Nxe4 Nf6"),
    ("w", "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 Be3"),
    ("w", "e4 c5 Nf3 Nc6 d4 cxd4 Nxd4 Nf6 Nc3 e5 Ndb5"),
    ("w", "e4 e6 d4 d5 Nc3 Nf6 e5"),
    ("w", "e4 c6 d4 d5 e5 Bf5 Nf3"),
    ("w", "e4 d5 exd5 Qxd5 Nc3"),
    ("b", "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 O-O c3 d5 exd5 Nxd5 Nxe5 Nxe5 Rxe5 c6 d4 Bd6 Re1 Qh4 g3 Qh3"),
    ("b", "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 O-O a4 Bb7"),
    ("b", "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 d6 c3 O-O"),
    ("b", "e4 e5 Nf3 Nc6 Bb5 f5 Nc3 fxe4 Nxe4 Nf6"),
    ("b", "e4 e5 Nf3 Nc6 Bc4 Nf6 d3 Bc5"),
    ("b", "e4 e5 Nf3 Nc6 d4 exd4 Nxd4 Nf6"),
    ("b", "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6"),
    ("b", "e4 c5 Nf3 Nc6 d4 cxd4 Nxd4 Nf6 Nc3 e5"),
    ("b", "d4 Nf6 c4 g6 Nc3 Bg7 e4 d6 Nf3 O-O Be2 e5"),
    ("b", "d4 Nf6 c4 g6 Nc3 d5 cxd5 Nxd5 e4 Nxc3 bxc3 Bg7"),
    ("b", "d4 Nf6 Nf3 g6 Bf4 Bg7 e3 O-O"),
    ("b", "c4 Nf6 Nc3 e5"),
    ("b", "Nf3 Nf6 g3 g6 Bg2 Bg7"),
]
VALUES = {chess.PAWN:1, chess.KNIGHT:3, chess.BISHOP:3, chess.ROOK:5, chess.QUEEN:9, chess.KING:0}
def key(board):
    return " ".join(board.fen().split()[:4])

def make_book():
    book = {}
    for side, line in LINES:
        board = chess.Board()
        for san in line.split():
            move = board.parse_san(san)
            if board.turn == (side == "w"):
                book.setdefault(key(board), set()).add(move)
            board.push(move)
    return book

BOOK = make_book()

def material(board):
    return sum(VALUES[p.piece_type] for p in board.piece_map().values())

def zone_pressure(board, color):
    king = board.king(not color)
    if king is None:
        return 0
    zone = chess.SquareSet(chess.BB_KING_ATTACKS[king] | chess.BB_SQUARES[king])
    return sum(min(2, len(board.attackers(color, sq))) for sq in zone)

def threats(board, color):
    # A proxy for latent pressure, not proof of a winning tactic.
    return sum(min(5, VALUES[p.piece_type]) for sq,p in board.piece_map().items()
               if p.color != color and p.piece_type != chess.KING
               and board.is_attacked_by(color, sq)
               and not board.is_attacked_by(not color, sq))

def phase(board, evaluation):
    if material(board) <= 20 or evaluation >= 250:
        return "precision"
    if board.fullmove_number <= 8:
        return "observer"
    if zone_pressure(board, board.turn) >= 6:
        return "executioner"
    return "strangler"

def legacy_style(board, move, mode):
    color = board.turn
    quiet = not board.is_capture(move) and not board.gives_check(move)
    baseline = zone_pressure(board, color)
    nxt = board.copy(stack=False)
    nxt.push(move)
    mobility = nxt.legal_moves.count()
    pressure = zone_pressure(nxt, color) - baseline
    latent = threats(nxt, color)
    restrict = 18 - mobility
    if mode == "observer":
        return 8*pressure + 2*restrict + 3*latent + 4*quiet
    if mode == "strangler":
        return 5*pressure + 5*restrict + 6*latent + 9*quiet
    if mode == "executioner":
        return 12*pressure + 3*restrict + 7*latent + 5*quiet + 7*board.gives_check(move)
    return 0

def relative_rank(square, color):
    rank = chess.square_rank(square)
    return rank if color else 7-rank

def pawn_pressure(board, color):
    """Territorial pawn pressure, supported wedges and advanced passed pawns."""
    pawns = board.pieces(chess.PAWN, color)
    enemy = board.pieces(chess.PAWN, not color)
    controlled = set()
    value = 0
    for sq in pawns:
        rank = relative_rank(sq, color)
        if rank >= 3:
            controlled.update(t for t in board.attacks(sq) if relative_rank(t,color)>=4)
        if rank >= 4 and board.is_attacked_by(color, sq):
            value += 2*(rank-3)
        passed = not any(abs(chess.square_file(sq)-chess.square_file(e))<=1
                         and relative_rank(e,color)>rank for e in enemy)
        if passed and rank >= 3:
            value += rank-2
    return value+len(controlled)

def rook_invasion(board, color):
    """Reward active rooks on open/semi-open files and the opposing seventh rank."""
    own = board.pieces(chess.PAWN, color)
    enemy = board.pieces(chess.PAWN, not color)
    value = 0
    for sq in board.pieces(chess.ROOK,color):
        file = chess.square_file(sq)
        if not any(chess.square_file(p)==file for p in own):
            value += 2 if any(chess.square_file(p)==file for p in enemy) else 3
        rank = relative_rank(sq,color)
        if rank >= 5:
            value += 2*(rank-4)
            if board.is_attacked_by(color,sq):
                value += 2
    return value

def tactical_pressure(board, color):
    """Approximate multiple simultaneous threats; not a static exchange evaluator."""
    total = 0
    for sq,piece in board.piece_map().items():
        if piece.color == color or piece.piece_type == chess.KING:
            continue
        attackers = board.attackers(color,sq)
        if not attackers:
            continue
        defenders = board.attackers(not color,sq)
        cheap = min(VALUES[board.piece_type_at(a)] if board.piece_type_at(a)!=chess.KING else 10 for a in attackers)
        if not defenders or cheap < VALUES[piece.piece_type]:
            total += min(5,VALUES[piece.piece_type])
    return total

def safe_reply_count(board):
    """Count plausible replies, discounting undefended moves into cheaper attacks.
    This is a positional proxy, not a proof that a reply is tactically sound.
    """
    color = board.turn
    count = 0
    for move in board.legal_moves:
        p = board.piece_type_at(move.from_square)
        if p == chess.KING or board.is_capture(move) or board.gives_check(move):
            count += 1
            continue
        attackers = board.attackers(not color,move.to_square)
        value = VALUES[p]
        if not any((VALUES[board.piece_type_at(a)] if board.piece_type_at(a)!=chess.KING else 10)<value for a in attackers):
            count += 1
    return count

def siege_features(board, move):
    color = board.turn
    after = board.copy(stack=False)
    after.push(move)
    before = board.copy(stack=False)
    before.turn = not color
    before.ep_square = None
    # If the hypothetical opponent turn is invalid (e.g. a king is in check),
    # omit the comparison rather than rewarding artificial forced responses.
    restriction = 0
    if not board.is_check() and not after.is_check() and before.is_valid():
        restriction = safe_reply_count(before)-safe_reply_count(after)
    return {
        "pawns": pawn_pressure(after,color)-pawn_pressure(board,color),
        "rooks": rook_invasion(after,color)-rook_invasion(board,color),
        "restriction": restriction,
        "threats": tactical_pressure(after,color)-tactical_pressure(board,color),
        "counterplay": zone_pressure(board,not color)-zone_pressure(after,not color),
        "king_pressure": zone_pressure(after,color)-zone_pressure(board,color),
    }

def siege_bonus(board, move, mode):
    if mode == "precision":
        return 0
    f = siege_features(board,move)
    weights = {
        "observer": (4,2,1,2,4,2),
        "strangler": (6,6,4,4,5,2),
        "executioner": (3,7,2,6,3,7),
    }[mode]
    raw = sum(v*w for v,w in zip(f.values(),weights))
    # A bounded bonus cannot replace the objective evaluation gate.
    return max(-45,min(45,raw))

def reply_difficulty(scores):
    """Opponent-perspective centipawn scores from a comparable reply search."""
    if len(scores)<2:
        return 0
    ordered = sorted(scores, reverse=True)
    close = sum(ordered[0]-s <= 35 for s in ordered)
    gap = min(100, ordered[0]-ordered[1])
    return min(20, (len(ordered)-close)*3 + gap//10)

def probe_replies(engine, board, infos, budget, cancel, game, max_loss):
    """Bounded second-pass search. Missing or incomplete probes add no bonus."""
    if budget < 0.09 or max_loss == 0:
        return {}
    ranked = sorted(infos,key=lambda i:i["score"].pov(board.turn).score(mate_score=100000),reverse=True)
    best = ranked[0]["score"].pov(board.turn)
    if best.is_mate() or any(i["score"].pov(board.turn).is_mate() for i in ranked):
        return {}
    cp = best.score()
    mode = phase(board,cp)
    if mode in ("observer","precision") or cp<=-250:
        return {}
    cap = min(max_loss,40 if mode=="strangler" else 50)
    eligible = [i for i in ranked if cp-i["score"].pov(board.turn).score() <= cap
                and not board.gives_check(i["pv"][0])][:3]
    if len(eligible)<2:
        return {}
    deadline=time.monotonic()+budget
    result={}
    for i,info in enumerate(eligible):
        remaining=deadline-time.monotonic()
        if cancel.is_set() or remaining<0.025:
            return {}
        move=info["pv"][0]
        child=board.copy()
        child.push(move)
        count=min(4,child.legal_moves.count())
        if count<2 or child.is_game_over():
            return {}
        replies=engine.analyse(child,chess.engine.Limit(depth=6,time=remaining/(len(eligible)-i)),multipv=count,game=game)
        if len(replies)!=count or any(r.get("depth")!=6 or r.get("lowerbound") or r.get("upperbound") or
                "score" not in r or r["score"].pov(child.turn).is_mate() for r in replies):
            return {}
        result[move]=reply_difficulty([r["score"].pov(child.turn).score() for r in replies])
    return result

def select(board, infos, max_loss=40, siege_strength=100, reply_bonus=None):
    ranked = sorted(infos, key=lambda i:i["score"].pov(board.turn).score(mate_score=100000), reverse=True)
    best = ranked[0]
    best_score = best["score"].pov(board.turn).score(mate_score=100000)
    if any(i["score"].pov(board.turn).is_mate() for i in ranked) or best_score <= -250:
        return best["pv"][0], "precision"
    mode = phase(board, best_score)
    if mode == "precision" or max_loss == 0:
        return best["pv"][0], mode
    cap = min(max_loss, {"observer":25, "strangler":40, "executioner":50}[mode])
    candidates = [i for i in ranked if best_score-i["score"].pov(board.turn).score(mate_score=100000) <= cap]
    def score(i):
        move = i["pv"][0]
        cp = i["score"].pov(board.turn).score(mate_score=100000)
        book_bonus = 55 if move in BOOK.get(key(board), ()) and mode == "observer" else 0
        # Keep the baseline style selectable, while Siege adds positional features.
        old = legacy_style(board,move,mode)
        bonus = siege_bonus(board,move,mode)*siege_strength/100 if siege_strength else 0
        return cp + old + bonus + book_bonus + (reply_bonus or {}).get(move,0)
    return max(candidates, key=score)["pv"][0], mode

def stockfish_path():
    explicit = os.getenv("STOCKFISH_PATH")
    if explicit:
        return explicit
    local = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor", "stockfish", "src", "stockfish")
    for candidate in (local, shutil.which("stockfish"), "/usr/games/stockfish", "/opt/homebrew/bin/stockfish", "/usr/local/bin/stockfish"):
        if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    raise FileNotFoundError("Stockfish not found; install it or set STOCKFISH_PATH")

def complete_candidates(iterations, count):
    """Select the deepest complete MultiPV iteration, never mix search depths."""
    for depth in sorted(iterations, reverse=True):
        group = iterations[depth]
        if all(i in group for i in range(1, count+1)):
            result = [group[i] for i in range(1,count+1)]
            if len({i["pv"][0] for i in result}) == count:
                return result
    # If stopped before the first complete iteration, use only the best line.
    for depth in sorted(iterations, reverse=True):
        if 1 in iterations[depth]:
            return [iterations[depth][1]]
    return []

class UCI:
    def __init__(self):
        self.engine = None
        self.board = chess.Board()
        self.thread = None
        self.cancel = threading.Event()
        self.depth = 13
        self.loss = 40
        self.multipv = 6
        self.siege_strength = 100
        self.deception = 100
        self.threads = 1
        self.hash = 64
        self.lock = threading.Lock()
        self.game = object()
    def send(self, text):
        with self.lock:
            print(text, flush=True)
    def open(self):
        if self.engine is None:
            engine = chess.engine.SimpleEngine.popen_uci(stockfish_path(), timeout=10)
            try:
                if "stockfish" not in engine.id.get("name", "").lower():
                    raise RuntimeError("Configured backend is not Stockfish")
                engine.configure({"Threads":self.threads, "Hash":self.hash})
                engine.ping()
            except Exception:
                engine.close()
                raise
            self.engine = engine
            self.send("info string backend "+engine.id.get("name", "Stockfish"))
        else:
            self.engine.configure({"Threads":self.threads, "Hash":self.hash})
    def stop(self):
        self.cancel.set()
        if self.thread is not None:
            self.thread.join()
            self.thread = None
    def position(self, args):
        if args[0] == "startpos":
            b = chess.Board()
            tail = args[1:]
        elif args[0] == "fen":
            b = chess.Board(" ".join(args[1:7]))
            tail = args[7:]
        else:
            raise ValueError("expected startpos or fen")
        if tail:
            if tail[0] != "moves":
                raise ValueError("expected moves")
            for uci in tail[1:]:
                b.push_uci(uci)
        self.board = b
    def search(self, board, args):
        roots = list(board.legal_moves)
        try:
            fields = {}
            idx = 0
            while idx < len(args):
                word = args[idx]; idx += 1
                if word == "searchmoves":
                    moves = []
                    while idx < len(args):
                        try:
                            m = board.parse_uci(args[idx])
                        except ValueError:
                            break
                        moves.append(m); idx += 1
                    roots = moves
                elif word in ("wtime","btime","winc","binc","movetime","depth","nodes","movestogo","mate") and idx < len(args):
                    fields[word] = int(args[idx]); idx += 1
            if not roots:
                self.send("bestmove 0000")
                return
            clock = fields.get("wtime" if board.turn else "btime")
            inc = fields.get("winc" if board.turn else "binc",0)
            budget = fields.get("movetime", 1000 if clock is None else min(max(10, clock-60), max(10, clock//30+inc//2)))
            budget = min(3000, max(5, budget))
            self.open()
            probe_enabled = self.deception and self.loss and budget>=800 and "nodes" not in fields and "depth" not in fields
            started=time.monotonic()
            reserve=budget/1000*0.25 if probe_enabled else 0
            limit = chess.engine.Limit(time=budget/1000-reserve, depth=min(self.depth, fields.get("depth",self.depth)), nodes=fields.get("nodes"))
            iterations = {}
            count = min(self.multipv, len(roots))
            with self.engine.analysis(board, limit, multipv=count, root_moves=roots, game=self.game) as analysis:
                for info in analysis:
                    if "pv" in info and "score" in info and info["pv"]:
                        if not info.get("lowerbound") and not info.get("upperbound") and info["pv"][0] in roots:
                            iterations.setdefault(info.get("depth",0), {})[info.get("multipv",1)] = info
                    if self.cancel.is_set():
                        analysis.stop()
                        break
            coherent = complete_candidates(iterations, count)
            if coherent:
                bonus={}
                if probe_enabled and not self.cancel.is_set():
                    remaining=min(reserve,max(0,budget/1000-(time.monotonic()-started)-0.02))
                    bonus=probe_replies(self.engine,board,coherent,remaining,self.cancel,self.game,self.loss)
                    bonus={m:v*self.deception/100 for m,v in bonus.items()}
                move, mode = select(board, coherent, self.loss, self.siege_strength, bonus)
                if bonus:
                    self.send("info string Deception "+" ".join(f"{m.uci()}={v:.1f}" for m,v in bonus.items()))
                chosen = next(i for i in coherent if i["pv"][0] == move)
                val = chosen["score"].pov(board.turn)
                cp = val.score()
                score = "mate "+str(val.mate()) if val.is_mate() else "cp "+str(cp)
                self.send("info depth "+str(chosen.get("depth",0))+" score "+score+" pv "+" ".join(m.uci() for m in chosen["pv"]))
                self.send("info string NEMESIS phase "+mode)
                if self.siege_strength and mode != "precision":
                    metrics = siege_features(board,move)
                    self.send("info string Siege "+" ".join(f"{k}={v:+d}" for k,v in metrics.items()))
                self.send("bestmove "+move.uci())
                return
            raise RuntimeError("Stockfish returned no usable search result")
        except Exception as exc:
            self.send("info string engine error: "+str(exc).replace("\n"," "))
            if self.engine:
                self.engine.close()
                self.engine = None
            self.send("bestmove 0000")
    def run(self):
        for raw in sys.stdin:
            parts=raw.strip().split()
            if not parts: continue
            cmd,*args=parts
            try:
                if cmd=="uci":
                    self.send("id name NEMESIS "+VERSION)
                    self.send("id author NOVA / Stockfish contributors")
                    for name,default,lo,hi in [("Depth",13,1,40),("MaxLoss",40,0,100),("Candidates",6,1,12),("SiegeStrength",100,0,100),("Deception",100,0,100),("Threads",1,1,16),("Hash",64,16,1024)]:
                        self.send(f"option name {name} type spin default {default} min {lo} max {hi}")
                    self.send("uciok")
                elif cmd=="isready":
                    if not (self.thread and self.thread.is_alive()):
                        self.open()
                        self.engine.ping()
                    self.send("readyok")
                elif cmd=="setoption":
                    self.stop()
                    name=args[1].lower()
                    attr,lo,hi={"depth":("depth",1,40),"maxloss":("loss",0,100),"candidates":("multipv",1,12),"siegestrength":("siege_strength",0,100),"deception":("deception",0,100),"threads":("threads",1,16),"hash":("hash",16,1024)}[name]
                    setattr(self,attr,max(lo,min(hi,int(args[-1]))))
                elif cmd=="position":
                    self.stop(); self.position(args)
                elif cmd=="go":
                    self.stop(); self.cancel.clear()
                    self.thread=threading.Thread(target=self.search,args=(self.board.copy(),args),daemon=True)
                    self.thread.start()
                elif cmd=="stop":
                    self.stop()
                elif cmd=="ucinewgame":
                    self.stop(); self.board=chess.Board(); self.game=object()
                elif cmd=="quit":
                    break
            except Exception as exc:
                self.send("info string command error: "+str(exc).replace("\n"," "))
                if cmd == "isready":
                    return
        self.stop()
        if self.engine: self.engine.quit()

if __name__ == "__main__":
    UCI().run()
