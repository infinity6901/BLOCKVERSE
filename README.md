# BLOCKVERSE

Local-first block animation and short-video factory. Phase 2 introduces a procedural Three.js preview.

## Quick start

Requires Python 3.11+, Node.js 24+ for JavaScript tests, and a browser with WebGL.

```sh
python scripts/vendor_three.py
python -m blockverse validate examples/demo.json
python -m blockverse serve
python -m unittest discover -s tests -v
node --test tests/timeline.test.mjs
```

Open http://127.0.0.1:8000/preview/. The dependency download needs internet once; the downloaded modules can then be used offline.

## Rendering

Needs Google Chrome, FFmpeg/ffprobe and `pip install -r scripts/render-requirements.txt`.

```sh
python scripts/render_test_short.py --duration 6 --output dist/test.mp4
```

Frames are encoded once with WebCodecs and muxed without re-encoding. Hardware WebGL and H.264 are required unless you pass `--allow-software` (or set `BLOCKVERSE_ALLOW_SOFTWARE=1`).

## Dialogue plans

A plan with a `cast` and `beats` is checked against `blockverse/schemas.py` and compiled so each shot follows its measured line. See `examples/dialogue_plan.json`.

```sh
python -m blockverse generate --plan examples/dialogue_plan.json --voice-model voices/en_US-lessac-medium.onnx --voice mia=voices/other.onnx --output dist/dialogue.mp4
```

Give characters their own voices with `--male-voice` and `--female-voice` (each cast member has a `voice`); `--voice mia=MODEL` overrides one speaker. `--voice-model` is the narrator and default. `"lighting"` is `day`, `sunset` or `night`. A plan with `"prop": "glowing_cube"` shows a cube that opens on a beat with `"action": "open"`.

## Check and benchmark

```sh
python -m blockverse doctor
python -m blockverse benchmark --voice-model voices/en_US-lessac-medium.onnx
```

`doctor` renders one frame and reports anything missing. `benchmark` writes `dist/benchmark.json` with stage times and peak memory against the budget; add `--idea "..."` to include Ollama.

## From an idea

With [Ollama](https://ollama.com) running and `ollama pull qwen2.5:3b` done:

```sh
python -m blockverse generate --idea "Two friends find a glowing cube" --duration 20 --voice-model voices/en_US-lessac-medium.onnx --output dist/idea.mp4
```

The plan is saved as `dist/idea.plan.json`; edit it and rerun with `--plan`.

## Implemented

- SceneScript validation and example.
- Three.js vertical preview, procedural block character and environment.
- Modular arm and leg pivots, walk, jump and wave timeline.
- Python and Node tests, Linux/Windows CI.

## Planned

GLB assets, more environments and actions, music and SFX. This is an early prototype. The dependency download is version-pinned but not checksum-verified yet. Browser rendering still needs end-to-end verification.

See docs/ROADMAP.md.
