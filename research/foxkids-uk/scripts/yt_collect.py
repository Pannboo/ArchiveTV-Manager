"""Collect Fox Kids UK candidates from YouTube without an API key.

Uses archivetv.providers.ytdlp_meta.list_videos("ytsearchN:<query>") — the
station's own polite yt-dlp wrapper (one call at a time, spaced out). Flat
listings only (id, title, duration); per-video pages are read later, only
for kept items, by yt_details.py. Results go to raw/yt_search.json and are
resumable (queries already run are skipped).

Run from the repo root's venv:  PYTHONPATH=<repo> python scripts/yt_collect.py
Stops at the first ProviderError (YouTube pushing back) and saves progress.
"""
import asyncio, json, sys
from pathlib import Path

RAW = Path(__file__).resolve().parent.parent / "raw"
RAW.mkdir(exist_ok=True)
N = 40

QUERIES = [
    "fox kids uk", "fox kids uk continuity", "fox kids uk adverts", "fox kids uk ident", "fox kids uk idents",
    "fox kids uk promo", "fox kids uk 1996", "fox kids uk 1997", "fox kids uk 1998", "fox kids uk 1999",
    "fox kids uk 2000", "fox kids uk 2001", "fox kids uk 2002", "fox kids uk 2003", "fox kids uk 2004",
    "fox kids network uk", "fox kids network sky 1997", "fox kids sky one", "fox kids + sky digital",
    "fox kids plus timeshift", "fox kids ads and continuity", "fox kids continuity and adverts",
    "fox kids uk launch 1996", "fox kids uk closedown", "fox kids uk vhs recording", "fox kids uk ad break",
    "fox kids uk christmas", "fox kids uk summer", "fox kids uk next", "fox kids europe continuity",
    "fox kids ireland", "fox kids british adverts", "fox kids uk goosebumps", "fox kids uk power rangers",
    "fox kids uk digimon", "fox kids uk x-men", "fox kids uk spider-man", "fox kids uk living with lionel",
    "fox kids uk oggy", "fox kids uk weekend", "jetix uk 2004", "jetix uk continuity 2004", "jetix uk launch",
    "fox kids uk to jetix", "jetix block fox kids uk", "fox kids uk 24 hours", "fox kids sky digital 1999",
    "fox kids uk menu", "fox kids uk presentation", "fox kids uk vhs 1998 adverts",
]


async def main():
    from archivetv.providers import ytdlp_meta
    from archivetv.providers.base import ProviderError

    path = RAW / "yt_search.json"
    data = json.loads(path.read_text()) if path.exists() else {"queries": {}, "videos": {}}
    for q in QUERIES:
        if q in data["queries"]:
            continue
        try:
            _, entries = await ytdlp_meta.list_videos(f"ytsearch{N}:{q}", N)
        except ProviderError as e:
            print("STOP:", q, e, file=sys.stderr)
            data.setdefault("errors", []).append({"query": q, "error": str(e)})
            break
        data["queries"][q] = [e["id"] for e in entries]
        for e in entries:
            v = data["videos"].setdefault(e["id"], {"id": e["id"], "title": e["title"], "duration": e["duration"], "queries": []})
            v["queries"].append(q)
        path.write_text(json.dumps(data, indent=1))
        print(f"{len(entries):3d} {q}  (total {len(data['videos'])})", file=sys.stderr)
    path.write_text(json.dumps(data, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
