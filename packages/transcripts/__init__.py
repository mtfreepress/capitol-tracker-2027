"""Manual, server-side transcript reads. No site or service dependencies."""

from collections.abc import Iterator

from .models import (
    Bill,
    BillRead,
    BillSections,
    LinkedRecording,
    Meeting,
    MeetingRead,
    Meetings,
    Metadata,
    Navigation,
    Occurrence,
    Page,
    RecordingRead,
    Speaker,
    Transcript,
    TranscriptError,
    Turn,
    decode,
    require,
    valid_day,
    valid_uuid,
)
from .transport import Transport


class Client:
    def __init__(self, transport: Transport | None = None, *, limit: int = 100):
        if type(limit) is not int or not 1 <= limit <= 500:
            raise TranscriptError("invalid_limit")
        self.limit = limit
        self.transport = transport or Transport.from_env()

    def discover(self, day: str, *, revalidate=False) -> tuple[Meeting, ...]:
        if not valid_day(day):
            raise TranscriptError("invalid_date")
        result = self.transport.get(("meetings",), {"date": day}, revalidate=revalidate)
        meetings = decode(Meetings, result).meetings
        require(all(m.day == day for m in meetings))
        return meetings

    def meeting(self, key: str) -> Meeting:
        if not key or key in (".", ".."):
            raise TranscriptError("invalid_key")
        meetings = decode(Meetings, self.transport.get(("meetings", key))).meetings
        require(len(meetings) == 1 and meetings[0].meeting_key == key)
        return meetings[0]

    def sections(self, asset: str, revision: str | None = None) -> Navigation:
        if not valid_uuid(asset):
            raise TranscriptError("invalid_asset")
        pins = {} if revision is None else {"revision": revision}
        nav = decode(Navigation, self.transport.get(("recordings", asset, "sections"), pins))
        require(nav.asset_uuid == asset and (revision is None or nav.revision == revision))
        require(len({s.id for s in nav.sections}) == len(nav.sections))
        return nav

    def occurrences(self, session_id: int, bill_id: int) -> tuple[Occurrence, ...]:
        if not all(type(i) is int and i > 0 for i in (session_id, bill_id)):
            raise TranscriptError("invalid_bill")
        result = self.transport.get(("bills", session_id, bill_id))
        items = decode(BillSections, result).occurrences
        pins = {}
        for item in items:
            require(Bill(session_id, bill_id) in item.bills)
            scope = (item.meeting_key, item.revision, item.context_revision)
            require(pins.setdefault(item.asset_uuid, scope) == scope)
        return items

    def pages(self, scope: Navigation | Occurrence) -> Iterator[Page]:
        """Pinned streaming read. Consumers must discard prior pages on any failure."""
        query = {"revision": scope.revision, "format": "display", "limit": self.limit}
        section = context = None
        if isinstance(scope, Occurrence):
            if scope.start_ms is None or scope.end_ms is None:
                raise TranscriptError("unresolved_bounds")
            section, context = scope.id, scope.context_revision
            query.update(section=section, context_revision=context)
        parts = ("recordings", scope.asset_uuid, "transcript")
        known = {}
        metadata = None
        last = 0
        while True:
            raw = self.transport.get(parts, query.copy())
            require("attribution_revision" not in raw and raw.get("attribution", "anonymous") == "anonymous")
            meta = decode(Metadata, raw)
            require(
                (meta.asset_uuid, meta.meeting_key, meta.revision, meta.section, meta.context_revision)
                == (scope.asset_uuid, scope.meeting_key, scope.revision, section, context)
            )
            if metadata is not None:
                require(meta == metadata)
            metadata = meta
            require("next_after" in raw)
            cursor = raw["next_after"]
            speakers = {}
            for speaker in decode(tuple[Speaker, ...], raw.get("speakers")):
                require(speaker.id not in speakers and known.setdefault(speaker.id, speaker) == speaker)
                speakers[speaker.id] = speaker
            turns = decode(tuple[Turn, ...], raw.get("turns"))
            require(len(turns) <= self.limit)
            for turn in turns:
                require(turn.id > last and (turn.speaker is None or turn.speaker in known))
                if isinstance(scope, Occurrence):
                    require(scope.start_ms <= turn.start_ms < scope.end_ms)
                last = turn.id
            if cursor is not None:
                require(type(cursor) is int and turns and cursor == last)
            yield Page(meta, speakers, turns, cursor)
            if cursor is None:
                return
            query["after"] = cursor

    def transcript(self, scope: Navigation | Occurrence) -> Transcript:
        turns, speakers = [], {}
        for page in self.pages(scope):
            turns.extend(page.turns)
            speakers.update(page.speakers)
            if page.next_after is None:
                return Transcript(page.metadata, speakers, tuple(turns))
        raise TranscriptError("incomplete")

    def read_recording(self, asset: str, revision: str | None = None) -> RecordingRead:
        nav = self.sections(asset, revision)
        return RecordingRead(nav, self.transcript(nav))

    def read_meeting(self, key: str) -> MeetingRead:
        meeting = self.meeting(key)
        links = []
        for recording in meeting.recordings:
            result = problem = None
            if recording.state == "ready" and recording.revision:
                try:
                    nav = self.sections(recording.asset_uuid, recording.revision)
                    require(nav.meeting_key == meeting.meeting_key)
                    result = RecordingRead(nav, self.transcript(nav))
                except TranscriptError as error:
                    if error.code not in ("unavailable", "transcript_not_ready"):
                        raise
                    problem = error.code
            else:
                problem = recording.state if recording.state != "ready" else "transcript_not_ready"
            links.append(LinkedRecording(recording, result, problem))
        return MeetingRead(meeting, tuple(links))

    def _read_occurrence(self, occurrence: Occurrence) -> BillRead:
        try:
            return BillRead(occurrence, self.transcript(occurrence), None)
        except TranscriptError as error:
            if error.code not in ("unresolved_bounds", "transcript_not_ready", "unavailable"):
                raise
            return BillRead(occurrence, None, error.code)

    def read_bill(self, session_id: int, bill_id: int) -> tuple[BillRead, ...]:
        for attempt in range(2):
            try:
                results = []
                unavailable = {}
                for occurrence in self.occurrences(session_id, bill_id):
                    asset = occurrence.asset_uuid
                    if asset in unavailable:
                        results.append(BillRead(occurrence, None, unavailable[asset]))
                        continue
                    result = self._read_occurrence(occurrence)
                    if result.unavailable in ("unavailable", "transcript_not_ready"):
                        # A withdrawal during a later reading invalidates this asset's earlier text.
                        unavailable[asset] = result.unavailable
                    results.append(result)
                return tuple(
                    BillRead(r.occurrence, None, unavailable[r.occurrence.asset_uuid])
                    if r.occurrence.asset_uuid in unavailable
                    else r
                    for r in results
                )
            except TranscriptError as error:
                if attempt or error.code != "context_changed":
                    raise
