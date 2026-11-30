"""YouTube in show blocks: shows and episodes read from titles and
playlists, keyless discovery with yt-dlp, and home viewing."""

import asyncio

import httpx
import pytest

from archivetv import lineup, packs, shows
from archivetv.catalogue import assign_to_channel, home_viewing_sweep, set_review_status
from archivetv.config import settings
from archivetv.enums import PlaybackType, ReviewStatus, RightsStatus, RuleKind, ScheduleMode
from archivetv.models import PlaybackSource
from archivetv.providers import ytdlp_meta
from archivetv.providers.youtube import YouTubeProvider
from archivetv.quota import QuotaTracker
from archivetv.scheduler import maintain
from tests.test_scheduler import NOW, make_channel, make_item

# ------------------------------------------------------------- titles


@pytest.mark.parametrize("title, season, episode, show", [
    ("Bonanza S01E01 A Rose for Lotta", 1, 1, "Bonanza"),
    ("The Lone Ranger - Enter the Lone Ranger", None, None, "The Lone Ranger"),
    ("Flash Gordon Chapter 3: Captured by Shark Men", None, 3, "Flash Gordon"),
    ("Popeye | Ali Baba (1937)", None, None, "Popeye"),
    ("Captain Video - Episode 12", None, 12, "Captain Video"),
    ("Dragnet 1x05 The Big Cast", 1, 5, "Dragnet"),
    ("Space Patrol Season 2 Episode 4", 2, 4, "Space Patrol"),
    ("Commando Cody Episode Two", None, 2, "Commando Cody"),
    ("The Three Stooges #12 Disorder in the Court", None, 12, "The Three Stooges"),
    ("Night of the Living Dead (1968)", None, None, None),
    ("Ten Minutes to Midnight", None, None, None),
])
def test_episode_and_show_from_titles(title, season, episode, show):
    assert shows.parse_episode(title) == shows.EpisodeInfo(season, episode)
    assert shows.show_guess(title) == show


def test_a_guessed_show_needs_several_programmes():
    P = shows.Programme
    progs = [P(1, "The Lone Ranger - Enter the Lone Ranger"), P(2, "Lone Ranger - The Lone Ranger Fights On"),
             P(3, "The Lone Ranger - War Horse"), P(4, "Charlie Chaplin - The Rink"), P(5, "Charlie Chaplin - Easy Street"),
             P(6, "Superman: Mechanical Monsters", colon_show="Superman"), P(7, "Anything", series="Space Patrol")]
    got = shows.assign_shows(progs)
    assert got[1] == got[2] == got[3] == "The Lone Ranger"
    assert 4 not in got and 5 not in got  # two Chaplins aren't a show
    assert got[6] == "Superman" and got[7] == "Space Patrol"


def test_a_serial_playlist_is_a_show():
    P = shows.Programme
    serial = [P(i, f"Untitled reel {i}", playlist_id="PL1", playlist_title="Flash Gordon (1936) - Complete Serial") for i in range(3)]
    mixed = [P(10 + i, f"Cartoon {i}", playlist_id="PL2", playlist_title="Cartoons I like") for i in range(4)]
    got = shows.assign_shows(serial + mixed)
    assert {got[p.key] for p in serial} == {"Flash Gordon (1936) - Complete Serial"}
    assert not any(p.key in got for p in mixed)


# ------------------------------------------------------- lineup blocks


def _yt(s, n, title, dur=1500, **restr):
    it = make_item(s, n, dur=dur, provider="youtube")
    it.title, it.restrictions = title, restr or None
    return it


def test_youtube_titles_play_as_show_runs_in_episode_order(session):
    s = session
    ch = make_channel(s, mode=ScheduleMode.LINEUP, slug="serials")
    ch.bump_every_minutes, ch.series_run = 0, 3
    eps = [_yt(s, i, f"Captain Video - Episode {7 - i}") for i in range(1, 7)]  # found newest first
    serial = [_yt(s, 20 + i, f"Reel {i}", playlist_id="PLx", playlist_title="Commando Cody - Complete Serial",
                  playlist_position=4 - i) for i in range(1, 4)]
    films = [_yt(s, 40 + i, f"Feature Film {i}", dur=5000) for i in range(3)]
    for it in eps + serial + films:
        assign_to_channel(s, it, ch.id)
    for ci in ch.items:
        ci.position = 0
    s.flush()
    s.refresh(ch)
    maintain(s, ch, NOW)
    order = lineup.load_versions(s, ch.id)[0].items
    cv = [d["episode"] for d in order if d.get("series") == "Captain Video"]
    assert cv == [1, 2, 3, 4, 5, 6]
    cody = [d["title"] for d in order if d.get("series") == "Commando Cody - Complete Serial"]
    assert cody == ["Reel 3", "Reel 2", "Reel 1"]  # playlist order
    assert not any(d.get("series") for d in order if d["title"].startswith("Feature"))


