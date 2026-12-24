import json
import struct
import unittest
import wave
from pathlib import Path
from tempfile import TemporaryDirectory

from blockverse.audio import envelope
from blockverse.compiler import compile_scene
from blockverse.schemas import ProductionPlan


def plan():
    return json.loads(Path('examples/dialogue_plan.json').read_text(encoding='utf-8'))


def audio_for(value):
    segments = []
    for i, beat in enumerate(value['beats']):
        segments.append({'id': f'line_{i}', 'beat_id': None, 'speaker': beat['speaker'],
                         'text': beat['line'], 'path': 'x.wav', 'start_ms': i * 1000,
                         'end_ms': i * 1000 + 800, 'pause_after_ms': 200,
                         'sample_rate': 16000, 'samples': 12800, 'channels': 1})
    return {'version': '1.0', 'segments': segments, 'duration_ms': len(segments) * 1000}


class CompilerTests(unittest.TestCase):
    def test_beats_lock_to_audio(self):
        value = plan()
        audio = audio_for(value)
        scene = compile_scene(value, audio, [[1]] * len(value['beats']))
        self.assertEqual([b['start_ms'] for b in scene['beats']],
                         [s['start_ms'] for s in audio['segments']])
        self.assertEqual(scene['beats'][-1]['end_ms'], audio['duration_ms'])
        self.assertEqual([s['end_ms'] for s in scene['shots']][:-1],
                         [s['start_ms'] for s in scene['shots']][1:])

    def test_close_up_is_nearer_than_wide(self):
        value = plan()
        scene = compile_scene(value, audio_for(value), [[]] * len(value['beats']))
        distance = {b['shot_type']: s['position'][2] for b, s in zip(value['beats'], scene['shots'])
                    if b.get('action') != 'open'}
        self.assertLess(distance['close_up'], distance['medium'])
        self.assertLess(distance['medium'], distance['wide'])

    def test_rejects_unknown_speaker_and_field(self):
        value = plan()
        value['beats'][0]['speaker'] = 'ghost'
        with self.assertRaisesRegex(ValueError, 'unknown speaker'):
            ProductionPlan.model_validate(value)
        value = plan()
        value['beats'][0]['position'] = [0, 0, 0]
        with self.assertRaises(ValueError):
            ProductionPlan.model_validate(value)

    def test_rejects_stale_audio(self):
        value = plan()
        audio = audio_for(value)
        value['beats'][0]['line'] = 'Changed.'
        with self.assertRaisesRegex(ValueError, 'does not match'):
            compile_scene(value, audio, [[]] * len(value['beats']))

    def test_prop_opens_on_its_beat(self):
        value = plan()
        scene = compile_scene(value, audio_for(value), [[]] * len(value['beats']))
        self.assertEqual(scene['prop_open_ms'], 3000)
        value['prop'] = 'none'
        with self.assertRaisesRegex(ValueError, 'needs a prop'):
            ProductionPlan.model_validate(value)

    def test_envelope_follows_loudness(self):
        with TemporaryDirectory() as d:
            path = Path(d) / 'a.wav'
            with wave.open(str(path), 'wb') as w:
                w.setparams((1, 2, 1000, 0, 'NONE', ''))
                w.writeframes(struct.pack('<300h', *([0] * 100 + [3000] * 100 + [10000] * 100)))
            self.assertEqual(envelope(path, 10), [0, 1, 2])


if __name__ == '__main__':
    unittest.main()
