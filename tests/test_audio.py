import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch
from blockverse.audio import synthesize, mix
from blockverse.pipeline import write_audio_subtitles, caption_cues

class AudioTests(unittest.TestCase):
    def test_captions_leave_no_orphan_word(self):
        text = "It's full of tiny lights."
        cues = caption_cues({'segments': [{'text': text, 'start_ms': 0, 'end_ms': 1000}]})
        self.assertEqual([c['text'] for c in cues], ["It's full of", 'tiny lights.'])

    def test_exact_timing_and_captions(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            model = root/'voice.onnx'
            model.write_bytes(b'fixture')
            def fake(cmd, **kwargs):
                output = Path(cmd[cmd.index('--output_file')+1])
                with wave.open(str(output), 'wb') as w:
                    w.setparams((1,2,16000,0,'NONE','not compressed'))
                    w.writeframes(b'\0\0'*8000)
            segments = [{'text':'one two three four five','pause_after_ms':250},
                        {'text':'six seven','pause_after_ms':0}]
            with patch('blockverse.audio.subprocess.run', side_effect=fake) as run:
                m = synthesize(segments, root/'segments','piper',{'narrator':model})
                again = synthesize(segments, root/'segments','piper',{'narrator':model})
            self.assertEqual(run.call_count,2)
            self.assertEqual(m,again)
            self.assertEqual([(s['start_ms'],s['end_ms']) for s in m['segments']],[(0,500),(750,1250)])
            self.assertEqual(m['duration_ms'],1250)
            captions=root/'captions.srt'
            write_audio_subtitles(m,captions)
            self.assertIn('00:00:00,750',captions.read_text())
            self.assertIn('00:00:01,250',captions.read_text())

if __name__ == '__main__':
    unittest.main()
