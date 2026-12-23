"""End-to-end local Shorts pipeline. External tools are invoked without a shell."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parent.parent

def plan(idea, duration, model, endpoint):
    prompt = ("Create a short animated story. Return only JSON with title, narration and "
              "caption. Narration should fit the requested duration. "
              "Use no unsupported characters or scene instructions. "
              f"Duration: {duration} seconds. Idea: {idea}")
    payload = json.dumps({"model": model, "prompt": prompt, "stream": False,
                          "format": "json"}).encode()
    req = urllib.request.Request(endpoint.rstrip('/') + '/api/generate', data=payload,
                                 headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=180) as response:
        data = json.loads(response.read())['response']
    return validate_plan(json.loads(data))

def validate_plan(value):
    if not isinstance(value, dict):
        raise ValueError('plan must be an object')
    for key in ('title', 'narration', 'caption'):
        if not isinstance(value.get(key), str) or not value[key].strip():
            raise ValueError(f'{key} must be non-empty text')
    return {k: value[k].strip() for k in ('title', 'narration', 'caption')}

def srt_time(seconds):
    ms = round(seconds * 1000)
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f'{h:02}:{m:02}:{s:02},{ms:03}'

def write_subtitles(text, duration, path):
    words = text.replace('\n', ' ').split()
    groups = [words[i:i+7] for i in range(0, len(words), 7)]
    lines = []
    for i, group in enumerate(groups):
        start, end = duration*i/len(groups), duration*(i+1)/len(groups)
        safe = ' '.join(group).replace('-->', '→')
        lines.append(f'{i+1}\n{srt_time(start)} --> {srt_time(end)}\n{safe}\n')
    path.write_text('\n'.join(lines), encoding='utf-8')

def run(args):
    if not 1 <= args.duration <= 60:
        raise ValueError('duration must be 1..60 seconds')
    if not 1 <= args.fps <= 60:
        raise ValueError('fps must be 1..60')
    output = Path(args.output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    production = (validate_plan(json.loads(Path(args.plan).read_text(encoding='utf-8')))
                  if args.plan else plan(args.idea, args.duration, args.model, args.ollama))
    if args.dry_run:
        print(json.dumps(production, ensure_ascii=False, indent=2))
        return
    if not args.voice_model:
        raise ValueError('--voice-model is required for full production (Piper ONNX model)')
    for tool in (args.piper, 'ffmpeg', 'ffprobe'):
        if shutil.which(tool) is None:
            raise FileNotFoundError(f'Required executable not found: {tool}')
    voice_model = Path(args.voice_model).resolve()
    if not voice_model.is_file():
        raise FileNotFoundError(voice_model)
    scene = Path(args.scene).resolve()
    if not scene.is_file():
        raise FileNotFoundError(scene)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        silent, voice, subtitles = tmp/'visual.mp4', tmp/'voice.wav', tmp/'captions.srt'
        subprocess.run([sys.executable, str(ROOT/'scripts/render_test_short.py'),
                        '--scene', str(scene), '--output', str(silent),
                        '--duration', str(args.duration), '--fps', str(args.fps)], check=True)
        subprocess.run([args.piper, '--model', str(voice_model), '--output_file', str(voice)],
                       input=production['narration'], text=True, encoding='utf-8', check=True)
        voice_duration = float(subprocess.check_output([
            'ffprobe','-v','error','-show_entries','format=duration','-of',
            'default=noprint_wrappers=1:nokey=1',str(voice)], text=True))
        if voice_duration > args.duration:
            raise ValueError(f'Narration ({voice_duration:.1f}s) exceeds video duration; shorten it or increase duration')
        write_subtitles(production['narration'], voice_duration, subtitles)
        # Keep the subtitle filename fixed and run FFmpeg from its parent directory.
        staged = tmp/'finished.mp4'
        subprocess.run(['ffmpeg','-y','-loglevel','error','-i',str(silent),'-i',str(voice),
                        '-vf','subtitles=captions.srt','-map','0:v:0','-map','1:a:0',
                        '-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',
                        '-af','apad','-t',str(args.duration),'-movflags','+faststart',
                        str(staged)], cwd=tmp, check=True)
        os.replace(staged, output)
    print(f'Finished: {output}')

def main():
    p=argparse.ArgumentParser(description='Generate a narrated BLOCKVERSE short locally')
    p.add_argument('idea', nargs='?', default='')
    p.add_argument('--plan', help='Offline production plan JSON instead of Ollama')
    p.add_argument('--scene', default=str(ROOT/'examples/cinematic_escape.json'),
                   help='Existing visual scene template (not yet generated from the story)')
    p.add_argument('--duration', type=int, default=12)
    p.add_argument('--fps', type=int, default=24)
    p.add_argument('--model', default='llama3.2')
    p.add_argument('--ollama', default='http://127.0.0.1:11434')
    p.add_argument('--piper', default='piper')
    p.add_argument('--voice-model')
    p.add_argument('--output', default='dist/short.mp4')
    p.add_argument('--dry-run', action='store_true')
    args=p.parse_args()
    if not args.plan and not args.idea:
        p.error('provide an idea or --plan')
    try:
        run(args)
    except (ValueError, OSError, subprocess.CalledProcessError, KeyError) as exc:
        p.exit(1, f'Production failed: {exc}\n')

if __name__ == '__main__':
    main()
