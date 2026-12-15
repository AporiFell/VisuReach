"""Regenerate the controlled Q3 fixture from the installed, bundled images only."""
from hashlib import sha256
from pathlib import Path
import sys

from experiment import Q3, check, pinned

sys.path.insert(0, str(Q3.parent / "aks-l-qcsf"))
from fixture import fixture


def run(path):
    from skimage import data
    photos = ["chelsea.png", "camera.png", "coffee.png", "astronaut.png", "rocket.jpg"]
    check(all((Path(data.__file__).parent / name).is_file() for name in photos),
          "expected local bundled photos; do not fetch missing assets")
    check(not path.exists(), "new file required")
    fixture(path)
    sha = sha256(path.read_bytes()).hexdigest()
    check(sha == pinned("controlled256")["request"]["sha256"], "changed Q3 media bytes")
    print(sha)


if __name__ == "__main__":
    run(Path(sys.argv[1]))
