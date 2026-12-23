"""Download the pinned Three.js browser modules."""
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "preview" / "vendor"
BASE = "https://cdn.jsdelivr.net/npm/three@0.180.0/build/"


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    for name in ("three.module.js", "three.core.js"):
        with urllib.request.urlopen(BASE + name, timeout=30) as response:
            data = response.read()
        if len(data) < 10000:
            raise RuntimeError(f"Unexpected dependency content: {name}")
        (ROOT / name).write_bytes(data)
    (ROOT / "package.json").write_text('{"type":"module"}\n', encoding="utf-8")


if __name__ == "__main__":
    main()
