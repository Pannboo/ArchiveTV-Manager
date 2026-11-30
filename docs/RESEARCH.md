# Inspiration from other projects

Open-source "fake TV" and IPTV projects that solve parts of what ArchiveTV
does, what each does well, and what ArchiveTV took from them. Nothing here
is copied code. These are ideas and patterns.

## The projects

**spelunkr.tv** (browser station built from Internet Archive tapes).
Curated channels with a strong identity: hand-picked tapes, including whole
off-air recordings with their original ads; dozens of bumps per channel
written in one voice; per-channel music; versioned running orders on a
fixed clock. See [LINEUP_ENGINE.md](LINEUP_ENGINE.md) for the full analysis.

**FieldStation42** ([shane-mason/FieldStation42](https://github.com/shane-mason/FieldStation42)).
A broadcast and cable TV simulator for Linux and Raspberry Pi. It schedules
programmes with commercials and station bumps from your own files,
generates schedules from catalogues with a CLI, and adds touches like
sign-offs and off-air patterns, static between channels, loop channels
and a guide-preview channel.

**Tunarr** ([chrisbenincasa/tunarr](https://github.com/chrisbenincasa/tunarr), the dizqueTV successor).
Builds IPTV channels from Plex, Jellyfin or local media. It separates
*flex time* (the gaps) from *filler lists* (the clips that fill them).
Filler has kinds tied to position (head, pre, post, tail), and there are
time slots, padding to round start times, and mid-roll breaks inside long
programmes.

**ErsatzTV** ([ErsatzTV/ErsatzTV](https://github.com/ErsatzTV/ErsatzTV), docs at [ersatztv.github.io](https://ersatztv.github.io/ErsatzTV/user-guide/filler)).
Similar idea, with *filler presets* by kind (pre-roll, mid-roll, post-roll,
tail, fallback) and mode (count, duration, pad to a boundary). A graphics
engine draws watermarks over programmes. The companion
[ErsatzTV-Filler](https://liam8888999.github.io/ErsatzTV-Filler/filler-types/vanity-cards)
project pre-renders vanity cards and channel-logo clips as filler videos.

## What ArchiveTV took

| Idea | Seen in | In ArchiveTV |
|---|---|---|
| Versioned running order on a fixed clock | spelunkr | lineup mode (`lineup.py`) |
| Bumps written in the channel's own voice | spelunkr | pack/channel `voice`; **Draft more with AI** writes a deck in that voice for you to edit |
| A break that tells you what's next | broadcast continuity; ErsatzTV/Tunarr post-roll filler | bump breaks close on a **NEXT** slide (title and start time) |
| A sting: moving pictures under the bump | spelunkr's clip slides; cable stings | the bump's background is a darkened, colour-washed clip of the next programme |
| Per-channel sound | spelunkr | music folders per channel and per decade (`media/music/<channel>/<1930s>/`) |
| Filler by position (pre/post/tail) | Tunarr, ErsatzTV | "up next" cards inside a block, bump breaks at the end of one |
| Curated core plus automatic discovery | spelunkr (curated), Tunarr (lists) | pack `tapes`: pinned Archive items or YouTube videos, with trims, never rested by rotation |
| Fallback when nothing can air | ErsatzTV fallback filler | off-air card, or a chosen fallback programme |
| Pre-rendered vs live graphics | ErsatzTV-Filler renders files | ArchiveTV draws cards live in FFmpeg, so nothing is stored and they always show the real schedule |

## Ideas not built yet

- **Channel bug:** a small logo watermark over programmes (ErsatzTV). It
  needs programmes transcoded rather than remuxed, so it should be a
  per-channel option.
- **"Next" lower third:** a strap over the last minute of a programme. It
  needs the same transcode as the channel bug.
- **Guide channel:** an IPTV channel that is the programme guide
  (FieldStation42's guide preview), rendered like the cards.
- **Sign-off and off-air hours:** a channel that "closes down" overnight
  with an anthem-style card and test pattern (FieldStation42).
- **Mid-roll breaks** for long films, at natural pauses (Tunarr, ErsatzTV).
- **Commercial slices:** short ads cut from archived broadcast tapes,
  matched to the programme's decade (spelunkr), drawn from the Old
  Commercials pack.
