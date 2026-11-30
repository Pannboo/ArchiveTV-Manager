"""Lineup engine: spelunkr-style always-on channels, served over IPTV.

A lineup channel does not keep a rolling generator. It *publishes versions*:
each version is a frozen running order (a manifest) plus the moment it
started (``epoch_ms``), the index it started from (``start_index``) and when
it took over from the previous version (``effective_at_ms``). Everything a
viewer sees is a pure function of those rows and the clock:

* the active version at time ``t`` is the newest with ``effective_at_ms <= t``;
* the version plays its items in order in *cycles*; cycle 0 starts at
  ``epoch_ms`` from ``start_index`` (so a new version carries on from where
  the old one was), later cycles play the whole list from the top;
* between programmes the engine inserts breaks: inside a block of about
  ``block.length_ms`` a short "up next" card, and at the end of a block a
  bump break of text slides (one from the channel's deck, one from the
  station's deck) over music. Picks are seeded from the version, cycle and
  break index, so every viewer, guide and restart agrees.

The browser original plays archive.org files directly and seeks to the right
second itself. Here the same timeline is *materialised* into ordinary
schedule entries (programmes with an in-point, BREAK entries for cards and
bumps), so the FFmpeg stream, HLS, Xtream, M3U/XMLTV and catch-up all serve
it unchanged. The manifests are also published as JSON (public.py) for
anything that wants to compute the timeline itself.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Iterator

from sqlalchemy import select
from sqlalchemy.orm import Session

from .catalogue import best_iptv_source, is_schedulable, programme_duration
from .db import utcnow
from .enums import ChannelRole, EntryKind
from .models import Channel, LineupVersion, MediaItem, ScheduleEntry

log = logging.getLogger(__name__)

ENGINE = 1
# Bump timing, in milliseconds.
SLIDE_MIN, SLIDE_BASE, SLIDE_PER_CHAR = 2500, 1500, 55
BUMP_INTRO, BUMP_HOLD, BUMP_OUT, BUMP_JOIN = 3500, 1000, 1000, 300
NEXT_MS = 4500  # the closing "next: <programme>, <time>" slide of a bump break
AD_GAP_MS = 20 * 60_000  # at most one commercial pod per 20 minutes of programmes
CARD_MIN_MS, CARD_MAX_MS = 4000, 120_000
GRACE_MS = 90_000  # a new version never takes over sooner than this
MAX_CYCLES = 1_000_000  # guard against a runaway walk
ROLL_AFTER = timedelta(days=7)  # an unchanged version is re-published (same order) to keep walks short
STATION_DECK = Path(__file__).with_name("lineup_bumps.json")


# --------------------------------------------------------------- randomness


def str_hash(s: str) -> int:
    """32-bit signed string hash (``h = h*31 + c``), as the reference engine."""
    h = 0
    for ch in s:
        h = (h * 31 + ord(ch)) & 0xFFFFFFFF
    return h - (1 << 32) if h & 0x80000000 else h


def rng(seed: int):
    """Small, fast seeded PRNG (32-bit, splitmix-style) returning floats in [0, 1)."""
    state = seed & 0xFFFFFFFF

    def imul(a: int, b: int) -> int:
        return (a * b) & 0xFFFFFFFF

    def nxt() -> float:
        nonlocal state
        state = (state + 1831565813) & 0xFFFFFFFF
        t = state
        n = imul(t ^ (t >> 15), 1 | t)
        n = (n ^ ((n + imul(n ^ (n >> 7), 61 | n)) & 0xFFFFFFFF)) & 0xFFFFFFFF
        return ((n ^ (n >> 14)) & 0xFFFFFFFF) / 4294967296

    return nxt


def seeded(key: str):
    return rng(str_hash(key))


def shuffled(seq: list, key: str) -> list:
    r = seeded(key)
    out = list(seq)
    for i in range(len(out) - 1, 0, -1):
        j = int(r() * (i + 1))
        out[i], out[j] = out[j], out[i]
    return out


# ------------------------------------------------------------------ bumps


def slide_ms(text: str) -> int:
    return max(SLIDE_MIN, SLIDE_BASE + len(text or "") * SLIDE_PER_CHAR)


def slides_ms(slides: list[dict]) -> int:
    return sum(slide_ms(s.get("text", "")) for s in slides)


def bump_break_ms(channel_bump: dict, station_bump: dict, next_title: str | None = None) -> int:
    base = (BUMP_INTRO + slides_ms(channel_bump["slides"]) + BUMP_HOLD + BUMP_OUT + BUMP_JOIN
            + slides_ms(station_bump["slides"]) + BUMP_HOLD + BUMP_OUT)
    return base + (NEXT_MS if next_title else 0)


def bump_layout(channel_bump: dict, station_bump: dict, next_title: str | None = None) -> list[tuple[str, float, float, str]]:
    """(text, start s, end s, part) for each slide of a bump break. Each
    half's last slide stays up through the hold that follows it, so the
    screen is never left empty between the halves. With ``next_title`` the
    break closes on a "next" slide naming the programme that follows (it
    replaces the final fade and runs ``NEXT_MS`` longer)."""
    out: list[tuple[str, float, float, str]] = []
    t = BUMP_INTRO
    for part, bump in (("channel", channel_bump), ("station", station_bump)):
        for i, sl in enumerate(bump["slides"]):
            d = slide_ms(sl.get("text", ""))
            hold = BUMP_HOLD if i == len(bump["slides"]) - 1 else 0
            out.append((sl.get("text", ""), t / 1000, (t + d + hold) / 1000, part))
            t += d
        t += BUMP_HOLD + BUMP_OUT + (BUMP_JOIN if part == "channel" else 0)
    if next_title:
        out.append((next_title, (t - BUMP_OUT) / 1000, (t + NEXT_MS) / 1000, "next"))
    return out


def split_layout(channel_bump: dict, station_bump: dict, next_title: str | None = None):
    """A bump break cut in two around a commercial pod: (open slides, open
    ms, close slides, close ms), each half's times from its own start. The
    halves add up to ``bump_break_ms``."""
    open_ms = BUMP_INTRO + slides_ms(channel_bump["slides"]) + BUMP_HOLD + BUMP_OUT
    full = bump_layout(channel_bump, station_bump, next_title)
    first = [x for x in full if x[3] == "channel"]
    rest = [(t, a - open_ms / 1000, b - open_ms / 1000, p) for t, a, b, p in full if p != "channel"]
    return first, open_ms, rest, bump_break_ms(channel_bump, station_bump, next_title) - open_ms


_MD = re.compile(r"^\d{2}-\d{2}$")


def in_date_range(rng_: list[str] | tuple[str, str], at: datetime) -> bool:
    """``["2026-12-01", "2026-12-26"]`` or a yearly ``["12-01", "12-26"]``
    (which may wrap the new year)."""
    try:
        a, b = rng_
    except (TypeError, ValueError):
        return False
    if _MD.match(a) and _MD.match(b):
        md = at.month * 100 + at.day
        lo, hi = int(a[:2]) * 100 + int(a[3:]), int(b[:2]) * 100 + int(b[3:])
        return lo <= md <= hi if lo <= hi else md >= lo or md <= hi
    try:
        return datetime.fromisoformat(a).date() <= at.date() <= datetime.fromisoformat(b).date()
    except ValueError:
        return False


def deck_pool(deck: list[dict], at: datetime) -> list[dict]:
    """Bumps that may air at ``at``: when a seasonal bump is in season the
    season's bumps join the year-round ones; otherwise year-round only."""
    live = [b for b in deck if b.get("active", True) and b.get("slides")]
    seasonal = [b for b in live if b.get("date_range")]
    if any(in_date_range(b["date_range"], at) for b in seasonal):
        return [b for b in live if not b.get("date_range") or in_date_range(b["date_range"], at)]
    return [b for b in live if not b.get("date_range")]


