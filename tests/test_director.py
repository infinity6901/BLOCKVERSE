import unittest
from blockverse.pipeline import validate_scenes, compile_visual

class DirectorTests(unittest.TestCase):
    def test_compiles_contiguous_shots(self):
        scenes=[{'start':0,'end':3,'action':'walk','camera':'wide'},
                {'start':3,'end':6,'action':'idle','camera':'closeup'}]
        visual=compile_visual(validate_scenes(scenes,6),6)
        self.assertEqual(visual['camera']['keys'][-1]['time'],6)
        self.assertEqual(visual['camera']['keys'][1]['position'],[0,3,8])
    def test_rejects_gaps(self):
        with self.assertRaises(ValueError):
            validate_scenes([{'start':1,'end':6,'action':'walk','camera':'wide'}],6)
    def test_rejects_unknown_actions(self):
        with self.assertRaises(ValueError):
            validate_scenes([{'start':0,'end':6,'action':'fly','camera':'wide'}],6)
