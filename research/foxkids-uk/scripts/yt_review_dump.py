"""Print fetched YouTube details compactly for hand review (helper)."""
import json, re, sys
from pathlib import Path
RAW = Path(__file__).resolve().parent.parent / "raw"
d = json.loads((RAW / "yt_details.json").read_text())
s = json.loads((RAW / "yt_search.json").read_text())["videos"]
skip = set(sys.argv[2].split(",")) if len(sys.argv) > 2 else set()
start = int(sys.argv[1]) if len(sys.argv) > 1 else 0
for n, (vid, v) in enumerate(list(d.items())[start:], start):
    if vid in skip:
        continue
    if v.get("gone"):
        print(f"#{n} {vid} GONE | {s[vid]['title']} | {s[vid]['duration']}s"); continue
    desc = re.sub(r"\s+", " ", v.get("description") or "")[:600]
    print(f"#{n} {vid} | {v['title']} | {v.get('duration')}s | {v.get('uploader')} | up {v.get('upload_date')}\n    {desc}")
