"""Unified catalogue operations: normalisation, duplicates, review and eligibility."""

from __future__ import annotations

import hashlib
import re
import unicodedata

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .config import settings
from .db import utcnow
from .enums import IPTV_ELIGIBLE, ChannelRole, Eligibility, PlaybackType, ReviewStatus, RightsStatus
from .models import AuditLog, ChannelItem, DiscoveryRule, MediaItem, MediaSource, PlaybackSource
from .providers.base import MediaRecord
from .security import is_youtube_url

IPTV_TYPES = {PlaybackType.DIRECT_URL, PlaybackType.LOCAL_FILE, PlaybackType.YOUTUBE_STREAM}


def youtube_stream_allowed(ps: PlaybackSource) -> bool:
    """The YouTube stream type only counts while YouTube streaming is switched on."""
    return ps.playback_type != PlaybackType.YOUTUBE_STREAM or bool(settings.youtube_streaming)

_NON_ALNUM = re.compile(r"[^a-z0-9]+")
_NOISE = re.compile(r"\b(full (episode|movie)|hd|sd|1080p|720p|480p|official|remastered|restored)\b")


# ------------------------------------------------------------------ titles

_UPLOAD_NOISE = (r"(?:full\s+(?:hd|episodes?|movies?|films?|cartoons?|shows?|length(?:\s+(?:movie|film))?)|complete\s+episodes?|"
                 r"high\s+quality|hq|hd|uhd|4k|\d{3,4}p|official\s+video|public\s+domain|free\s+movies?)")
_NOISE_BRACKET = re.compile(r"\s*[(\[]\s*" + _UPLOAD_NOISE + r"(?:\s*[/,|-]\s*" + _UPLOAD_NOISE + r")*\s*[)\]]", re.I)
_NOISE_TAIL = re.compile(r"\s*(?:[-|–—:]\s*)?(?:\bin\s+)?\b" + _UPLOAD_NOISE + r"\s*[!.]*\s*$", re.I)
_TAIL_ARTICLE = re.compile(r"^(?P<body>.+?),\s*(?P<art>the|a|an|la|le|les|il|el|der|die|das|l')$", re.I)
_TAIL_PARTS = re.compile(r"(?P<main>.*?)(?P<tail>(?:\s*[(\[][^()\[\]]*[)\]])*)$")
_SMALL = {"a", "an", "and", "as", "at", "but", "by", "for", "from", "in", "into", "nor", "of", "on", "or", "the", "to", "vs", "with"}
_ROMAN = re.compile(r"^(?=[ivxlc]+$)c{0,3}(xc|xl|l?x{0,3})(ix|iv|v?i{0,3})$", re.I)


def _title_case(text: str) -> str:
    """Title case for titles shouted in capitals; small words stay small
    (except first), roman numerals and words with digits are kept."""
    originals = text.split(" ")
    words = text.lower().split(" ")
    out = []
    for i, w in enumerate(words):
        core = w.strip("\"'([")
        if _ROMAN.match(core) and len(core) > 1 and core not in ("mix", "mild", "dill", "civil", "lid"):
            out.append(w.upper())
        elif any(c.isdigit() for c in w):
            out.append(originals[i])  # "S01E01", "1930s"
        elif i and core in _SMALL and not out[-1].endswith(":") and not re.fullmatch(r"s\d+e\d+", out[-1], re.I):
            out.append(w)
        else:
            lead = len(w) - len(w.lstrip("\"'(["))
            out.append(w[:lead] + w[lead:lead + 1].upper() + w[lead + 1:])
    return " ".join(out)


def _front_article(segment: str) -> str:
    """``Magnetic Telescope, The`` → ``The Magnetic Telescope`` (library-catalogue order undone)."""
    m = _TAIL_ARTICLE.match(segment.strip())
    if not m:
        return segment
    art, body = m.group("art"), m.group("body").strip()
    art = art[0].upper() + art[1:].lower()
    return f"{art}{body}" if art.endswith("'") else f"{art} {body}"


