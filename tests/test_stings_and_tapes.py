"""Bump breaks that close on the next programme over a sting clip,
per-channel music, AI-drafted bumps in a channel's voice, the reworked
up-next card and packs' pinned tapes."""

import asyncio
import shutil
import subprocess
from datetime import timedelta

import pytest
from sqlalchemy import select

from archivetv import ai, cards, discovery, lineup, packs
from archivetv.catalogue import assign_to_channel
from archivetv.config import settings
from archivetv.enums import ReviewStatus, RuleKind, ScheduleMode
from archivetv.models import ChannelItem, MediaItem, MediaSource
from archivetv.scheduler import maintain
from tests.test_ai_curation import local_ai  # noqa: F401 - fixture
from tests.test_lineup import lineup_channel
from tests.test_scheduler import NOW, entries, make_item

FFMPEG = shutil.which("ffmpeg")


# ------------------------------------------------------------ next slide


def test_bump_breaks_close_on_the_next_programme():
    cb, sb = lineup.clean_deck([["One", "Two"]])[0], lineup.station_deck()[0]
    plain = lineup.bump_break_ms(cb, sb)
    assert lineup.bump_break_ms(cb, sb, "Congo Jazz") == plain + lineup.NEXT_MS
    lay = lineup.bump_layout(cb, sb, "Congo Jazz")
    assert lay[-1][0] == "Congo Jazz" and lay[-1][3] == "next"
    assert lay[-1][2] * 1000 == pytest.approx(plain + lineup.NEXT_MS)
    assert all(a[2] <= b[1] + 1e-9 for a, b in zip(lay, lay[1:]))


def test_new_versions_have_the_next_slide_and_old_ones_keep_their_timing(session):
    s = session
    ch, _ = lineup_channel(s, every=0)
    maintain(s, ch, NOW)
    row = lineup.load_versions(s, ch.id)[0]
    assert row.bumps["next"] is True
    bump = next(e for e in entries(s, ch) if (e.state or {}).get("card") == "bump")
    nxt = next(e for e in entries(s, ch) if e.start == bump.end)
    assert bump.state["slides"][-1][0] == nxt.media_item.title and bump.state["slides"][-1][3] == "next"
    # A version published before the next slide existed walks as it always did.
    old = lineup.Version.from_row(row)
    old.next_slide = False
    seg = next(sg for sg in lineup.build_cycle(old, 0, 0, ch.slug) if sg.kind == "bump")
    assert seg.closing is None and seg.dur_ms == lineup.bump_break_ms(seg.channel_bump, seg.station_bump)


def test_bump_card_has_a_sting_and_the_next_start_time(session):
    s = session
    ch, _ = lineup_channel(s, every=0)
    maintain(s, ch, NOW)
    bump = next(e for e in entries(s, ch) if (e.state or {}).get("card") == "bump")
    card = cards.break_card(s, ch, bump)
    assert card.style == "slides" and card.next_time
    assert card.clip is not None and card.clip.url.startswith("https://archive.org/download/")


# ----------------------------------------------------------------- music


def test_music_comes_from_the_most_specific_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "music_dir", tmp_path)
    (tmp_path / "shared.mp3").write_bytes(b"x")
    (tmp_path / "1930s").mkdir()
    (tmp_path / "1930s" / "era.mp3").write_bytes(b"x")
    (tmp_path / "cartoons").mkdir()
    (tmp_path / "cartoons" / "toons.mp3").write_bytes(b"x")
    (tmp_path / "cartoons" / "1930s").mkdir()
    (tmp_path / "cartoons" / "1930s" / "jazz.mp3").write_bytes(b"x")
    assert cards.pick_music(1, "cartoons", "1932").path.name == "jazz.mp3"
    assert cards.pick_music(1, "cartoons", "1955").path.name == "toons.mp3"
    assert cards.pick_music(1, "westerns", "1934").path.name == "era.mp3"
    assert cards.pick_music(1, "westerns", None).path.name == "shared.mp3"
    assert cards.pick_music(1, "../etc", None).path.name == "shared.mp3"  # no path tricks


# -------------------------------------------------------------- AI bumps


def test_ai_drafts_bumps_in_the_channel_voice(local_ai):  # noqa: F811
    local_ai["replies"] = [{"bumps": [
        {"slides": ["the projector hums.", "cartoons."]},
        {"slides": ["the projector hums.", "cartoons."]},  # duplicate: dropped
        {"slides": ["visit http://spam.example"]},  # link: dropped
        {"slides": ["ink, paint and patience.", "#blessed", "cartoons."]},
    ]}]
    out = asyncio.run(ai.draft_bumps("Cartoons", "Golden-age shorts", "a fond projectionist", 5, [["already", "here"]]))
    assert [[x["text"] for x in b["slides"]] for b in out] == [["the projector hums.", "cartoons."],
                                                               ["ink, paint and patience.", "cartoons."]]
    sent = local_ai["requests"][0]["body"]["messages"][-1]["content"]
    assert "a fond projectionist" in sent and "already" in sent


# ---------------------------------------------------------- up-next card


