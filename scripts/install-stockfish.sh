#!/usr/bin/env bash
# Build a reproducible upstream release; no modified Stockfish binary is shipped.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
dest="$root/vendor/stockfish"
tag=sf_18
case "$(uname -m)" in
  x86_64) arch=x86-64 ;;
  aarch64|arm64) arch=armv8 ;;
  *) echo "Unsupported architecture; set STOCKFISH_PATH to an official binary" >&2; exit 1 ;;
esac
if [[ -e "$dest" ]]; then
  if [[ "$(git -C "$dest" remote get-url origin)" != "https://github.com/official-stockfish/Stockfish.git" ]] ||
     [[ "$(git -C "$dest" describe --tags --exact-match HEAD)" != "$tag" ]] ||
     [[ -n "$(git -C "$dest" status --porcelain --untracked-files=no)" ]]; then
    echo "Existing source does not match clean upstream $tag; move it aside first" >&2
    exit 1
  fi
else
  mkdir -p "$root/vendor"
  git clone --depth 1 --branch "$tag" https://github.com/official-stockfish/Stockfish.git "$dest"
fi
make -C "$dest/src" -j"${JOBS:-2}" build ARCH="$arch"
printf 'uci\nquit\n' | "$dest/src/stockfish"
echo "Stockfish $tag ready at $dest/src/stockfish"
