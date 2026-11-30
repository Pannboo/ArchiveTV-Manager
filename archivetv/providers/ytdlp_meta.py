"""Keyless YouTube discovery with yt-dlp (``ATV_YOUTUBE_KEYLESS``, on by default).

Without a Data API key, the official API can't list a channel or playlist
or search. yt-dlp, which the station already uses to play YouTube videos,
can: a *flat* listing of a playlist, a channel's uploads or a search reads
one page per 100 or so videos and gives ids, titles, durations and the
playlist's own title. Full metadata (description, date, tags, live and
availability status) comes from reading each video's page, one at a time
and spaced out.

It goes through the same anonymous, logged-out web pages a browser would:
no cookies, no account, no proxies and no bot-check workarounds. If YouTube
refuses, the scan stops with an error on the dashboard. yt-dlp updates
track YouTube's page changes, so keep it current (it's pinned in
requirements.txt).
"""

from __future__ import annotations

import asyncio
import re
import shutil
import time
from typing import Any

from ..config import settings
from ..enums import Eligibility, PlaybackType
from .base import MediaRecord, PlaybackOption, ProviderError

KEYLESS_YTDLP_FLAG = "Metadata read without a YouTube API key (yt-dlp); refreshed from the official API once a key is added"
LIST_TIMEOUT = 120.0
VIDEO_TIMEOUT = 60.0

_lock = asyncio.Lock()
_last_call = 0.0


class _QuietLogger:
    def debug(self, msg: str) -> None:
        pass

    info = warning = error = debug


def _opts(**extra) -> dict:
    opts = {"quiet": True, "no_warnings": True, "skip_download": True, "socket_timeout": 20, "retries": 1,
            "cachedir": False, "logger": _QuietLogger(), "noprogress": True}
    runtimes = {name: {} for name in ("deno", "node") if shutil.which(name)}
    if runtimes:
        opts["js_runtimes"] = runtimes
    opts.update(extra)
    return opts


def _clean_error(e: Exception) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", str(e)).replace("ERROR: ", "")[:200]


async def _polite(fn, timeout: float):
    """One yt-dlp call at a time, at least ``youtube_unofficial_interval`` apart."""
    global _last_call
    async with _lock:
        wait = _last_call + max(1, settings.youtube_unofficial_interval) - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        try:
            return await asyncio.wait_for(asyncio.to_thread(fn), timeout)
        except asyncio.TimeoutError:
            raise ProviderError("yt-dlp timed out reading YouTube")
        finally:
            _last_call = time.monotonic()


def _list_sync(url: str, limit: int) -> dict:
    import yt_dlp

    with yt_dlp.YoutubeDL(_opts(extract_flat="in_playlist", playlistend=limit, lazy_playlist=True)) as ydl:
        return ydl.extract_info(url, download=False) or {}


def _video_sync(vid: str) -> dict:
    import yt_dlp

    # process=False: the video's metadata without choosing (or checking) formats.
    with yt_dlp.YoutubeDL(_opts(noplaylist=True)) as ydl:
        return ydl.extract_info(f"https://www.youtube.com/watch?v={vid}", download=False, process=False) or {}


async def list_videos(url: str, limit: int) -> tuple[str | None, list[dict]]:
    """(playlist or channel title, flat entries) for a playlist, channel
    uploads page or ``ytsearchN:`` query. Entries carry ``id``, ``title``,
    ``duration`` and ``position`` (1-based, as listed)."""
    try:
        info = await _polite(lambda: _list_sync(url, limit), LIST_TIMEOUT)
    except ProviderError:
        raise
    except Exception as e:  # yt_dlp.utils.DownloadError and friends
        raise ProviderError(f"YouTube listing failed (yt-dlp): {_clean_error(e)}") from e
    out = []
    for i, e in enumerate(info.get("entries") or [], start=1):
        if not isinstance(e, dict):
            continue
        vid = e.get("id")
        if not vid or len(vid) != 11 or e.get("ie_key") not in (None, "Youtube"):
            continue  # skip nested playlists, shorts shelves and channels
        out.append({"id": vid, "title": e.get("title"), "duration": e.get("duration"), "position": i,
                    "live": e.get("live_status") in ("is_live", "is_upcoming")})
        if len(out) >= limit:
            break
    return info.get("title"), out


async def video_record(vid: str) -> MediaRecord | None:
    """Full metadata for one video, or None if YouTube says it's gone."""
    try:
        info = await _polite(lambda: _video_sync(vid), VIDEO_TIMEOUT)
    except ProviderError:
        raise
    except Exception as e:
        msg = _clean_error(e)
        if re.search(r"private|removed|unavailable|terminated|does not exist|copyright", msg, re.I):
            return None
        raise ProviderError(f"YouTube video {vid} (yt-dlp): {msg}") from e
    return info_to_record(info)


def _date(upload_date: Any) -> str | None:
    s = str(upload_date or "")
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}" if re.fullmatch(r"\d{8}", s) else None


def info_to_record(info: dict) -> MediaRecord:
    vid = info["id"]
    watch = f"https://www.youtube.com/watch?v={vid}"
    live_status = info.get("live_status") or ("is_live" if info.get("is_live") else "not_live")
    live = {"is_live": "live", "is_upcoming": "upcoming"}.get(live_status, "none")
    embeddable = info.get("playable_in_embed") is not False
    availability = info.get("availability") or "public"
    age = int(info.get("age_limit") or 0) >= 18
    flags = [KEYLESS_YTDLP_FLAG]
    if not embeddable:
        flags.append("Embedding disabled by the uploader — reference only")
    if live != "none":
        flags.append(f"Live broadcast status: {live}")
    if age:
        flags.append("Age-restricted on YouTube")
    lic = str(info.get("license") or "")
    if "creative commons" in lic.lower():
        flags.append("Uploader selected Creative Commons (CC BY) on YouTube")
    option = PlaybackOption(
        playback_type=PlaybackType.YOUTUBE_EMBED if embeddable else PlaybackType.REFERENCE,
        url=f"https://www.youtube.com/embed/{vid}" if embeddable else watch,
        label="YouTube embedded player" if embeddable else "YouTube page (reference)",
        eligibility=Eligibility.EMBED_ONLY if embeddable else Eligibility.REFERENCE_ONLY,
        iptv_capable=False, priority=900 if embeddable else 950,
    )
    thumbs = info.get("thumbnails") or []
    thumb = info.get("thumbnail") or (thumbs[-1].get("url") if thumbs and isinstance(thumbs[-1], dict) else None)
    return MediaRecord(
        provider="youtube", external_id=vid, title=info.get("title") or vid, original_url=watch,
        description=info.get("description"), creator=info.get("channel") or info.get("uploader"),
        creator_id=info.get("channel_id"), publication_date=_date(info.get("upload_date")),
        duration=float(info["duration"]) if info.get("duration") and live == "none" else None,
        thumbnail_url=thumb, tags=list(info.get("tags") or [])[:30], categories=list(info.get("categories") or [])[:5],
        available=availability in ("public", "unlisted"),
        restrictions={"privacy_status": availability, "embeddable": embeddable, "live_broadcast": live, "age_restricted": age,
                      "youtube_license": "creativeCommon" if "creative commons" in lic.lower() else ("youtube" if lic else None),
                      "metadata_source": "yt-dlp"},
        flags=flags, playback=[option], artwork_in_epg=False, raw={"source": "yt-dlp"},
    )


def available() -> bool:
    try:
        import yt_dlp  # noqa: F401
    except ImportError:
        return False
    return True
