# NEMESIS 3.2.0 — Deception (alpha)

<p align="center"><img src="assets/siege-logo.webp" width="144" alt="NEMESIS Siege mascot artwork"></p>

*Siege-era mascot artwork, retained as the visual identity for Deception.*

## New in 3.2 — Deception

NEMESIS reserves up to 25% of its allocated search time on longer moves (800 ms or more) to investigate up to three non-checking candidates. Stockfish searches the opponent's best four replies at depth 6. Only complete, comparable reply searches contribute a bounded bonus of up to 20 points for moves with fewer near-best defenses or a large gap between the best and second-best reply. The root evaluation-loss guard still applies. The `Deception` UCI option (0–100) controls this bonus; 0 disables the extra search. These are practical difficulty proxies, not a calibrated human error probability. The 3.1 baseline is preserved on branch `baseline-3.1.0`.

A standalone standard-chess UCI engine with Stockfish as its tactical search backend. NEMESIS is a new move-selection layer, not a renamed Stockfish binary or a retrained NNUE. Target: approximately 2500 Lichess rating after calibration; no rating or benchmark has yet been established.

## New in 3.1 — Siege Doctrine

- Pawn pressure: favors supported advanced pawns, territorial control and passed pawns.
- Rook infiltration: rewards open/semi-open files and deep penetration.
- Defensive difficulty: estimates plausible enemy replies using a cheap mobility proxy, and avoids mistaking checks for positional suffocation.
- Tactical pressure: recognizes simultaneous threats to valuable or undefended pieces, without claiming a forced tactical win.
- Counterplay suppression: favors reducing pressure against its own king.
- Precision mode: selects the top Stockfish result in winning or simplified positions. MaxLoss=0 also disables stylistic departures.
- SiegeStrength (0–100) controls the new bounded bonus; zero disables the new features but retains legacy style and the updated precision guard. The exact previous engine is preserved on branch `baseline-3.0.1`.
- Diagnostic UCI lines report the selected move's Siege feature deltas.

These are handcrafted positional proxies within a Stockfish evaluation guard, not a new neural network or proof of stronger play. The previously tested ACAS personality is separate and unchanged.

## Design

- Observer: development and Spanish repertoire preference.
- Strangler: restrict opponent legal mobility and reward quiet moves and latent pressure.
- Executioner: amplify pressure near the opposing king.
- Precision: prioritize the underlying evaluation in simplified or clearly winning positions.
- Evaluation guard: select only candidates within a phase-dependent centipawn loss limit; preserve mate scores and prioritize best move in clearly losing positions.
- Built-in 23-line SAN seed book, favoring Ruy Lopez, Marshall, Schliemann, Open Sicilian and King's Indian. Book moves receive a bonus within the gate, not a forced override.
- The original ACAS PBIN and EPD are not required or parsed. This is an independent implementation with a smaller seed book, not an exact port.

## Quick start (Ubuntu/Debian)
```sh
cd NEMESIS
sudo apt-get update
sudo apt-get install git make g++ curl wget ca-certificates python3-venv
bash scripts/install-stockfish.sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
export STOCKFISH_PATH="$PWD/vendor/stockfish/src/stockfish"
export REQUIRE_STOCKFISH=1
python -m unittest -v test_nemesis
python nemesis.py
```

Then type `uci`, `isready`, `position startpos`, `go movetime 1000`, and finally `quit`. The installer builds official Stockfish 18 (tag `sf_18`) from upstream source. Set `STOCKFISH_PATH` to override it with another official binary. NEMESIS validates the backend identity and reports its name via UCI.

Docker: `docker build -t nemesis .` then `docker run --rm -i nemesis`. The image builds Stockfish 18 and retains the corresponding upstream source and license. Tests run during image build.

## Lichess bot
Use a dedicated authorized BOT account and the [lichess-bot bridge](https://github.com/lichess-bot-devs/lichess-bot). Never use it to assist play on ordinary accounts.

Clone the bridge alongside this project, install its requirements and copy its default config to config.yml. Set the following engine fields (use absolute paths on your system):
```yaml
engine:
  dir: "/absolute/path/to/NEMESIS"
  name: "nemesis.py"
  interpreter: "/absolute/path/to/NEMESIS/.venv/bin/python"
  protocol: "uci"
  ponder: false
  uci_options:
    Depth: 13
    MaxLoss: 40
    Candidates: 6
    SiegeStrength: 100
    Deception: 100
    Threads: 1
    Hash: 64
```
Merge these into the bridge's default config rather than replacing all fields. Configure standard chess only, one concurrent game initially, and a BOT API token in the local config (never commit the token). Start the bridge on a persistent CPU VPS. The engine image alone does not connect to Lichess.

## Stockfish integration and benchmark

The backend is persistent. NEMESIS collects Stockfish's internal MultiPV results from a single completed depth, applies its phase-dependent evaluation-loss guard, and emits the chosen move, score and principal variation. The exposed UCI `Candidates` option controls internal MultiPV (renamed to avoid conflict with python-chess managed options).

Run an equal-move-time paired comparison after installing Stockfish and Python dependencies:

```sh
python benchmark.py --pairs 5 --ms 500 --siege-strength 100 --pgn siege.pgn
python benchmark.py --pairs 5 --ms 500 --siege-strength 0 --pgn legacy-style.pgn
```

Each opening is played once per color with one thread and 64 MB hash per engine. Results measure this local configuration only, not an established Lichess rating. The benchmark does not use ACAS PBIN; the original ACAS personality remains a separate implementation.

## Limitations
Alpha prototype; no live integration or rated matches have been run. The search is time/depth capped (up to 3 seconds), does not ponder or support Chess960, and uses approximate mobility and threat proxies. Stop is cooperative. It is not intended as an unrestricted analysis engine. A search failure emits an error and returns `bestmove 0000` rather than silently choosing a random move; check logs and stop the bot if failures recur. Depth and evaluation loss are not Elo settings. Calibrate against known opponents at the intended time control. The UCI server accepts common finite searches; infinite and mate-only searches are not implemented as such.

## Attribution
Stockfish is GPL-3.0 software by the Stockfish contributors: https://github.com/official-stockfish/Stockfish . The installer checks out upstream tag sf_18 and builds it locally; an external official binary is also supported. NEMESIS uses python-chess (GPL-3.0-or-later): https://github.com/niklasf/python-chess . Preserve upstream license notices and provide corresponding source if distributing binaries as required by their licenses. No upstream binary or NNUE is committed here; upstream source and network files are obtained during installation.
