import copy
import subprocess
import sys
import unittest
from pathlib import Path
from blockverse.scene import SceneError, load, validate

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / 'examples' / 'demo.json'


class SceneTests(unittest.TestCase):
    def setUp(self):
        self.scene = load(DEMO)

    def test_demo(self):
        self.assertEqual(self.scene['title'], 'The missing diamond')

    def test_invalid_root(self):
        with self.assertRaises(SceneError):
            validate([])

    def test_boolean_duration(self):
        self.scene['duration'] = True
        with self.assertRaises(SceneError):
            validate(self.scene)

    def test_nan(self):
        self.scene['actors'][0]['x'] = float('nan')
        with self.assertRaises(SceneError):
            validate(self.scene)

    def test_duplicate_names(self):
        self.scene['actors'].append(copy.deepcopy(self.scene['actors'][0]))
        with self.assertRaises(SceneError):
            validate(self.scene)

    def test_overlap(self):
        self.scene['actors'][0]['actions'][1]['start'] = 0
        with self.assertRaises(SceneError):
            validate(self.scene)

    def test_unknown_action(self):
        self.scene['actors'][0]['actions'][0]['type'] = 'explode'
        with self.assertRaises(SceneError):
            validate(self.scene)

    def test_invalid_time(self):
        self.scene['actors'][0]['actions'][0]['end'] = float('inf')
        with self.assertRaises(SceneError):
            validate(self.scene)

    def test_cli(self):
        result = subprocess.run([sys.executable, '-m', 'blockverse', 'validate', str(DEMO)], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_missing_file(self):
        with self.assertRaises(SceneError):
            load(ROOT / 'missing.json')
