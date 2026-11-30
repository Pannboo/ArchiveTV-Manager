"""Lineup engine: versioned manifests, the deterministic timeline, bump
breaks, materialised schedule entries and channel delete/recreate."""

import shutil
import subprocess
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from archivetv import cards, channels, lineup, packs
from archivetv.catalogue import assign_to_channel
from archivetv.config import settings
from archivetv.enums import EntryKind, ScheduleMode
from archivetv.main import app
from archivetv.models import Channel, ChannelItem, ChannelPack
from archivetv.scheduler import check_continuity, maintain, media_offset
from tests.test_scheduler import NOW, entries, make_channel, make_item

FFMPEG = shutil.which("ffmpeg")
DECK = lineup.clean_deck([["Hello", "World"], ["Another bump"], ["Third", "one"]])


def _version(v, items, epoch, start_index=0, block=None):
    return lineup.Version(v, items, epoch, epoch, start_index, block, DECK, list(lineup.station_deck()))


def lineup_channel(s, n=4, dur=600, every=20, cards_on=True):
    ch = make_channel(s, mode=ScheduleMode.LINEUP)
    ch.bump_every_minutes = every
    ch.breaks_enabled, ch.break_seconds = cards_on, 8
    items = [make_item(s, i, dur=dur + i * 30) for i in range(n)]
    for it in items:
        assign_to_channel(s, it, ch.id)
    s.flush()
    s.refresh(ch)
    return ch, items


# ----------------------------------------------------------------- engine


def test_prng_and_hash_are_stable():
    assert lineup.str_hash("") == 0 and lineup.str_hash("a") == 97
    assert lineup.str_hash("hello world") == 1794106052  # 32-bit signed, h*31+c
    r1, r2 = lineup.seeded("x"), lineup.seeded("x")
    assert [r1() for _ in range(5)] == [r2() for _ in range(5)]
    assert all(0 <= lineup.seeded(str(i))() < 1 for i in range(50))
    assert lineup.shuffled(list(range(10)), "k") == lineup.shuffled(list(range(10)), "k") != list(range(10))


def test_timeline_is_contiguous_deterministic_and_breaks_by_block():
    items = [{"id": i, "duration": 600} for i in range(4)]
    ver = _version(1, items, 0, block={"length_ms": 25 * 60_000, "card_ms": 8000})
    segs = list(lineup.Engine("t", [ver]).segments(0, 6 * 3600_000))
    assert all(a.end_ms == b.start_ms for a, b in zip(segs, segs[1:]))
    kinds = [s.kind for s in segs[:8]]
    # 10-min programmes, 25-min blocks: card, card, then a bump break.
    assert kinds == ["video", "up-next", "video", "up-next", "video", "bump", "video", "bump"]
    bump = next(s for s in segs if s.kind == "bump")
    assert bump.dur_ms == lineup.bump_break_ms(bump.channel_bump, bump.station_bump)
    # Same answer from a fresh engine, and from the middle of the walk.
    again = lineup.Engine("t", [_version(1, items, 0, block=ver.block)])
    mid = segs[11]
    hit = again.at(mid.start_ms + 1234)
    assert (hit.kind, hit.start_ms, hit.cycle) == (mid.kind, mid.start_ms, mid.cycle)


def test_cycle_zero_starts_at_start_index_and_later_cycles_from_the_top():
    items = [{"id": i, "duration": 300} for i in range(3)]
    ver = _version(1, items, 0, start_index=2)
    segs = [s for s in lineup.Engine("t", [ver]).segments(0, 3600_000) if s.kind == "video"]
    assert [s.item["id"] for s in segs[:5]] == [2, 0, 1, 2, 0]


def test_a_new_version_takes_over_at_its_moment():
    items = [{"id": i, "duration": 600} for i in range(3)]
    v1 = _version(1, items, 0)
    eng = lineup.Engine("t", [v1])
    boundary = next(s for s in eng.segments(2000_000, 9000_000) if s.start_ms >= 2000_000).start_ms
    v2 = _version(2, [{"id": 9, "duration": 120}] + items, boundary, start_index=0)
    both = list(lineup.Engine("t", [v1, v2]).segments(0, boundary + 1800_000))
    assert all(a.end_ms == b.start_ms for a, b in zip(both, both[1:]))
    assert {s.v for s in both if s.end_ms <= boundary} == {1}
    after = [s for s in both if s.start_ms >= boundary]
    assert after[0].v == 2 and after[0].item["id"] == 9


