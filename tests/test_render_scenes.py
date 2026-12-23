import copy
import json
import unittest
from pathlib import Path
from scripts.render_test_short import validate_scene

class RenderSceneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.examples = [json.loads((Path('examples') / (n+'.json')).read_text())
                        for n in ('cinematic_escape','two_characters','camera_move')]
    def test_examples(self):
        for scene in self.examples:
            self.assertIs(validate_scene(scene), scene)
    def test_missing_camera_target(self):
        scene=copy.deepcopy(self.examples[0])
        del scene['camera']['keys'][0]['target']
        with self.assertRaisesRegex(ValueError,'invalid target'): validate_scene(scene)
    def test_duplicate_timestamp(self):
        scene=copy.deepcopy(self.examples[0])
        scene['actors'][0]['keys'][1]['time']=0
        with self.assertRaisesRegex(ValueError,'strictly increase'): validate_scene(scene)
    def test_missing_actor(self):
        scene=copy.deepcopy(self.examples[0]);scene['actors']=[]
        with self.assertRaisesRegex(ValueError,'actors required'): validate_scene(scene)

if __name__=='__main__': unittest.main()