# ---------------------------------------------------- keyless discovery


def test_keyless_playlist_listing_carries_the_show(session, monkeypatch):
    monkeypatch.setattr(settings, "youtube_keyless", True)
    monkeypatch.setattr(settings, "youtube_unofficial", False)
    monkeypatch.setattr(settings, "youtube_unofficial_interval", 0)
    seen = []

    def fake_list(url, limit):
        seen.append(url)
        return {"title": "Flash Gordon - Complete Serial", "entries": [
            {"id": "aaaaaaaaaaa", "title": "Chapter 1", "duration": 1200, "ie_key": "Youtube"},
            {"id": "PLnested123", "title": "a nested playlist", "ie_key": "YoutubeTab"},
            {"id": "bbbbbbbbbbb", "title": "Chapter 2", "duration": 1100, "ie_key": "Youtube"}]}

    def fake_video(vid):
        return {"id": vid, "title": f"Flash Gordon {vid[:1]}", "duration": 1200, "upload_date": "20200105", "channel": "Serials",
                "channel_id": "UC" + "x" * 22, "availability": "public", "playable_in_embed": True, "live_status": "not_live",
                "tags": ["serial"], "categories": ["Film & Animation"], "thumbnail": "https://i.ytimg.com/vi/x/hq.jpg"}

    monkeypatch.setattr(ytdlp_meta, "_list_sync", fake_list)
    monkeypatch.setattr(ytdlp_meta, "_video_sync", fake_video)

    async def run():
        yt = YouTubeProvider(api_key="", client=httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(500))))
        assert yt.status()["configured"] and yt.status()["keyless"]
        stubs = await yt.search("https://www.youtube.com/playlist?list=PLabcdefghij", {}, RuleKind.PLAYLIST, 50)
        return stubs, await yt.expand(stubs)

    stubs, recs = asyncio.run(run())
    assert seen == ["https://www.youtube.com/playlist?list=PLabcdefghij"]
    assert [x.external_id for x in stubs] == ["aaaaaaaaaaa", "bbbbbbbbbbb"]
    r = recs[0]
    assert r.duration == 1200 and r.publication_date == "2020-01-05" and r.creator == "Serials"
    assert r.restrictions["playlist_title"] == "Flash Gordon - Complete Serial"
    assert [x.restrictions["playlist_position"] for x in recs] == [1, 3]
    assert any(o.playback_type == PlaybackType.YOUTUBE_STREAM for o in r.playback)


def test_official_playlist_rules_record_title_and_positions(session):
    def handler(request):
        ep = request.url.path.rsplit("/", 1)[-1]
        if ep == "playlistItems":
            return httpx.Response(200, json={"items": [
                {"snippet": {"position": 0, "resourceId": {"videoId": "aaaaaaaaaaa"}}},
                {"snippet": {"position": 1, "resourceId": {"videoId": "bbbbbbbbbbb"}}}]})
        if ep == "playlists":
            return httpx.Response(200, json={"items": [{"snippet": {"title": "Space Patrol Season 1"}}]})
        raise AssertionError(ep)

    yt = YouTubeProvider(api_key="k", client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
                         quota=QuotaTracker("youtube", 10000, 0))
    stubs = asyncio.run(yt.search("https://www.youtube.com/playlist?list=PLabcdefghij", {}, RuleKind.PLAYLIST, 10))
    assert [(x.external_id, x.raw["playlist_title"], x.raw["playlist_position"]) for x in stubs] == [
        ("aaaaaaaaaaa", "Space Patrol Season 1", 1), ("bbbbbbbbbbb", "Space Patrol Season 1", 2)]


# ---------------------------------------------------------- home viewing


def _yt_stream_item(s, n=1):
    it = make_item(s, n, provider="youtube", authorised=False)
    it.review_status = ReviewStatus.PENDING_REVIEW
    ps = it.playback_sources[0]
    ps.playback_type, ps.url = PlaybackType.YOUTUBE_STREAM, f"https://www.youtube.com/watch?v=vid{n:08d}"
    s.flush()
    return it, ps


