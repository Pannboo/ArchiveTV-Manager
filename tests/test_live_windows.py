"""Live windows: a lineup channel hands over to a live stream at set times
and picks its running order back up at a programme start."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi import HTTPException

from archivetv import feeds, lineup
from archivetv.api import _clean_live_windows
from archivetv.config import settings
from archivetv.enums import EntryKind, PlaybackType, ReviewStatus
from archivetv.scheduler import check_continuity, maintain
from tests.test_lineup import lineup_channel
from tests.test_scheduler import NOW, entries, make_item

FRI = datetime(2026, 11, 6)  # NOW is Wednesday 4 November 2026


@pytest.fixture(autouse=True)
def _utc(monkeypatch):
    monkeypatch.setattr(settings, "timezone", ZoneInfo("UTC"))


def _live_item(s, n=90, on_air=True):
    it = make_item(s, n, provider="youtube")
    it.title, it.duration = "Friday Night Live", None
    ps = it.playback_sources[0]
    ps.playback_type, ps.url, ps.live, ps.duration = PlaybackType.YOUTUBE_STREAM, "https://www.youtube.com/@example/live", True, None
    ps.health_ok = on_air
    s.flush()
    return it


def _windowed(s, item, **w):
    ch, _ = lineup_channel(s, n=5, dur=1500, every=0)
    ch.live_windows = [{"days": ["fri"], "start": "20:00", "end": "23:00", "item_id": item.id, **w}]
    s.flush()
    return ch


def test_window_times_follow_the_weekday():
    class C:
        live_windows = [{"days": ["fri"], "start": "20:00", "end": "23:00", "item_id": 1},
                        {"start": "23:30", "end": "01:00", "item_id": 2}]  # every day, past midnight

    got = lineup.live_window_times(C, datetime(2026, 11, 4), datetime(2026, 11, 8))
    fri = [(a, b) for a, b, w in got if w["item_id"] == 1]
    assert fri == [(FRI.replace(hour=20), FRI.replace(hour=23))]
    late = [(a, b) for a, b, w in got if w["item_id"] == 2]
    assert (datetime(2026, 11, 4, 23, 30), datetime(2026, 11, 5, 1)) in late and len(late) >= 4


def test_the_channel_goes_live_after_the_programme_and_comes_back_at_a_programme_start(session):
    s = session
    live = _live_item(s)
    ch = _windowed(s, live, title="Friday Night Live!")
    maintain(s, ch, NOW)
    es = entries(s, ch)
    assert check_continuity(es) == []
    lv = [e for e in es if (e.state or {}).get("live_window")]
    assert lv, "the Friday window is in the guide"
    e = lv[0]
    assert e.media_item_id == live.id and e.title == "Friday Night Live!" and e.kind == EntryKind.PROGRAMME
    before, after = es[es.index(e) - 1], es[es.index(e) + 1]
    assert FRI.replace(hour=20) <= e.start < FRI.replace(hour=20, minute=30)  # after the programme on air at 20:00
    assert before.end == e.start
    assert e.end >= FRI.replace(hour=23) and after.kind == EntryKind.PROGRAMME and after.start == e.end
    xml = feeds.build_xmltv(s, days=3, past_hours=0, now=NOW)
    assert "Friday Night Live!" in xml and '<category lang="en">Live</category>' in xml


def test_a_window_is_skipped_while_the_stream_is_off_air(session):
    s = session
    live = _live_item(s, on_air=False)
    ch = _windowed(s, live)
    maintain(s, ch, NOW)
    assert any((e.state or {}).get("live_window") for e in entries(s, ch))  # Friday is days away: still planned
    # At the window itself, a stream that isn't broadcasting is skipped and the lineup carries on.
    at = FRI.replace(hour=19, minute=58)

    def friday():
        return [e for e in entries(s, ch) if (e.state or {}).get("live_window") and e.start.date() == FRI.date()]

    lineup.rematerialise(s, ch, now=at)  # what playback failover does when the stream won't play
    assert friday() == [] and check_continuity(entries(s, ch)) == []
    live.playback_sources[0].health_ok = True  # the live check finds it broadcasting
    lineup.rematerialise(s, ch, now=at + timedelta(minutes=1))
    assert len(friday()) == 1 and check_continuity(entries(s, ch)) == []


def test_live_windows_are_validated(session):
    s = session
    live = _live_item(s)
    film = make_item(s, 91)
    assert _clean_live_windows(s, [{"days": ["Friday"], "start": "20:00", "end": "23:00", "item_id": live.id}])[0]["days"] == ["fri"]
    with pytest.raises(HTTPException):
        _clean_live_windows(s, [{"start": "20:00", "end": "23:00", "item_id": film.id}])  # not a live stream
    with pytest.raises(HTTPException):
        _clean_live_windows(s, [{"start": "8pm", "end": "23:00", "item_id": live.id}])
    live.review_status = ReviewStatus.PENDING_REVIEW
    with pytest.raises(HTTPException):
        _clean_live_windows(s, [{"start": "20:00", "end": "23:00", "item_id": live.id}])
    assert _clean_live_windows(s, []) is None
    ch = _windowed(s, film)
    assert lineup.windows_for_item(s, film.id) == [ch]


def test_a_window_opening_mid_bump_goes_live_straight_after_the_programme(session):
    from archivetv.models import ScheduleEntry

    s = session
    live = _live_item(s)
    ch = _windowed(s, live)
    t = FRI.replace(hour=19)

    def e(a, b, kind, title):
        return ScheduleEntry(channel_id=ch.id, start=t + timedelta(seconds=a), end=t + timedelta(seconds=b), kind=kind, title=title, state={})

    es = [e(0, 3590, EntryKind.PROGRAMME, "Earlier"), e(3590, 3620, EntryKind.BREAK, "Coming up: Skipped"),
          e(3620, 5120, EntryKind.PROGRAMME, "Skipped"), e(5120, 5140, EntryKind.BREAK, "bump")]
    es += [e(5140 + i * 1500, 5140 + (i + 1) * 1500, EntryKind.PROGRAMME, f"After {i}") for i in range(8)]
    got = lineup.apply_live_windows(s, ch, es, now=t)
    lv = next(x for x in got if (x.state or {}).get("live_window"))
    assert lv.start == t + timedelta(seconds=3590)  # where the bump was: right after "Earlier" ends
    assert not any(x.title in ("Coming up: Skipped", "Skipped") for x in got)
    assert check_continuity(got) == []
