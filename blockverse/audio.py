"""Local speech synthesis and sample-accurate production timing."""
import array
import hashlib
import json
import sys
from pathlib import Path
import shutil
import subprocess
import wave

def wav_info(path):
    with wave.open(str(path), "rb") as w:
        frames, rate = w.getnframes(), w.getframerate()
        if frames <= 0 or rate <= 0:
            raise ValueError(f"Empty or invalid WAV: {path}")
        return frames, rate, w.getnchannels()

def trim_silence(path, keep_ms=40, threshold=200):
    """Cut leading and trailing silence from a 16-bit WAV, keeping a short margin."""
    with wave.open(str(path), "rb") as w:
        params = w.getparams()
        data = w.readframes(w.getnframes())
    if params.sampwidth != 2:
        return
    samples = array.array("h", data)
    if sys.byteorder == "big":
        samples.byteswap()
    loud = [i for i, v in enumerate(samples) if abs(v) > threshold]
    if not loud:
        return
    margin = params.framerate * keep_ms // 1000
    first = max(0, loud[0] // params.nchannels - margin)
    last = min(params.nframes, loud[-1] // params.nchannels + 1 + margin)
    size = params.sampwidth * params.nchannels
    with wave.open(str(path), "wb") as w:
        w.setparams(params)
        w.writeframes(data[first * size:last * size])

def envelope(path, fps):
    """Mouth shape per video frame (0 closed, 1 half, 2 open) from 16-bit WAV loudness."""
    with wave.open(str(path), "rb") as w:
        if w.getsampwidth() != 2:
            raise ValueError(f"Expected 16-bit PCM: {path}")
        rate, channels = w.getframerate(), w.getnchannels()
        samples = array.array("h", w.readframes(w.getnframes()))
    if sys.byteorder == "big":
        samples.byteswap()
    total = len(samples) // channels
    levels = []
    for i in range(-(-total * fps // rate)):
        window = samples[i * rate // fps * channels:(i + 1) * rate // fps * channels]
        levels.append((sum(v * v for v in window) / len(window)) ** 0.5 if window else 0)
    peak = max(levels, default=0)
    return [0 if level < max(peak * 0.1, 100) else 1 if level < peak * 0.5 else 2
            for level in levels]

def synthesize(segments, directory, piper, voices):
    """Synthesize each ordered segment and derive timestamps from actual WAV samples."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    if not segments:
        raise ValueError("No speech segments")
    cursor = 0
    manifest = []
    for i, segment in enumerate(segments):
        text = segment["text"].strip()
        if not text:
            raise ValueError("Empty speech segment")
        speaker = segment.get("speaker", "narrator")
        model = Path(voices[speaker]).resolve()
        if not model.is_file():
            raise FileNotFoundError(model)
        pause = segment.get("pause_after_ms", 0)
        if type(pause) is not int or not 0 <= pause <= 5000:
            raise ValueError("pause_after_ms must be 0..5000")
        key = hashlib.sha256((text + "\0" + str(model)).encode() + model.read_bytes()).hexdigest()[:24]
        wav = directory / (key + ".wav")
        if not wav.exists():
            temp = wav.with_suffix(".tmp.wav")
            try:
                subprocess.run([piper, "--model", str(model), "--output_file", str(temp)],
                               input=text, text=True, encoding="utf-8", check=True)
                wav_info(temp)
                trim_silence(temp)
                temp.replace(wav)
            finally:
                temp.unlink(missing_ok=True)
        frames, rate, channels = wav_info(wav)
        length = round(frames * 1000 / rate)
        end = cursor + length
        manifest.append({"id": segment.get("id", f"line_{i+1:03}"),
                         "beat_id": segment.get("beat_id"), "speaker": speaker,
                         "text": text, "path": str(wav), "start_ms": cursor,
                         "end_ms": end, "pause_after_ms": pause,
                         "sample_rate": rate, "samples": frames, "channels": channels})
        cursor = end + pause
    return {"version": "1.0", "segments": manifest, "duration_ms": cursor}

def mix(manifest, output, ffmpeg="ffmpeg"):
    """Delay and sum speech segments on the authoritative timeline."""
    segments = manifest["segments"]
    if not segments:
        raise ValueError("No audio to mix")
    cmd = [ffmpeg, "-y", "-loglevel", "error"]
    for s in segments:
        cmd += ["-i", s["path"]]
    filters = [f"[{i}:a]aresample=48000,adelay={s['start_ms']}|{s['start_ms']}[a{i}]"
               for i,s in enumerate(segments)]
    inputs = "".join(f"[a{i}]" for i in range(len(segments)))
    filters.append(f"{inputs}amix=inputs={len(segments)}:duration=longest:normalize=0,"
                   "apad,atrim=0:{:.3f}[out]".format(manifest["duration_ms"]/1000))
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    raw = output.with_suffix(".raw.wav")
    temp = output.with_suffix(".tmp.wav")
    try:
        subprocess.run(cmd + ["-filter_complex", ";".join(filters), "-map", "[out]",
                              "-ac", "2", "-ar", "48000", str(raw)], check=True)
        normalize(raw, temp, ffmpeg)
        wav_info(temp)
        temp.replace(output)
    finally:
        raw.unlink(missing_ok=True)
        temp.unlink(missing_ok=True)
    return str(output)

def normalize(source, output, ffmpeg="ffmpeg", target="I=-14:TP=-1.5:LRA=11"):
    """Two-pass EBU R128 loudness normalisation."""
    first = subprocess.run([ffmpeg, "-hide_banner", "-nostats", "-i", str(source), "-af",
                            f"loudnorm={target}:print_format=json", "-f", "null", "-"],
                           check=True, capture_output=True, text=True, encoding="utf-8",
                           errors="replace").stderr
    m = json.loads(first[first.rindex("{"):first.rindex("}") + 1])
    second = (f"loudnorm={target}:measured_I={m['input_i']}:measured_TP={m['input_tp']}"
              f":measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}"
              f":offset={m['target_offset']}:linear=true")
    subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(source), "-af", second,
                    "-ar", "48000", str(output)], check=True)