def tidy_title(title: str | None, creator: str | None = None) -> str:
    """A title fit for a guide and an on-screen card: catalogue-style
    inverted articles fronted, upload noise ("[HD]", "Full Episode") and a
    trailing "| Uploader" removed, underscores turned into spaces and titles
    in capitals put in title case. Anything it can't improve is returned
    as it came; it never returns an empty title."""
    raw = (title or "").strip()
    if not raw:
        return raw
    t = raw
    if "_" in t and " " not in t:
        t = re.sub(r"\s((?:18|19|20)\d\d)$", r" (\1)", t.replace("_", " ").strip())
    t = re.sub(r"\s+", " ", t).strip()
    if creator:
        c = re.escape(creator.strip())
        t = re.sub(r"\s*[|–—-]\s*" + c + r"\s*$", "", t, flags=re.I) if c else t
    for _ in range(3):  # "Title (HD) - Full Episode [1080p]"
        t2 = _NOISE_TAIL.sub("", _NOISE_BRACKET.sub("", t)).strip(" -|–—:")
        if t2 == t or not t2:
            break
        t = t2
    # Shouting, in the whole title or one part of it ("FLASH GORDON (1936) - Chapter 1").
    pieces = re.split(r"(:\s+|\s+[-–—|]\s+)", t)
    for i in range(0, len(pieces), 2):
        letters = [ch for w in pieces[i].split() if not any(c.isdigit() for c in w) for ch in w if ch.isalpha()]
        acronym = len(pieces[i].split()) == 1 and len(letters) <= 5  # NASA, BBC, USSR
        if len(letters) >= 4 and not acronym and all(ch.isupper() for ch in letters):
            pieces[i] = _title_case(pieces[i])
    t = "".join(pieces)
    m = _TAIL_PARTS.match(t)
    main, tail = m.group("main"), m.group("tail")
    # Each part of "Series: Episode" or "Series - Episode" can be inverted.
    parts = re.split(r"(:\s+|\s+[-–—]\s+)", main)
    main = "".join(_front_article(p) if i % 2 == 0 else p for i, p in enumerate(parts))
    t = (main.strip() + tail).strip()
    if t and t[0].islower():
        t = t[0].upper() + t[1:]
    return t or raw


TITLES_KEY = "_titles_tidied"
TITLES_VERSION = "1"  # bump when tidy_title changes, so the catalogue is tidied again


def tidy_catalogue_titles(s: Session, now=None) -> int:
    """One-off pass over the catalogue with :func:`tidy_title` (items whose
    metadata was edited by hand are left alone). Upcoming schedule entries
    carrying the old title are renamed with them; lineup channels pick the
    new titles up in their next version. Returns how many titles changed."""
    from datetime import timedelta

    from .models import AppSetting, ScheduleEntry

    row = s.get(AppSetting, TITLES_KEY)
    if row is not None and row.value == TITLES_VERSION:
        return 0
    now = (now or utcnow()) - timedelta(hours=1)
    changed = 0
    items = s.scalars(select(MediaItem).where(MediaItem.metadata_locked.is_not(True))).all()
    for item in items:
        new = tidy_title(item.title, item.source.creator if item.source else None)
        if new == item.title:
            continue
        old, item.title, item.title_key = item.title, new, title_key(new)
        for e in s.scalars(select(ScheduleEntry).where(ScheduleEntry.media_item_id == item.id, ScheduleEntry.end > now,
                                                       ScheduleEntry.title == old)).all():
            e.title = new
        changed += 1
    row = row or AppSetting(key=TITLES_KEY, value="")
    row.value = TITLES_VERSION
    s.add(row)
    s.flush()
    return changed


_YEAR = re.compile(r"\b(18|19|20)\d\d\b")
_STOP = {"a", "an", "the", "in", "and", "of", "starring", "featuring", "feat", "with"}
_COLLECTION_SEP = " — "  # "<Archive item> — <file>" titles of multi-video items


def _key_words(text: str) -> list[str]:
    t = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    t = re.sub(r"\(.*?\)|\[.*?\]", " ", t)
    t = _NON_ALNUM.sub(" ", t)  # first, so "_1936" and "-hd" separate into words
    t = _YEAR.sub(" ", _NOISE.sub(" ", t))
    words = t.split()
    while words and words[0].isdigit():  # track numbers: "01 Congo Jazz"
        words.pop(0)
    return [w for w in words if w not in _STOP]


