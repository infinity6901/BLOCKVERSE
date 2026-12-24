"""Semantic plan + measured audio -> deterministic scene manifest."""
import math

from .schemas import AudioManifest, ProductionPlan, SceneManifest

FOV = 38  # vertical degrees; must match preview/engine.mjs
MARKS = {1: (0.0,), 2: (-0.9, 0.9), 3: (-1.6, 0.0, 1.6)}


def frame_distance(width_units, height_units, aspect):
    """Camera distance at which a box of this size fits the portrait frame."""
    half = math.tan(math.radians(FOV / 2))
    return max(height_units / 2 / half, width_units / 2 / (half * aspect))


def shot_camera(shot_type, speaker_x, marks, aspect):
    if shot_type == 'wide' or speaker_x is None:  # narrator: show everyone
        span = max(marks) - min(marks)
        x, height = (max(marks) + min(marks)) / 2, 1.4
        distance = frame_distance(span + 1.8, 4.0, aspect)
    elif shot_type == 'medium':
        x, height = speaker_x, 1.5
        distance = frame_distance(2.5, 3.0, aspect)
    else:
        x, height = speaker_x, 1.8
        distance = frame_distance(1.5, 1.6, aspect)
    return (x, height + distance * 0.08, round(distance, 3)), (x, height, 0.0)


def compile_scene(plan, audio, envelopes, *, fps=30, width=720, height=1280, seed=42):
    """envelopes[i] is the per-frame mouth shape (0..2) of audio segment i."""
    plan = ProductionPlan.model_validate(plan)
    audio = AudioManifest.model_validate(audio)
    if not len(plan.beats) == len(audio.segments) == len(envelopes):
        raise ValueError('every beat needs exactly one audio segment and envelope')
    for beat, segment in zip(plan.beats, audio.segments):
        if (beat.speaker, beat.line.strip()) != (segment.speaker, segment.text):
            raise ValueError(f'audio does not match plan at {segment.id}')

    marks = MARKS[len(plan.cast)]
    positions = {member.id: x for member, x in zip(plan.cast, marks)}
    starts = [segment.start_ms for segment in audio.segments]
    ends = starts[1:] + [audio.duration_ms]
    shots, beats = [], []
    for beat, segment, mouth, end in zip(plan.beats, audio.segments, envelopes, ends):
        # A raised arm does not fit a close-up.
        shot_type = 'medium' if beat.action == 'wave' and beat.shot_type == 'close_up' else beat.shot_type
        if beat.action == 'open':  # the audience must see the prop open
            shot_type = 'wide'
        position, target = shot_camera(shot_type, positions.get(beat.speaker), marks, width / height)
        shots.append({'start_ms': segment.start_ms, 'end_ms': end,
                      'position': position, 'target': target})
        beats.append({'start_ms': segment.start_ms, 'end_ms': end, 'speech_end_ms': segment.end_ms,
                      'speaker': beat.speaker, 'emotion': beat.emotion, 'action': beat.action,
                      'mouth': mouth})
    return SceneManifest.model_validate({
        'version': '2.0', 'duration_ms': audio.duration_ms, 'fps': fps, 'width': width,
        'height': height, 'seed': seed, 'environment': plan.beats[0].environment,
        'prop': plan.prop, 'lighting': plan.lighting,
        # Hovers between two characters; in front of the middle one otherwise.
        'prop_position': (0.0, 1.2, 0.45) if len(plan.cast) == 2 else (0.0, 0.8, 0.9),
        'prop_open_ms': next((s.start_ms for b, s in zip(plan.beats, audio.segments)
                              if b.action == 'open'), None),
        'characters': [{'id': m.id, 'color': m.color, 'voice': m.voice, 'position': (positions[m.id], 0.0, 0.0)}
                       for m in plan.cast],
        'shots': shots, 'beats': beats,
    }).model_dump()
