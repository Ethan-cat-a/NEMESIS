"""NEMESIS Arena: HTTP rules and original Python move selection."""
from pathlib import Path
import re
import json
import urllib.request
import urllib.parse
import chess
import chess.engine
import chess.pgn
from flask import Flask, request, jsonify, send_file, Response, abort
from nemesis import VERSION, select, phase, reply_difficulty

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 32768
BASE = Path(__file__).resolve().parent
CLIENT_ID = "nemesis-arena"

@app.after_request
def headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response

def board_from(data):
    moves = data.get("moves", [])
    if not isinstance(moves, list) or len(moves) > 1000:
        raise ValueError("Invalid move history")
    board = chess.Board()
    for move in moves:
        if not isinstance(move, str) or not re.fullmatch(r"[a-h][1-8][a-h][1-8][qrbn]?", move):
            raise ValueError("Invalid move")
        if board.is_game_over():
            raise ValueError("Game already ended")
        board.push_uci(move)
    return board

def state(board):
    outcome = board.outcome(claim_draw=True)
    return {"fen": board.fen(), "turn": "white" if board.turn else "black",
            "pieces": {chess.square_name(s): p.symbol() for s,p in board.piece_map().items()},
            "legal": [] if outcome else [m.uci() for m in board.legal_moves],
            "check": board.is_check(),
            "result": outcome.result() if outcome else None,
            "reason": outcome.termination.name.lower().replace("_"," ") if outcome else None}

def parse_infos(board, rows, maximum=6):
    if not isinstance(rows, list) or not 1 <= len(rows) <= maximum:
        raise ValueError("Invalid search result")
    infos, seen = [], set()
    for row in rows:
        move = board.parse_uci(row["move"])
        if move in seen:
            raise ValueError("Duplicate candidate")
        seen.add(move)
        value = row["score"]
        if type(value) is not int or abs(value) > 100000 or row["kind"] not in ("cp", "mate"):
            raise ValueError("Invalid evaluation")
        score = chess.engine.Cp(value) if row["kind"] == "cp" else chess.engine.Mate(value)
        infos.append({"pv":[move], "score":chess.engine.PovScore(score, board.turn)})
    return infos

def targets(board, infos):
    ranked = sorted(infos,key=lambda i:i["score"].pov(board.turn).score(mate_score=100000),reverse=True)
    best = ranked[0]["score"].pov(board.turn)
    if any(i["score"].pov(board.turn).is_mate() for i in ranked):
        return []
    cp = best.score()
    mode = phase(board,cp)
    if mode in ("observer","precision") or cp <= -250:
        return []
    eligible = [i["pv"][0] for i in ranked if cp-i["score"].pov(board.turn).score() <= 40
                and not board.gives_check(i["pv"][0])][:3]
    if len(eligible)<2:
        return []
    result=[]
    for move in eligible:
        child=board.copy()
        child.push(move)
        count=min(4,child.legal_moves.count())
        if count<2 or child.is_game_over():
            return []
        result.append({"move":move.uci(),"count":count})
    return result

@app.get("/")
def index():
    return send_file(BASE / "arena.html")

@app.get("/mascot.webp")
def mascot():
    return send_file(BASE / "assets" / "siege-logo.webp")

# The build creates these in a bundled directory, not the static output.
ENGINE=BASE / "engine_assets"
WORKER_PREFIX=r"""
const arenaFetch=self.fetch.bind(self);
self.fetch=async function(input,init){
  const url=typeof input==="string"?input:(input.url||String(input));
  if(url.includes("stockfish-18-lite-single.wasm")){
    const chunks=await Promise.all([0,1,2].map(async n=>{
      const response=await arenaFetch("/engine/part/"+n);
      if(!response.ok)throw Error("Engine asset unavailable");
      return response.arrayBuffer();
    }));
    return new Response(new Blob(chunks),{headers:{"Content-Type":"application/wasm"}});
  }
  return arenaFetch(input,init);
};
"""

@app.get("/engine/stockfish-18-lite-single.js")
def worker_js():
    source=ENGINE / "stockfish-18-lite-single.js"
    if not source.is_file():
        abort(503)
    return Response(WORKER_PREFIX+"\n"+source.read_text(),mimetype="text/javascript",
                    headers={"Cache-Control":"public, max-age=86400"})

@app.get("/engine/part/<int:index>")
def wasm_part(index):
    source=ENGINE / "stockfish-18-lite-single.wasm"
    if index not in (0,1,2) or not source.is_file():
        abort(404)
    with source.open("rb") as f:
        f.seek(index*3000000)
        data=f.read(3000000)
    return Response(data,mimetype="application/octet-stream",headers={"Cache-Control":"public, max-age=86400"})

