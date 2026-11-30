# Fox Kids UK & Ireland (1996–2004): survival research

This is step 1 of the Fox Kids UK era channel: what survives of the UK & Ireland Fox Kids channel (19 Oct 1996 – 31 Dec 2004, including the 2004 Jetix block) on the Internet Archive and YouTube. It is research data only. Nothing here touches playback, scheduling or the lineup engine, and no media was downloaded.

| File | What it is |
|---|---|
| [`coverage.md`](coverage.md) | The coverage map: month-by-month table with change points, richest months, surviving days, gaps, shows by period (cited), what we learn about hours and presentation, schedule sources still needed, and the recommendation. |
| [`recordings.json`](recordings.json) | One record per kept item (194, of which 12 are duplicate copies). Fields: `source`, `id`, `url`, `title`, `uploader`, `credited_tape_source`, `class`, `also_contains`, `air_date`, `air_date_precision` (day/month/year/unknown), `air_date_kind`, `air_from`/`air_to`, `air_date_text`, `air_date_from`, `pinned_days`, `duration_s`, `partial`, `provenance`, `uk_confidence`, `mixed_channels`, `duplicate_of`, `shows`, `notes`, `page_read` (YouTube). |
| [`rejected.json`](rejected.json) | Every dropped hit, with its reason and how it was judged (`reviewed` by hand vs `title_rule` / `search_noise`), plus counts by reason and source. |
| `scripts/` | The collectors, the hand curation and the builders (below). |
| `raw/` | Cached search results and metadata, so the build can be re-run without new requests. Internet Archive uploader e-mails are anonymised. |

## Re-running

From the repo root, with the repo's venv (`.venv/bin/python`):

```bash
cd research/foxkids-uk
python scripts/ia_collect.py search                 # IA advancedsearch -> raw/ia_search.json
python scripts/ia_collect.py metadata $(cat raw/ia_candidates.txt) $(cat raw/ia_extra.txt)
PYTHONPATH=../.. python scripts/yt_collect.py       # ytsearch listings via archivetv.providers.ytdlp_meta
python scripts/yt_shortlist.py                      # title triage -> raw/yt_shortlist.txt
PYTHONPATH=../.. python scripts/yt_details.py       # one page at a time; stops on bot-check / rate limit
python scripts/sanitize_raw.py                      # anonymise IA uploader e-mails before committing
python scripts/build.py                             # -> recordings.json, rejected.json
python scripts/coverage.py                          # -> coverage.md (appends scripts/coverage_notes.md)
```

`build.py` and `coverage.py` work offline from `raw/`. Hand decisions live in `scripts/curation.py`, and air-date parsing in `scripts/airdate.py`, which never invents a date and reads UK numeric dates day-first.

**Status of the YouTube reads:** YouTube asked for a bot-check sign-in after 179 page reads, so collection stopped as instructed. The remaining shortlisted videos were judged on title and length (`page_read: false`). Running `yt_details.py` again later picks up where it stopped.