def title_key(title: str) -> str:
    """Loose form of a title for spotting the same film from different
    uploads: punctuation, years, track numbers, small words and quality
    tags are ignored, and a "<collection> — <file>" title is keyed on its
    file part when that part says enough on its own. Only titles with
    compatible running times count as duplicates (find_duplicate)."""
    title = title or ""
    if _COLLECTION_SEP in title:
        tail = _key_words(title.rsplit(_COLLECTION_SEP, 1)[1])
        if len(tail) >= 3:
            return " ".join(tail)
    return " ".join(_key_words(title))


# ---------------------------------------------------------------- eligibility


def source_is_iptv_ok(ps: PlaybackSource) -> bool:
    """A playback source may feed a published IPTV schedule."""
    return (
        ps.playback_type in IPTV_TYPES
        and ps.eligibility in IPTV_ELIGIBLE
        and ps.rights_status == RightsStatus.AUTHORISED
        and ps.health_ok
        and youtube_stream_allowed(ps)
        and not (ps.url and is_youtube_url(ps.url) and ps.playback_type != PlaybackType.YOUTUBE_STREAM)
    )


def source_speed_ratio(ps: PlaybackSource) -> float | None:
    """Measured download speed over media bitrate (2.0 = downloads twice as fast as it plays)."""
    if ps.live or not ps.throughput_kbps or not ps.bitrate_kbps:
        return None
    return ps.throughput_kbps / ps.bitrate_kbps


def source_is_slow(ps: PlaybackSource) -> bool:
    """The origin's measured speed leaves too little margin over the bitrate to stream reliably."""
    ratio = source_speed_ratio(ps)
    return ratio is not None and ratio < settings.min_speed_ratio


def speed_fields(ps: PlaybackSource) -> dict:
    ratio = source_speed_ratio(ps)
    return {"bitrate_kbps": ps.bitrate_kbps, "throughput_kbps": ps.throughput_kbps,
            "speed_ratio": round(ratio, 2) if ratio is not None else None, "slow": source_is_slow(ps)}


def best_iptv_source(item: MediaItem) -> PlaybackSource | None:
    # Priority decides, except that a source flagged slow only wins when no
    # other usable source exists (a slow source still beats none).
    for ps in sorted(item.playback_sources, key=lambda p: (source_is_slow(p), p.priority, p.id or 0)):
        if source_is_iptv_ok(ps):
            return ps
    return None


LIVE_SLOT_SECONDS = 3600.0  # a live source outside any block is scheduled in hourly slots


def programme_duration(item: MediaItem, ps: PlaybackSource | None) -> float | None:
    if ps is not None and ps.live:
        return LIVE_SLOT_SECONDS  # nominal: the scheduler cuts live slots at block boundaries
    d = (ps.duration if ps and ps.duration else None) or item.duration
    return float(d) if d and d > 0 else None


def is_schedulable(item: MediaItem) -> bool:
    """Approved + authorised, compatible, healthy playback source + known duration."""
    if item.review_status != ReviewStatus.APPROVED:
        return False
    ps = best_iptv_source(item)
    return ps is not None and programme_duration(item, ps) is not None


def iptv_status(item: MediaItem) -> str:
    """Human-readable reason an item is or isn't IPTV-eligible."""
    if item.review_status != ReviewStatus.APPROVED:
        return "not approved"
    iptv = [p for p in item.playback_sources if p.playback_type in IPTV_TYPES]
    if not iptv:
        if item.provider == "youtube":
            return "no authorised IPTV source (YouTube is discovery only)"
        return "no IPTV-capable source"
    if not any(p.eligibility in IPTV_ELIGIBLE for p in iptv):
        return "no technically compatible source (validate)"
    if not any(p.eligibility in IPTV_ELIGIBLE and p.rights_status == RightsStatus.AUTHORISED for p in iptv):
        return "rights not authorised"
    if not best_iptv_source(item):
        return "failing health checks"
    if not is_schedulable(item):
        return "unknown duration"
    return "eligible"