def test_home_viewing_lets_an_approved_youtube_video_air(session, monkeypatch):
    s = session
    monkeypatch.setattr(settings, "youtube_streaming", True)
    it, ps = _yt_stream_item(s)
    set_review_status(s, it, ReviewStatus.APPROVED)
    assert ps.rights_status == RightsStatus.UNREVIEWED  # off by default: rights stay a separate step

    monkeypatch.setattr(settings, "youtube_home_viewing", True)
    assert home_viewing_sweep(s) == 1  # switching it on clears what's already approved
    assert ps.rights_status == RightsStatus.AUTHORISED

    other, ps2 = _yt_stream_item(s, 2)
    ps2.rights_status = RightsStatus.CATALOGUE_ONLY  # someone said no: that stands
    set_review_status(s, other, ReviewStatus.APPROVED)
    assert ps2.rights_status == RightsStatus.CATALOGUE_ONLY
    third, ps3 = _yt_stream_item(s, 3)
    set_review_status(s, third, ReviewStatus.APPROVED)
    assert ps3.rights_status == RightsStatus.AUTHORISED


def test_home_viewing_lets_auto_air_packs_air_youtube(session, monkeypatch):
    s = session
    monkeypatch.setattr(settings, "youtube_streaming", True)
    it, ps = _yt_stream_item(s)
    it.restrictions = {"youtube_license": "youtube"}
    assert packs.auto_air_evidence(it, ps, [])[0] is False
    monkeypatch.setattr(settings, "youtube_home_viewing", True)
    ok, why = packs.auto_air_evidence(it, ps, [])
    assert ok and "home viewing" in why
    archive = make_item(s, 9, authorised=False)
    assert packs.auto_air_evidence(archive, archive.playback_sources[0], [])[0] is False  # Archive rules unchanged
    assert isinstance(ps, PlaybackSource)


def test_a_rule_fed_channel_plays_runs_from_its_first_version(session):
    from archivetv.models import DiscoveryRule

    s = session
    ch = make_channel(s, mode=ScheduleMode.LINEUP, slug="fed")
    ch.bump_every_minutes, ch.series_run = 0, 3
    rule = DiscoveryRule(name="serial", provider="youtube", kind=RuleKind.SEARCH, query="flash gordon")
    rule.channels.append(ch)
    s.add(rule)
    found = [_yt(s, i, f"Flash Gordon - Chapter {n}") for i, n in enumerate([1, 13, 8, 4, 9], start=1)]
    found.append(_yt(s, 6, 'Flash Gordon 1936 in colour! Ch. 6 "Flaming Torture"'))
    found += [_yt(s, 30 + i, f"Some Feature {i}", dur=5000) for i in range(3)]
    for it in found:  # assigned in the order found: positions 10, 20, 30, ...
        assign_to_channel(s, it, ch.id)
    s.flush()
    s.refresh(ch)
    maintain(s, ch, NOW)
    order = lineup.load_versions(s, ch.id)[0].items
    assert [d["episode"] for d in order if d.get("series") == "Flash Gordon"] == [1, 4, 6, 8, 9, 13]
    # Someone rearranging the positions by hand is a curated order, and it stands.
    for r in lineup.load_versions(s, ch.id):
        s.delete(r)
    cis = sorted(ch.items, key=lambda c: c.id)
    cis[0].position, cis[-1].position = cis[-1].position, cis[0].position
    s.flush()
    first = lineup.publish(s, ch, reason="x", now=NOW, force=True)
    assert first.items[0]["id"] == cis[-1].media_item_id


def test_the_guide_lists_detected_shows_with_episode_numbers(session):
    from archivetv import feeds

    s = session
    ch = make_channel(s, mode=ScheduleMode.LINEUP, slug="guide")
    ch.bump_every_minutes = 0
    eps = [_yt(s, i, f"Flash Gordon (1936) - Chapter {i} of 13 - Part {i}") for i in range(1, 4)]
    for it in eps:
        assign_to_channel(s, it, ch.id)
    for ci in ch.items:
        ci.position = 0
    s.flush()
    s.refresh(ch)
    maintain(s, ch, NOW)
    xml = feeds.build_xmltv(s, days=1, past_hours=0, now=NOW)
    assert '<title lang="en">Flash Gordon</title>' in xml
    assert '<sub-title lang="en">Chapter 1 of 13 - Part 1</sub-title>' in xml
    assert '<episode-num system="onscreen">E01</episode-num>' in xml
    assert '<episode-num system="xmltv_ns">.0.</episode-num>' in xml
