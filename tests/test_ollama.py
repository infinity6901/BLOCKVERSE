import json
import unittest
from pathlib import Path

from blockverse.director import DirectorError, direct, response_schema


def good():
    return Path('examples/dialogue_plan.json').read_text(encoding='utf-8')


class FakeOllama:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def __call__(self, url, payload, timeout=0):
        self.calls.append((url, json.loads(json.dumps(payload))))
        if url.endswith('/api/generate'):
            return {}
        return {'message': {'content': self.replies.pop(0)}}


class OllamaTests(unittest.TestCase):
    def test_repairs_then_unloads(self):
        fake = FakeOllama('not json', good())
        plan = direct('cube', 15, 'm', 'http://x/', post=fake)
        self.assertEqual(plan['cast'][0]['id'], 'alex')
        self.assertEqual([url.rsplit('/', 1)[1] for url, _ in fake.calls], ['chat', 'chat', 'generate'])
        self.assertIn('Fix this', fake.calls[1][1]['messages'][-1]['content'])
        self.assertEqual(fake.calls[-1][1]['keep_alive'], 0)

    def test_gives_up_and_still_unloads(self):
        fake = FakeOllama('{}', '{}', '{}')
        with self.assertRaises(DirectorError):
            direct('cube', 15, 'm', 'http://x', post=fake)
        self.assertTrue(fake.calls[-1][0].endswith('/api/generate'))

    def test_fixes_capitalised_ids(self):
        value = json.loads(good())
        value['cast'][0]['id'] = 'Alex'
        plan = direct('cube', 15, 'm', 'http://x', post=FakeOllama(json.dumps(value)))
        self.assertEqual(plan['cast'][0]['id'], 'alex')

    def test_rejects_the_end_and_calms_repeats(self):
        value = json.loads(good())
        for beat in value['beats'][1:]:
            beat['action'] = 'wave'
        value['beats'][-1]['line'] = 'The end.'
        fixed = json.loads(good())
        for beat in fixed['beats'][1:]:
            beat['action'] = 'wave'
        fake = FakeOllama(json.dumps(value), json.dumps(fixed))
        plan = direct('cube', 15, 'm', 'http://x', post=fake)
        self.assertEqual([b['action'] for b in plan['beats']], ['idle', 'wave', 'idle', 'idle'])
        self.assertIn('punchline', fake.calls[1][1]['messages'][-1]['content'])

    def test_schema_hides_code_owned_fields(self):
        beat = response_schema()['$defs']['Beat']
        self.assertNotIn('target', beat['properties'])
        self.assertIn('emotion', beat['required'])


if __name__ == '__main__':
    unittest.main()
