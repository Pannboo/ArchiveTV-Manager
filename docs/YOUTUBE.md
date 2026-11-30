# YouTube in ArchiveTV

How YouTube videos are found, described, cleared to air, played over IPTV
and grouped into show blocks.

## Finding videos: four modes

The YouTube provider (`archivetv/providers/youtube.py`) picks one mode, in
this order:

| Mode | When | Playlists | Channels | Search | Full details |
|---|---|---|---|---|---|
| **Official Data API v3** | `YOUTUBE_API_KEY` set | yes (1 unit/page) | yes (uploads playlist, 1 unit/page) | yes (100 units/page, own daily budget) | yes, 50 videos per unit |
| **ytscrape** (YouTube's private web API) | opted in with `ATV_YOUTUBE_UNOFFICIAL`, no key | no | yes | yes | yes |
| **yt-dlp, keyless** | default with no key (`ATV_YOUTUBE_KEYLESS`) | yes | yes | yes (`ytsearchN:`) | yes, one page read per video |
| **oEmbed** | keyless turned off | no | no | no | title, channel and thumbnail only |

**Keyless with yt-dlp** (`providers/ytdlp_meta.py`):
- yt-dlp is already installed, because it's how YouTube videos play.
- It lists a playlist, a channel's `/videos` page or a search flat: about one page per 100 videos, with titles, durations and the playlist's name.
- It then reads each new video's page for its date, description, tags, and live and availability status.
- It makes one request at a time, spaced `ATV_YOUTUBE_UNOFFICIAL_INTERVAL` seconds apart (default 2), with no cookies, account or proxies.
- A scan of 10 new videos takes about a minute.
- When YouTube changes its pages, a yt-dlp update follows within days. Keep `yt-dlp` current in `requirements.txt`.

**Other keyless options considered:**
- **RSS feeds** (`youtube.com/feeds/videos.xml?channel_id=…` or `?playlist_id=…`): official and very stable, but only the latest 15 videos and no durations. Good only for spotting new uploads cheaply.
- **Invidious / Piped instances:** public mirrors that come and go. Not worth depending on.
- **ytscrape:** works, but doesn't do playlists and is more brittle than yt-dlp. It stays as an opt-in.

## Clearing a video to air

Every YouTube item gets a `youtube_stream` playback source, which yt-dlp
resolves at play time. Nothing is downloaded or stored. To air, the item
must be approved and the stream source must pass validation and have its
rights authorised.

- **Default:** authorising rights is a separate, deliberate step. Auto-air packs only air YouTube uploads marked Creative Commons.
- **Home viewing** (`ATV_YOUTUBE_HOME_VIEWING`, or Settings → "Home viewing: approved YouTube videos air"):
  - The station only plays inside the home, so a YouTube video plays much as if it had been opened on youtube.com.
  - Approving a video authorises its stream, and auto-air packs air their YouTube finds.
  - Switching it on clears videos that are already approved. A source someone marked catalogue-only keeps that decision.
  - Internet Archive finds still need a public-domain or Creative Commons licence.
  - Leave it off if the station can be reached from outside the home.

## Playing over IPTV

- `ytstream.resolve` asks yt-dlp for H.264 + AAC at up to `ATV_YOUTUBE_STREAM_MAX_HEIGHT`. FFmpeg reads the video and audio URLs directly and remuxes them into the channel's MPEG-TS/HLS, so no transcode is needed unless the logo or strap is drawn.
- Addresses expire after a few hours and are resolved again as needed.
- Age-restricted, members-only, private and DRM videos don't play: nothing logs in.
- A channel's `/live` address follows whatever it's broadcasting.

## Show blocks

YouTube uploads rarely carry series metadata, so `archivetv/shows.py` reads
it from titles and playlists. The lineup decides per channel:

1. **Catalogue series:** from the provider or the AI clean-up.
2. **"Show: Episode" titles.**
3. **A shared title prefix:**
   - Before a separator: "The Lone Ranger - Enter the Lone Ranger", "Popeye | Ali Baba".
   - Or before an episode marker: "Bonanza S01E01 …", "Flash Gordon Chapter 3 …".
   - It counts once at least three programmes on the channel share it.
   - A numbered upload whose title starts with a known show's name joins it ("Flash Gordon 1936 in colour! Ch. 6").
4. **A playlist that reads as a show:**
   - Its title says so (season, serial, chapters, complete, …), or most of its videos are numbered.
   - It needs at least three videos.
   - It plays in playlist order.

Episode numbers come from `S01E02`, `1x02`, `Season 1 Episode 2`, `Episode 12`,
`Ep. 12`, `Chapter 3`, `Ch. 6`, `Part 2`, `#12` and "Episode Two". Runs play in
season, episode, playlist position, then date order.

A channel fed by discovery rules builds runs from its first version. Its item
positions only count as a hand-arranged order once someone has changed them.
To regroup a channel that's already on air, use **Publish reshuffled**.
