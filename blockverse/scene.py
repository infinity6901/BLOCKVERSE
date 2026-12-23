"""SceneScript validation."""
import json
import math
from pathlib import Path

ACTIONS = {'idle', 'walk', 'jump', 'wave'}


class SceneError(ValueError):
    """Invalid scene."""


def validate(scene):
    if not isinstance(scene, dict):
        raise SceneError('scene must be an object')
    if type(scene.get('version')) is not int or scene['version'] != 1:
        raise SceneError('version must be 1')
    duration = scene.get('duration')
    if type(duration) not in (int, float) or not math.isfinite(duration) or not 0 < duration <= 120:
        raise SceneError('duration must be finite and between 0 and 120')
    title = scene.get('title')
    if not isinstance(title, str) or not title.strip() or len(title) > 100:
        raise SceneError('invalid title')
    actors = scene.get('actors')
    if not isinstance(actors, list) or not 1 <= len(actors) <= 8:
        raise SceneError('actors must contain 1 to 8 entries')
    names = set()
    for actor in actors:
        if not isinstance(actor, dict):
            raise SceneError('actor must be an object')
        name = actor.get('name')
        if not isinstance(name, str) or not name.strip() or name in names:
            raise SceneError('actor names must be nonempty and unique')
        names.add(name)
        x = actor.get('x')
        if type(x) not in (int, float) or not math.isfinite(x) or not 0 <= x <= 1:
            raise SceneError('actor x must be finite and between 0 and 1')
        actions = actor.get('actions')
        if not isinstance(actions, list) or not actions:
            raise SceneError('actions must be nonempty')
        previous_end = 0
        for action in actions:
            if not isinstance(action, dict) or action.get('type') not in ACTIONS:
                raise SceneError('unsupported action')
            start, end = action.get('start'), action.get('end')
            if any(type(v) not in (int, float) or not math.isfinite(v) for v in (start, end)):
                raise SceneError('action times must be finite')
            if not previous_end <= start < end <= duration:
                raise SceneError('actions must be ordered and nonoverlapping')
            previous_end = end
    return scene


def load(path):
    try:
        return validate(json.loads(Path(path).read_text(encoding='utf-8')))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise SceneError(str(exc)) from exc
