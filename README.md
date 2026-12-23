# BLOCKVERSE

Local-first block animation factory. Phase 1: runnable deterministic scene planner and browser preview.

## Quick start

```sh
python -m blockverse validate examples/demo.json
python -m blockverse serve
python -m unittest discover -s tests -v
```

Open http://127.0.0.1:8000/preview/. Python 3.11+ required. No cloud account or Blender required.

The initial renderer is 2D canvas, not the planned 3D production renderer. Sculta, Ollama, TTS and FFmpeg are not yet integrated. See docs/ROADMAP.md.
