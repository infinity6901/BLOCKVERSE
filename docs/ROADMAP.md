# Roadmap

## Phase 1
SceneScript validation, local preview and CLI, tests and CI.

## Phase 2: 3D renderer (started)
Three.js modular block rig, procedural environment, deterministic timeline and Node tests. Run python scripts/vendor_three.py before preview. This downloads pinned Three.js 0.180.0 from jsDelivr; dependency bytes are not committed. Next: checksum pinning, browser integration tests, Sculta adapter, GLB import, camera controls and FFmpeg encoding.

## Phase 3
Ollama structured scene generation, local TTS, subtitles, episode persistence.

## Phase 4
Local dashboard, resumable job queue, review and Windows setup. No automatic platform upload.

Current prototype has no Sculta, Ollama, TTS or video export integration.