def test_seasonal_bumps_replace_year_round_ones_in_season():
    from datetime import datetime

    deck = lineup.clean_deck([{"id": "a", "slides": ["all year"]}, {"id": "x", "slides": ["festive"], "date_range": ["12-20", "01-02"]}])
    assert [b["id"] for b in lineup.deck_pool(deck, datetime(2026, 7, 1))] == ["a"]
    assert [b["id"] for b in lineup.deck_pool(deck, datetime(2026, 12, 31))] == ["a", "x"]
    assert lineup.in_date_range(["12-20", "01-02"], datetime(2027, 1, 1))
    assert not lineup.in_date_range(["2026-01-01", "2026-01-31"], datetime(2026, 2, 1))


def test_bump_layout_matches_its_duration():
    cb, sb = DECK[0], lineup.station_deck()[0]
    lay = lineup.bump_layout(cb, sb)
    assert lay[0][1] == lineup.BUMP_INTRO / 1000 and [p for *_, p in lay].count("channel") == 2
    assert lay[-1][2] * 1000 + lineup.BUMP_OUT == pytest.approx(lineup.bump_break_ms(cb, sb))
    # Each half's last slide holds; slides never overlap.
    assert all(a[2] <= b[1] for a, b in zip(lay, lay[1:]))


# ---------------------------------------------------------- materialising


def test_lineup_channel_materialises_programmes_cards_and_bumps(session):
    s = session
    ch, items = lineup_channel(s)
    maintain(s, ch, NOW)
    rows = lineup.load_versions(s, ch.id)
    assert [r.v for r in rows] == [1]
    es = entries(s, ch)
    assert check_continuity(es) == []
    assert es[-1].end >= NOW + timedelta(days=settings.schedule_days)
    kinds = {e.kind for e in es}
    assert kinds == {EntryKind.PROGRAMME, EntryKind.BREAK}
    bumps = [e for e in es if (e.state or {}).get("card") == "bump"]
    ups = [e for e in es if (e.state or {}).get("card") == "up-next"]
    assert bumps and ups
    assert bumps[0].state["slides"] and bumps[0].title.startswith("Coming up: ")
    assert all((e.end - e.start).total_seconds() == 8 for e in ups)
    # The stored timeline is exactly what the engine computes.
    eng = lineup.engine_for(s, ch)
    for e in es[:30]:
        seg = eng.at(lineup.dt_to_ms(e.start) + 1)
        assert lineup.dt_to_ms(e.start) == seg.start_ms and lineup.dt_to_ms(e.end) == seg.end_ms
    # Maintenance with nothing changed publishes nothing new.
    maintain(s, ch, NOW + timedelta(minutes=5))
    assert len(lineup.load_versions(s, ch.id)) == 1


def test_new_find_publishes_a_version_at_the_next_boundary(session):
    s = session
    ch, items = lineup_channel(s)
    maintain(s, ch, NOW)
    before = {e.start: (e.kind, e.media_item_id) for e in entries(s, ch)}
    later = NOW + timedelta(hours=2)
    new = make_item(s, 50, dur=900)
    assign_to_channel(s, new, ch.id)
    s.flush()
    s.refresh(ch)
    maintain(s, ch, later)
    rows = lineup.load_versions(s, ch.id)
    assert [r.v for r in rows] == [1, 2]
    v2 = rows[1]
    take = lineup._ms_to_dt(v2.effective_at_ms)
    assert take >= later + timedelta(milliseconds=lineup.GRACE_MS)
    es = entries(s, ch)
    assert check_continuity(es) == []
    # Nothing before the takeover moved; the new tape is in the rotation.
    for e in es:
        if e.end <= take:
            assert before.get(e.start) == (e.kind, e.media_item_id)
    assert new.id in {d["id"] for d in v2.items}
    assert any(e.media_item_id == new.id for e in es if e.start >= take)


def test_trims_set_the_in_point_and_runtime(session):
    s = session
    ch, items = lineup_channel(s, n=2, every=0)
    ci = s.scalar(select(ChannelItem).where(ChannelItem.channel_id == ch.id, ChannelItem.media_item_id == items[0].id))
    ci.in_s, ci.out_s = 30, 500
    s.flush()
    maintain(s, ch, NOW)
    row = lineup.load_versions(s, ch.id)[0]
    d = next(x for x in row.items if x["id"] == items[0].id)
    assert (d["duration"], d["in_s"], d["out_s"]) == (470, 30, 500)
    e = next(e for e in entries(s, ch) if e.media_item_id == items[0].id)
    assert (e.end - e.start).total_seconds() == 470
    assert media_offset(e, e.start + timedelta(seconds=10)) == pytest.approx(40)


