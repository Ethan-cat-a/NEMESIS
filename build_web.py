"""Install the pinned Stockfish.js browser build from the npm registry."""
import io, pathlib, tarfile, urllib.request
out=pathlib.Path("engine_assets")
out.mkdir(parents=True,exist_ok=True)
version="18.0.5"
names=("stockfish-18-lite-single.js","stockfish-18-lite-single.wasm")
def get(url):
    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"}),timeout=120) as r:
        return r.read()
def validate(name,data):
    if name.endswith(".wasm") and not data.startswith(b"\x00asm"):
        raise ValueError("Invalid WASM")
    if name.endswith(".js") and (len(data)<1000 or data.lstrip().startswith(b"<")):
        raise ValueError("Invalid worker JS")
try:
    for name in names:
        data=get("https://unpkg.com/stockfish@"+version+"/bin/"+name)
        validate(name,data)
        (out/name).write_bytes(data)
    try:
        (out/"COPYING.txt").write_bytes(get("https://unpkg.com/stockfish@"+version+"/Copying.txt"))
    except Exception:
        (out/"COPYING.txt").write_bytes(get("https://www.gnu.org/licenses/gpl-3.0.txt"))
except Exception as exc:
    print("UNPKG fallback:",str(exc))
    archive=get("https://registry.npmjs.org/stockfish/-/stockfish-"+version+".tgz")
    with tarfile.open(fileobj=io.BytesIO(archive),mode="r:gz") as tar:
        for name in names:
            member=next(m for m in tar.getmembers() if m.isfile() and m.name.endswith("/"+name))
            data=tar.extractfile(member).read()
            validate(name,data)
            (out/name).write_bytes(data)
        license_file=next((m for m in tar.getmembers() if m.isfile() and pathlib.PurePosixPath(m.name).name.lower() in ("copying.txt","copying","license","license.txt")),None)
        (out/"COPYING.txt").write_bytes(tar.extractfile(license_file).read() if license_file else get("https://www.gnu.org/licenses/gpl-3.0.txt"))
for name in names:
    print("Installed",name,(out/name).stat().st_size)
(out/"SOURCE.txt").write_text("Stockfish.js 18.0.5, GPL-3.0. Unmodified Stockfish binary; the website prepends a fetch wrapper to the JS loader to deliver the binary in chunks.\nSource and build instructions: https://github.com/nmrugg/stockfish.js/tree/v18.0.5\nUpstream: https://github.com/official-stockfish/Stockfish/tree/sf_18\nLicense: /engine/COPYING.txt\n")
