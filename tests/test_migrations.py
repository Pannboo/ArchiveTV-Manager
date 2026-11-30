"""Upgrading a database full of data must keep the data.

SQLite rebuilds tables for some schema changes; with foreign keys enforced
the old table's DROP would cascade into every table pointing at it. This
runs the real migration path (db.migrate, foreign keys on, as the app
does) over a populated database from the oldest supported revision."""

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event, text

from archivetv import db

NOW = "2026-11-01 00:00:00"
COUNTS = {
    "channels": "select count(*) from channels",
    "rule_channels": "select count(*) from rule_channels",
    "sources_found_by_rule": "select count(*) from media_sources where discovered_by_rule_id is not null",
    "channel_items": "select count(*) from channel_items",
    "schedule_entries": "select count(*) from schedule_entries",
    "media_items": "select count(*) from media_items",
    "playback_sources": "select count(*) from playback_sources",
}


def _engine(path):
    eng = create_engine(f"sqlite:///{path}")

    @event.listens_for(eng, "connect")
    def _fk(dbapi_conn, _):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")  # as the app's engine does

    return eng


def _insert(c, table, **kw):
    info = c.execute(text(f"pragma table_info({table})")).all()
    have = {r[1] for r in info}
    kw = {k: v for k, v in kw.items() if k in have}
    for _, name, typ, notnull, dflt, pk in info:
        if notnull and dflt is None and not pk and name not in kw:
            t = (typ or "").upper()
            kw[name] = 0 if any(x in t for x in ("INT", "BOOL", "FLOAT")) else (NOW if "DATE" in t else ("{}" if "JSON" in t else ""))
    c.execute(text(f"insert into {table} ({','.join(kw)}) values ({','.join(':' + k for k in kw)})"), kw)


def _counts(eng):
    with eng.connect() as c:
        return {k: c.execute(text(q)).scalar() for k, q in COUNTS.items()}


def test_upgrading_a_populated_database_keeps_everything(tmp_path):
    eng = _engine(tmp_path / "old.sqlite3")
    cfg = Config()
    cfg.set_main_option("script_location", "archivetv:migrations")
    with eng.begin() as c:
        cfg.attributes["connection"] = c
        command.upgrade(cfg, "0005")
    with eng.begin() as c:
        _insert(c, "channels", id=1, slug="c", tvg_id="c.a", name="C", group_title="g", enabled=1, mode="shuffle", seed="s",
                playback_format="auto", created_at=NOW)
        _insert(c, "channels", id=2, slug="d", tvg_id="d.a", name="D", group_title="g", enabled=1, mode="shuffle", seed="s",
                playback_format="auto", created_at=NOW)
        _insert(c, "discovery_rules", id=1, name="r", provider="archive", kind="search", query="q", params="{}", created_at=NOW)
        _insert(c, "rule_channels", rule_id=1, channel_id=1)
        _insert(c, "rule_channels", rule_id=1, channel_id=2)
        for i in (1, 2, 3):
            _insert(c, "media_sources", id=i, provider="archive", external_id=f"x/{i}", discovered_by_rule_id=1, raw="{}", created_at=NOW)
            _insert(c, "media_items", id=i, source_id=i, title=f"T{i}", title_key=f"t{i}", review_status="APPROVED", tags="[]",
                    categories="[]", restrictions="{}", flags="[]", created_at=NOW, updated_at=NOW)
            _insert(c, "playback_sources", id=i, media_item_id=i, playback_type="direct_url", url=f"https://archive.org/download/x/{i}.mp4",
                    rights_status="AUTHORISED", eligibility="IPTV_READY", created_at=NOW)
            _insert(c, "channel_items", id=i, channel_id=1, media_item_id=i, role="programme", position=i)
            _insert(c, "schedule_entries", id=i, channel_id=1, start=NOW, end=NOW, kind="programme", media_item_id=i, title=f"T{i}",
                    state="{}", created_at=NOW)
    before = _counts(eng)
    assert before == {"channels": 2, "rule_channels": 2, "sources_found_by_rule": 3, "channel_items": 3, "schedule_entries": 3,
                      "media_items": 3, "playback_sources": 3}
    db.migrate(eng)  # the real path, to head
    assert _counts(eng) == before
    with eng.connect() as c:
        assert c.execute(text("PRAGMA foreign_keys")).scalar() == 1  # back on afterwards
        assert c.execute(text("PRAGMA foreign_key_check")).all() == []
