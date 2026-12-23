import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from blockverse.pipeline import validate_plan, write_subtitles, srt_time

class PipelineTests(unittest.TestCase):
    def test_fixture(self):
        p=validate_plan(json.loads(Path('examples/production_plan.json').read_text()))
        self.assertTrue(p['narration'])
    def test_missing_fields(self):
        with self.assertRaisesRegex(ValueError,'narration'):
            validate_plan({'title':'x'})
    def test_subtitles(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'a.srt'
            write_subtitles('one two three',2,p)
            self.assertIn('00:00:02,000',p.read_text())
    def test_dry_run(self):
        p=subprocess.run([sys.executable,'-m','blockverse.pipeline','--plan','examples/production_plan.json','--dry-run'],capture_output=True,text=True)
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertEqual(json.loads(p.stdout)['title'],'The mysterious cube')

if __name__=='__main__': unittest.main()