def test_switching_mode_waits_for_the_programme_on_air(session):
    s = session
    ch, items = lineup_channel(s)
    ch.mode = ScheduleMode.SHUFFLE
    maintain(s, ch, NOW)
    cur = next(e for e in entries(s, ch) if e.start <= NOW < e.end)
    ch.mode = ScheduleMode.LINEUP
    s.flush()
    row = lineup.start(s, ch, now=NOW)
    assert lineup._ms_to_dt(row.effective_at_ms) == cur.end
    es = entries(s, ch)
    assert check_continuity(es) == [] and any(e.id == cur.id for e in es)


def test_regenerate_reshuffles_into_a_new_version(session):
    from archivetv.scheduler import regenerate

    s = session
    ch, _ = lineup_channel(s, n=6)
    maintain(s, ch, NOW)
    regenerate(s, ch, NOW + timedelta(minutes=1))
    rows = lineup.load_versions(s, ch.id)
    assert [r.v for r in rows] == [1, 2] and rows[1].reason == "regenerate"
    assert check_continuity(entries(s, ch)) == []


# ------------------------------------------------------- delete / recreate


def test_recreate_starts_over_with_a_new_seed(session, monkeypatch):
    s = session
    ch, items = lineup_channel(s)
    maintain(s, ch, NOW - timedelta(hours=1))
    monkeypatch.setattr(channels, "utcnow", lambda: NOW)
    old_seed = ch.seed
    out = channels.recreate(s, ch)
    assert out["seed"] != old_seed and out["lineup_version"] == 1
    rows = lineup.load_versions(s, ch.id)
    assert len(rows) == 1 and rows[0].reason == "reset"
    es = entries(s, ch)
    assert check_continuity([e for e in es if e.start >= NOW]) == []
    assert any(e.end <= NOW for e in es)  # aired history stays for catch-up
    out = channels.recreate(s, ch, clear_items=True)
    assert out["items_cleared"] == len(items)
    assert {e.kind for e in entries(s, ch) if e.start >= NOW} == {EntryKind.SLATE}


@pytest.fixture()
def api(session, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "admin_password", "pw")
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "public_guide", True)
    monkeypatch.setattr(settings, "feed_token", "")
    from archivetv.web import admin

    admin._attempts.clear()
    c = TestClient(app)
    assert c.post("/api/v1/auth/login", json={"username": "admin", "password": "pw"}).status_code == 200
    return c


def test_deleting_a_pack_channel_lets_the_pack_install_again(api, session):
    s = session
    spec = packs.starter_pack("cartoons")
    pack = packs.install(s, spec)
    s.commit()
    cid = pack.channel_id
    r = api.delete(f"/api/v1/channels/{cid}", params={"confirm": "cartoons"}).json()
    assert r["pack_uninstalled"] == "cartoons"
    s.expire_all()
    assert s.get(Channel, cid) is None and s.scalar(select(ChannelPack)) is None
    again = packs.install(s, spec)
    s.commit()
    assert again.channel is not None and again.channel.mode == ScheduleMode.LINEUP
    assert again.channel.bumps  # the starter brings its own bump deck


def test_an_orphaned_pack_is_replaced_on_install(session):
    s = session
    spec = packs.starter_pack("westerns")
    pack = packs.install(s, spec)
    s.flush()
    s.delete(pack.channel)  # as older versions did: the pack was left behind
    s.flush()
    s.expire_all()
    assert s.scalar(select(ChannelPack)).channel_id is None
    again = packs.install(s, spec)
    assert again.channel is not None


def test_recreate_and_lineup_endpoints(api, session):
    s = session
    ch, items = lineup_channel(s)
    maintain(s, ch, NOW)
    s.commit()
    assert api.post(f"/api/v1/channels/{ch.id}/recreate", params={"confirm": "nope"}).status_code == 400
    r = api.post(f"/api/v1/channels/{ch.id}/recreate", params={"confirm": ch.slug}).json()
    assert r["slug"] == ch.slug and r["lineup_version"] == 1
    info = api.get(f"/api/v1/channels/{ch.id}/lineup").json()
    assert info["mode"] == "lineup" and info["versions"][0]["v"] == 1 and info["segments"]
    assert info["default_bumps"] is True
    p = api.post(f"/api/v1/channels/{ch.id}/lineup/publish", json={"reshuffle": True}).json()
    assert p["v"] == 2
    deck = [{"slides": [{"text": "Our own bump"}]}]
    d = api.patch(f"/api/v1/channels/{ch.id}", json={"bumps": deck, "bump_every_minutes": 45}).json()
    assert d["bumps"][0]["slides"][0]["text"] == "Our own bump" and d["bump_every_minutes"] == 45
    assert api.get(f"/api/v1/channels/{ch.id}/lineup").json()["versions"][-1]["v"] == 3


