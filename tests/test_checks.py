import struct
import unittest
import wave
from pathlib import Path
from tempfile import TemporaryDirectory

from blockverse.audio import trim_silence, wav_info
from blockverse.benchmark import over_budget
from blockverse.validation import check_probe


class CheckTests(unittest.TestCase):
    def test_trim_keeps_a_margin(self):
        with TemporaryDirectory() as d:
            path = Path(d) / 'a.wav'
            with wave.open(str(path), 'wb') as w:
                w.setparams((1, 2, 1000, 0, 'NONE', ''))
                w.writeframes(struct.pack('<700h', *([0] * 300 + [5000] * 100 + [0] * 300)))
            trim_silence(path)
            self.assertEqual(wav_info(path)[0], 180)

    def test_probe_problems(self):
        video = {'codec_type': 'video', 'codec_name': 'h264', 'width': 720, 'height': 1280,
                 'r_frame_rate': '30/1', 'duration': '2.0'}
        audio = {'codec_type': 'audio', 'codec_name': 'aac', 'duration': '2.0'}
        expected = dict(duration_ms=2000, width=720, height=1280, fps=30)
        self.assertEqual(check_probe({'streams': [video, audio]}, **expected), [])
        self.assertIn('no audio stream', check_probe({'streams': [video]}, **expected))
        short = dict(video, duration='1.0')
        self.assertTrue(check_probe({'streams': [short, audio]}, **expected))

    def test_budget(self):
        self.assertEqual(over_budget({'draw_calls': 46, 'peak_vram_mib': None}), [])
        self.assertEqual(len(over_budget({'draw_calls': 120})), 1)


if __name__ == '__main__':
    unittest.main()
