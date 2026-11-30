"""Channel lifecycle: delete and recreate.

* Deleting a channel removes it, its schedule and its lineup versions. A
  channel made by a pack takes the pack (and its discovery rules) with it,
  so the starter can be installed again. Catalogue items are never touched.
* Recreating starts a channel over without losing it: a new seed, the
  upcoming schedule (and every lineup version) discarded, and a fresh
  timeline from now. Aired history stays for catch-up. ``clear_items``
  also empties the running order: a pack channel keeps only what its own
  rules found and refills from them; any other channel is left empty for
  new content.
"""

from __future__ import annotations

import asyncio
import logging
import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from .catalogue import _audit as audit_item
from .db import session_scope, utcnow
from .enums import ScheduleMode
from .models import Channel, ChannelPack, MediaSource
from .scheduler import current_entry, extend, record_version, truncate_from

log = logging.getLogger(__name__)


class ChannelError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def _pack_for(s: Session, ch: Channel) -> ChannelPack | None:
    return s.scalar(select(ChannelPack).where(ChannelPack.channel_id == ch.id))


async def _stop_stream(channel_id: int) -> None:
    from .stream import manager

    st = manager.streams.get(channel_id)
    if st is not None:
        await st.stop()


async def delete_channel(channel_id: int, confirm: str, *, actor: str = "admin") -> dict:
    with session_scope() as s:
        ch = s.get(Channel, channel_id)
        if ch is None:
            raise ChannelError(404, "unknown channel")
        if confirm != ch.slug:
            raise ChannelError(400, "confirm must equal the channel slug")
    await _stop_stream(channel_id)
    with session_scope() as s:
        ch = s.get(Channel, channel_id)
        pack = _pack_for(s, ch)
        removed_pack = None
        if pack is not None:
            from . import packs

            removed_pack = pack.key
            packs.uninstall(s, pack, actor=actor)
        slug = ch.slug
        audit_item(s, None, "channel_delete", note=f"{slug}" + (f" (pack {removed_pack} uninstalled)" if removed_pack else ""),
                   actor=actor)
        s.delete(ch)
    return {"deleted": channel_id, "slug": slug, "pack_uninstalled": removed_pack}


def _clear_items(s: Session, ch: Channel, pack: ChannelPack | None) -> int:
    """Empty the running order. A pack channel keeps what its rules found."""
    keep: set[int] = set()
    if pack is not None and pack.rules:
        rule_ids = [r.id for r in pack.rules]
        found = select(MediaSource.id).where(MediaSource.discovered_by_rule_id.in_(rule_ids))
        from .models import MediaItem

        keep = set(s.scalars(select(MediaItem.id).where(MediaItem.source_id.in_(found))).all())
    gone = [ci for ci in ch.items if ci.media_item_id not in keep]
    for ci in gone:
        s.delete(ci)
    s.flush()
    return len(gone)


def recreate(s: Session, ch: Channel, *, clear_items: bool = False, actor: str = "admin") -> dict:
    """Start the channel over from now (see module docstring)."""
    now = utcnow()
    pack = _pack_for(s, ch)
    ch.seed = secrets.token_hex(4)
    cleared = _clear_items(s, ch, pack) if clear_items else 0
    s.expire(ch, ["items"])
    cur = current_entry(s, ch.id, now)
    if cur is not None:
        cur.end = max(cur.start, now)
    removed = truncate_from(s, ch, now)
    version = None
    if ch.mode == ScheduleMode.LINEUP:
        from . import lineup

        row = lineup.reset(s, ch, actor=actor, now=now)
        version = row.v if row else None
        added = 0
    else:
        added = extend(s, ch, now)
    record_version(s, ch, "recreate", now, added, removed, actor=actor,
                   note="channel started over" + (f", {cleared} items cleared" if cleared else ""))
    if pack is not None:
        pack.enabled = True
        pack.last_fill_at = None  # refill straight away
        pack.last_error = None
    audit_item(s, None, "channel_recreate", note=f"{ch.slug}: new seed {ch.seed}, cleared {cleared}", actor=actor)
    return {"channel_id": ch.id, "slug": ch.slug, "seed": ch.seed, "items_cleared": cleared,
            "entries_removed": removed, "lineup_version": version, "pack_id": pack.id if pack else None}


async def recreate_channel(channel_id: int, confirm: str, *, clear_items: bool = False, actor: str = "admin") -> dict:
    with session_scope() as s:
        ch = s.get(Channel, channel_id)
        if ch is None:
            raise ChannelError(404, "unknown channel")
        if confirm != ch.slug:
            raise ChannelError(400, "confirm must equal the channel slug")
    await _stop_stream(channel_id)  # viewers reconnect straight onto the new timeline
    with session_scope() as s:
        out = recreate(s, s.get(Channel, channel_id), clear_items=clear_items, actor=actor)
    if out["pack_id"]:
        from . import packs

        async def refill() -> None:
            try:
                await packs.fill_pack(out["pack_id"], force=True)
            except Exception:  # noqa: BLE001 - the regular fill job retries
                log.exception("refill after recreating %s failed", out["slug"])

        asyncio.get_running_loop().create_task(refill())
        out["refilling"] = True
    return out

