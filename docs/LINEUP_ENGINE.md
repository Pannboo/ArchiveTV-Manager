# The lineup engine

How a spelunkr-style "always-on cable" station builds its channels, and how
ArchiveTV recreates that engine for IPTV (MPEG-TS, HLS, Xtream Codes,
M3U/XMLTV) with both the Internet Archive and YouTube as sources.

## 1. How the reference station works

The analysis below comes from the public data files that spelunkr.tv's web
client loads (`lineup.json`, `live.json`, `manifests/<channel>/v<N>.json`,
`platform/<hash>.json`, `stretch.json`) and from its client bundle. This is
a description of the approach, not a copy of anything. ArchiveTV's code,
bump texts and visuals are its own.

### No server-side playout

There is no streaming server. Every viewer's browser:

1. downloads `lineup.json`, which lists the channels (id, name, dial number,
   colour, description, a pixel-art logomark) and, for each channel, its
   published **versions**;
2. downloads the manifest of the active version: a frozen, ordered list of
   items, each with an Internet Archive identifier, a file name, a whole-second
   `duration`, optional `inS`/`outS` trims (to skip tape leaders and tails), a
   `moov` byte offset (for a fast seek start), a title and a year;
3. computes *where in that list "now" falls* and the offset into the item;
4. plays the file straight from `archive.org/download/...` and seeks to that
   second.

Because every client does the same arithmetic, everyone lands on the same
frame. That is the "live sync". `live.json` only reports viewers per
channel, notices, broken tapes and the newest version numbers, so clients
know when to reload.

### Versions

Each version carries `epochMs` (when it started), `effectiveAtMs` (when it
took over from the previous version) and `startIndex` (which item it
started from). The active version at time *t* is the newest one with
`effectiveAtMs <= t`.

A curator publishing a change (a new tape, a removed tape, a new order)
creates a new version that takes over at a future moment and starts from the
programme that would have played next. Nobody sees a jump. Old versions stay
valid for the past, so the guide can show history.

### Cycles

A version plays its list in **cycles**. Cycle 0 starts at `epochMs` from
`startIndex`. Every later cycle plays the whole list from the top. A
cycle's length is the sum of its programmes plus the breaks inserted
between them. Cycles are built forward from the epoch, and backward for the
guide's history.

### Breaks

After every programme the client inserts one of these:

- **an "up next" card** (`block.cardMs` long) while the time since the last
  bump break is under `block.lengthMs`; or
- **a bump break**: a channel bump (a few short text slides written for that
  channel) followed by a platform bump (text slides about the station),
  played over a licensed music bed. Slide time is
  `max(2.5 s, 1.5 s + 55 ms × characters)`. Fixed intro, hold and outro
  gaps surround the slides.
- Some channels also cut in archived commercial "slices" from the right
  decade, keeping a memory of recent slices so none repeat too soon.

Bumps can be **seasonal** (`date_range`, yearly `MM-DD` or absolute dates).
While a seasonal bump is in season, the season's bumps join the year-round
deck. Channel bumps are dealt from a shuffled deck so none repeats until the
deck is used up. Platform bumps and music are a seeded pick per break.

### Determinism

Every random choice (deck shuffles, bump picks, music, the start offset into
a track) comes from a small 32-bit PRNG seeded by a string hash of
`"<channel>-<what>-<break index>-<version>.<cycle>"`. Given the same versions
and clock, every client builds byte-for-byte the same timeline.

### TV shows and "blocks"

Spelunkr's blocks aren't tied to the time of day. They come from how each
running order is *arranged*. Measured across its series channels:

| Channel type | How shows are arranged |
|---|---|
| Half-hour cartoons and anime | runs of **5** episodes of one show, then a run of another |
| Short kids' shows | runs of **2** |
| Hour-long dramas | runs of **3** |
| One-series channels (painting, MST3K) | one long run in broadcast order |
| Between runs | standalone films and whole off-air recordings (`offAir`, ads included) |

Each show plays in episode order across its runs, so the next run carries on
where the last one stopped, the way cable "stripped" a show. Items name
their show with a `show` field or a "Show: Episode" title. The guide labels
channels of short films "… Marathon", which I take to mean it groups them
when cells get too small to label. I couldn't confirm that from their code.

## 2. What ArchiveTV does differently: IPTV playout

An IPTV client (Dispatcharr, TiviMate, VLC) can't run that arithmetic. It
just opens a stream. So ArchiveTV keeps the same model and does the
playout on the server:

| Reference station (browser)                  | ArchiveTV lineup engine (server)                                         |
|----------------------------------------------|---------------------------------------------------------------------------|
| `lineup.json` + versioned manifests          | `lineup_versions` table; published at `/api/public/lineup.json` and `/api/public/manifests/<slug>/v<N>.json` |
| client computes now → item + offset          | `archivetv/lineup.py` `Engine` computes the same timeline              |
| browser plays the archive.org MP4 and seeks  | the timeline is **materialised** into schedule entries; FFmpeg streams them as MPEG-TS/HLS, seeking to `in-point + elapsed` |
| up-next cards, bump slides drawn in the page | rendered live by FFmpeg (`cards.py`: up-next lineup card, animated bumper, or text-slide bump over the music bed) |
| everyone in sync because everyone computes   | everyone in sync because there is one shared stream per channel        |
| Internet Archive only                        | Internet Archive **and** YouTube (any schedulable catalogue item)       |
| `live.json`                                  | `/api/public/live.json` (viewers per channel, newest version numbers)   |

Materialising means Xtream, M3U/XMLTV, catch-up and Start Over, HLS, the
public guide and the admin schedule all keep working unchanged. A lineup
channel is just another source of schedule entries.

