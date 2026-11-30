"""Titles fit for a guide and an on-screen card (catalogue.tidy_title)."""

from datetime import timedelta

import pytest

from archivetv import lineup
from archivetv.catalogue import tidy_catalogue_titles, tidy_title, upsert_record
from archivetv.providers.base import MediaRecord
from archivetv.scheduler import maintain
from tests.test_lineup import lineup_channel
from tests.test_scheduler import NOW, entries


@pytest.mark.parametrize("raw, creator, want", [
    ("Magnetic Telescope, The", None, "The Magnetic Telescope"),
    ("Superman: Magnetic Telescope, The (1942)", None, "Superman: The Magnetic Telescope (1942)"),
    ("Grande Illusion, La", None, "La Grande Illusion"),
    ("Atalante, L'", None, "L'Atalante"),
    ("POPEYE THE SAILOR - ALI BABA (1937) [HD]", None, "Popeye the Sailor - Ali Baba (1937)"),
    ("Betty Boop - Minnie the Moocher | Full Episode", None, "Betty Boop - Minnie the Moocher"),
    ("Popeye Meets Sindbad (1936) | Classic Cartoons", "Classic Cartoons", "Popeye Meets Sindbad (1936)"),
    ("Betty_Boop_A_Song_a_Day_1936", None, "Betty Boop A Song a Day (1936)"),
    ("The Three Stooges - Disorder in the Court (HD, 1080p)", None, "The Three Stooges - Disorder in the Court"),
    ("Night of the Living Dead (1968) Full Movie", None, "Night of the Living Dead (1968)"),
    ("BONANZA S01E01 A ROSE FOR LOTTA", None, "Bonanza S01E01 A Rose for Lotta"),
    ("ROCKY II", None, "Rocky II"),
    ("THE 1930s IN COLOR", None, "The 1930s in Color"),
    ("FLASH GORDON (1936) - Chapter 1 of 13 - The Planet of Peril", None, "Flash Gordon (1936) - Chapter 1 of 13 - The Planet of Peril"),
    ("Flash Gordon (1936) – Episode 1: Planet of Peril | Serial in 4K", None, "Flash Gordon (1936) – Episode 1: Planet of Peril | Serial"),
    ("NASA - Apollo 11 in HD", None, "NASA - Apollo 11"),
    # Left alone:
    ("Westward Ho, The Wagons!", None, "Westward Ho, The Wagons!"),
    ("Me, Myself and I", None, "Me, Myself and I"),
    ("Gulliver's Travels, Part 1", None, "Gulliver's Travels, Part 1"),
    ("HD", None, "HD"),
    ("", None, ""),
])
def test_tidy_title(raw, creator, want):
    assert tidy_title(raw, creator) == want


def test_imports_are_tidied(session):
    rec = MediaRecord(provider="archive", external_id="magnetic_telescope", title="Magnetic Telescope, The")
    item, _ = upsert_record(session, rec)
    assert item.title == "The Magnetic Telescope"


def test_catalogue_pass_renames_items_and_upcoming_entries_once(session):
    s = session
    ch, items = lineup_channel(s, n=3, every=0)
    items[0].title = "Magnetic Telescope, The"
    items[1].title = "Ali Baba, The"
    items[1].metadata_locked = True  # edited by hand: left alone
    s.flush()
    maintain(s, ch, NOW)
    assert any(e.title == "Magnetic Telescope, The" for e in entries(s, ch))
    v1 = len(lineup.load_versions(s, ch.id))

    assert tidy_catalogue_titles(s, NOW) == 1
    assert items[0].title == "The Magnetic Telescope" and items[1].title == "Ali Baba, The"
    assert not any(e.title == "Magnetic Telescope, The" for e in entries(s, ch))
    # The lineup republishes so its closing "next" slides carry the new title.
    maintain(s, ch, NOW + timedelta(minutes=5))
    rows = lineup.load_versions(s, ch.id)
    assert len(rows) == v1 + 1
    assert "The Magnetic Telescope" in [d["title"] for d in rows[-1].items]
    # One-off: a second run changes nothing, even if a title regresses.
    items[0].title = "Magnetic Telescope, The"
    assert tidy_catalogue_titles(s, NOW) == 0
