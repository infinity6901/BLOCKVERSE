"""Pydantic contracts between pipeline stages."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Emotion = Literal['neutral', 'happy', 'angry', 'shocked', 'sad']
ShotType = Literal['wide', 'medium', 'close_up']
Action = Literal['idle', 'wave', 'jump', 'open']
Prop = Literal['none', 'glowing_cube']
Voice = Literal['male', 'female']
Lighting = Literal['day', 'sunset', 'night']
Environment = Literal['town_square']
Id = Field(pattern=r'^[a-z0-9_-]{1,32}$')


class Contract(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)


class CastMember(Contract):
    id: str = Id
    color: str = Field('#287bb8', pattern=r'^#[0-9a-fA-F]{6}$')
    voice: Voice | None = None


class Beat(Contract):
    environment: Environment = 'town_square'
    shot_type: ShotType
    speaker: str = Id
    line: str = Field(min_length=1, max_length=300, pattern=r'\S')
    emotion: Emotion = 'neutral'
    action: Action = 'idle'
    target: str | None = None
    pause_after_ms: int = Field(250, ge=0, le=5000)


class ProductionPlan(Contract):
    title: str = Field(min_length=1, max_length=100)
    prop: Prop = 'none'
    lighting: Lighting = 'day'
    cast: list[CastMember] = Field(min_length=1, max_length=3)
    beats: list[Beat] = Field(min_length=1, max_length=40)

    @model_validator(mode='after')
    def references(self):
        ids = [member.id for member in self.cast]
        if len(set(ids)) != len(ids):
            raise ValueError('cast ids must be unique')
        if 'narrator' in ids:
            raise ValueError("'narrator' is reserved for off-screen speech")
        for number, beat in enumerate(self.beats, 1):
            if beat.speaker != 'narrator' and beat.speaker not in ids:
                raise ValueError(f'beat {number}: unknown speaker {beat.speaker!r}')
            if beat.target is not None and beat.target not in ids:
                raise ValueError(f'beat {number}: unknown target {beat.target!r}')
            if beat.action == 'open' and self.prop == 'none':
                raise ValueError(f"beat {number}: action 'open' needs a prop")
        return self


class AudioSegment(Contract):
    id: str
    beat_id: str | None
    speaker: str
    text: str
    path: str
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    pause_after_ms: int = Field(ge=0)
    sample_rate: int = Field(gt=0)
    samples: int = Field(gt=0)
    channels: int = Field(gt=0)


class AudioManifest(Contract):
    version: Literal['1.0']
    segments: list[AudioSegment] = Field(min_length=1)
    duration_ms: int = Field(gt=0, le=60_000)


class Character(Contract):
    id: str
    color: str
    voice: Voice | None
    position: tuple[float, float, float]


class Shot(Contract):
    start_ms: int
    end_ms: int
    position: tuple[float, float, float]
    target: tuple[float, float, float]


class TimelineBeat(Contract):
    start_ms: int
    end_ms: int
    speech_end_ms: int
    speaker: str
    emotion: Emotion
    action: Action
    mouth: list[Literal[0, 1, 2]]  # one entry per frame of speech


class SceneManifest(Contract):
    version: Literal['2.0']
    duration_ms: int = Field(gt=0, le=60_000)
    fps: int = Field(ge=1, le=60)
    width: int
    height: int
    seed: int
    environment: Environment
    lighting: Lighting
    prop: Prop
    prop_position: tuple[float, float, float]
    prop_open_ms: int | None
    characters: list[Character]
    shots: list[Shot]
    beats: list[TimelineBeat]
