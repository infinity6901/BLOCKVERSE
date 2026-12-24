"""Idea -> validated ProductionPlan using a local Ollama model."""
import json
import sys
import urllib.error
import urllib.request

from .schemas import ProductionPlan

COLORS = ('#287bb8', '#c2413b', '#3f8f4f')
WORDS_PER_SECOND = 2.3  # planning estimate only; speech is measured afterwards

SYSTEM = """You write very short vertical videos acted by block characters.
Return one JSON object matching the schema.
Rules:
- 1 to 3 cast members with short lowercase ids and a voice that suits the name. "narrator" is off-screen and never in the cast.
- Every beat has one spoken line of plain English: no stage directions, no emoji.
- The first line is a hook of at most 10 words.
- The last beat is the payoff: a character's punchline or reaction, emotion not neutral. Never write "The end".
- The emotion must match what the line says.
- action is usually idle. Use wave only to greet, jump only for excitement, at most twice each.
- If the idea involves a glowing or magic cube, set prop to glowing_cube and use action open on
  the beat where it is opened. Otherwise prop is none.
- lighting is day, sunset or night, whichever fits the mood of the idea.
- Start wide, use medium for actions and close_up for reactions.
Example:
{"title":"The mystery box","prop":"glowing_cube","lighting":"sunset","cast":[{"id":"sam","voice":"male"},{"id":"nia","voice":"female"}],"beats":[
{"shot_type":"wide","speaker":"narrator","line":"That box was not there yesterday.","emotion":"neutral","action":"idle","pause_after_ms":200},
{"shot_type":"medium","speaker":"sam","line":"Finders keepers!","emotion":"happy","action":"jump","pause_after_ms":200},
{"shot_type":"close_up","speaker":"nia","line":"Sam, it is humming.","emotion":"shocked","action":"idle","pause_after_ms":300},
{"shot_type":"medium","speaker":"sam","line":"Only one way to find out.","emotion":"happy","action":"open","pause_after_ms":500},
{"shot_type":"close_up","speaker":"nia","line":"Why does it know my name?","emotion":"shocked","action":"idle","pause_after_ms":500}]}"""


class DirectorError(RuntimeError):
    """The model could not produce a usable plan."""


def response_schema():
    """Schema sent to Ollama: every offered field required, code-owned fields removed."""
    schema = ProductionPlan.model_json_schema()
    schema['required'] = list(schema['properties'])
    hidden = {'CastMember': ('color',), 'Beat': ('environment', 'target')}
    for name, definition in schema['$defs'].items():
        for field in hidden.get(name, ()):
            definition['properties'].pop(field, None)
        definition['required'] = list(definition['properties'])
        if name == 'CastMember':
            definition['properties']['voice'] = {'type': 'string', 'enum': ['male', 'female']}
        for prop in definition['properties'].values():
            prop.pop('pattern', None)  # not all Ollama versions can compile regexes
    return schema


def parse_plan(text):
    value = json.loads(text)
    try:  # harmless slips that are cheaper to fix than to retry
        for member, color in zip(value['cast'], COLORS):
            member['id'] = member['id'].strip().lower().replace(' ', '_')
            member['color'] = color
        for beat in value['beats']:
            beat['speaker'] = beat['speaker'].strip().lower().replace(' ', '_')
    except (KeyError, TypeError, AttributeError):
        pass  # validation below reports the real problem
    plan = ProductionPlan.model_validate(value)
    if len(plan.beats[0].line.split()) > 12:
        raise ValueError('the first line must be a hook of at most 10 words')
    if plan.beats[-1].emotion == 'neutral':
        raise ValueError('the last beat is the payoff; its emotion must not be neutral')
    last = plan.beats[-1]
    if last.speaker == 'narrator' or 'the end' in last.line.lower():
        raise ValueError('end on a character punchline or reaction, not the narrator or "The end"')
    calm_repeats(plan.beats)
    return plan


def calm_repeats(beats):
    """Small models repeat one gesture; cheaper to drop repeats here than to retry."""
    previous, used = 'idle', {'wave': 0, 'jump': 0}
    for beat in beats:
        action = beat.action
        if action in used:
            if action == previous or used[action] >= 2:
                beat.action = 'idle'
            else:
                used[action] += 1
        previous = action


def post_json(url, payload, timeout=300):
    request = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                     headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode('utf-8', 'replace')[:300]
        raise DirectorError(f'Ollama returned HTTP {exc.code}: {detail}') from exc
    except urllib.error.URLError as exc:
        raise DirectorError(f'Cannot reach Ollama at {url}; is it running? ({exc.reason})') from exc


def direct(idea, duration, model, endpoint, *, feedback=None, retries=2, post=post_json):
    """Return a plan dict, then unload the model so the renderer gets the VRAM."""
    base = endpoint.rstrip('/')
    words = round(duration * WORDS_PER_SECOND)
    request = f'Idea: {idea}\nThe video lasts {duration} seconds: about {words} spoken words in total.'
    if feedback:
        request += f'\n{feedback}'
    messages = [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': request}]
    try:
        for attempt in range(retries + 1):
            reply = post(base + '/api/chat', {
                'model': model, 'messages': messages, 'stream': False,
                'format': response_schema(), 'options': {'num_ctx': 4096}})
            content = reply['message']['content']
            try:
                return parse_plan(content).model_dump()
            except ValueError as exc:  # includes JSON and Pydantic errors
                error = str(exc)[:800]
                print(f'Plan attempt {attempt + 1} rejected: {error}', file=sys.stderr)
                messages += [{'role': 'assistant', 'content': content},
                             {'role': 'user', 'content': f'Fix this and return the whole JSON: {error}'}]
        raise DirectorError(f'No valid plan after {retries + 1} attempts: {error}')
    finally:
        try:
            post(base + '/api/generate', {'model': model, 'keep_alive': 0}, 30)
        except (DirectorError, OSError) as exc:
            print(f'Warning: could not unload {model}: {exc}', file=sys.stderr)
