"""Read full metadata (description, upload date, channel) for shortlisted
YouTube ids, one at a time via archivetv.providers.ytdlp_meta.video_record.

Input: ids as arguments, or raw/yt_shortlist.txt (one id per line).
Output: raw/yt_details.json (resumable; ids already read are skipped).
Stops at the first ProviderError other than "video gone".
"""
import asyncio, json, re, sys
from pathlib import Path

RAW = Path(__file__).resolve().parent.parent / "raw"


async def main(ids):
    from archivetv.providers import ytdlp_meta
    from archivetv.providers.base import ProviderError

    path = RAW / "yt_details.json"
    data = json.loads(path.read_text()) if path.exists() else {}
    todo = [i for i in ids if i not in data]
    for n, vid in enumerate(todo, 1):
        try:
            rec = await ytdlp_meta.video_record(vid)
        except ProviderError as e:
            msg = str(e)
            if re.search(r"bot|429|too many|sign in|rate", msg, re.I) or "timed out" in msg:
                print("STOP (pushback):", vid, msg, file=sys.stderr)
                break
            # "not available" (region-blocked / withdrawn) and similar: record and move on
            data[vid] = {"gone": True, "error": msg[:160]}
            print("unavailable:", vid, msg[:120], file=sys.stderr)
            continue
        if rec is None:
            data[vid] = {"gone": True}
        else:
            data[vid] = {"title": rec.title, "description": rec.description, "uploader": rec.creator,
                         "channel_id": rec.creator_id, "upload_date": rec.publication_date, "duration": rec.duration,
                         "embeddable": rec.restrictions.get("embeddable"), "tags": rec.tags}
        if n % 10 == 0:
            path.write_text(json.dumps(data, indent=1))
            print(f"{n}/{len(todo)}", file=sys.stderr)
    path.write_text(json.dumps(data, indent=1))
    print("done", len(data), file=sys.stderr)


if __name__ == "__main__":
    ids = sys.argv[1:] or [l.strip() for l in (RAW / "yt_shortlist.txt").read_text().split() if l.strip()]
    asyncio.run(main(ids))
