"""Run serial, isolated processes and retain complete receipts outside version control."""
from pathlib import Path
import sys
import json
import os
from hashlib import sha256

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "aks-l-qcsf5" / "bench"))
from inputs_q5 import prepare
from process_meter import launch


def bench(photo, folder):
    folder.mkdir(exist_ok=True, parents=True)
    short = folder / "short.mp4"
    if not short.exists():
        short, _ = prepare("short", folder)
    for rep, arms in enumerate((("cold", "stock", "strict"), ("strict", "stock", "cold"))):
        for case, path in (("photo", photo), ("short", short), ("text", short), ("evict", short)):
            src = sha256(path.read_bytes()).hexdigest()
            if case == "photo":
                assert src == "923c74202209ac9d0db93bc554c670f3c0d898d1eb1694ba1754b2d8b9172045"
            else:
                assert src == "321e4e51f5ee57a18aaa60066e0b524d835e4edf4eae4286834470c2bf407d3a"
            for arm in arms:
                out = folder / f"{case}-{rep}-{arm}.json"
                if out.exists():
                    raise FileExistsError(out)
                row = launch(HERE/"worker.py", dict(media=str(path), source=src, arm=arm,
                             case=case, weights=os.environ["Q5_WEIGHTS"]))
                out.write_text(json.dumps(row, allow_nan=False))
                print(out.name, row["cost"]["wall_ns"], row["stats"]["image_encodings"], flush=True)


if __name__ == "__main__":
    bench(*(Path(p).resolve() for p in sys.argv[1:]))
