"""Checks on a finished MP4 (plan section 6.11)."""
import json
import re
import subprocess


def check_probe(probe, *, duration_ms, width, height, fps):
    """Return a list of problems found in ffprobe's JSON output."""
    streams = {s.get('codec_type'): s for s in probe.get('streams', [])}
    video, audio = streams.get('video'), streams.get('audio')
    problems = []
    if not video:
        problems.append('no video stream')
    else:
        if video.get('codec_name') != 'h264':
            problems.append(f"video codec is {video.get('codec_name')}, expected h264")
        if (video.get('width'), video.get('height')) != (width, height):
            problems.append(f"size is {video.get('width')}x{video.get('height')}")
        if video.get('r_frame_rate') != f'{fps}/1':
            problems.append(f"frame rate is {video.get('r_frame_rate')}, expected {fps}")
    if not audio:
        problems.append('no audio stream')
    elif audio.get('codec_name') != 'aac':
        problems.append(f"audio codec is {audio.get('codec_name')}, expected aac")
    for name, stream in (('video', video), ('audio', audio)):
        if stream and abs(float(stream.get('duration', 0)) * 1000 - duration_ms) > 150:
            problems.append(f"{name} lasts {stream.get('duration')}s, expected {duration_ms / 1000}s")
    return problems


def validate_output(path, *, duration_ms, width=720, height=1280, fps=30):
    """Raise on a broken file; return warnings for black or frozen stretches."""
    probe = json.loads(subprocess.check_output(
        ['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', str(path)]))
    problems = check_probe(probe, duration_ms=duration_ms, width=width, height=height, fps=fps)
    decoded = subprocess.run(
        ['ffmpeg', '-hide_banner', '-nostats', '-xerror', '-i', str(path), '-vf',
         'blackdetect=d=0.5,freezedetect=d=2', '-f', 'null', '-'],
        capture_output=True, text=True, encoding='utf-8', errors='replace')
    if decoded.returncode:
        problems.append(f'file does not decode: {decoded.stderr[-300:]}')
    if problems:
        raise RuntimeError('Output check failed: ' + '; '.join(problems))
    found = re.findall(r'(black_start|freeze_start):\s*([\d.]+)', decoded.stderr)
    return [f"{kind.split('_')[0]} picture from {start}s" for kind, start in found]