@app.get("/engine/SOURCE.txt")
@app.get("/engine/COPYING.txt")
def engine_license():
    return send_file(ENGINE / request.path.rsplit("/",1)[1],mimetype="text/plain")

@app.get("/api/health")
def health():
    return jsonify(ok=True, version=VERSION, engine="Stockfish 18 browser + NEMESIS Python selection")

@app.post("/api/state")
def game_state():
    try:
        board=board_from(request.get_json())
        result=state(board)
        if board.move_stack:
            move=board.pop()
            result["san"]=board.san(move)
        return jsonify(result)
    except (ValueError, TypeError, KeyError, AttributeError):
        return jsonify(error="Invalid chess move history"),400

@app.post("/api/plan")
def plan():
    try:
        data=request.get_json()
        board=board_from(data)
        infos=parse_infos(board,data["candidates"])
        return jsonify(targets=targets(board,infos))
    except (ValueError, TypeError, KeyError, AttributeError):
        return jsonify(error="Invalid search candidates"),400

@app.post("/api/choose")
def choose():
    try:
        data=request.get_json()
        board=board_from(data)
        if board.is_game_over(claim_draw=True):
            raise ValueError("Game ended")
        infos=parse_infos(board,data["candidates"])
        expected=targets(board,infos)
        supplied=data.get("probes",{})
        bonus={}
        if expected and isinstance(supplied,dict) and set(supplied)=={x["move"] for x in expected}:
            for item in expected:
                child=board.copy()
                move=board.parse_uci(item["move"])
                child.push(move)
                probe=supplied[item["move"]]
                replies=parse_infos(child,probe["rows"],4)
                if probe["depth"] != 6 or len(replies)!=item["count"] or any(i["score"].pov(child.turn).is_mate() for i in replies):
                    bonus={}
                    break
                bonus[move]=reply_difficulty([i["score"].pov(child.turn).score() for i in replies])
        move,mode=select(board,infos,reply_bonus=bonus)
        san=board.san(move)
        board.push(move)
        return jsonify(move=move.uci(),san=san,phase=mode,deception=bool(bonus),state=state(board))
    except (ValueError, TypeError, KeyError, AttributeError):
        return jsonify(error="Invalid search result"),400

@app.post("/api/pgn")
def export_pgn():
    try:
        data=request.get_json()
        board=board_from(data)
        game=chess.pgn.Game.from_board(board)
        player=data.get("player")
        if player not in ("white","black"):
            raise ValueError()
        game.headers["Event"]="NEMESIS Arena"
        game.headers["White"]="Challenger" if player=="white" else "NEMESIS"
        game.headers["Black"]="NEMESIS" if player=="white" else "Challenger"
        result=data.get("result")
        if result in ("1-0","0-1","1/2-1/2"):
            game.headers["Result"]=result
        return jsonify(pgn=str(game))
    except (ValueError, TypeError, KeyError, AttributeError):
        return jsonify(error="Invalid game"),400

@app.post("/api/lichess")
def lichess_identity():
    # Public OAuth client, PKCE. No gameplay scopes, no retained access token.
    try:
        data=request.get_json()
        code, verifier, redirect=data["code"],data["verifier"],data["redirect"]
        if not isinstance(code,str) or not 1<=len(code)<=2048 or not re.fullmatch(r"[A-Za-z0-9._~-]{43,128}",verifier):
            raise ValueError()
        parsed=urllib.parse.urlparse(redirect)
        if parsed.scheme!="https" or parsed.netloc!=request.host or parsed.path!="/" or parsed.query or parsed.fragment:
            raise ValueError()
        body=urllib.parse.urlencode({"grant_type":"authorization_code","code":code,"code_verifier":verifier,
            "redirect_uri":redirect,"client_id":CLIENT_ID}).encode()
        req=urllib.request.Request("https://lichess.org/api/token",data=body,headers={"Content-Type":"application/x-www-form-urlencoded","Accept":"application/json","User-Agent":"NEMESIS-Arena/1.0"})
        with urllib.request.urlopen(req,timeout=10) as res:
            token=json.load(res)["access_token"]
        try:
            auth={"Authorization":"Bearer "+token,"Accept":"application/json","User-Agent":"NEMESIS-Arena/1.0"}
            with urllib.request.urlopen(urllib.request.Request("https://lichess.org/api/account",headers=auth),timeout=10) as res:
                profile=json.load(res)
        finally:
            try:
                urllib.request.urlopen(urllib.request.Request("https://lichess.org/api/token",headers={"Authorization":"Bearer "+token},method="DELETE"),timeout=5).close()
            except Exception:
                pass
        return jsonify(username=profile["username"],id=profile["id"])
    except Exception:
        return jsonify(error="Lichess sign-in could not be completed. Please retry."),400

if __name__=="__main__":
    app.run(port=8000)
