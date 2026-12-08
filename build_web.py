"""Fetch pinned, unmodified Stockfish browser assets and license notices."""
import pathlib, urllib.request
out=pathlib.Path("public/engine")
out.mkdir(parents=True,exist_ok=True)
base="https://cdn.jsdelivr.net/npm/stockfish@18.0.5/"
for name in ("stockfish-18-lite-single.js","stockfish-18-lite-single.wasm"):
    for prefix in ("bin/","","src/"):
        try:
            req=urllib.request.Request(base+prefix+name,headers={"User-Agent":"NEMESIS-Arena-build"})
            with urllib.request.urlopen(req,timeout=60) as response:
                data=response.read()
            if name.endswith(".wasm") and not data.startswith(b"\x00asm"):
                raise ValueError("Not WASM")
            if name.endswith(".js") and len(data)<1000:
                raise ValueError("Invalid JS")
            (out/name).write_bytes(data)
            print("Installed",name,len(data))
            break
        except Exception as exc:
            print("Asset location failed:",prefix,type(exc).__name__)
    else:
        raise RuntimeError("Unable to download "+name)
(out/"SOURCE.txt").write_text("Stockfish.js 18.0.5, GPL-3.0. Unmodified browser build.\nSource and build instructions: https://github.com/nmrugg/stockfish.js/tree/v18.0.5\nUpstream: https://github.com/official-stockfish/Stockfish/tree/sf_18\n")
