"""Download pinned Three.js release for local offline preview."""
import hashlib
import sys
import urllib.request
from pathlib import Path
URL = 'https://cdn.jsdelivr.net/npm/three@0.180.0/build/three.module.js'
TARGET = Path(__file__).resolve().parents[1] / 'preview' / 'vendor' / 'three.module.js'
def main():
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(URL, timeout=30) as response:
        data = response.read()
    if b'Three.js' not in data[:5000] and b'Three.js' not in data:
        raise RuntimeError('Unexpected dependency content')
    TARGET.write_bytes(data)
    print(hashlib.sha256(data).hexdigest())
if __name__ == '__main__':
    sys.exit(main())