def item_eligibility(item: MediaItem) -> Eligibility:
    """Best technical classification across an item's sources (for filtering)."""
    order = [
        Eligibility.IPTV_READY,
        Eligibility.IPTV_NEEDS_TRANSCODE,
        Eligibility.EMBED_ONLY,
        Eligibility.REFERENCE_ONLY,
        Eligibility.UNVERIFIED,
        Eligibility.UNAVAILABLE,
    ]
    present = {p.eligibility for p in item.playback_sources}
    return next((e for e in order if e in present), Eligibility.REFERENCE_ONLY)


# ------------------------------------------------------------------- upserts


def is_known(s: Session, provider: str, external_id: str) -> bool:
    return (
        s.scalar(
            select(MediaSource.id).where(
                MediaSource.provider == provider,
                or_(MediaSource.external_id == external_id, MediaSource.parent_external_id == external_id),
            ).limit(1)
        )
        is not None
    )


def find_duplicate(s: Session, item: MediaItem) -> tuple[MediaItem, str] | None:
    """Possible duplicate of another catalogue item, with the reason.

    Checked strongest first: the same file (checksum or URL) on another item,
    then the same normalised title with compatible episode numbers and
    duration. Duplicates are only flagged for review, never removed.
    (Exact provider ids are already unique per MediaSource.)
    """
    me = item.id or -1
    sums = {p.checksum for p in item.playback_sources if p.checksum}
    if sums:
        other = s.scalar(select(PlaybackSource).where(PlaybackSource.checksum.in_(sums), PlaybackSource.media_item_id != me).limit(1))
        if other is not None:
            return (other.media_item.duplicate_of or other.media_item), f"identical file ({other.checksum.split(':')[0]} match)"
    urls = {p.url for p in item.playback_sources if p.url and p.playback_type in IPTV_TYPES}
    if urls:
        other = s.scalar(select(PlaybackSource).where(PlaybackSource.url.in_(urls), PlaybackSource.media_item_id != me).limit(1))
        if other is not None:
            return (other.media_item.duplicate_of or other.media_item), "same media URL"
    if not item.title_key or len(item.title_key) < 4:
        return None
    candidates = s.scalars(select(MediaItem).where(MediaItem.title_key == item.title_key, MediaItem.id != me).limit(20)).all()
    for c in candidates:
        if same_programme(item, c):
            orig = c.duplicate_of or c
            if orig.id != item.id:
                return orig, "same title and duration"
    return None


def same_programme(a: MediaItem, b: MediaItem) -> bool:
    """Two catalogue items with the same title key are the same programme
    unless their episode numbers differ or their running times don't match."""
    if a.episode is not None and b.episode is not None and (a.season, a.episode) != (b.season, b.episode):
        return False  # same series title, different episode
    if a.duration and b.duration:
        tol = max(5.0, 0.03 * max(a.duration, b.duration))
        if abs(a.duration - b.duration) > tol:
            return False
    return True


