"""Discovery engine: run provider searches, normalise into the catalogue,
detect duplicates, validate technically, and queue for manual review.

Nothing here ever approves content or authorises rights.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

import httpx
from sqlalchemy import func, select

from .catalogue import IPTV_TYPES, is_known, title_key, upsert_record
from .config import settings
from .db import session_scope, utcnow
from .enums import Eligibility, PlaybackType, ReviewStatus, RuleKind
from .models import AppSetting, AuditLog, DiscoveryRule, MediaItem, MediaSource, PlaybackSource
from .providers import MediaRecord, ProviderError, QuotaExhausted, get_provider
from .quota import record_error, record_success
from .validator import validate_source

log = logging.getLogger(__name__)
BATCH = 6  # finds validated and applied together


@dataclass
class DiscoveryResult:
    found: int = 0
    new: int = 0
    skipped_known: int = 0
    filtered: int = 0
    errors: list[str] = field(default_factory=list)
    new_item_ids: list[int] = field(default_factory=list)
    auto_aired: int = 0  # put on air by a channel pack's policy


def _csv(v: Any) -> list[str]:
    if not v:
        return []
    if isinstance(v, list):
        return [str(x).strip().lower() for x in v if str(x).strip()]
    return [x.strip().lower() for x in str(v).split(",") if x.strip()]


def apply_preferences(rec: MediaRecord, params: dict[str, Any]) -> None:
    """Re-rank a record's IPTV-capable files by the rule's preferred formats
    (ordered keywords matched against format/label/container) and preferred
    resolution (closest height first). Validation and playback both pick the
    lowest priority, so this decides which file is probed and aired."""
    formats = _csv(params.get("preferred_formats"))
    try:
        target = int(params.get("preferred_height") or 0)
    except (TypeError, ValueError):
        target = 0
    if not formats and not target:
        return
    for opt in rec.playback:
        if not opt.iptv_capable:
            continue
        text = f"{opt.label or ''} {opt.container or ''}".lower()
        rank = next((i for i, f in enumerate(formats) if f in text), None)
        prio = opt.priority
        if formats:
            # Rank steps (100) outweigh provider base priorities (< 100).
            prio += -1000 + 100 * rank if rank is not None else 1000
        if target and opt.height:
            prio += min(abs(opt.height - target) // 60, 30)
        opt.priority = prio


def passes_filters(rec: MediaRecord, params: dict[str, Any]) -> tuple[bool, str | None]:
    """Provider-agnostic post-filters applied to every discovered record."""
    p = params or {}
    if p.get("min_duration") and rec.duration and rec.duration < float(p["min_duration"]):
        return False, "shorter than minimum duration"
    if p.get("max_duration") and rec.duration and rec.duration > float(p["max_duration"]):
        return False, "longer than maximum duration"
    text = f"{rec.title}\n{rec.description or ''}".lower()
    for kw in _csv(p.get("excluded_keywords")):
        if kw in text:
            return False, f"excluded keyword '{kw}'"
    creators = {x for x in (rec.creator, rec.creator_id) if x}
    excluded = set(_csv(p.get("excluded_channels")) + _csv(p.get("excluded_creators")))
    if excluded and {c.lower() for c in creators} & excluded:
        return False, "excluded channel/creator"
    if rec.publication_date:
        d = rec.publication_date[:10]
        if p.get("published_after") and len(d) >= 4 and d < str(p["published_after"])[: len(d)]:
            return False, "published before range"
        if p.get("published_before") and len(d) >= 4 and d > str(p["published_before"])[: len(d)]:
            return False, "published after range"
    wanted = _csv(p.get("categories"))
    if wanted and rec.provider == "youtube":
        have = {c.lower() for c in rec.categories} | {str(rec.raw.get("category_id", "")).lower()}
        if not have & set(wanted):
            return False, "category not wanted"
    return True, None


async def run_query(
    provider_name: str,
    kind: str,
    query: str | None,
    params: dict[str, Any] | None = None,
    max_results: int = 50,
    rule_id: int | None = None,
    interactive: bool = False,
    preset: list[MediaRecord] | None = None,
) -> DiscoveryResult:
    """Search (or take ``preset`` stubs, e.g. video ids from a channel's RSS
    feed), then expand, filter, catalogue, validate and queue for review."""
    provider = get_provider(provider_name)
    res = DiscoveryResult()
    params = params or {}
    if hasattr(provider, "use_reserve"):
        provider.use_reserve = interactive
    try:
        stubs = preset if preset is not None else await provider.search(query, params, kind, max_results)
        res.found = len(stubs)
        with session_scope() as s:
            fresh = [st for st in stubs if not is_known(s, st.provider, st.external_id)]
        res.skipped_known = len(stubs) - len(fresh)
        records = await provider.expand(fresh) if fresh else []
        record_success(provider_name)
    except QuotaExhausted as e:
        record_error(provider_name, str(e))
        res.errors.append(str(e))
        return res
    except (ProviderError, httpx.HTTPError) as e:
        record_error(provider_name, str(e))
        res.errors.append(str(e))
        return res

    to_validate: list[int] = []
    pack_rule = False
    with session_scope() as s:
        rule = s.get(DiscoveryRule, rule_id) if rule_id else None
        pack_rule = bool(rule and rule.pack_id)
        for rec in records:
            ok, why = passes_filters(rec, params)
            if not ok:
                res.filtered += 1
                continue
            apply_preferences(rec, params)
            item, created = upsert_record(s, rec, rule)
            if created:
                res.new += 1
                s.flush()
                res.new_item_ids.append(item.id)
                if item.review_status == ReviewStatus.DISCOVERED:
                    if params.get("skip_validation"):
                        # Unprobed sources stay UNVERIFIED, so they cannot be
                        # scheduled until validated from the item page.
                        item.review_status = ReviewStatus.PENDING_REVIEW
                    else:
                        item.review_status = ReviewStatus.VALIDATING
                        to_validate.append(item.id)
    # Validate in small batches and apply each batch straight away, so the
    # first finds can air within a minute instead of after the whole page.
    checking = set(to_validate)
    for i in range(0, len(res.new_item_ids), BATCH):
        batch = res.new_item_ids[i:i + BATCH]
        await validate_items([x for x in batch if x in checking])
        if settings.ai_enrich:
            # Clean titles, tag and classify before anyone (or any pack) looks at them.
            from . import ai

            if ai.available():
                await ai.enrich_items(batch)
        if pack_rule and rule_id is not None:
            # A channel pack's rule: apply the pack's policy (auto-air or review queue).
            from .packs import after_validation

            done = await after_validation(rule_id, batch)
            res.auto_aired += done.get("aired", 0)
            if done.get("aired"):
                _wake_off_air_channels(rule_id)
    if pack_rule and rule_id is not None:
        if provider_name == "youtube" and kind == "search":
            # The channels behind these finds become suggestions to curate.
            from .ytfollow import note_search_finds

            await note_search_finds(rule_id, res.new_item_ids)
    waiting = res.new - res.auto_aired
    if waiting > 0:
        await notify(f"ArchiveTV: {waiting} new {provider.label} item(s) awaiting review")
    return res


def _wake_off_air_channels(rule_id: int) -> None:
    """A channel showing its off-air slate goes on air as soon as finds are
    approved (others pick them up on the next schedule pass)."""
    from .enums import EntryKind
    from .scheduler import current_entry, maintain

    with session_scope() as s:
        rule = s.get(DiscoveryRule, rule_id)
        for ch in rule.channels if rule else []:
            cur = current_entry(s, ch.id)
            if ch.enabled and (cur is None or cur.kind == EntryKind.SLATE):
                maintain(s, ch)


async def run_ids(provider_name: str, ids: list[str], params: dict[str, Any] | None = None,
                  rule_id: int | None = None) -> DiscoveryResult:
    """Catalogue specific videos (e.g. new uploads seen in a followed
    channel's RSS feed) through the normal discovery pipeline."""
    stubs = [MediaRecord(provider=provider_name, external_id=i, title=i) for i in ids]
    return await run_query(provider_name, RuleKind.VIDEO, None, params, len(ids), rule_id=rule_id, preset=stubs)


async def import_youtube_live(url: str) -> DiscoveryResult:
    """Catalogue a YouTube channel's live address (``…/@handle/live``) as a
    live item. It follows whatever the channel is broadcasting now, so a
    recurring stream with a new video id each time keeps working. Needs YouTube
    (ATV_YOUTUBE_STREAMING); it still needs approval and authorised rights."""
    from . import ytstream

    res = DiscoveryResult()
    live_url = ytstream.channel_live_url(url)
    if not live_url:
        res.errors.append("not a YouTube channel /live address")
        return res
    if not settings.youtube_streaming:
        res.errors.append("YouTube streaming is switched off (ATV_YOUTUBE_STREAMING)")
        return res
    who = live_url.split("youtube.com/", 1)[1].rsplit("/live", 1)[0]
    ext = f"live:{who}"
    res.found = 1
    with session_scope() as s:
        if is_known(s, "youtube", ext):
            res.skipped_known = 1
            return res
        name = who if who.startswith("@") else who.split("/", 1)[-1]
        item = MediaItem(
            source=MediaSource(provider="youtube", external_id=ext, original_url=live_url, creator=name,
                               availability_status="available"),
            title=f"{name} — YouTube live", title_key=title_key(f"{name} youtube live"), review_status=ReviewStatus.VALIDATING,
            tags=["live"], artwork_in_epg=False,
            flags=["Live stream from a YouTube channel's /live address: airs whenever the channel is live",
                   "YouTube stream: only authorise rights for streams you may rebroadcast"],
        )
        item.playback_sources.append(PlaybackSource(
            playback_type=PlaybackType.YOUTUBE_STREAM, url=live_url, label="YouTube live (channel)",
            live=True, priority=500, eligibility=Eligibility.UNVERIFIED))
        s.add(item)
        s.flush()
        res.new = 1
        res.new_item_ids.append(item.id)
    await validate_items(res.new_item_ids)
    return res


async def validate_items(item_ids: list[int], concurrency: int = 3) -> None:
    """Probe each item's preferred IPTV-capable source, then queue it for review."""
    sem = asyncio.Semaphore(concurrency)

    async def one(item_id: int) -> None:
        async with sem:
            with session_scope() as s:
                item = s.get(MediaItem, item_id)
                if item is None:
                    return
                candidates = [p for p in item.playback_sources if p.playback_type in IPTV_TYPES and p.eligibility != "UNAVAILABLE"]
                ps = min(candidates, key=lambda p: p.priority) if candidates else None
                for p in item.playback_sources:
                    if p.playback_type not in IPTV_TYPES:
                        await validate_source(p)
            # Probe outside the write transaction.
            if ps is not None:
                await validate_source(ps)
                with session_scope() as s:
                    s.merge(ps)
            with session_scope() as s:
                item = s.get(MediaItem, item_id)
                if item and item.review_status in (ReviewStatus.DISCOVERED, ReviewStatus.VALIDATING):
                    item.review_status = ReviewStatus.PENDING_REVIEW

    await asyncio.gather(*(one(i) for i in item_ids))


async def run_rule(rule_id: int, interactive: bool = False) -> DiscoveryResult:
    with session_scope() as s:
        rule = s.get(DiscoveryRule, rule_id)
        if rule is None:
            raise ValueError("rule not found")
        provider, kind, query, params, maxr = rule.provider, rule.kind, rule.query, dict(rule.params or {}), rule.max_results
        rule.last_status = "running"
        preset = None
        if params.get("pinned"):
            # A pack's pinned tapes: fetch only the ones not catalogued yet.
            preset = [MediaRecord(provider=provider, external_id=str(i), title=str(i)) for i in params["pinned"]
                      if not is_known(s, provider, str(i))]
    if preset is not None and not preset:
        res = DiscoveryResult()
    else:
        res = await run_query(provider, kind, query, params, maxr, rule_id=rule_id, interactive=interactive, preset=preset)
    with session_scope() as s:
        rule = s.get(DiscoveryRule, rule_id)
        if rule:
            rule.last_run_at = utcnow()
            rule.last_new_count = res.new
            rule.last_status = "error" if res.errors else "ok"
            rule.last_error = "; ".join(res.errors)[:2000] or None
    return res


def due_rules() -> list[int]:
    now = utcnow()
    with session_scope() as s:
        # Channel-pack rules are run by the pack's fill job (packs.fill_tick).
        rules = s.scalars(select(DiscoveryRule).where(DiscoveryRule.enabled.is_(True), DiscoveryRule.pack_id.is_(None))).all()
        return [
            r.id
            for r in rules
            if r.last_run_at is None or r.last_run_at + timedelta(minutes=max(5, r.scan_interval_minutes)) <= now
        ]


async def refresh_stale(provider_name: str, older_than_days: int, limit: int = 200) -> int:
    """Re-fetch provider metadata for items not checked recently (e.g. YouTube's
    requirement to keep stored API data fresh)."""
    cutoff = utcnow() - timedelta(days=older_than_days)
    with session_scope() as s:
        rows = s.scalars(
            select(MediaSource)
            .where(MediaSource.provider == provider_name, (MediaSource.last_checked_at.is_(None)) | (MediaSource.last_checked_at < cutoff))
            .limit(limit)
        ).all()
        stubs = [MediaRecord(provider=provider_name, external_id=r.external_id, title=r.external_id) for r in rows]
    if not stubs:
        return 0
    provider = get_provider(provider_name)
    try:
        records = await provider.expand(stubs)
        record_success(provider_name)
    except (ProviderError, httpx.HTTPError) as e:
        record_error(provider_name, str(e))
        return 0
    with session_scope() as s:
        for rec in records:
            upsert_record(s, rec)
    return len(records)


async def refresh_item(item_id: int) -> bool:
    with session_scope() as s:
        item = s.get(MediaItem, item_id)
        if not item:
            return False
        provider_name, ext = item.source.provider, item.source.external_id
    if provider_name not in ("archive", "youtube"):
        return False
    provider = get_provider(provider_name)
    if hasattr(provider, "use_reserve"):
        provider.use_reserve = True
    rec = await provider.get_metadata(ext)
    if rec is None:
        return False
    with session_scope() as s:
        upsert_record(s, rec)
    return True


REGROUP_KEY = "_archive_regrouped"
REGROUP_VERSION = "3"  # bump when Archive file grouping, titles or duplicate keys change


async def regroup_archive() -> dict:
    """Re-read Archive items that were split into several catalogue items
    (one per encoding) and fold the copies together (catalogue.merge_split_copies).
    Only records already in the catalogue are touched; nothing new is added."""
    with session_scope() as s:
        parents = s.scalars(
            select(MediaSource.parent_external_id)
            .where(MediaSource.provider == "archive", MediaSource.parent_external_id.is_not(None))
            .group_by(MediaSource.parent_external_id)
            .having(func.count() > 1)
        ).all()
        before = s.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "merged_duplicate"))
    provider = get_provider("archive")
    checked = 0
    for parent in parents:
        try:
            recs = await provider.get_item_records(parent)
        except ProviderError as e:
            log.warning("regroup %s: %s", parent, e)
            continue
        checked += 1
        with session_scope() as s:
            known = s.scalars(select(MediaSource).where(MediaSource.provider == "archive", MediaSource.parent_external_id == parent)).all()
            ids = {src.external_id for src in known}
            files = {f for src in known for f in (src.raw or {}).get("files") or []}
            for rec in recs:
                if rec.external_id in ids or files & set((rec.raw or {}).get("files") or []):
                    upsert_record(s, rec)
    from .catalogue import rekey_duplicates

    with session_scope() as s:
        dups = rekey_duplicates(s)  # titles may have changed: re-key and flag duplicates across uploads
    with session_scope() as s:
        after = s.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "merged_duplicate"))
        row = s.get(AppSetting, REGROUP_KEY) or AppSetting(key=REGROUP_KEY, value="")
        row.value = REGROUP_VERSION
        s.add(row)
    log.info("regrouped %d Archive items, merged %d duplicate copies, flagged %d duplicates across uploads "
             "(%d taken off pack channels)", checked, after - before, dups["flagged"], dups["removed_from_channels"])
    return {"checked": checked, "merged": after - before, **dups}


def regroup_due() -> bool:
    with session_scope() as s:
        row = s.get(AppSetting, REGROUP_KEY)
        return not row or row.value != REGROUP_VERSION


async def notify(message: str) -> None:
    url = settings.notify_webhook_url
    if not url:
        return
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            # Works with ntfy (plain body), Discord/Slack-style JSON receivers
            # accept {"content"}/{"text"}.
            await c.post(url, json={"text": message, "content": message})
    except httpx.HTTPError as e:
        log.warning("notification webhook failed: %s", e)