def clean_deck(raw) -> list[dict]:
    """Normalise a bump deck: ``[{"id", "slides": [{"text"}], "date_range"?}]``.
    Also accepts a bare list of slide-text lists."""
    out = []
    for i, b in enumerate(raw or []):
        if isinstance(b, (list, tuple)):
            b = {"slides": list(b)}
        if not isinstance(b, dict):
            continue
        slides = [{"text": str(s.get("text") if isinstance(s, dict) else s).strip()[:140]}
                  for s in b.get("slides") or []]
        slides = [s for s in slides if s["text"]][:6]
        if not slides:
            continue
        d = {"id": str(b.get("id") or f"b{i + 1:03d}")[:40], "slides": slides}
        if isinstance(b.get("date_range"), (list, tuple)) and len(b["date_range"]) == 2:
            d["date_range"] = [str(x) for x in b["date_range"]]
        if b.get("active") is False:
            d["active"] = False
        out.append(d)
    return out


@lru_cache(maxsize=1)
def station_deck() -> tuple[dict, ...]:
    try:
        return tuple(clean_deck(json.loads(STATION_DECK.read_text(encoding="utf-8"))))
    except (OSError, ValueError):
        log.warning("station bump deck %s is missing or invalid", STATION_DECK)
        return ()


def default_channel_deck(ch: Channel) -> list[dict]:
    """A channel with no bumps of its own still gets a few station-ID style ones."""
    name = ch.name.upper()
    num = f"CHANNEL {ch.number}" if ch.number is not None else name
    lines = [
        [f"You're watching {name}."],
        [name, "We'll be right back."],
        [num, f"This is {name}."],
        ["Don't touch that dial.", name],
        [f"{name}", "Always on."],
    ]
    if ch.description:
        lines.append([name, ch.description.split(".")[0][:120]])
    return clean_deck(lines)


# ---------------------------------------------------------------- versions


@dataclass
class Version:
    """A published manifest, ready to walk."""

    v: int
    items: list[dict]
    epoch_ms: int
    effective_at_ms: int
    start_index: int = 0
    block: dict | None = None
    channel_deck: list[dict] = field(default_factory=list)
    station_deck: list[dict] = field(default_factory=list)
    next_slide: bool = False  # bump breaks close on a "next" slide (versions published since it existed)
    ads: dict | None = None  # commercial pods: {"items": [...], "seconds": n, "gap_ms": n}
    cycles: list[tuple[int, int]] = field(default_factory=list)  # (start ms, length ms) per cycle, built lazily

    @classmethod
    def from_row(cls, row: LineupVersion) -> "Version":
        b = row.bumps or {}
        return cls(row.v, list(row.items or []), int(row.epoch_ms), int(row.effective_at_ms), int(row.start_index or 0),
                   row.block, clean_deck(b.get("channel")), clean_deck(b.get("station")), bool(b.get("next")),
                   b.get("ads") if isinstance(b.get("ads"), dict) and b["ads"].get("items") else None)


@dataclass
class Segment:
    kind: str  # "video" | "up-next" | "bump"
    start_ms: int
    dur_ms: int
    v: int
    cycle: int
    index: int  # position within the cycle's segment list
    item: dict | None = None  # for videos: the manifest item
    item_index: int | None = None  # for videos: index in the version's item list
    channel_bump: dict | None = None
    station_bump: dict | None = None
    next_item: dict | None = None  # for cards and bumps: the programme that follows
    closing: str | None = None  # for bumps: the title on the closing "next" slide, if the version has one

    @property
    def end_ms(self) -> int:
        return self.start_ms + self.dur_ms


def next_title(item: dict | None) -> str | None:
    return ((item or {}).get("title") or "").strip()[:120] or None


def _decade(year) -> int | None:
    try:
        y = int(str(year)[:4])
    except (TypeError, ValueError):
        return None
    return y // 10 * 10 if 1880 <= y <= 2100 else None


def pick_pod(ads: dict, key: str, near_year, used: set) -> list[dict]:
    """Commercials for one pod: from the programme's decade when there are
    any, else the decade either side, else any; no repeats within a cycle
    until the pool runs out. A long reel gives a pod-length slice at a
    seeded point (archived commercial tapes are mostly long compilations)."""
    target = max(15, int(ads.get("seconds") or 120))
    pool = [a for a in ads["items"] if a.get("duration")]
    dec = _decade(near_year)
    if dec is not None:
        for span in (0, 10):
            near = [a for a in pool if (d := _decade(a.get("year"))) is not None and abs(d - dec) <= span]
            if near:
                pool = near
                break
    fresh = [a for a in pool if a["id"] not in used] or pool
    r = seeded(key)
    out: list[dict] = []
    total = 0
    for a in shuffled(fresh, key):
        dur = int(a["duration"])
        if dur > target * 1.5:
            if out:
                continue
            start = int(r() * max(1, dur - target))
            out.append({**a, "duration": target, "in_s": int(a.get("in_s", 0)) + start})
            used.add(a["id"])
            break
        if total + dur > target * 1.5 and out:
            continue
        out.append(dict(a))
        used.add(a["id"])
        total += dur
        if total >= target * 0.8:
            break
    return out


def runtime_s(item: dict) -> int:
    return int(item["duration"])


def _ms_to_dt(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).replace(tzinfo=None)