@pytest.mark.skipif(FFMPEG is None, reason="needs ffmpeg")
def test_up_next_card_and_sting_render(tmp_path):
    clip = tmp_path / "clip.mp4"
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=320x240:r=25:d=8",
                    "-c:v", "libx264", "-preset", "ultrafast", str(clip)], check=True)
    rows = [cards.LineupRow("7.30", "PM", "A rather long programme title for the hero row"), cards.LineupRow("7.41", "PM", "Two"),
            cards.LineupRow("7.49", "PM", "Three")]
    cb, sb = lineup.clean_deck([["One"]])[0], lineup.station_deck()[0]
    specs = [cards.CardSpec(1, "Retro", 4, "UP NEXT", rows, "via archive.org"),
             cards.CardSpec(2, "Retro", 4, "RETRO", style="slides", slides=lineup.bump_layout(cb, sb, "Two"), next_time="7.41 PM",
                            clip=cards.ClipSource(str(clip), 1.0))]
    for spec in specs:
        r = cards.render(spec, 2.0, 0.5)
        out = tmp_path / f"{spec.seed}.ts"
        proc = subprocess.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", *r.inputs, "-filter_complex", r.filter_complex,
                               "-map", "[v]", "-map", "[a]", "-t", "2", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
                               "-f", "mpegts", str(out)], capture_output=True, text=True, timeout=60)
        r.cleanup()
        assert proc.returncode == 0, proc.stderr[-2000:]


# ---------------------------------------------------------- pinned tapes


def _spec_with_tapes():
    data = packs.starter_pack("cartoons").model_dump(mode="json")
    data["tapes"] = ["popeye_ali_baba", {"id": "betty_boop_minnie", "in_s": 12, "out_s": 400}, "youtube:dQw4w9WgXcQ"]
    return packs.parse_spec(data)


def test_pinned_tapes_become_rules(session):
    s = session
    spec = _spec_with_tapes()
    assert [(t.provider, t.id) for t in spec.tapes] == [("archive", "popeye_ali_baba"), ("archive", "betty_boop_minnie"),
                                                        ("youtube", "dQw4w9WgXcQ")]
    pack = packs.install(s, spec)
    s.flush()
    pinned = [r for r in pack.rules if (r.params or {}).get("pinned")]
    assert {(r.provider, tuple(r.params["pinned"])) for r in pinned} == {
        ("archive", ("popeye_ali_baba", "betty_boop_minnie")), ("youtube", ("dQw4w9WgXcQ",))}
    assert all(r.kind == RuleKind.VIDEO and r.channels == [pack.channel] for r in pinned)
    assert packs.pinned_rule_ids(pack) == {r.id for r in pinned}


def test_pinned_rule_fetches_only_new_tapes(session, monkeypatch):
    s = session
    pack = packs.install(s, _spec_with_tapes())
    s.commit()
    rule = next(r for r in pack.rules if r.provider == "archive" and (r.params or {}).get("pinned"))
    s.add(MediaItem(source=MediaSource(provider="archive", external_id="popeye_ali_baba/x", parent_external_id="popeye_ali_baba"),
                    title="Ali Baba"))
    s.commit()
    seen = {}

    async def fake_query(provider, kind, query, params, maxr, rule_id=None, interactive=False, preset=None):
        seen["preset"] = [p.external_id for p in preset or []]
        return discovery.DiscoveryResult()

    monkeypatch.setattr(discovery, "run_query", fake_query)
    asyncio.run(discovery.run_rule(rule.id))
    assert seen["preset"] == ["betty_boop_minnie"]
    # Once everything is catalogued, nothing is fetched at all.
    s.add(MediaItem(source=MediaSource(provider="archive", external_id="betty_boop_minnie/y", parent_external_id="betty_boop_minnie"),
                    title="Minnie"))
    s.commit()
    seen.clear()
    asyncio.run(discovery.run_rule(rule.id))
    assert seen == {}


def test_pinned_trims_apply_and_pinned_tapes_are_never_rested(session):
    s = session
    pack = packs.install(s, _spec_with_tapes())
    s.flush()
    ch = pack.channel
    rule = next(r for r in pack.rules if r.provider == "archive" and (r.params or {}).get("pinned"))
    minnie = make_item(s, 1, dur=500)
    minnie.source.external_id, minnie.source.parent_external_id = "betty_boop_minnie/v", "betty_boop_minnie"
    minnie.source.discovered_by_rule_id = rule.id
    others = [make_item(s, i, dur=500) for i in range(2, 8)]
    for it in [minnie] + others:
        assign_to_channel(s, it, ch.id)
    s.flush()
    assert packs.apply_pinned_trims(s, pack) == 1
    ci = s.scalar(select(ChannelItem).where(ChannelItem.channel_id == ch.id, ChannelItem.media_item_id == minnie.id))
    assert (ci.in_s, ci.out_s) == (12, 400)
    ch.mode = ScheduleMode.SHUFFLE
    pack.rotate_percent = 50
    pack.target_hours = 0.01
    s.flush()
    from archivetv.scheduler import extend

    extend(s, ch, NOW - timedelta(days=3), days=3)  # an aired week to count plays from
    out = packs._rotate(s, pack, NOW)
    assert out["rotated_out"] >= 1
    still = {c.media_item_id for c in s.scalars(select(ChannelItem).where(ChannelItem.channel_id == ch.id)).all()}
    assert minnie.id in still  # the pinned tape stays on air
    assert minnie.review_status == ReviewStatus.APPROVED