def rekey_duplicates(s: Session) -> dict:
    """Recompute every title key and flag the duplicates the looser key now
    finds. In each group the copy already airing (else the oldest) stays the
    original. A later copy is taken off pack channels that already air the
    original; on other channels it is only flagged for the admin."""
    from .models import ChannelPack

    items = s.scalars(select(MediaItem).order_by(MediaItem.id)).all()
    for it in items:
        it.title_key = title_key(it.title)
    s.flush()
    on_air = {ci.media_item_id for ci in s.scalars(select(ChannelItem)).all()}
    groups: dict[str, list[MediaItem]] = {}
    for it in items:
        if it.title_key and len(it.title_key) >= 4:
            groups.setdefault(it.title_key, []).append(it)
    pack_channels = {cid for cid in s.scalars(select(ChannelPack.channel_id)).all() if cid}
    flagged = removed = 0
    for group in groups.values():
        if len(group) < 2:
            continue
        group.sort(key=lambda it: (it.id not in on_air, it.id))
        originals: list[MediaItem] = []
        for it in group:
            orig = next((o for o in originals if same_programme(it, o)), None)
            if orig is None:
                originals.append(it)
                continue
            if it.duplicate_of_id is None:
                it.duplicate_of_id = orig.id
                it.flags = [f for f in it.flags or [] if not f.startswith("Possible duplicate of")] + [
                    f"Possible duplicate of #{orig.id} ({orig.source.provider if orig.source else '?'}: {orig.title}) — same title and duration"]
                flagged += 1
            mine = s.scalars(select(ChannelItem).where(ChannelItem.media_item_id == it.id)).all()
            theirs = {ci.channel_id for ci in s.scalars(select(ChannelItem).where(ChannelItem.media_item_id == orig.id)).all()}
            for ci in mine:
                if ci.channel_id in pack_channels and ci.channel_id in theirs:
                    s.delete(ci)
                    _audit(s, it, "duplicate_off_air", note=f"same programme as #{orig.id} on channel #{ci.channel_id}")
                    removed += 1
    s.flush()
    return {"flagged": flagged, "removed_from_channels": removed}


_STATUS_RANK = {ReviewStatus.APPROVED: 0, ReviewStatus.PENDING_REVIEW: 1, ReviewStatus.VALIDATING: 2, ReviewStatus.DISCOVERED: 3}


def merge_split_copies(s: Session, rec: MediaRecord) -> MediaSource | None:
    """Fold catalogue items that hold *parts of* this record back into one.

    Older imports could split one video into an item per encoding
    (``film_256k``, ``film_vcd``...). When a record now covers files those
    items were built from, the best of them (approved first, then oldest)
    takes over the record's id and the unreviewed rest are rejected as merged.
    Approved copies are only flagged, so nothing on air changes.
    """
    files = set((rec.raw or {}).get("files") or [])
    if not files or not rec.parent_external_id:
        return None
    siblings = s.scalars(
        select(MediaSource).where(
            MediaSource.provider == rec.provider,
            MediaSource.parent_external_id == rec.parent_external_id,
            MediaSource.external_id != rec.external_id,
        )
    ).all()
    parts = [src for src in siblings if src.item is not None and files & set((src.raw or {}).get("files") or [])]
    if not parts:
        return None
    parts.sort(key=lambda src: (_STATUS_RANK.get(src.item.review_status, 9), src.id))
    keeper, rest = parts[0], parts[1:]
    keeper.external_id = rec.external_id
    keep = keeper.item
    if keep.duplicate_of_id in {src.item.id for src in rest}:
        keep.duplicate_of_id = None
        keep.flags = [f for f in keep.flags or [] if not f.startswith("Possible duplicate of")]
    for src in rest:
        item = src.item
        item.duplicate_of_id = keep.id
        if item.review_status in (ReviewStatus.APPROVED, ReviewStatus.REJECTED):
            continue
        _audit(s, item, "merged_duplicate", item.review_status, ReviewStatus.REJECTED,
               note=f"same video as #{keep.id} in another encoding")
        item.review_status = ReviewStatus.REJECTED
        item.review_note = f"Merged into #{keep.id}: same video in another encoding"
    s.flush()
    return keeper