### Publishing

`lineup.publish()` builds a version from the channel's schedulable
programmes:

- **First version:** the channel's item positions if set, otherwise a seeded
  shuffle. It takes over when the programme on air now ends.
- **Later versions:** items already airing keep their order. New finds are
  inserted at seeded positions, so a new tape turns up inside the rotation
  rather than at the end. Removed items drop out. The version takes over at
  the first segment boundary at least 90 s from now, and `startIndex`
  continues with the next old programme still present.
- **When it happens automatically:** whenever the eligible pool, trims, block
  settings or bumps change. The scheduler's maintenance pass checks every
  five minutes, so packs filling a channel and weekly freshness publish on
  their own.
- **Roll:** an unchanged version is re-published every 7 days with the same
  order and a fresh epoch, so walking the timeline stays cheap.
- **Reshuffle:** "Regenerate" (or *Publish reshuffled*) publishes a freshly
  shuffled version.

### Settings per channel

- `mode = "lineup"`
- `bump_every_minutes`: block length. A bump break comes after about this
  much programming. 0 means a bump break after every programme.
- `breaks_enabled` + `break_seconds`: the up-next card between programmes
  inside a block.
- `voice`: one line on how the channel talks; AI-drafted bumps follow it.
- `bumps`: the channel's bump deck,
  `[{"id", "slides": [{"text"}], "date_range"?: ["12-01", "12-26"]}]`.
  Without one, a few station-ID bumps are generated from the channel name.
  The station deck is `archivetv/lineup_bumps.json`.
- Per item `in_s` / `out_s` trims (channel items), the equivalent of
  `inS`/`outS`.

Bump breaks published since the closing slide was added end on a **NEXT**
slide (the coming programme's title and start time, 4.5 s), over a sting
clip of that programme. Versions published earlier keep their exact timing.

**Show runs.** A version's running order groups each show's episodes into
runs, in episode order (season, episode, air date), alternating with other
shows' runs and with films. The same show never runs twice in a row while
another is available, and a new episode slots in straight after its
predecessor. The run length is `series_run` on the channel: unset means
about two hours of episodes (five half-hour cartoons, three hour-long
dramas), and 0 turns runs off. The show comes from the catalogue's
`series` (filled by AI enrichment) or a "Show: Episode" title.

**Commercial pods.** With `ads_channel_id` (another channel, such as an Old
Commercials pack) and `ad_seconds`, a bump break splits in two around a pod
of commercials, at most once per 20 minutes of programmes:

1. the channel's half (ident and channel slides, then "BACK AFTER THIS")
2. the pod
3. the station's half (station slides, then the NEXT slide)

Ads are matched to the next programme's decade (or the decade either side),
don't repeat within a cycle while others are left, and long reels give a
pod-length slice at a seeded point. Guides fold pods into the programme
around them.

**On-screen graphics.** `on_screen` = `bug` draws the channel logo in the
corner of programmes; `bug_next` also shows a "NEXT  title · time" strap
over the last minute. Programmes are then re-encoded rather than passed
through, and catch-up replays stay clean.

**Overnight closedown.** `signoff` = `{"start": "02:00", "end": "06:00"}`
(display timezone). The channel closes after the programme running at the
start time, shows colour bars with "Closed down. Back at …" and a short
tone, and signs on with the first programme at or after the end time. The
lineup's clock keeps running underneath.

Packs choose the engine with `"order": "lineup"` and bring `bumps`, `voice`,
`bump_every_minutes`, pinned `tapes`, `series_run`, `ads_from` (an installed
pack's key, e.g. `"old-commercials"`), `ad_seconds`, `on_screen` and `signoff`. The starter packs use it, except Newsreels, which stays
sequential.

## 3. Channel lifecycle

- **Delete** (`DELETE /api/v1/channels/{id}?confirm=<slug>`): removes the
  channel, its schedule and its versions. A pack's channel takes the pack
  and its rules with it, so the starter can be installed again. Catalogue
  items are never touched. Installing a pack whose channel was deleted by an
  older version now clears the leftover pack and recreates the channel.
- **Recreate** (`POST /api/v1/channels/{id}/recreate?confirm=<slug>[&clear_items=true]`):
  starts the channel over from now. You get a new seed, the upcoming
  schedule and every lineup version are discarded, and a fresh v1 is
  built. Aired history stays for catch-up. With `clear_items`, a pack
  channel keeps only what its rules found and refills from them; any other
  channel is left empty.

Both are on the channel page in the admin UI.

## 4. API summary

| Endpoint | What |
|---|---|
| `GET /api/v1/channels/{id}/lineup` | versions, block, bump decks, the next segments as the engine computes them |
| `POST /api/v1/channels/{id}/lineup/publish` `{"reshuffle": bool}` | publish now (takes over at the next boundary) |
| `PATCH /api/v1/channels/{id}` | `mode`, `bump_every_minutes`, `bumps`, … (a change publishes) |
| `PATCH /api/v1/channels/{id}/items/{ci}` | `in_s`, `out_s` trims |
| `POST /api/v1/channels/{id}/recreate` | start over |
| `DELETE /api/v1/channels/{id}` | delete (and uninstall its pack) |
| `GET /api/public/lineup.json` | channels, looks, streams, latest versions |
| `GET /api/public/manifests/{slug}/v{N}.json` | one frozen version: items with direct Archive URLs or YouTube ids, block, bumps |
| `GET /api/public/live.json` | viewers per channel, newest versions |

The public endpoints follow the public-guide switch and feed token. "Public"
means the lab network.