def dt_to_ms(dt: datetime) -> int:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(round(dt.timestamp() * 1000))


def build_cycle(ver: Version, k: int, start_ms: int, slug: str) -> list[Segment]:
    """Segments of cycle ``k`` of a version, starting at ``start_ms``."""
    first = ver.start_index if k == 0 else 0
    items = ver.items[first:]
    seed = f"{ver.v}.{k}"
    block = ver.block or None
    card_ms = int(block.get("card_ms") or 0) if block else 0
    length_ms = int(block.get("length_ms") or 0) if block else 0
    out: list[Segment] = []
    t, in_block = start_ms, 0
    deck: list[dict] = []
    deck_pos, deck_round = 0, 0
    ads = ver.ads
    gap = int((ads or {}).get("gap_ms") or AD_GAP_MS)
    since_pod, used_ads = 0, set()
    for h, it in enumerate(items):
        j = first + h
        d = runtime_s(it) * 1000
        out.append(Segment("video", t, d, ver.v, k, len(out), item=it, item_index=j))
        t += d
        in_block += d
        since_pod += d
        last = h == len(items) - 1
        nxt = items[h + 1] if not last else ver.items[0]
        if card_ms > 0 and length_ms > 0 and not last and in_block < length_ms:
            out.append(Segment("up-next", t, card_ms, ver.v, k, len(out), next_item=nxt))
            t += card_ms
            in_block += card_ms
            continue
        in_block = 0
        at = _ms_to_dt(t)
        pool = deck_pool(ver.channel_deck, at)
        spool = deck_pool(ver.station_deck, at)
        if not pool or not spool:
            continue
        # Channel bumps walk a shuffled deck (no repeat until it's used up);
        # station bumps are a seeded pick per break.
        if deck_pos >= len(deck) or {b["id"] for b in deck} != {b["id"] for b in pool}:
            deck = shuffled(pool, f"{slug}-deck-{seed}-{deck_round}")
            deck_pos, deck_round = 0, deck_round + 1
        cb = deck[deck_pos]
        deck_pos += 1
        sb = spool[int(seeded(f"station-break-{j}-{seed}")() * len(spool))]
        closing = next_title(nxt) if ver.next_slide else None
        pod = pick_pod(ads, f"{slug}-ads-{seed}-{j}", nxt.get("year") or it.get("year"), used_ads) \
            if ads and since_pod >= gap else []
        if pod:
            # Spelunkr-style break: the channel's half, the commercials, then
            # the station's half closing on what's next.
            since_pod = 0
            _, open_ms, _, close_ms = split_layout(cb, sb, closing)
            out.append(Segment("bump-open", t, open_ms, ver.v, k, len(out), channel_bump=cb, station_bump=sb,
                               next_item=nxt, closing=closing))
            t += open_ms
            for ad in pod:
                ad_ms = int(ad["duration"]) * 1000
                out.append(Segment("ad", t, ad_ms, ver.v, k, len(out), item=ad, next_item=nxt))
                t += ad_ms
            out.append(Segment("bump-close", t, close_ms, ver.v, k, len(out), channel_bump=cb, station_bump=sb,
                               next_item=nxt, closing=closing))
            t += close_ms
            continue
        d = bump_break_ms(cb, sb, closing)
        out.append(Segment("bump", t, d, ver.v, k, len(out), channel_bump=cb, station_bump=sb, next_item=nxt,
                           closing=closing))
        t += d
    return out


class Engine:
    """Walks a channel's versions. Cycles are built forward from each
    version's epoch and cached, so walking a week ahead is cheap."""

    def __init__(self, slug: str, versions: list[Version]):
        self.slug = slug
        self.versions = sorted(versions, key=lambda x: x.v)
        self._built: dict[tuple[int, int], list[Segment]] = {}

    def version_at(self, t_ms: int) -> Version | None:
        live = [v for v in self.versions if v.effective_at_ms <= t_ms]
        if live:
            return max(live, key=lambda v: (v.effective_at_ms, v.v))
        return min(self.versions, key=lambda v: (v.effective_at_ms, -v.v)) if self.versions else None

    def next_takeover(self, ver: Version, t_ms: int) -> int | None:
        later = [v.effective_at_ms for v in self.versions if v.v > ver.v and v.effective_at_ms > t_ms]
        return min(later) if later else None

    def cycle(self, ver: Version, k: int) -> list[Segment]:
        key = (ver.v, k)
        if key not in self._built:
            start = self.cycle_start(ver, k)
            self._built[key] = build_cycle(ver, k, start, self.slug)
            if len(self._built) > 64:
                self._built.pop(next(iter(self._built)))
        return self._built[key]

    def cycle_start(self, ver: Version, k: int) -> int:
        while len(ver.cycles) <= k:
            i = len(ver.cycles)
            start = ver.epoch_ms if i == 0 else ver.cycles[-1][0] + ver.cycles[-1][1]
            segs = build_cycle(ver, i, start, self.slug)
            ver.cycles.append((start, sum(s.dur_ms for s in segs)))
        return ver.cycles[k][0]

    def _cycle_index(self, ver: Version, t_ms: int) -> int:
        if t_ms < ver.epoch_ms:
            return 0
        k = 0
        if ver.cycles:  # skip straight to the last cycle we know about
            k = max(0, next((i for i, (s, n) in enumerate(ver.cycles) if s <= t_ms < s + n), len(ver.cycles) - 1))
        for _ in range(MAX_CYCLES):
            self.cycle_start(ver, k)
            s, n = ver.cycles[k]
            if t_ms < s + n or n <= 0:
                return k
            k += 1
        raise RuntimeError(f"{self.slug} v{ver.v}: timeline walk did not converge")

    def segments(self, from_ms: int, to_ms: int) -> Iterator[Segment]:
        """Segments overlapping [from_ms, to_ms), cut where a newer version
        takes over. The first may start before ``from_ms``."""
        t = from_ms
        while t < to_ms:
            ver = self.version_at(t)
            if ver is None or not ver.items:
                return
            t = max(t, ver.epoch_ms)
            stop = self.next_takeover(ver, t)
            k = self._cycle_index(ver, t)
            moved = False
            while t < to_ms and k < MAX_CYCLES:
                for seg in self.cycle(ver, k):
                    if seg.end_ms <= t:
                        continue
                    if stop is not None and seg.start_ms >= stop:
                        break
                    if stop is not None and seg.end_ms > stop:
                        seg = Segment(**{**seg.__dict__, "dur_ms": stop - seg.start_ms})
                    yield seg
                    t = seg.end_ms
                    moved = True
                    if t >= to_ms or (stop is not None and t >= stop):
                        break
                if stop is not None and t >= stop:
                    t = stop
                    break
                k += 1
            if not moved:
                return

    def at(self, t_ms: int) -> Segment | None:
        return next(self.segments(t_ms, t_ms + 1), None)


