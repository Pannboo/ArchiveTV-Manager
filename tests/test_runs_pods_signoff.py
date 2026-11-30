"""Show runs, commercial pods, on-screen graphics and overnight closedown."""

import shutil
import subprocess
from datetime import datetime, timedelta

import pytest

from archivetv import feeds, lineup
from archivetv.catalogue import assign_to_channel
from archivetv.config import settings
from archivetv.enums import EntryKind, ScheduleMode
from archivetv.scheduler import check_continuity, maintain
from archivetv.stream import Overlay, overlay_filters
from tests.test_scheduler import NOW, entries, make_channel, make_item

FFMPEG = shutil.which("ffmpeg")


def _ep(s, n, show, season, ep, dur=1500, year="1966"):
    it = make_item(s, n, dur=dur)
    it.series, it.season, it.episode = show, season, ep
    it.title = f"{show}: Episode {ep}" if show else f"Film {n}"
    it.publication_date = year
    return it


def _lineup(s, items, **kw):
    ch = make_channel(s, mode=ScheduleMode.LINEUP, slug=kw.pop("slug", "retro"))
    ch.bump_every_minutes = 0
    for k, v in kw.items():
        setattr(ch, k, v)
    for it in items:
        assign_to_channel(s, it, ch.id)
    for ci in ch.items:
        ci.position = 0  # a pack-like channel: positions are just the order found
    s.flush()
    s.refresh(ch)
    return ch


# ---------------------------------------------------------------- show runs


def test_shows_play_in_runs_in_episode_order(session):
    s = session
    items = [_ep(s, i, "Space Patrol", 1, 7 - i) for i in range(1, 7)]  # added out of order
    items += [_ep(s, 10 + i, "Captain Video", 1, i) for i in range(1, 7)]
    items += [_ep(s, 20 + i, None, None, None, dur=5000) for i in range(3)]
    ch = _lineup(s, items, series_run=3)
    maintain(s, ch, NOW)
    order = lineup.load_versions(s, ch.id)[0].items
    shows = [d.get("series") for d in order]
    # Runs of three, each show in episode order across its runs.
    runs = []
    for show in shows:
        if runs and runs[-1][0] == show:
            runs[-1][1] += 1
        else:
            runs.append([show, 1])
    assert all(n == 3 for show, n in runs if show), runs
    for show in ("Space Patrol", "Captain Video"):
        eps = [d["episode"] for d in order if d.get("series") == show]
        assert eps == sorted(eps) == [1, 2, 3, 4, 5, 6]
    # The same show never runs twice back to back while another is available.
    assert all(a[0] != b[0] or a[0] is None for a, b in zip(runs, runs[1:]))


def test_run_length_is_automatic_and_can_be_switched_off(session):
    s = session
    ch = make_channel(s)
    half_hours = [{"duration": 1500}] * 8
    hours = [{"duration": 3000}] * 8
    assert lineup.run_length(ch, half_hours) == 5  # five half-hour cartoons ≈ two hours
    assert lineup.run_length(ch, hours) == 2
    ch.series_run = 0
    assert lineup.run_length(ch, half_hours) == 0
    assert lineup.series_of(None, "The Flintstones: The Flintstone Flyer") == "The Flintstones"
    assert lineup.series_of(None, "Night of the Living Dead") is None


def test_a_new_episode_slots_in_after_its_predecessor(session):
    s = session
    items = [_ep(s, i, "Space Patrol", 1, i) for i in (1, 2, 4)]
    items += [_ep(s, 10 + i, None, None, None, dur=4000) for i in range(4)]
    ch = _lineup(s, items, series_run=3)
    maintain(s, ch, NOW)
    ep3 = _ep(s, 3, "Space Patrol", 1, 3)
    assign_to_channel(s, ep3, ch.id)
    s.flush()
    s.refresh(ch)
    maintain(s, ch, NOW + timedelta(hours=1))
    order = [d.get("episode") for d in lineup.load_versions(s, ch.id)[-1].items if d.get("series") == "Space Patrol"]
    assert order == [1, 2, 3, 4]


# ------------------------------------------------------------ commercial pods


def _ads(s, base=100):
    ads_ch = make_channel(s, slug="ads")
    spots = []
    for i, (dur, year) in enumerate([(30, "1966"), (45, "1964"), (60, "1968"), (30, "1985"), (1800, "1962")]):
        it = make_item(s, base + i, dur=dur)
        it.title, it.publication_date = f"Spot {i}", year
        spots.append(it)
        assign_to_channel(s, it, ads_ch.id)
    s.flush()
    s.refresh(ads_ch)
    return ads_ch, spots


