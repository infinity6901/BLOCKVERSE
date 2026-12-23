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

    def test_position_continuity(self):
        scenes = validate_scenes([
            {'start':0,'end':2,'action':'walk','camera':'wide'},
            {'start':2,'end':4,'action':'idle','camera':'closeup'},
            {'start':4,'end':6,'action':'run','camera':'wide'},
        ], 6)
        keys = compile_visual(scenes, 6)['actors'][0]['keys']
        self.assertEqual([k['time'] for k in keys], [0,2,4,6])
        self.assertEqual([k['position'][0] for k in keys], [-2,0,0,3])

    def test_idle_does_not_reset_position(self):
        scenes = validate_scenes([
            {'start':0,'end':2,'action':'run','camera':'wide'},
            {'start':2,'end':6,'action':'wave','camera':'wide'},
        ], 6)
        keys = compile_visual(scenes, 6)['actors'][0]['keys']
        self.assertTrue(all(k['position'][0] == 1 for k in keys[1:]))

    def test_performance_cues_preserve_semantics(self):
        scenes = validate_scenes([
            {'start':0,'end':3,'action':'wave','camera':'wide','expression':'happy'},
            {'start':3,'end':6,'action':'run','camera':'closeup','expression':'shocked'},
        ], 6)
        cues = compile_visual(scenes,6)['actors'][0]['actions']
        self.assertEqual([(c['type'],c['expression']) for c in cues],
                         [('wave','happy'),('run','shocked')])
        self.assertEqual(cues[1]['start'],3)

    def test_rejects_unknown_expression(self):
        with self.assertRaises(ValueError):
            validate_scenes([{'start':0,'end':6,'action':'idle','camera':'wide','expression':'invisible'}],6)
