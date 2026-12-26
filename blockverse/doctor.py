"""Checks every dependency and renders one frame to test the GPU and encoder."""
import argparse
import importlib.util
import json
import shutil
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def check_modules():
    missing = [m for m in ('pydantic', 'playwright', 'psutil') if importlib.util.find_spec(m) is None]
    if missing:
        return False, f"missing {', '.join(missing)}; run pip install -r scripts/render-requirements.txt"
    return True, 'installed'


def check_tool(name):
    path = shutil.which(name)
    return bool(path), path or 'not found on PATH'


def check_three():
    ok = (ROOT / 'preview/vendor/three.module.js').is_file()
    return ok, 'present' if ok else 'run python scripts/vendor_three.py'


def check_voices(directory):
    voices = sorted(p.stem for p in Path(directory).glob('*.onnx')
                    if p.with_name(p.name + '.json').is_file())
    return bool(voices), ', '.join(voices) or f'none in {directory}; run python -m piper.download_voices'


def check_ollama(endpoint, model):
    try:
        with urllib.request.urlopen(endpoint.rstrip('/') + '/api/tags', timeout=5) as response:
            names = [m['name'] for m in json.loads(response.read())['models']]
    except (OSError, ValueError, KeyError) as exc:
        return False, f'not reachable at {endpoint} ({exc})'
    wanted = model if ':' in model else model + ':latest'
    if wanted not in names:
        return False, f'run ollama pull {model}'
    return True, f'{model} is ready'


def check_render():
    """One real frame: proves Chrome, WebGL, the encoder and the FFmpeg mux together."""
    try:
        from scripts.render_test_short import render, validate_scene
        scene = validate_scene(json.loads(
            (ROOT / 'examples/cinematic_escape.json').read_text(encoding='utf-8')))
        with tempfile.TemporaryDirectory() as tmp:
            used = render(scene, Path(tmp) / 'frame.mp4', duration=1 / 30)
    except Exception as exc:  # any failure here is the diagnosis
        return False, str(exc).splitlines()[0][:400]
    return True, f"{used['gpu']} ({used['encoder']})"


def main(argv=None):
    parser = argparse.ArgumentParser(prog='blockverse doctor', description=__doc__)
    parser.add_argument('--model', default='qwen2.5:3b')
    parser.add_argument('--ollama', default='http://127.0.0.1:11434')
    parser.add_argument('--piper', default='piper')
    parser.add_argument('--voices', default='voices')
    args = parser.parse_args(argv)
    checks = [
        ('Python packages', check_modules),
        ('FFmpeg', lambda: check_tool('ffmpeg')),
        ('ffprobe', lambda: check_tool('ffprobe')),
        ('Piper', lambda: check_tool(args.piper)),
        ('Voices', lambda: check_voices(args.voices)),
        ('Three.js', check_three),
        ('Ollama', lambda: check_ollama(args.ollama, args.model)),
        ('GPU render', check_render),
    ]
    failed = 0
    for name, check in checks:
        ok, detail = check()
        failed += not ok
        print(f"[{'ok' if ok else 'FAIL'}] {name}: {detail}")
    raise SystemExit(1 if failed else 0)