def test_pods_split_the_bump_break_and_match_the_decade(session):
    s = session
    ads_ch, spots = _ads(s)
    progs = [_ep(s, i, None, None, None, dur=1500, year="1966") for i in range(6)]
    ch = _lineup(s, progs, ads_channel_id=ads_ch.id, ad_seconds=90)
    maintain(s, ch, NOW)
    es = entries(s, ch)
    assert check_continuity(es) == []
    pods = [e for e in es if (e.state or {}).get("ad")]
    assert pods and all(e.kind == EntryKind.FILLER for e in pods)
    assert {e.media_item_id for e in pods} <= {spots[0].id, spots[1].id, spots[2].id, spots[4].id}  # 1960s only
    first = es.index(pods[0])
    assert es[first - 1].state["half"] == "open" and es[first - 1].state["slides"][-1][3] == "channel"
    after = next(e for e in es[first:] if not (e.state or {}).get("ad"))
    assert after.state["half"] == "close" and after.state["slides"][-1][3] == "next"
    # At most one pod per 20 minutes of programmes.
    starts = sorted({e.start for e in es if (e.state or {}).get("half") == "open"})
    assert all((b - a) >= timedelta(minutes=20) for a, b in zip(starts, starts[1:]))
    # Guides fold the commercials into the programme around them.
    xml = feeds.build_xmltv(s, days=1, past_hours=0, now=NOW)
    assert "<programme " in xml and "Commercial break" not in xml


def test_a_long_reel_gives_a_pod_length_slice():
    ads = {"items": [{"id": 1, "duration": 1800, "year": "1962"}], "seconds": 120}
    pod = lineup.pick_pod(ads, "k", "1962", set())
    assert len(pod) == 1 and pod[0]["duration"] == 120 and 0 <= pod[0]["in_s"] <= 1680
    assert lineup.pick_pod(ads, "k", "1962", set()) == pod  # seeded


# --------------------------------------------------------- on-screen graphics


def test_overlay_plan_and_filter(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    logo = tmp_path / "logo.png"
    ov = Overlay(str(logo), "0xff3d7f", "NEXT   Congo Jazz   ·   7.30 PM", 54.0, 108.0)
    vf = overlay_filters(ov, 1280, 720, drawtext=True)
    assert "movie=" in vf and "[bug]" in vf and "drawtext" in vf and vf.endswith("[out]")
    assert "between(t,54.00,108.00)" in vf
    plain = overlay_filters(Overlay(None, "0xff3d7f"), 1280, 720, drawtext=True)
    assert plain == "[pic]null[out]"


@pytest.mark.skipif(FFMPEG is None, reason="needs ffmpeg")
def test_overlay_renders_with_ffmpeg(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    logo, clip, out = tmp_path / "logo.png", tmp_path / "clip.mp4", tmp_path / "out.ts"
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=red:s=128x128:d=1", "-frames:v", "1", str(logo)], check=True)
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=320x240:r=25:d=4", "-c:v", "libx264",
                    "-preset", "ultrafast", str(clip)], check=True)
    ov = Overlay(str(logo), "0xff3d7f", "NEXT   Two   ·   7.30 PM", 1.0, 3.0)
    vf = "[in]scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=25,format=yuv420p[pic];"
    vf += overlay_filters(ov, 1280, 720, drawtext=True)
    proc = subprocess.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(clip), "-vf", vf, "-c:v", "libx264",
                           "-preset", "ultrafast", "-f", "mpegts", str(out)], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr[-2000:]


# ------------------------------------------------------------------ sign-off


def test_signoff_windows_cross_midnight(session, monkeypatch):
    from zoneinfo import ZoneInfo

    monkeypatch.setattr(settings, "timezone", ZoneInfo("UTC"))
    ch = make_channel(session)
    ch.signoff = {"start": "23:30", "end": "06:00"}
    wins = lineup.signoff_windows(ch, datetime(2026, 11, 4, 12), datetime(2026, 11, 6, 12))
    assert (datetime(2026, 11, 4, 23, 30), datetime(2026, 11, 5, 6)) in wins
    assert (datetime(2026, 11, 5, 23, 30), datetime(2026, 11, 6, 6)) in wins
    ch.signoff = {"start": "bad"}
    assert lineup.signoff_windows(ch, datetime(2026, 11, 4), datetime(2026, 11, 6)) == []


def test_channel_closes_after_the_last_show_and_reopens_on_a_programme(session, monkeypatch):
    from zoneinfo import ZoneInfo

    monkeypatch.setattr(settings, "timezone", ZoneInfo("UTC"))
    s = session
    progs = [_ep(s, i, None, None, None, dur=1700 + i * 60) for i in range(5)]
    ch = _lineup(s, progs, signoff={"start": "02:00", "end": "06:00"})
    maintain(s, ch, NOW)
    es = entries(s, ch)
    assert check_continuity(es) == []
    closed = [e for e in es if (e.state or {}).get("card") == "signoff"]
    assert closed
    c = closed[0]
    assert c.start >= datetime(2026, 11, 5, 2) and c.end >= datetime(2026, 11, 5, 6)
    before = es[es.index(c) - 1]
    after = es[es.index(c) + 1]
    assert before.kind == EntryKind.PROGRAMME and before.end == c.start  # it closes after a show ends
    assert after.kind == EntryKind.PROGRAMME  # and signs on with a programme
    assert c.start - datetime(2026, 11, 5, 2) < timedelta(seconds=2000)


def test_packs_take_ads_from_another_installed_pack(session):
    from archivetv import packs

    s = session
    sat = packs.install(s, packs.starter_pack("saturday-morning"))
    s.flush()
    assert sat.channel.ads_channel_id is None and sat.channel.ad_seconds == 120  # Old Commercials isn't installed yet
    ads = packs.install(s, packs.starter_pack("old-commercials"))
    s.flush()
    packs.link_ads(s, sat, packs.parse_spec(sat.spec), sat.channel)
    assert sat.channel.ads_channel_id == ads.channel_id