def upsert_record(s: Session, rec: MediaRecord, rule: DiscoveryRule | None = None) -> tuple[MediaItem, bool]:
    """Insert or refresh a provider record. Returns (item, created)."""
    src = s.scalar(select(MediaSource).where(MediaSource.provider == rec.provider, MediaSource.external_id == rec.external_id))
    if src is None:
        src = merge_split_copies(s, rec)
    created = src is None
    now = utcnow()
    if created:
        src = MediaSource(provider=rec.provider, external_id=rec.external_id, discovered_by_rule_id=rule.id if rule else None)
        s.add(src)
    src.parent_external_id = rec.parent_external_id or src.parent_external_id
    src.original_url = rec.original_url
    src.creator = rec.creator
    src.creator_id = rec.creator_id
    src.availability_status = "available" if rec.available else "unavailable"
    src.last_checked_at = now
    src.raw = rec.raw

    item = src.item if not created else None
    if item is None:
        item = MediaItem(source=src, review_status=ReviewStatus.DISCOVERED, title=rec.title)
        s.add(item)
    if created or not item.metadata_locked:
        item.title = tidy_title(rec.title, rec.creator)
        item.title_key = title_key(item.title)
        item.description = rec.description
        item.publication_date = rec.publication_date
        item.duration = rec.duration
        item.thumbnail_url = rec.thumbnail_url
        item.tags = rec.tags
        item.categories = rec.categories
        item.series = rec.series if rec.series is not None else item.series
        item.season = rec.season if rec.season is not None else item.season
        item.episode = rec.episode if rec.episode is not None else item.episode
        item.artwork_in_epg = rec.artwork_in_epg
    meta = item.ai_meta or {}
    if (created or not item.metadata_locked) and meta.get("title") and meta.get("source_title") == rec.title:
        # Keep the AI clean-up while the provider's title is unchanged (ai.py).
        item.title, item.title_key = meta["title"], title_key(meta["title"])
        item.tags = list(dict.fromkeys(list(rec.tags or []) + list(meta.get("tags") or [])))
        if meta.get("series"):
            item.series = meta["series"]
    item.restrictions = rec.restrictions
    item.flags = rec.flags

    # Provider-supplied playback options: add new ones, refresh known ones by URL.
    existing = {(p.playback_type, p.url): p for p in item.playback_sources if p.url}
    for opt in rec.playback:
        ps = existing.get((opt.playback_type, opt.url))
        if ps is None:
            ps = PlaybackSource(
                playback_type=opt.playback_type,
                url=opt.url,
                rights_status=RightsStatus.UNREVIEWED,
                eligibility=opt.eligibility,
            )
            item.playback_sources.append(ps)
        ps.label = opt.label
        ps.priority = opt.priority
        ps.license_url = opt.license_url
        ps.size_bytes = opt.size_bytes
        ps.checksum = opt.checksum or ps.checksum
        if ps.eligibility == Eligibility.UNVERIFIED:
            ps.width, ps.height, ps.duration = opt.width, opt.height, opt.duration
        if not opt.iptv_capable and ps.playback_type in IPTV_TYPES:
            # Provider says this file must not be used (e.g. access-restricted).
            ps.eligibility = Eligibility.UNAVAILABLE
    s.flush()

    if not rec.available and item.review_status not in (ReviewStatus.REJECTED,):
        if item.review_status != ReviewStatus.UNAVAILABLE:
            _audit(s, item, "provider_unavailable", item.review_status, ReviewStatus.UNAVAILABLE)
        item.review_status = ReviewStatus.UNAVAILABLE
    elif rec.available and item.review_status == ReviewStatus.UNAVAILABLE:
        _audit(s, item, "provider_available_again", item.review_status, ReviewStatus.PENDING_REVIEW)
        item.review_status = ReviewStatus.PENDING_REVIEW

    if created:
        flag_duplicate(s, item)
    return item, created


def file_sha1(path) -> str:
    """Checksum of a local file in the same form providers use."""
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return f"sha1:{h.hexdigest()}"


def flag_duplicate(s: Session, item: MediaItem) -> MediaItem | None:
    found = find_duplicate(s, item)
    if found is None:
        return None
    dup, why = found
    item.duplicate_of_id = dup.id
    item.flags = list(item.flags) + [f"Possible duplicate of #{dup.id} ({dup.source.provider}: {dup.title}) — {why}"]
    return dup


# -------------------------------------------------------------------- review


def _audit(s: Session, item: MediaItem | None, action: str, frm=None, to=None, note=None, actor="system") -> None:
    s.add(
        AuditLog(
            media_item_id=item.id if item else None,
            action=action,
            from_status=str(frm) if frm else None,
            to_status=str(to) if to else None,
            note=note,
            actor=actor,
        )
    )


