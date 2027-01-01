"""Private anonymous display contract. Keep payloads out of default object reprs."""

import re
from dataclasses import dataclass, fields
from datetime import date
from functools import cache
from types import UnionType
from typing import Literal, get_args, get_origin
from uuid import UUID

CONTRACT_VERSION = "1.0.0"
CLIENT_VERSION = "1.0.0"
Timing = Literal["verified", "estimated", "uncertain", "unavailable"]


class TranscriptError(Exception):
    """Only controlled operational codes and status numbers may reach the CLI."""

    def __init__(self, code: str, status: int | None = None):
        self.code, self.status = code, status
        super().__init__(code)


def require(condition):
    if not condition:
        raise TranscriptError("invalid_response")


@dataclass(frozen=True, repr=False)
class Envelope:
    schema_version: Literal["1.0"]


@dataclass(frozen=True, repr=False)
class Recording:
    asset_uuid: str
    item_uuid: str | None
    state: Literal["archive_pending", "not_started", "prepared", "processing", "needs_review", "ready"]
    revision: str | None
    source_video_url: str | None


@dataclass(frozen=True, repr=False)
class Meeting:
    meeting_key: str
    meeting_id: int
    session_id: int | None
    legislature_id: int | None
    day: str
    committee_code: str
    title: str
    recordings: tuple[Recording, ...]


@dataclass(frozen=True, repr=False)
class Meetings(Envelope):
    meetings: tuple[Meeting, ...]


@dataclass(frozen=True, repr=False)
class Bill:
    session_id: int
    bill_id: int


@dataclass(frozen=True, repr=False)
class Section:
    id: str
    kind: str
    label: str
    bills: tuple[Bill, ...]
    start_ms: int | None
    end_ms: int | None
    alignment: Timing


@dataclass(frozen=True, repr=False)
class Occurrence(Section):
    meeting_key: str
    asset_uuid: str
    revision: str
    context_revision: str


@dataclass(frozen=True, repr=False)
class BillSections(Envelope):
    occurrences: tuple[Occurrence, ...]


@dataclass(frozen=True, repr=False)
class Navigation(Envelope):
    meeting_key: str
    asset_uuid: str
    revision: str
    context_revision: str
    sections: tuple[Section, ...]


@dataclass(frozen=True, repr=False)
class Speaker:
    id: int
    name: None
    attribution_status: Literal["unknown"]


@dataclass(frozen=True, repr=False)
class Turn:
    id: int
    start_ms: int
    end_ms: int
    speaker: int | None
    text: str
    display_text: str | None
    boundary: bool


@dataclass(frozen=True, repr=False)
class Metadata(Envelope):
    meeting_key: str
    asset_uuid: str
    revision: str
    section: str | None
    context_revision: str | None
    source_kind: Literal["asr_audio"]
    editorial_status: Literal["unreviewed"]
    public: Literal[False]
    format: Literal["display"]
    source_video_url: str
    provider: str
    model: str
    duration_ms: int
    timeline_status: Timing
    audio_coverage: Literal["complete"]
    speech_coverage: Literal["unverified"]


@dataclass(frozen=True, repr=False)
class Page:
    metadata: Metadata
    speakers: dict[int, Speaker]
    turns: tuple[Turn, ...]
    next_after: int | None


@dataclass(frozen=True, repr=False)
class Transcript:
    """Only constructed after the terminal cursor. Boundary flags belong to this scope."""

    metadata: Metadata
    speakers: dict[int, Speaker]
    turns: tuple[Turn, ...]
    complete: bool = True


@dataclass(frozen=True, repr=False)
class RecordingRead:
    navigation: Navigation
    transcript: Transcript


@dataclass(frozen=True, repr=False)
class LinkedRecording:
    recording: Recording
    result: RecordingRead | None
    unavailable: str | None


@dataclass(frozen=True, repr=False)
class MeetingRead:
    meeting: Meeting
    recordings: tuple[LinkedRecording, ...]


@dataclass(frozen=True, repr=False)
class BillRead:
    occurrence: Occurrence
    transcript: Transcript | None
    unavailable: str | None


@cache
def _fields(model):
    return fields(model)


def decode(model, value):
    """Strictly decode the declared fields of the v1 dataclasses, ignoring additions."""
    origin = get_origin(model)
    if origin is UnionType:  # All optional wire fields are T | None.
        return None if value is None else decode(get_args(model)[0], value)
    if origin is Literal:
        require(any(type(value) is type(v) and value == v for v in get_args(model)))
    elif origin is tuple:
        require(isinstance(value, list))
        item = get_args(model)[0]
        return tuple(decode(item, v) for v in value)
    elif model in (str, int, bool):
        require(type(value) is model)
    elif model is None:
        require(value is None)
    else:
        require(isinstance(value, dict))
        parsed = {}
        for field in _fields(model):
            key = field.name
            require(key in value)
            v = decode(field.type, value[key])
            if v is not None:
                if key in ("asset_uuid", "item_uuid"):
                    require(valid_uuid(v))
                elif key in ("revision", "context_revision"):
                    require(re.fullmatch("[a-f0-9]{64}", v))
                elif key == "day":
                    require(valid_day(v))
                elif key in ("id", "meeting_key", "section"):
                    require(bool(v))
                if type(v) is int:
                    require(v >= 0 if key == "start_ms" else v > 0)
            parsed[key] = v
        if parsed.get("start_ms") is not None and parsed.get("end_ms") is not None:
            require(parsed["start_ms"] < parsed["end_ms"])
        return model(**parsed)
    return value


def valid_uuid(value):
    try:
        return isinstance(value, str) and str(UUID(value)) == value.lower()
    except ValueError:
        return False


def valid_day(value):
    try:
        return isinstance(value, str) and date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False