def test_public_engine_json(api, session):
    s = session
    ch, items = lineup_channel(s)
    maintain(s, ch, NOW)
    s.commit()
    lu = api.get("/api/public/lineup.json").json()
    c = next(x for x in lu["channels"] if x["id"] == ch.slug)
    assert c["mode"] == "lineup" and c["versions"][0]["manifest"] == f"manifests/{ch.slug}/v1.json"
    assert c["streams"]["hls"].endswith("/index.m3u8")
    m = api.get(f"/api/public/manifests/{ch.slug}/v1.json").json()
    assert m["version"] == 1 and len(m["items"]) == len(items)
    assert m["items"][0]["url"].startswith("https://archive.org/download/") and m["bumps"]["station"]
    assert api.get(f"/api/public/manifests/{ch.slug}/v9.json").status_code == 404
    live = api.get("/api/public/live.json").json()
    assert live["versions"][ch.slug] == 1


# ---------------------------------------------------------------- render


def test_bump_card_spec_from_a_break_entry(session):
    s = session
    ch, _ = lineup_channel(s)
    maintain(s, ch, NOW)
    e = next(e for e in entries(s, ch) if (e.state or {}).get("card") == "bump")
    card = cards.break_card(s, ch, e)
    assert card.style == "slides" and card.slides and card.slides[0][3] == "channel"


@pytest.mark.skipif(FFMPEG is None, reason="needs ffmpeg")
@pytest.mark.parametrize("offset", [0.0, 5.0])
def test_bump_renders_with_ffmpeg(tmp_path, offset):
    cb, sb = DECK[0], lineup.station_deck()[0]
    slides = lineup.bump_layout(cb, sb)
    card = cards.CardSpec(7, "Retro", 4, "RETRO", style="slides", slides=slides)
    r = cards.render(card, 3.0, offset)
    out = tmp_path / "bump.ts"
    cmd = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", *r.inputs, "-filter_complex", r.filter_complex,
           "-map", "[v]", "-map", "[a]", "-t", "3", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-f", "mpegts", str(out)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    r.cleanup()
    assert proc.returncode == 0, proc.stderr[-2000:]
    assert out.stat().st_size > 10_000


def test_an_unchanged_lineup_rolls_weekly_without_a_jump(session):
    s = session
    ch, _ = lineup_channel(s)
    maintain(s, ch, NOW)
    later = NOW + timedelta(days=8)
    maintain(s, ch, later)
    rows = lineup.load_versions(s, ch.id)
    assert [r.reason for r in rows] == ["first", "roll"]
    assert rows[0].items == rows[1].items
    es = entries(s, ch)
    assert check_continuity([e for e in es if e.end > later - timedelta(hours=1)]) == []


def test_pack_channels_shuffle_and_curated_channels_keep_positions(session):
    s = session
    ch, items = lineup_channel(s, n=8)
    for i, ci in enumerate(sorted(ch.items, key=lambda c: c.media_item_id)):
        ci.position = i + 1
    s.flush()
    maintain(s, ch, NOW)
    order = [d["id"] for d in lineup.load_versions(s, ch.id)[0].items]
    assert order == sorted(order)  # the admin's running order
    s.add(ChannelPack(key="p", name="P", channel_id=ch.id, spec={}))
    s.flush()
    regenerate_order = lineup.publish(s, ch, reason="x", now=NOW + timedelta(minutes=1), force=True, reshuffle=True)
    assert [d["id"] for d in regenerate_order.items] != order
    for r in lineup.load_versions(s, ch.id):
        s.delete(r)
    s.flush()
    first = lineup.publish(s, ch, reason="x", now=NOW + timedelta(minutes=2), force=True)
    assert [d["id"] for d in first.items] != sorted(order)  # found order is shuffled


def test_takeover_happens_at_a_programme_start_after_the_break(session):
    s = session
    ch, _ = lineup_channel(s, every=0)  # a bump after every programme
    maintain(s, ch, NOW)
    new = make_item(s, 60, dur=700)
    assign_to_channel(s, new, ch.id)
    s.flush()
    s.refresh(ch)
    later = NOW + timedelta(minutes=37)
    maintain(s, ch, later)
    v2 = lineup.load_versions(s, ch.id)[1]
    take = lineup._ms_to_dt(v2.effective_at_ms)
    es = entries(s, ch)
    before = next(e for e in es if e.end == take)
    after = next(e for e in es if e.start == take)
    assert before.kind == EntryKind.BREAK and after.kind == EntryKind.PROGRAMME
    assert (after.state or {}).get("lineup", {}).get("v") == 2