def set_review_status(s: Session, item: MediaItem, status: ReviewStatus, actor: str = "admin", note: str | None = None) -> None:
    prev = item.review_status
    item.review_status = status
    item.reviewed_at = utcnow()
    if note:
        item.review_note = note
    _audit(s, item, "review", prev, status, note, actor)
    if status == ReviewStatus.APPROVED:
        home_viewing_authorise(s, item, actor=actor)
    if status == ReviewStatus.APPROVED and item.source and item.source.rule:
        for ch in item.source.rule.channels:
            assign_to_channel(s, item, ch.id)


HOME_VIEWING_NOTE = "home viewing: plays inside your home, as if opened on youtube.com (no rebroadcast check)"


def home_viewing_on() -> bool:
    return bool(settings.youtube_home_viewing and settings.youtube_streaming)


def home_viewing_authorise(s: Session, item: MediaItem, actor: str = "system") -> int:
    """With home viewing on, an approved YouTube video's yt-dlp stream is
    authorised along with the approval. Sources someone marked catalogue-only
    or restricted keep that decision."""
    if not home_viewing_on() or item.review_status != ReviewStatus.APPROVED:
        return 0
    if not item.source or item.source.provider != "youtube":
        return 0
    n = 0
    for ps in item.playback_sources:
        if ps.playback_type == PlaybackType.YOUTUBE_STREAM and ps.rights_status == RightsStatus.UNREVIEWED:
            set_rights(s, ps, RightsStatus.AUTHORISED, note=HOME_VIEWING_NOTE, actor=actor)
            n += 1
    return n


def home_viewing_sweep(s: Session) -> int:
    """Authorise the streams of approved YouTube videos still waiting on a
    rights decision (home viewing just switched on, or a stream source
    added after approval). Returns how many sources it authorised."""
    if not home_viewing_on():
        return 0
    rows = s.scalars(
        select(MediaItem).join(MediaSource, MediaItem.source_id == MediaSource.id).join(PlaybackSource, PlaybackSource.media_item_id == MediaItem.id)
        .where(MediaSource.provider == "youtube", MediaItem.review_status == ReviewStatus.APPROVED,
               PlaybackSource.playback_type == PlaybackType.YOUTUBE_STREAM, PlaybackSource.rights_status == RightsStatus.UNREVIEWED)
        .distinct()
    ).all()
    return sum(home_viewing_authorise(s, it, actor="home-viewing") for it in rows)


def assign_to_channel(s: Session, item: MediaItem, channel_id: int, role: ChannelRole = ChannelRole.PROGRAMME) -> ChannelItem:
    ci = s.scalar(
        select(ChannelItem).where(ChannelItem.channel_id == channel_id, ChannelItem.media_item_id == item.id, ChannelItem.role == role)
    )
    if ci is None:
        last = s.scalar(
            select(ChannelItem.position).where(ChannelItem.channel_id == channel_id).order_by(ChannelItem.position.desc()).limit(1)
        )
        ci = ChannelItem(channel_id=channel_id, media_item_id=item.id, role=role, position=(last or 0) + 10)
        s.add(ci)
    return ci


def set_rights(s: Session, ps: PlaybackSource, rights: RightsStatus, note: str | None = None, actor: str = "admin") -> None:
    if rights == RightsStatus.AUTHORISED and ps.playback_type not in IPTV_TYPES:
        raise ValueError("Only direct media files/streams and local files can be authorised for IPTV")
    if rights == RightsStatus.AUTHORISED and ps.playback_type == PlaybackType.YOUTUBE_STREAM and not settings.youtube_streaming:
        raise ValueError("YouTube streaming is switched off (ATV_YOUTUBE_STREAMING)")
    if rights == RightsStatus.AUTHORISED and ps.url and is_youtube_url(ps.url) and ps.playback_type != PlaybackType.YOUTUBE_STREAM:
        raise ValueError("YouTube URLs cannot be authorised as IPTV sources")
    prev = ps.rights_status
    ps.rights_status = rights
    if note is not None:
        ps.rights_note = note
    _audit(s, ps.media_item, "rights", prev, rights, f"source #{ps.id}: {note or ''}".strip(), actor)


def audit(s: Session, item: MediaItem | None, action: str, note: str | None = None, actor: str = "admin") -> None:
    _audit(s, item, action, note=note, actor=actor)
