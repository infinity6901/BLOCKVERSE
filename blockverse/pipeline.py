"""End-to-end local Shorts pipeline. External tools are invoked without a shell."""
import argparse
import json
import os
from pathlib import Path
from .audio import synthesize, mix
import shutil
import subprocess
import sys
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parent.parent

def plan(idea, duration, model, endpoint):
    prompt = ("Create a short animated story. Return only JSON with title, narration and "
              "caption and scenes. Return a JSON object with keys title, narration, caption, scenes. Each scene has start, end, action (walk, idle, wave, run), expression, camera (wide or closeup). Cover the entire duration with contiguous scenes. Narration should fit the requested duration. "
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
    result = {k: value[k].strip() for k in ('title', 'narration', 'caption')}
    if 'scenes' in value:
        result['scenes'] = value['scenes']
    if 'segments' in value:
        result['segments'] = value['segments']
    return result

def validate_scenes(scenes, duration):
    if not isinstance(scenes, list) or not scenes:
        raise ValueError('scenes must be non-empty')
    previous = 0
    result = []
    for scene in scenes:
        if not isinstance(scene, dict):
            raise ValueError('scene must be an object')
        start, end = scene.get('start'), scene.get('end')
        if type(start) not in (int, float) or type(end) not in (int, float) or start != previous or not start < end <= duration:
            raise ValueError('scenes must be contiguous and cover duration')
        action, camera = scene.get('action'), scene.get('camera')
        if scene.get('expression', 'neutral') not in ('neutral', 'happy', 'angry', 'shocked', 'sad'):
            raise ValueError('unsupported expression')
        if action not in ('walk','idle','wave','run') or camera not in ('wide','closeup'):
            raise ValueError('unsupported action or camera')
        result.append(dict(scene, start=start, end=end))
        previous = end
    if previous != duration:
        raise ValueError('scenes must cover duration')
    return result

def compile_visual(scenes, duration):
    """Compile the supported action/camera subset into the current renderer format."""
    positions = {'idle': 0, 'walk': 2, 'run': 3, 'wave': 0}
    scenes = validate_scenes(scenes, duration)
    actors, cameras = [], []
    actor_x = -2
    for scene in scenes:
        start, end = scene['start'], scene['end']
        distance = positions[scene['action']]
        for t, x in ((start, actor_x), (end, actor_x + distance)):
            actors.append({'time':t,'position':[x,0.175,0]})
            cameras.append({'time':t,'position':[0,3,8] if scene['camera']=='closeup' else [0,5,14],
                            'target':[0,0,0]})
        actor_x += distance
    # Shared scene boundaries use the following shot.
    def dedupe(keys):
        return list({k['time']: k for k in keys}.values())
    return {'platforms':[{'position':[0,0,0],'size':[12,0.35,4],'color':'#528c71'}],
            'actors':[{'keys':dedupe(actors), 'actions':[
                {k: scene[k] for k in ('start','end','action')} | {'type': scene['action'], 'expression': scene.get('expression','neutral')}
                for scene in scenes]}], 'camera':{'keys':dedupe(cameras)}}

def srt_time(seconds):
    ms = round(seconds * 1000)
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f'{h:02}:{m:02}:{s:02},{ms:03}'

def write_audio_subtitles(manifest, path):
    lines = []
    index = 0
    for segment in manifest["segments"]:
        words = segment["text"].split()
        groups = [words[i:i+4] for i in range(0, len(words), 4)]
        start, end = segment["start_ms"], segment["end_ms"]
        weights = [sum(len(w) for w in group) for group in groups]
        total = sum(weights)
        elapsed = 0
        for group, weight in zip(groups, weights):
            a = start + (end-start)*elapsed/total
            elapsed += weight
            b = start + (end-start)*elapsed/total
            index += 1
            safe = ' '.join(group).replace('-->', '→')
            lines.append(f'{index}\n{srt_time(a/1000)} --> {srt_time(b/1000)}\n{safe}\n')
    path.write_text('\n'.join(lines), encoding='utf-8')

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
    scenes = validate_scenes(production['scenes'], args.duration) if 'scenes' in production else None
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
        segments = production.get('segments') or [{'text':production['narration'],'speaker':'narrator'}]
        voices = {s.get('speaker','narrator'):voice_model for s in segments}
        audio = synthesize(segments, tmp/'segments', args.piper, voices)
        if audio['duration_ms'] > args.duration*1000:
            raise ValueError('Measured speech exceeds requested duration; shorten script')
        mix(audio, voice)
        write_audio_subtitles(audio, subtitles)
        if scenes:
            measured = audio['duration_ms']/1000
            if measured <= 0:
                raise ValueError('Measured speech duration is zero')
            scenes = [dict(s, start=s['start']*measured/args.duration,
                           end=s['end']*measured/args.duration) for s in scenes]
            scenes[-1]['end'] = args.duration
            for i in range(len(scenes)-1):
                scenes[i+1]['start'] = scenes[i]['end']
            scene = tmp/'generated_scene.json'
            scene.write_text(json.dumps(compile_visual(scenes, args.duration)), encoding='utf-8')
        if scenes:
            scene = tmp/'generated_scene.json'
            scene.write_text(json.dumps(compile_visual(scenes, args.duration)), encoding='utf-8')
        subprocess.run([sys.executable, str(ROOT/'scripts/render_test_short.py'),
                        '--scene', str(scene), '--output', str(silent),
                        '--duration', str(args.duration), '--fps', str(args.fps)], check=True)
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
