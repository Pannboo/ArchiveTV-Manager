"""Discovery quality: duplicates across uploads, readable titles for
multi-video Archive items, and finds applied in small batches."""

import asyncio

from archivetv import discovery, packs
from archivetv.catalogue import assign_to_channel, rekey_duplicates, title_key
from archivetv.enums import ReviewStatus
from archivetv.models import ChannelItem, ChannelPack, MediaItem, MediaSource
from archivetv.providers.archive import clean_file_title, records_from_metadata, video_title
from archivetv.providers.base import MediaRecord
from tests.test_scheduler import make_channel, make_item


def test_title_key_matches_the_same_film_from_different_uploads():
    same = [
        ("Betty Boop Cartoons — Betty_Boop_A_Song_a_Day_1936", "Betty Boop: A Song A Day"),
        ("Betty Boop: Poor Cinderella (1934)", 'Betty Boop in "Poor Cinderella" (HD)'),
        ("Felix the Cat in April Maze", "Felix The Cat - April Maze"),
        ("A Car-Tune Portrait", "A Car Tune Portrait - 1937"),
    ]
    for a, b in same:
        assert title_key(a) == title_key(b), (a, b)
    # A generic file part keeps its collection, and episode numbers stay.
    assert title_key("Show — Part 1") != title_key("Other Show — Part 1")
    assert title_key("Getter Robo - 08") != title_key("Getter Robo - 09")


def test_multi_video_titles_are_readable():
    assert clean_file_title("01_Congo_Jazz_1930.divx") == "Congo Jazz (1930)"
    assert clean_file_title("GUTS/ Getter Robo - 08 [8A3E90FB].360.ia.mp4") == "Getter Robo - 08"
    assert clean_file_title("Betty_Boop_A_Song_a_Day_1936_512kb.mp4") == "Betty Boop A Song a Day (1936)"
    assert video_title("Serial", {"name": "Part_2.mp4"}) == "Serial — Part 2"
    assert video_title("Serial", {"name": "x.mp4", "title": "The Phantom Strikes"}) == "The Phantom Strikes"
    recs = records_from_metadata({
        "metadata": {"identifier": "bosko", "title": "A Bosko Cartoon Collection"},
        "files": [{"name": "01_Congo_Jazz_1930.mp4", "format": "h.264"}, {"name": "02_Bosko_Shipwrecked_1931.mp4", "format": "h.264"}],
    })
    assert [r.title for r in recs] == ["Congo Jazz (1930)", "Bosko Shipwrecked (1931)"]


def _item(s, n, title, dur):
    it = make_item(s, n, dur=dur)
    it.title = title
    return it


def test_rekey_flags_cross_upload_duplicates_and_takes_them_off_pack_channels(session):
    s = session
    ch = make_channel(s)
    s.add(ChannelPack(key="cartoons", name="Cartoons", channel_id=ch.id, spec={}))
    a = _item(s, 1, "Betty Boop Cartoons — Betty_Boop_A_Song_a_Day_1936", 417)
    b = _item(s, 2, "Betty Boop: A Song A Day", 417)
    c = _item(s, 3, "Betty Boop: A Song A Day", 900)  # same title, different cut
    d = _item(s, 4, "Felix the Cat in April Maze", 578)
    for it in (a, b, c, d):
        assign_to_channel(s, it, ch.id)
    s.flush()
    out = rekey_duplicates(s)
    assert out == {"flagged": 1, "removed_from_channels": 1}
    assert b.duplicate_of_id == a.id and c.duplicate_of_id is None and d.duplicate_of_id is None
    on = {ci.media_item_id for ci in s.query(ChannelItem).filter_by(channel_id=ch.id)}
    assert on == {a.id, c.id, d.id}
    assert rekey_duplicates(s) == {"flagged": 0, "removed_from_channels": 0}  # idempotent


def test_rekey_only_flags_on_hand_built_channels(session):
    s = session
    ch = make_channel(s)
    a = _item(s, 1, "Felix the Cat in April Maze", 578)
    b = _item(s, 2, "Felix The Cat - April Maze", 570)
    for it in (a, b):
        assign_to_channel(s, it, ch.id)
    s.flush()
    assert rekey_duplicates(s) == {"flagged": 1, "removed_from_channels": 0}
    assert s.query(ChannelItem).filter_by(channel_id=ch.id).count() == 2


def test_finds_are_validated_and_applied_in_batches(session, monkeypatch):
    s = session
    pack = packs.install(s, packs.starter_pack("cartoons"))
    rule = pack.rules[0]
    s.commit()

    class Fake:
        label = "Fake"

        async def search(self, *a, **k):
            return [MediaRecord(provider="archive", external_id=f"id{i}", title=f"t{i}") for i in range(14)]

        async def expand(self, stubs):
            return [MediaRecord(provider="archive", external_id=f"{st.external_id}/v", title=f"Cartoon number {i}",
                                duration=400.0) for i, st in enumerate(stubs)]

    validated, applied = [], []

    async def fake_validate(ids, concurrency=3):
        validated.append(list(ids))
        with discovery.session_scope() as s2:
            for i in ids:
                s2.get(MediaItem, i).review_status = ReviewStatus.PENDING_REVIEW

    async def fake_after(rule_id, ids, recount=True):
        applied.append(list(ids))
        return {"aired": 0, "inbox": len(ids)}

    monkeypatch.setattr(discovery, "get_provider", lambda name: Fake())
    monkeypatch.setattr(discovery, "validate_items", fake_validate)
    monkeypatch.setattr(packs, "after_validation", fake_after)
    monkeypatch.setattr(discovery, "notify", lambda msg: asyncio.sleep(0))
    res = asyncio.run(discovery.run_query("archive", rule.kind, "x", {}, 50, rule_id=rule.id))
    assert res.new == 14
    assert [len(b) for b in validated] == [6, 6, 2]
    assert applied == validated  # each batch is applied as soon as it is checked
    assert s.query(MediaSource).count() == 14
