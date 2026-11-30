"""Which TV show a programme belongs to, and which episode it is.

Archive items often carry a series and SxxEyy file names; YouTube uploads
almost never do. Their titles still say it, in a handful of ways:

    The Lone Ranger - Enter the Lone Ranger
    Bonanza S01E01 A Rose for Lotta
    Flash Gordon Chapter 3: Captured by Shark Men
    Popeye | Ali Baba (1937)
    Captain Video - Episode 12

and a playlist of a serial is the show itself, in playlist order. These
helpers read all of that. They are provider-neutral and pure; the lineup
decides per channel which guesses to trust (a title prefix must be shared
by at least ``MIN_EPISODES`` programmes on the channel to count as a show).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

MIN_EPISODES = 3  # a guessed show needs this many programmes on the channel

_SXXEXX = re.compile(r"\bS(?:eason)?\s*(\d{1,2})\s*[ ._-]?\s*E(?:p(?:isode)?)?\s*\.?\s*(\d{1,3})\b", re.I)
_NXNN = re.compile(r"(?<![\d.])(\d{1,2})x(\d{2,3})(?![\d])", re.I)
_SEASON_EPISODE = re.compile(r"\bseason\s+(\d{1,2})\W{0,3}\s*(?:episode|ep\.?)\s*(\d{1,3})\b", re.I)
_EPISODE = re.compile(r"\b(?:episode|ep\.?|chapter|chap\.?|ch\.?|part|pt\.?|no\.?|#)\s*(\d{1,3})\b(?!\s*(?:of\s+\d+\s+)?(?:min|minutes|seconds|years?)\b)", re.I)
_HASH_NUM = re.compile(r"(?:^|\s)#(\d{1,3})\b")
_WORD_NUMS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
              "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15}
_EPISODE_WORD = re.compile(r"\b(?:episode|chapter|part)\s+(" + "|".join(_WORD_NUMS) + r")\b", re.I)
_SEPARATORS = re.compile(r"\s+[-–—|~]\s+|\s*\|\s*")
_MARKER_START = re.compile(r"\s*(?:[-–—|:,]\s*)?(?:\bS(?:eason)?\s*\d{1,2}\s*[ ._-]?\s*E|\b\d{1,2}x\d{2}\b|\bseason\s+\d|"
                           r"\b(?:episode|ep\.?|chapter|chap\.?|ch\.?|no\.?)\s*\d|#\d|\b(?:episode|chapter)\s+(?:" + "|".join(_WORD_NUMS) + r")\b)", re.I)
_YEAR_TAIL = re.compile(r"\s*[(\[]?\b(?:18|19|20)\d\d\b[)\]]?\s*$")
_SHOWY_PLAYLIST = re.compile(r"\b(season|series|episodes?|serial|chapters?|complete|all\s+parts|full\s+run|collection)\b", re.I)


@dataclass(frozen=True)
class EpisodeInfo:
    season: int | None = None
    episode: int | None = None


def parse_episode(title: str | None) -> EpisodeInfo:
    """Season and episode numbers written in a title, if any."""
    t = title or ""
    for rx in (_SXXEXX, _SEASON_EPISODE, _NXNN):
        m = rx.search(t)
        if m:
            return EpisodeInfo(int(m.group(1)), int(m.group(2)))
    m = _EPISODE.search(t) or _HASH_NUM.search(t)
    if m:
        return EpisodeInfo(None, int(m.group(1)))
    m = _EPISODE_WORD.search(t)
    if m:
        return EpisodeInfo(None, _WORD_NUMS[m.group(1).lower()])
    return EpisodeInfo()


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"^the\s+", "", t)
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def show_guess(title: str | None) -> str | None:
    """The show name a title seems to start with: the text before an
    episode marker ("Bonanza S01E01 …") or before a separator ("The Lone
    Ranger - Enter the Lone Ranger"). Only a guess: it counts once several
    programmes on a channel share it (see :func:`assign_shows`)."""
    t = (title or "").strip()
    if not t:
        return None
    m = _MARKER_START.search(t)
    if m and m.start() >= 2:
        head = t[: m.start()].strip(" -–—|:,")
        if len(_norm(head)) >= 2:
            return _YEAR_TAIL.sub("", head).strip() or head
    parts = _SEPARATORS.split(t, maxsplit=1)
    if len(parts) == 2 and parts[0].strip() and parts[1].strip():
        head = _YEAR_TAIL.sub("", parts[0]).strip()
        if 2 <= len(head) <= 60 and len(_norm(head)) >= 2:
            return head
    return None


def showy_playlist(title: str | None) -> bool:
    """A playlist whose title says it holds a run of something ("Season 1",
    "Complete Serial", "All Chapters")."""
    return bool(_SHOWY_PLAYLIST.search(title or ""))


@dataclass
class Programme:
    """What :func:`assign_shows` needs about one programme on a channel."""

    key: int
    title: str
    series: str | None = None  # from the catalogue (provider or AI)
    colon_show: str | None = None  # "<Show>: <episode>" prefix (the lineup's long-standing rule)
    playlist_id: str | None = None
    playlist_title: str | None = None
    episode_marked: bool = False


def assign_shows(progs: list[Programme]) -> dict[int, str]:
    """Show name per programme key, for the programmes that belong to one.

    In order of trust: the catalogue's series; a "<Show>: " title prefix;
    a title prefix shared by at least ``MIN_EPISODES`` programmes; then a
    playlist that reads as a show (its title says so, or most of its
    videos carry episode numbers) holding at least ``MIN_EPISODES``."""
    out: dict[int, str] = {}
    for p in progs:
        if p.series and p.series.strip():
            out[p.key] = p.series.strip()[:120]
        elif p.colon_show:
            out[p.key] = p.colon_show
    # Shared title prefixes, compared loosely ("The Lone Ranger" == "lone ranger").
    guesses: dict[str, list[tuple[int, str]]] = {}
    for p in progs:
        if p.key in out:
            continue
        g = show_guess(p.title)
        if g:
            guesses.setdefault(_norm(g), []).append((p.key, g))
    known = {_norm(v): v for v in out.values()}
    for norm, members in guesses.items():
        if len(members) < MIN_EPISODES and norm not in known:
            continue
        # Display the catalogue's spelling if it has one, else the commonest.
        names = [g for _, g in members]
        name = known.get(norm) or max(set(names), key=lambda n: (names.count(n), -len(n), n))
        for key, _ in members:
            out[key] = name[:120]
    # A numbered episode whose title starts with a show's name joins it
    # ("Flash Gordon 1936 in colour! Ch. 6 …" → "Flash Gordon").
    names = sorted({_norm(v): v for v in out.values()}.items(), key=lambda kv: -len(kv[0]))
    for p in progs:
        if p.key in out or not p.episode_marked:
            continue
        t = re.sub(r"\b(?:18|19|20)\d\d\b", " ", _norm(p.title))
        t = re.sub(r"\s+", " ", t).strip()
        for norm, name in names:
            if norm and (t == norm or t.startswith(norm + " ")):
                out[p.key] = name
                break
    # Playlists that read as a show.
    lists: dict[str, list[Programme]] = {}
    for p in progs:
        if p.key not in out and p.playlist_id:
            lists.setdefault(p.playlist_id, []).append(p)
    for members in lists.values():
        title = next((m.playlist_title for m in members if m.playlist_title), None)
        if len(members) < MIN_EPISODES or not title:
            continue
        marked = sum(1 for m in members if m.episode_marked)
        if showy_playlist(title) or marked * 2 >= len(members):
            for m in members:
                out[m.key] = title.strip()[:120]
    return out
