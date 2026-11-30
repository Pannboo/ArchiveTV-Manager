"""Collect Fox Kids candidates from the Internet Archive (metadata only).

Stage 1 (search): runs advancedsearch queries and stores every hit with its
title, description, subject, date, uploader and collection fields in
raw/ia_search.json.
Stage 2 (metadata): for hits that pass a loose pre-filter (mentions Fox Kids
/ Jetix and is not obviously something else), fetches /metadata/<id> for the
file list (durations) into raw/ia_metadata.json.

Polite: one request at a time, about 1s apart. No media is downloaded.
Usage: python scripts/ia_collect.py [search|metadata|all]
"""
import json, re, sys, time, urllib.parse, urllib.request
from pathlib import Path

RAW = Path(__file__).resolve().parent.parent / "raw"
RAW.mkdir(exist_ok=True)
UA = "ArchiveTV-research/0.1 (metadata only)"
FIELDS = ["identifier", "title", "date", "year", "mediatype", "uploader", "addeddate", "collection", "creator",
          "description", "subject"]

QUERIES = [
    '"fox kids"',
    '"foxkids"',
    '"fox kids network"',
    '"fox kids plus"',
    '"fox kids europe"',
    'jetix',
    '"uk continuity" AND (kids OR fox)',
    'title:(continuity) AND (sky OR uk) AND (1997 OR 1998 OR 1999 OR 2000 OR 2001 OR 2002 OR 2003)',
]


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as e:
            if attempt == 2:
                raise
            print("retry", url[:80], e, file=sys.stderr)
            time.sleep(5 * (attempt + 1))


def search(q):
    out, page = [], 1
    while True:
        params = {"q": q, "fl[]": FIELDS, "rows": 500, "page": page, "output": "json"}
        d = get("https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(params, doseq=True))
        docs = d["response"]["docs"]
        out += docs
        if len(out) >= d["response"]["numFound"] or not docs:
            return out, d["response"]["numFound"]
        page += 1
        time.sleep(1)


def text(v):
    if isinstance(v, list):
        return " ".join(map(str, v))
    return str(v or "")


def prefilter(doc):
    blob = (text(doc.get("title")) + " " + text(doc.get("description")) + " " + text(doc.get("subject"))).lower()
    return bool(re.search(r"fox\s*kids|foxkids|jetix", blob))


def stage_search():
    hits, counts = {}, {}
    for q in QUERIES:
        docs, n = search(q)
        counts[q] = n
        for doc in docs:
            hits.setdefault(doc["identifier"], {**doc, "queries": []})["queries"].append(q)
        print(f"{n:5d}  {q}", file=sys.stderr)
        time.sleep(1)
    (RAW / "ia_search.json").write_text(json.dumps({"query_counts": counts, "hits": hits}, indent=1))
    print(len(hits), "unique hits", file=sys.stderr)


def stage_metadata(ids=None):
    hits = json.loads((RAW / "ia_search.json").read_text())["hits"]
    meta_path = RAW / "ia_metadata.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    todo = ids if ids is not None else [i for i, d in hits.items() if prefilter(d)]
    for n, ident in enumerate(todo):
        if ident in meta:
            continue
        try:
            m = get(f"https://archive.org/metadata/{urllib.parse.quote(ident)}")
        except Exception as e:
            print("metadata failed", ident, e, file=sys.stderr)
            continue
        files = [{k: f.get(k) for k in ("name", "format", "length", "size", "source")} for f in m.get("files", [])
                 if f.get("source") == "original" or f.get("length")]
        meta[ident] = {"metadata": m.get("metadata", {}), "files": files}
        if n % 25 == 0:
            meta_path.write_text(json.dumps(meta, indent=1))
            print(n, "/", len(todo), file=sys.stderr)
        time.sleep(0.8)
    meta_path.write_text(json.dumps(meta, indent=1))
    print(len(meta), "with metadata", file=sys.stderr)


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else "all"
    if stage in ("search", "all"):
        stage_search()
    if stage == "metadata":
        stage_metadata(sys.argv[2:] or None)
    elif stage == "all":
        stage_metadata()
