from datetime import date, datetime, time
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field

ZONE = ZoneInfo("Asia/Ho_Chi_Minh")


def now():
    return datetime.now(ZONE)


def stamp(value=None, end=False):
    if isinstance(value, str):
        value = datetime.fromisoformat(value) if len(value) > 10 else date.fromisoformat(value)
    if isinstance(value, date) and not isinstance(value, datetime):
        value = datetime.combine(value, time.max if end else time.min)
    value = value or now()
    if not value.tzinfo:
        value = value.replace(tzinfo=ZONE)
    return value.astimezone(ZONE).isoformat(timespec="microseconds")


Kind = Literal["episodic", "semantic", "preference", "decision", "goal"]


class Entity(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    kind: Literal[
        "person", "project", "topic", "place", "org", "preference", "goal", "decision"
    ] = "topic"


class Link(BaseModel):
    source: str
    target: str
    relation: str = Field(max_length=50)


class Fact(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    content: str = Field(min_length=1, max_length=12000)
    memory_type: Kind = "episodic"
    occurred_at: datetime | None = None
    topic: str = Field(default="", max_length=120)
    importance: float = Field(default=0.6, ge=0, le=1)
    entities: list[Entity] = Field(default_factory=list, max_length=30)
    relations: list[Link] = Field(default_factory=list, max_length=50)


class Extraction(BaseModel):
    facts: list[Fact] = Field(max_length=12)


class Message(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=6000)


class Answer(BaseModel):
    answer: str = Field(min_length=1, max_length=7000)
    citations: list[int] = Field(default_factory=list)