def load_versions(s: Session, channel_id: int) -> list[LineupVersion]:
    return list(s.scalars(select(LineupVersion).where(LineupVersion.channel_id == channel_id).order_by(LineupVersion.v)).all())


def engine_for(s: Session, ch: Channel) -> Engine:
    return Engine(ch.slug, [Version.from_row(r) for r in load_versions(s, ch.id)])


# ---------------------------------------------------------------- publishing


def manifest_items(s: Session, ch: Channel) -> list[dict]:
    """Manifest entries for the channel's schedulable programmes. Which show
    each belongs to is decided across the whole channel (shows.assign_shows):
    a title prefix only counts as a show when several programmes share it."""
    from .shows import Programme, assign_shows, parse_episode

    out = []
    progs: list[Programme] = []
    meta: dict[int, MediaItem] = {}
    for ci in ch.items:
        if ci.role != ChannelRole.PROGRAMME:
            continue
        item = ci.media_item
        if item is None or not is_schedulable(item):
            continue
        ps = best_iptv_source(item)
        dur = programme_duration(item, ps)
        if ps is None or dur is None or ps.live:
            continue
        full = int(dur)
        in_s = max(0, int(ci.in_s or 0))
        out_s = int(ci.out_s) if ci.out_s and 0 < ci.out_s <= full else full
        if out_s - in_s < 1:
            continue
        d = {"id": item.id, "source_id": ps.id, "duration": out_s - in_s, "title": item.title[:200],
             "pos": ci.position, "cid": ci.id}
        if in_s:
            d["in_s"] = in_s
        if out_s < full:
            d["out_s"] = out_s
        year = (item.publication_date or "")[:4]
        if year.isdigit():
            d["year"] = year
        restr = item.restrictions or {}
        ep = parse_episode(item.title) if item.episode is None else None
        progs.append(Programme(item.id, item.title or "", series=item.series, colon_show=series_of(None, item.title),
                               playlist_id=restr.get("playlist_id"), playlist_title=restr.get("playlist_title"),
                               episode_marked=item.episode is not None or bool(ep and ep.episode is not None)))
        meta[item.id] = item
        out.append(d)
    shows = assign_shows(progs)
    for d in out:
        show = shows.get(d["id"])
        if not show:
            continue
        item = meta[d["id"]]
        d["series"] = show
        season, episode = item.season, item.episode
        if episode is None:
            ep = parse_episode(item.title)
            season, episode = (season if season is not None else ep.season), ep.episode
        if season is not None:
            d["season"] = season
        if episode is not None:
            d["episode"] = episode
        pl = (item.restrictions or {}).get("playlist_position")
        if isinstance(pl, int):
            d["pl"] = pl
        if item.publication_date:
            d["date"] = item.publication_date[:10]
    return out


_SHOW_PREFIX = re.compile(r"^(.{2,60}?):\s+\S")
RUN_TARGET_S = 2 * 3600  # an automatic show run lasts about two hours
RUN_MIN, RUN_MAX = 2, 6


def series_of(series: str | None, title: str | None) -> str | None:
    """The show an item belongs to: its catalogue series, else a
    "<Show>: <episode>" title prefix."""
    if series and series.strip():
        return series.strip()[:120]
    m = _SHOW_PREFIX.match(title or "")
    return m.group(1).strip() if m else None


def _episode_key(d: dict) -> tuple:
    return (d.get("season") or 0, d.get("episode") or 0, d.get("pl", 1 << 30), d.get("date") or "", d.get("title") or "", d["id"])


def run_length(ch: Channel, episodes: list[dict]) -> int:
    """Episodes per show run: the channel's setting, or about two hours'
    worth (five half-hour cartoons, three hour-long dramas)."""
    fixed = getattr(ch, "series_run", None)
    if fixed is not None:
        return max(0, int(fixed))
    avg = sum(d["duration"] for d in episodes) / max(1, len(episodes))
    return max(RUN_MIN, min(RUN_MAX, round(RUN_TARGET_S / max(60, avg))))


def _runs_and_singles(ch: Channel, pool: list[dict]) -> tuple[dict[str, list[list[dict]]], list[dict]]:
    by_show: dict[str, list[dict]] = {}
    singles: list[dict] = []
    for d in pool:
        (by_show.setdefault(d["series"], []) if d.get("series") else singles).append(d)
    runs: dict[str, list[list[dict]]] = {}
    for show, eps in by_show.items():
        n = run_length(ch, eps)
        if len(eps) < 2 or n <= 1:
            singles.extend(eps)
            continue
        eps.sort(key=_episode_key)
        runs[show] = [eps[i:i + n] for i in range(0, len(eps), n)]
    return runs, singles


def _interleave(seqs: list[list[list[dict]]], key: str) -> list[dict]:
    """Merge sequences of units (show runs, single films) into one order:
    each sequence keeps its own order, picks are weighted by what's left so
    every show is spread across the rotation, and the same show never runs
    twice in a row while another is available."""
    r = seeded(key)
    seqs = [list(q) for q in seqs if q]
    out: list[dict] = []
    last = -1
    while seqs:
        pool = [i for i in range(len(seqs)) if i != last] or [0]
        weights = [len(seqs[i]) for i in pool]
        x = r() * sum(weights)
        pick = pool[-1]
        for i, w in zip(pool, weights):
            if x < w:
                pick = i
                break
            x -= w
        out.extend(seqs[pick].pop(0))
        if not seqs[pick]:
            seqs.pop(pick)
            last = -1 if pick == last else (last - 1 if pick < last else last)
        else:
            last = pick
    return out


