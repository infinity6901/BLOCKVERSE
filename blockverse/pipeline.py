"""End-to-end local Shorts pipeline. External tools are invoked without a shell."""
import argparse
import json
import os
from pathlib import Path
from .audio import synthesize, mix, envelope
import shutil
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parent.parent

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

def caption_cues(manifest):
    """Split each segment into evenly sized cues of up to 4 words, weighted by characters."""
    cues = []
    for segment in manifest["segments"]:
        words = segment["text"].split()
        count = -(-len(words) // 4)
        groups = [words[-(-i * len(words) // count):-(-(i + 1) * len(words) // count)]
                  for i in range(count)]
        start, end = segment["start_ms"], segment["end_ms"]
        weights = [sum(len(w) for w in group) for group in groups]
        total = sum(weights)
        elapsed = 0
        for group, weight in zip(groups, weights):
            a = start + (end-start)*elapsed/total
            elapsed += weight
            b = start + (end-start)*elapsed/total
            cues.append({'start_ms': a, 'end_ms': b, 'text': ' '.join(group)})
    return cues

def write_audio_subtitles(manifest, path):
    lines = []
    for index, cue in enumerate(caption_cues(manifest), 1):
        safe = cue['text'].replace('-->', '→')
        lines.append(f"{index}\n{srt_time(cue['start_ms']/1000)} --> {srt_time(cue['end_ms']/1000)}\n{safe}\n")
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

def check_tools(args):
    for tool in (args.piper, 'ffmpeg', 'ffprobe'):
        if shutil.which(tool) is None:
            raise FileNotFoundError(f'Required executable not found: {tool}')
    for model in [args.voice_model, args.male_voice, args.female_voice] + [
            item.split('=', 1)[-1] for item in args.voice]:
        if model and not Path(model).is_file():
            raise FileNotFoundError(f'Voice model not found: {Path(model).resolve()} '
                                    '(download it with python -m piper.download_voices)')

def add_time(timings, stage, start):
    timings[stage] = round(timings.get(stage, 0) + time.perf_counter() - start, 2)

def run_idea(args):
    """Typed idea -> director -> cast-and-beats pipeline."""
    from .director import direct
    if not args.dry_run:
        if not args.voice_model:
            raise ValueError('--voice-model is required (Piper ONNX model)')
        check_tools(args)  # fail before spending time on the model
    saved = Path(args.output).resolve().with_suffix('.plan.json')
    timings = {}

    def ask(feedback=None):
        start = time.perf_counter()
        plan_data = direct(args.idea, args.duration, args.model, args.ollama, feedback=feedback)
        add_time(timings, 'director', start)
        if not args.dry_run:
            saved.parent.mkdir(parents=True, exist_ok=True)
            saved.write_text(json.dumps(plan_data, indent=2), encoding='utf-8')
        return plan_data

    return run_plan(ask(), args, revise=ask, timings=timings)

def run_plan(plan_data, args, revise=None, timings=None):
    """Cast-and-beats plan: the measured audio sets the duration."""
    from .compiler import compile_scene
    from .schemas import ProductionPlan
    from .validation import validate_output
    timings = {} if timings is None else timings
    parsed = ProductionPlan.model_validate(plan_data)
    if args.dry_run:
        print(parsed.model_dump_json(indent=2))
        return
    output = Path(args.output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    from scripts.render_test_short import render
    overrides = dict(item.split('=', 1) for item in args.voice if '=' in item)
    if len(overrides) != len(args.voice):
        raise ValueError('--voice must be SPEAKER=MODEL')
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for rewrite in range(3):
            speakers = {beat.speaker for beat in parsed.beats}
            if revise is None and set(overrides) - speakers:
                raise ValueError('--voice names a speaker that is not in the plan')
            gendered = {'male': args.male_voice, 'female': args.female_voice}
            cast_voices = {m.id: gendered.get(m.voice) for m in parsed.cast}
            voices = {speaker: overrides.get(speaker) or cast_voices.get(speaker) or args.voice_model
                      for speaker in speakers}
            if not all(voices.values()):
                raise ValueError('--voice-model, or --voice for every speaker, is required')
            check_tools(args)
            segments = [{'text': b.line.strip(), 'speaker': b.speaker, 'pause_after_ms': b.pause_after_ms}
                        for b in parsed.beats]
            start = time.perf_counter()
            audio = synthesize(segments, tmp/'segments', args.piper, voices)
            add_time(timings, 'speech', start)
            seconds = audio['duration_ms'] / 1000
            if revise is None or abs(seconds - args.duration) <= args.duration * 0.1:
                break
            if rewrite == 2:
                print(f'Warning: speech lasts {seconds:.1f}s, requested {args.duration}s')
                break
            change = 'shorter' if seconds > args.duration else 'longer'
            plan_data = revise(f'Your last script was spoken in {seconds:.1f} seconds with '
                               f'{sum(len(b.line.split()) for b in parsed.beats)} words. Write it {change}.')
            parsed = ProductionPlan.model_validate(plan_data)
        if audio['duration_ms'] > 60_000:
            raise ValueError(f'Speech lasts {seconds:.1f}s; the limit is 60s')
        scene = compile_scene(plan_data, audio,
                              [envelope(s['path'], args.fps) for s in audio['segments']], fps=args.fps)
        voice = tmp/'voice.wav'
        start = time.perf_counter()
        mix(audio, voice)
        add_time(timings, 'mix', start)
        start = time.perf_counter()
        result = render(scene, output, duration=scene['duration_ms']/1000, fps=args.fps,
                        cues=caption_cues(audio), audio=voice)
        add_time(timings, 'render', start)
        start = time.perf_counter()
        for warning in validate_output(output, duration_ms=scene['duration_ms'], fps=args.fps):
            print(f'Warning: {warning}')
        add_time(timings, 'validate', start)
        write_audio_subtitles(audio, output.with_suffix('.srt'))
        output.with_suffix('.scene.json').write_text(json.dumps(scene, indent=2), encoding='utf-8')
    print(f"Finished: {output} (GPU: {result['gpu']}, encoder: {result['encoder']})")
    return dict(result, timings=timings, video_seconds=scene['duration_ms'] / 1000)

def run(args):
    if not 1 <= args.duration <= 60:
        raise ValueError('duration must be 1..60 seconds')
    if not 1 <= args.fps <= 60:
        raise ValueError('fps must be 1..60')
    if args.plan:
        data = json.loads(Path(args.plan).read_text(encoding='utf-8'))
        if isinstance(data, dict) and 'beats' in data:
            return run_plan(data, args)
    else:
        return run_idea(args)
    output = Path(args.output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    production = validate_plan(data)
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
    from scripts.render_test_short import render, validate_scene
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        voice = tmp/'voice.wav'
        segments = production.get('segments') or [{'text':production['narration'],'speaker':'narrator'}]
        voices = {s.get('speaker','narrator'):voice_model for s in segments}
        audio = synthesize(segments, tmp/'segments', args.piper, voices)
        if audio['duration_ms'] > args.duration*1000:
            raise ValueError('Measured speech exceeds requested duration; shorten script')
        mix(audio, voice)
        if scenes:
            measured = audio['duration_ms']/1000
            if measured <= 0:
                raise ValueError('Measured speech duration is zero')
            scenes = [dict(s, start=s['start']*measured/args.duration,
                           end=s['end']*measured/args.duration) for s in scenes]
            scenes[-1]['end'] = args.duration
            for i in range(len(scenes)-1):
                scenes[i+1]['start'] = scenes[i]['end']
            visual = compile_visual(scenes, args.duration)
        else:
            visual = json.loads(scene.read_text(encoding='utf-8'))
        result = render(validate_scene(visual), output, duration=args.duration, fps=args.fps,
                        cues=caption_cues(audio), audio=voice)
        write_audio_subtitles(audio, output.with_suffix('.srt'))
    print(f"Finished: {output} (GPU: {result['gpu']}, encoder: {result['encoder']})")

def build_parser():
    p=argparse.ArgumentParser(description='Generate a narrated BLOCKVERSE short locally')
    p.add_argument('idea', nargs='?', default='')
    p.add_argument('--idea', dest='idea_option', help='same as the positional idea')
    p.add_argument('--plan', help='Offline production plan JSON instead of Ollama')
    p.add_argument('--scene', default=str(ROOT/'examples/cinematic_escape.json'),
                   help='Existing visual scene template (not yet generated from the story)')
    p.add_argument('--duration', type=int, default=12)
    p.add_argument('--fps', type=int, default=30)
    p.add_argument('--model', default='qwen2.5:3b')
    p.add_argument('--ollama', default='http://127.0.0.1:11434')
    p.add_argument('--piper', default='piper')
    p.add_argument('--voice-model', help='narrator and default voice')
    p.add_argument('--male-voice', help='voice for male cast members')
    p.add_argument('--female-voice', help='voice for female cast members')
    p.add_argument('--voice', action='append', default=[], metavar='SPEAKER=MODEL',
                   help='voice for one speaker of a cast-and-beats plan (repeatable)')
    p.add_argument('--output', default='dist/short.mp4')
    p.add_argument('--dry-run', action='store_true')
    return p

def main():
    p=build_parser()
    args=p.parse_args()
    args.idea = args.idea_option or args.idea
    if not args.plan and not args.idea:
        p.error('provide an idea or --plan')
    try:
        run(args)
    except (ValueError, OSError, RuntimeError, subprocess.CalledProcessError, KeyError) as exc:
        p.exit(1, f'Production failed: {exc}\n')

if __name__ == '__main__':
    main()
