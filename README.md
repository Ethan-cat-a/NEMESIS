# NEMESIS 3.0 — Inevitability (alpha)

A standalone standard-chess UCI engine with Stockfish as its tactical search backend. NEMESIS is a new move-selection layer, not a renamed Stockfish binary or a retrained NNUE. Target: approximately 2500 Lichess rating after calibration; no rating or benchmark has yet been established.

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
sudo apt-get install stockfish python3-venv
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
export STOCKFISH_PATH=/usr/games/stockfish
python -m unittest -v test_nemesis
python nemesis.py
```

Then type `uci`, `isready`, `position startpos`, `go movetime 1000`, and finally `quit`. Use `STOCKFISH_PATH` to point at an official newer binary if desired.

Docker: `docker build -t nemesis .` then `docker run --rm -i nemesis`. The image installs the distro Stockfish package, not necessarily the latest release. Tests run during image build.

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
    MultiPV: 6
    Threads: 1
    Hash: 64
```
Merge these into the bridge's default config rather than replacing all fields. Configure standard chess only, one concurrent game initially, and a BOT API token in the local config (never commit the token). Start the bridge on a persistent CPU VPS. The engine image alone does not connect to Lichess.

## Limitations
Alpha prototype; no live integration or rated matches have been run. The search is time/depth capped (up to 3 seconds), does not ponder or support Chess960, and uses approximate mobility and threat proxies. Stop is cooperative. It is not intended as an unrestricted analysis engine. A search failure emits an error and falls back to a legal move; check logs and stop the bot if failures recur. Depth and evaluation loss are not Elo settings. Calibrate against known opponents at the intended time control. The UCI server accepts common finite searches; infinite and mate-only searches are not implemented as such.

## Attribution
Stockfish is GPL-3.0 software by the Stockfish contributors: https://github.com/official-stockfish/Stockfish . Install upstream binaries separately or use the distro package. NEMESIS uses python-chess (GPL-3.0-or-later): https://github.com/niklasf/python-chess . Preserve upstream license notices and provide corresponding source if distributing binaries as required by their licenses. No upstream binary or NNUE is committed here.