def _order(ch: Channel, pool: list[dict], prev: Version | None, v: int, positions: bool = True,
           salt: str = "order") -> list[dict]:
    """Running order for a new version.

    The first follows the channel's item positions when an admin set them
    (``positions``). Otherwise TV shows play in *runs*, the way cable stripped
    them: a few episodes of one show in episode order, then another show's
    run, with films and one-offs between; the next run of a show carries on
    where the last stopped (``series_run`` episodes, or about two hours).

    Later versions keep the order already on air. A new episode slots in
    straight after its show's previous episode; other new finds are spread
    through the rotation at seeded positions (a new tape turns up within it
    rather than all at the end)."""
    by_id = {d["id"]: d for d in pool}
    if prev is None:
        if positions and any(d.get("pos") for d in pool):
            return sorted(pool, key=lambda d: (d.get("pos") or 0, d["id"]))
        base = sorted(pool, key=lambda d: d["id"])
        runs, singles = _runs_and_singles(ch, base)
        if not runs:
            return shuffled(base, f"{ch.seed}:{ch.slug}:{salt}")
        seqs = [runs[k] for k in sorted(runs)] + [[[d]] for d in shuffled(singles, f"{ch.seed}:{salt}:singles")]
        return _interleave(seqs, f"{ch.seed}:{ch.slug}:{salt}")
    order = [by_id[d["id"]] for d in prev.items if d["id"] in by_id]
    kept = {d["id"] for d in order}
    new = sorted((d for d in pool if d["id"] not in kept), key=lambda d: d["id"])
    loose: list[dict] = []
    for d in sorted(new, key=_episode_key):
        show = d.get("series")
        before = [i for i, o in enumerate(order) if show and o.get("series") == show and _episode_key(o) < _episode_key(d)]
        if before:
            order.insert(before[-1] + 1, d)  # right after the show's previous episode
        else:
            loose.append(d)
    r = seeded(f"{ch.seed}:{v}:place")
    runs, singles = _runs_and_singles(ch, loose)
    units = [run for k in sorted(runs) for run in runs[k]] + [[d] for d in singles]
    for unit in shuffled(units, f"{ch.seed}:{v}:new"):
        at = int(r() * (len(order) + 1))
        order[at:at] = unit
    return order


def _hand_ordered(pool: list[dict]) -> bool:
    """Whether someone arranged the running order of a channel fed by
    discovery rules: its positions differ from the order the programmes
    were added in (otherwise they're just the order found, and shows
    should play in runs)."""
    if not any(d.get("pos") for d in pool):
        return False
    by_pos = [d["id"] for d in sorted(pool, key=lambda d: (d.get("pos") or 0, d.get("cid") or 0))]
    added = [d["id"] for d in sorted(pool, key=lambda d: d.get("cid") or 0)]
    return by_pos != added


def block_config(ch: Channel) -> dict | None:
    minutes = int(ch.bump_every_minutes or 0)
    if minutes <= 0:
        return None
    card = int(ch.break_seconds or 0) * 1000 if ch.breaks_enabled else 0
    if card:
        card = max(CARD_MIN_MS, min(card, CARD_MAX_MS))
    return {"length_ms": minutes * 60_000, "card_ms": card}


def bump_decks(ch: Channel) -> dict:
    return {"channel": clean_deck(ch.bumps) or default_channel_deck(ch), "station": list(station_deck()), "next": True}


def ad_config(s: Session, ch: Channel) -> dict | None:
    """Commercial pods for this channel: the schedulable programmes of its
    ads channel (e.g. an Old Commercials pack), with trims and years."""
    if not ch.ad_seconds or not ch.ads_channel_id or ch.ads_channel_id == ch.id:
        return None
    src = s.get(Channel, ch.ads_channel_id)
    if src is None:
        return None
    items = [{k: d[k] for k in ("id", "source_id", "duration", "year", "in_s", "title") if k in d}
             for d in manifest_items(s, src)]
    if not items:
        return None
    return {"items": sorted(items, key=lambda d: d["id"]), "seconds": int(ch.ad_seconds), "gap_ms": AD_GAP_MS}


def _signature(items: list[dict], block, bumps) -> str:
    # Titles count too: the closing "next" slide shows them (and its length follows them).
    core = [(d["id"], d["duration"], d.get("in_s", 0), d.get("source_id"), d.get("title") or "") for d in items]
    return json.dumps([sorted(core), block, bumps], sort_keys=True, default=str)


def publish(s: Session, ch: Channel, *, reason: str = "publish", actor: str = "system",
            now: datetime | None = None, force: bool = False, reshuffle: bool = False) -> LineupVersion | None:
    """Publish a new version when the channel's programmes, block settings or
    bumps changed (or ``force``), and re-materialise the schedule from the
    moment it takes over. Returns the new row, or None if nothing changed
    or there is nothing to air."""
    now = now or utcnow()
    row = _new_version(s, ch, reason=reason, actor=actor, now=now, force=force, reshuffle=reshuffle)
    if row is None:
        return None
    from .scheduler import record_version, truncate_from

    cut = _ms_to_dt(row.effective_at_ms)
    removed = truncate_from(s, ch, cut)
    # An entry spanning the takeover (e.g. one an admin overrode) ends there.
    for e in s.scalars(select(ScheduleEntry).where(ScheduleEntry.channel_id == ch.id, ScheduleEntry.start < cut,
                                                   ScheduleEntry.end > cut)).all():
        e.end = cut
    s.flush()
    added = extend(s, ch, now)
    record_version(s, ch, "lineup", cut, added, removed, actor=actor, note=f"lineup v{row.v} ({reason})")
    log.info("channel %s: published lineup v%d (%d items, from %s, start index %d)",
             ch.slug, row.v, len(row.items), cut, row.start_index)
    return row


def _new_version(s: Session, ch: Channel, *, reason: str, actor: str, now: datetime, force: bool,
                 reshuffle: bool) -> LineupVersion | None:
    """The version row only. It takes over at the first segment boundary at
    least ``GRACE_MS`` from now, carrying on with the programme that would
    have played next."""
    now_ms = dt_to_ms(now)
    rows = load_versions(s, ch.id)
    pool = manifest_items(s, ch)
    if not pool:
        return None
    block, bumps = block_config(ch), bump_decks(ch)
    ads = ad_config(s, ch)
    if ads:
        bumps["ads"] = ads
    eng = Engine(ch.slug, [Version.from_row(r) for r in rows])
    cur = eng.version_at(now_ms) if rows else None
    latest = rows[-1] if rows else None
    if latest is not None and not force:
        lv = Version.from_row(latest)
        was = {"channel": lv.channel_deck, "station": lv.station_deck, "next": lv.next_slide}
        if lv.ads:
            was["ads"] = lv.ads
        if _signature(lv.items, lv.block, was) == _signature(pool, block, bumps):
            return None
    v = (latest.v if latest else 0) + 1
    if latest is None and reason in ("pool_changed", "publish"):
        reason = "first"
    from .models import ChannelPack

    # A pack's positions are just the order things were found: shuffle those.
    curated = s.scalar(select(ChannelPack.id).where(ChannelPack.channel_id == ch.id)) is None
    if curated and ch.rules and not _hand_ordered(pool):
        # Fed by discovery rules: positions are only the order things were found.
        curated = False
    items = _order(ch, pool, None if (reshuffle or cur is None) else cur, v, positions=curated and not reshuffle,
                   salt=f"reshuffle:{v}" if reshuffle else "order")
    start_index = 0
    if cur is None:
        # First version: take over when whatever is on air now ends.
        from .scheduler import current_entry

        on_air = current_entry(s, ch.id, now)
        eff = dt_to_ms(on_air.end) if on_air is not None and on_air.kind != EntryKind.SLATE else (now_ms // 1000) * 1000
    else:
        eff, nxt_id = _takeover(eng, now_ms + GRACE_MS)
        ids = [d["id"] for d in items]
        old = [d["id"] for d in cur.items]
        if nxt_id is not None and nxt_id in old and not reshuffle:
            # Carry on with the next old programme still in the new order.
            i = old.index(nxt_id)
            start_index = next((ids.index(c) for c in old[i:] + old[:i] if c in ids), 0)
    for d in items:
        d.pop("pos", None)
        d.pop("cid", None)
    row = LineupVersion(channel_id=ch.id, v=v, items=items, epoch_ms=eff, effective_at_ms=eff,
                        start_index=start_index, block=block, bumps=bumps, reason=reason[:32], actor=actor[:64],
                        created_at=now)
    s.add(row)
    s.flush()
    return row


def _takeover(eng: Engine, t_ms: int) -> tuple[int, int | None]:
    """Where a new version takes over: the start of the first programme the
    old version would begin at or after ``t_ms`` (so the break before it
    still airs and the seam is invisible), and that programme's id."""
    for seg in eng.segments(t_ms, t_ms + 7 * 86_400_000):
        if seg.kind == "video" and seg.item and seg.start_ms >= t_ms:
            return seg.start_ms, seg.item["id"]
    seg = eng.at(t_ms)
    return (seg.end_ms if seg is not None and seg.start_ms < t_ms else t_ms), None


def roll_due(s: Session, ch: Channel, now: datetime) -> bool:
    rows = load_versions(s, ch.id)
    if not rows:
        return False
    cur = Engine(ch.slug, [Version.from_row(r) for r in rows]).version_at(dt_to_ms(now))
    return cur is not None and cur.v == rows[-1].v and now - _ms_to_dt(cur.epoch_ms) > ROLL_AFTER


def start(s: Session, ch: Channel, *, actor: str = "admin", now: datetime | None = None) -> LineupVersion | None:
    """Switch a channel into lineup mode: forget any versions from an earlier
    stint and publish v1, taking over when the programme on air now ends."""
    for r in load_versions(s, ch.id):
        s.delete(r)
    s.flush()
    return publish(s, ch, reason="start", actor=actor, now=now, force=True)


def rematerialise(s: Session, ch: Channel, now: datetime | None = None) -> int:
    """Rewrite upcoming entries from the current versions (after a change
    that only affects how the timeline is laid out, like sign-off hours).
    What is on air now is kept."""
    from .scheduler import current_entry, record_version, truncate_from

    now = now or utcnow()
    cur = current_entry(s, ch.id, now)
    cut = cur.end if cur is not None else now
    removed = truncate_from(s, ch, cut)
    added = extend(s, ch, now)
    record_version(s, ch, "rebuild", cut, added, removed, note="lineup re-laid (sign-off hours)")
    return added


def reset(s: Session, ch: Channel, *, actor: str = "admin", now: datetime | None = None) -> LineupVersion | None:
    """Start the lineup over: forget every version (upcoming entries go
    too; aired history stays for catch-up) and publish v1 from now."""
    from .scheduler import current_entry, truncate_from

    now = now or utcnow()
    for r in load_versions(s, ch.id):
        s.delete(r)
    s.flush()
    cur = current_entry(s, ch.id, now)
    if cur is not None:
        cur.end = max(cur.start, now)
    truncate_from(s, ch, now)
    row = publish(s, ch, reason="reset", actor=actor, now=now, force=True)
    if row is None:
        extend(s, ch, now)  # nothing to air: off-air slate until content arrives
    return row


# ------------------------------------------------------------ materialising


def _titles(s: Session, ids: set[int]) -> dict[int, MediaItem]:
    if not ids:
        return {}
    return {m.id: m for m in s.scalars(select(MediaItem).where(MediaItem.id.in_(ids))).all()}


def extend(s: Session, ch: Channel, now: datetime | None = None, horizon: datetime | None = None) -> int:
    """Write schedule entries for the lineup up to ``horizon``. Returns entries added."""
    from .config import settings
    from .scheduler import SLATE_MAX, floor_hour, last_entry

    now = now or utcnow()
    horizon = horizon or now + timedelta(days=settings.schedule_days)
    last = last_entry(s, ch.id)
    t = last.end if last is not None and last.end > now - timedelta(hours=6) else None
    rows = load_versions(s, ch.id)
    if not rows and _new_version(s, ch, reason="first", actor="system", now=now, force=True, reshuffle=False):
        rows = load_versions(s, ch.id)
    if not rows:
        # Nothing to air yet: an off-air slate, as for other channels.
        t = t or floor_hour(now)
        added = 0
        while t < horizon:
            end = min(t + SLATE_MAX, horizon)
            s.add(ScheduleEntry(channel_id=ch.id, start=t, end=end, kind=EntryKind.SLATE, title=f"{ch.name} — off air",
                                description="No approved, IPTV-eligible programmes are available for this channel.", state={}))
            t, added = end, added + 1
        s.flush()
        return added
    eng = Engine(ch.slug, [Version.from_row(r) for r in rows])
    if last is not None and last.kind == EntryKind.SLATE and last.end > now:
        # Off air until now: content arrived, so end the slate.
        last.end = max(last.start, now)
        t = last.end
    start = t or now
    from_ms, to_ms = dt_to_ms(start), dt_to_ms(horizon)
    if from_ms >= to_ms:
        return 0
    segs = list(eng.segments(from_ms, to_ms))
    items = _titles(s, {sg.item["id"] for sg in segs if sg.item} | {sg.next_item["id"] for sg in segs if sg.next_item})
    out: list[ScheduleEntry] = []
    for sg in segs:
        begin = max(sg.start_ms, from_ms) if t is not None else sg.start_ms
        if sg.end_ms - begin < 500:
            continue
        lead = (begin - sg.start_ms) / 1000  # joined part-way (only after a cut)
        e = to_entry(ch, sg, items, _ms_to_dt(begin), _ms_to_dt(sg.end_ms), lead)
        if e is not None:
            out.append(e)
    out = apply_live_windows(s, ch, out, now)
    out = apply_signoff(ch, out)
    for e in out:
        s.add(e)
    s.flush()
    return len(out)


_HM = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def signoff_windows(ch: Channel, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
    """The channel's nightly closedown windows (UTC) overlapping [start, end)."""
    cfg = ch.signoff or {}
    a, b = _HM.match(str(cfg.get("start") or "")), _HM.match(str(cfg.get("end") or ""))
    if not a or not b or cfg.get("start") == cfg.get("end"):
        return []
    from .config import settings
    from .scheduler import _to_utc_naive, to_local

    out = []
    day = to_local(start - timedelta(days=1)).date()
    last = to_local(end).date()
    while day <= last:
        ws = datetime.combine(day, datetime.min.time(), tzinfo=settings.timezone).replace(hour=int(a[1]), minute=int(a[2]))
        we = datetime.combine(day, datetime.min.time(), tzinfo=settings.timezone).replace(hour=int(b[1]), minute=int(b[2]))
        if we <= ws:
            we += timedelta(days=1)  # "23:30" to "06:00" runs past midnight
        ws, we = _to_utc_naive(ws), _to_utc_naive(we)
        if we > start and ws < end:
            out.append((ws, we))
        day += timedelta(days=1)
    return out


def apply_signoff(ch: Channel, entries: list[ScheduleEntry]) -> list[ScheduleEntry]:
    """Close the channel down overnight. The closedown begins when the
    programme running at the window's start ends (broadcasters close after
    the last show) and lasts until the first programme starting at or after
    the window's end, so it signs back on at a programme start. The
    lineup's clock keeps running underneath."""
    if not entries or not ch.signoff:
        return entries
    for ws, we in signoff_windows(ch, entries[0].start, entries[-1].end):
        spanning = next((e for e in entries if e.start < ws < e.end and e.kind == EntryKind.PROGRAMME), None)
        cut = spanning.end if spanning is not None else ws
        resume = next((e.start for e in entries if e.kind == EntryKind.PROGRAMME and e.start >= we), None)
        resume = resume or entries[-1].end
        if resume <= cut:
            continue
        kept = [e for e in entries if e.end <= cut or e.start >= resume]
        for e in entries:
            if e.start < cut < e.end and e not in kept:
                e.end = cut  # a break cut short by the closedown
                kept.append(e)
        from .scheduler import to_local

        back = to_local(resume)
        kept.append(ScheduleEntry(channel_id=ch.id, start=cut, end=resume, kind=EntryKind.BREAK,
                                  title=f"{ch.name} — closed down until {back:%H:%M}",
                                  description="The channel signs off overnight and comes back with the next programme.",
                                  state={"card": "signoff", "back": back.strftime("%H:%M")}))
        entries = sorted(kept, key=lambda e: e.start)
    return entries


DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
LIVE_DECIDE = timedelta(minutes=5)  # a window this close must be on air now to be kept


def _window_days(w: dict) -> set[int]:
    days = [str(d).lower()[:3] for d in (w.get("days") or [])]
    return {DAYS.index(d) for d in days if d in DAYS} or set(range(7))


def live_window_times(ch: Channel, start: datetime, end: datetime) -> list[tuple[datetime, datetime, dict]]:
    """The channel's weekly live windows (UTC) overlapping [start, end), with
    the window each came from. Times are local (``ATV_TIMEZONE``); a window
    ending at or before its start runs past midnight."""
    from .config import settings
    from .scheduler import _to_utc_naive, to_local

    out = []
    for w in ch.live_windows or []:
        if not isinstance(w, dict):
            continue
        a, b = _HM.match(str(w.get("start") or "")), _HM.match(str(w.get("end") or ""))
        if not a or not b or w.get("start") == w.get("end") or not w.get("item_id"):
            continue
        days = _window_days(w)
        day = to_local(start - timedelta(days=1)).date()
        last = to_local(end).date()
        while day <= last:
            if day.weekday() in days:
                base = datetime.combine(day, datetime.min.time(), tzinfo=settings.timezone)
                ws, we = base.replace(hour=int(a[1]), minute=int(a[2])), base.replace(hour=int(b[1]), minute=int(b[2]))
                if we <= ws:
                    we += timedelta(days=1)
                ws, we = _to_utc_naive(ws), _to_utc_naive(we)
                if we > start and ws < end:
                    out.append((ws, we, w))
            day += timedelta(days=1)
    return sorted(out, key=lambda x: x[0])


def live_source(item: MediaItem | None, on_air: bool = False):
    """The authorised live source of an approved live item, or None. With
    ``on_air`` it must also be broadcasting now (healthy and eligible)."""
    from .catalogue import source_is_iptv_ok, youtube_stream_allowed
    from .enums import ReviewStatus, RightsStatus

    if item is None or item.review_status != ReviewStatus.APPROVED:
        return None
    for ps in sorted(item.playback_sources, key=lambda p: (p.priority, p.id or 0)):
        if not ps.live or ps.rights_status != RightsStatus.AUTHORISED or not youtube_stream_allowed(ps):
            continue
        if on_air and not source_is_iptv_ok(ps):
            continue
        return ps
    return None


def apply_live_windows(s: Session, ch: Channel, entries: list[ScheduleEntry], now: datetime | None = None) -> list[ScheduleEntry]:
    """Hand the channel to a live stream during its weekly live windows.

    Like the closedown: the live stream starts when the programme running
    at the window's start ends, and runs until the first programme
    starting at or after the window's end, so the lineup picks up at a
    programme start; its clock keeps running underneath. Windows ahead are
    planned (and listed in the guide); one that is starting or under way is
    kept only while the stream is actually broadcasting, so a channel that
    isn't live is skipped and the lineup carries on. Playback failover
    (the stream fails, its source is marked offline, the schedule is
    rebuilt) and the live check (``jobs.live_tick``) re-lay the window when
    that changes."""
    if not entries or not ch.live_windows:
        return entries
    now = now or utcnow()
    for ws, we, w in live_window_times(ch, entries[0].start, entries[-1].end):
        item = s.get(MediaItem, int(w["item_id"]))
        ps = live_source(item, on_air=ws <= now + LIVE_DECIDE)
        if ps is None:
            continue
        spanning = next((e for e in entries if e.start < ws < e.end), None)
        if spanning is not None and spanning.kind == EntryKind.PROGRAMME:
            cut = spanning.end
        elif spanning is not None and spanning.start >= max(entries[0].start, now):
            # A bump or card is on: go live where it starts, straight after the
            # programme (its "next" would announce a programme that won't air).
            cut = spanning.start
        else:
            cut = max(ws, entries[0].start)
        resume = next((e.start for e in entries if e.kind == EntryKind.PROGRAMME and e.start >= we), None)
        resume = resume or entries[-1].end
        if resume <= cut or cut >= we:
            continue
        kept = [e for e in entries if e.end <= cut or e.start >= resume]
        for e in entries:
            if e.start < cut < e.end and e not in kept:
                e.end = cut  # a break cut short by the live window
                kept.append(e)
        title = str(w.get("title") or "").strip()[:200] or item.title
        kept.append(ScheduleEntry(channel_id=ch.id, start=cut, end=resume, kind=EntryKind.PROGRAMME, media_item_id=item.id,
                                  playback_source_id=ps.id, title=title, description=item.description,
                                  state={"live_window": True}))
        entries = sorted(kept, key=lambda e: e.start)
    return entries


def windows_for_item(s: Session, item_id: int) -> list[Channel]:
    """Lineup channels with a live window on this item."""
    from .enums import ScheduleMode

    chans = s.scalars(select(Channel).where(Channel.mode == ScheduleMode.LINEUP, Channel.enabled.is_(True),
                                            Channel.live_windows.is_not(None))).all()
    return [c for c in chans if any(isinstance(w, dict) and str(w.get("item_id")) == str(item_id) for w in c.live_windows or [])]


def to_entry(ch: Channel, sg: Segment, items: dict[int, MediaItem], start: datetime, end: datetime,
             lead: float = 0.0) -> ScheduleEntry | None:
    ref = {"v": sg.v, "k": sg.cycle, "i": sg.index}
    if sg.kind in ("video", "ad"):
        it = sg.item or {}
        mi = items.get(it.get("id"))
        if mi is None:
            return None
        state = {"lineup": ref, "in_s": round(float(it.get("in_s", 0)) + lead, 3)}
        if sg.kind == "ad":
            state["ad"] = True
            return ScheduleEntry(channel_id=ch.id, start=start, end=end, kind=EntryKind.FILLER, media_item_id=mi.id,
                                 playback_source_id=it.get("source_id"), title=f"Commercial break: {mi.title}"[:512],
                                 description=None, state=state)
        # The show and episode the lineup read from titles and playlists, for
        # the guide (catalogue series/episodes are read from the item itself).
        for k in ("series", "season", "episode"):
            if it.get(k) is not None:
                state[k] = it[k]
        return ScheduleEntry(channel_id=ch.id, start=start, end=end, kind=EntryKind.PROGRAMME, media_item_id=mi.id,
                             playback_source_id=it.get("source_id"), title=mi.title, description=mi.description, state=state)
    nxt = items.get((sg.next_item or {}).get("id"))
    coming = f"Coming up: {nxt.title}" if nxt is not None else f"{ch.name}"
    if sg.kind == "up-next":
        return ScheduleEntry(channel_id=ch.id, start=start, end=end, kind=EntryKind.BREAK, title=coming,
                             state={"lineup": ref, "card": "up-next", "lead": lead})
    cb, sb = sg.channel_bump or {}, sg.station_bump or {}
    if sg.kind in ("bump-open", "bump-close"):
        first, _, rest, _ = split_layout(cb, sb, sg.closing)
        half = "open" if sg.kind == "bump-open" else "close"
        slides = first if half == "open" else rest
        return ScheduleEntry(channel_id=ch.id, start=start, end=end, kind=EntryKind.BREAK, title=coming,
                             description=" / ".join(x[0] for x in slides)[:1000] or None,
                             state={"lineup": ref, "card": "bump", "half": half, "lead": lead,
                                    "bump": [cb.get("id"), sb.get("id")],
                                    "slides": [[t_, round(a, 3), round(b, 3), part] for t_, a, b, part in slides]})
    text = " / ".join(x["text"] for x in cb.get("slides", []) + sb.get("slides", []))
    return ScheduleEntry(channel_id=ch.id, start=start, end=end, kind=EntryKind.BREAK, title=coming,
                         description=text[:1000] or None,
                         state={"lineup": ref, "card": "bump", "lead": lead, "bump": [cb.get("id"), sb.get("id")],
                                "slides": [[t_, round(a, 3), round(b, 3), part] for t_, a, b, part in bump_layout(cb, sb, sg.closing)]})


def in_point(e: ScheduleEntry) -> float:
    """Seconds into the media (or, for a card, into the card) where this
    entry starts: a programme's in-point, or how far into a break an entry
    cut part-way through begins."""
    st = e.state or {}
    try:
        return max(0.0, float(st.get("in_s") or st.get("lead") or 0.0))
    except (TypeError, ValueError):
        return 0.0


# ----------------------------------------------------------------- exports


def manifest_json(s: Session, ch: Channel, row: LineupVersion) -> dict:
    """A version as published JSON: enough for any client to compute the
    timeline itself, with each programme's direct source and our streams."""
    from .models import PlaybackSource

    ids = {d["id"] for d in row.items}
    media = _titles(s, ids)
    srcs = {p.id: p for p in s.scalars(select(PlaybackSource).where(PlaybackSource.media_item_id.in_(ids))).all()} if ids else {}
    items = []
    for d in row.items:
        mi = media.get(d["id"])
        if mi is None:
            continue
        ps = srcs.get(d.get("source_id"))
        out = {"id": mi.source.external_id if mi.source else str(mi.id), "item": mi.id,
               "provider": mi.source.provider if mi.source else None, "title": d.get("title") or mi.title,
               "duration": d["duration"]}
        for k in ("in_s", "out_s", "year"):
            if d.get(k) is not None:
                out[{"in_s": "inS", "out_s": "outS"}.get(k, k)] = d[k]
        if ps is not None and ps.url and ps.playback_type == "direct_url":
            out["url"] = ps.url
        if mi.source is not None and mi.source.provider == "youtube":
            out["youtube"] = mi.source.external_id
        items.append(out)
    return {"engine": ENGINE, "channel": ch.slug, "version": row.v, "epochMs": row.epoch_ms,
            "effectiveAtMs": row.effective_at_ms, "startIndex": row.start_index, "block": row.block,
            "items": items, "bumps": row.bumps or {}, "reason": row.reason,
            "createdAt": row.created_at.isoformat() + "Z" if row.created_at else None}


def version_summary(row: LineupVersion, slug: str) -> dict:
    return {"v": row.v, "manifest": f"manifests/{slug}/v{row.v}.json", "epochMs": row.epoch_ms,
            "effectiveAtMs": row.effective_at_ms, "startIndex": row.start_index, "items": len(row.items or []),
            "videoSeconds": sum(int(d.get("duration", 0)) for d in row.items or []), "reason": row.reason,
            "actor": row.actor, "createdAt": row.created_at.isoformat() + "Z" if row.created_at else None}
