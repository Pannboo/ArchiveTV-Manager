"""Build recordings.json, rejected.json and coverage_data.json from the raw
collections (raw/ia_*.json, raw/yt_*.json) plus the hand curation in
curation.py. Metadata only; nothing is downloaded.

    python scripts/build.py
"""
import hashlib, json, re, sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RAW = ROOT / "raw"
sys.path.insert(0, str(HERE))
import airdate  # noqa: E402
from curation import IA, YT, DUPLICATES, MIXED  # noqa: E402
from yt_shortlist import reject_title  # noqa: E402

WINDOW = ("1996-10-01", "2004-12-31")

CLASS_RULES = [  # first match wins; applied to the title (then description) when curation gives no class
    ("prelaunch", r"pre.?launch"),
    ("block", r"tv recording|vhs recording|full episodes|block\b|hours? of"),
    ("adverts", r"\b(adverts?|ads|ad breaks?|commercials?)\b"),
    ("continuity", r"continuity|closedown|sign.?on|handover|start.?up|next\b|coming up|bumpers?|in 15 minutes|links?\b"),
    ("ident", r"\bidents?\b|\bids?\b|logos?\b"),
    ("promo", r"promos?\b|trailer|teaser|advert\b|spot\b|this week"),
    ("programme", r"episode|\bS\d+E\d+\b|opening|intro"),
]


def classify(text):
    for cls, pat in CLASS_RULES:
        if re.search(pat, text or "", re.I):
            return cls
    return "other"


def anon(s):
    if not s or str(s).startswith("ia-uploader-"):
        return s or None
    return "ia-uploader-" + hashlib.sha1(s.encode()).hexdigest()[:8]


def credited(desc):
    m = re.search(r"thanks to ([\w .'-]{3,40}?)(?: for|\.|,|$)", desc or "", re.I)
    return m.group(1).strip() if m else None


def clean(s):
    s = re.sub(r"<[^>]+>", " ", str(s or ""))
    s = s.replace("&amp;", "&").replace("&nbsp;", " ")
    return re.sub(r"\s+", " ", s).strip()


def length(files):
    vals = []
    for f in files:
        try:
            vals.append(float(f.get("length")))
        except (TypeError, ValueError):
            pass
    return round(max(vals), 1) if vals else None


def ia_items():
    meta = json.loads((RAW / "ia_metadata.json").read_text())
    for ident, v in meta.items():
        md = v["metadata"]
        title = clean(md.get("title") if not isinstance(md.get("title"), list) else md["title"][0])
        desc = clean(md.get("description") if not isinstance(md.get("description"), list) else " ".join(md["description"]))
        yield {"source": "internet_archive", "id": ident, "url": f"https://archive.org/details/{ident}", "title": title,
               "description": desc, "uploader": anon(md.get("uploader")), "credited_source": credited(desc),
               "duration_s": length(v["files"]), "published": str(md.get("date") or md.get("publicdate") or "")[:10] or None,
               "ia_date_field": md.get("date")}


def yt_items():
    search = json.loads((RAW / "yt_search.json").read_text())["videos"]
    details = json.loads((RAW / "yt_details.json").read_text()) if (RAW / "yt_details.json").exists() else {}
    for vid, v in search.items():
        d = details.get(vid) or {}
        yield {"source": "youtube", "id": vid, "url": f"https://www.youtube.com/watch?v={vid}",
               "title": (d.get("title") or v.get("title") or "").strip(), "description": clean(d.get("description")),
               "uploader": d.get("uploader"), "credited_source": credited(d.get("description")),
               "duration_s": d.get("duration") or v.get("duration"), "published": d.get("upload_date"),
               "page_read": vid in details and not d.get("gone"), "page_unavailable": bool(d.get("gone"))}


def in_window(start, end):
    return not (end < WINDOW[0] or start > WINDOW[1])


def build():
    kept, rejected = [], []
    for item in list(ia_items()) + list(yt_items()):
        table = IA if item["source"] == "internet_archive" else YT
        cur = table.get(item["id"])
        if cur is None:
            # Not hand-reviewed: count it with a title-based reason (YouTube) or as unreviewed noise (IA).
            if item["source"] == "youtube":
                reason = reject_title(item["title"]) or "no_uk_evidence"
            else:
                reason = "not_fox_kids_uk_title_or_description"
            rejected.append({"source": item["source"], "id": item["id"], "title": item["title"], "reason": reason,
                             "how": "title_rule" if item["source"] == "youtube" else "search_noise"})
            continue
        if cur.get("reject"):
            rejected.append({"source": item["source"], "id": item["id"], "title": item["title"], "reason": cur["reject"],
                             "how": "reviewed", "note": cur.get("note")})
            continue
        text = item["title"]
        date = None
        if cur.get("date"):
            date = cur["date"]  # explicit curation: {"date","precision","kind","start","end","text","from"}
        else:
            date = airdate.parse(item["title"])
            src = "title"
            if date is None and cur.get("date_from_description"):
                date = airdate.parse(item["description"]); src = "description"
            if date:
                date["from"] = src
        rec = {
            "source": item["source"], "id": item["id"], "url": item["url"], "title": item["title"],
            "uploader": item["uploader"], "credited_tape_source": item.get("credited_source"),
            "class": cur.get("class") or classify(text),
            "also_contains": cur.get("also", []),
            "air_date": date["date"] if date else None,
            "air_date_precision": date["precision"] if date else "unknown",
            "air_date_kind": date["kind"] if date else None,
            "air_from": date["start"] if date else None, "air_to": date["end"] if date else None,
            "air_date_text": date.get("text") if date else None, "air_date_from": date.get("from") if date else None,
            "pinned_days": cur.get("pinned_days", []),
            "duration_s": item["duration_s"], "partial": cur.get("partial", None),
            "provenance": cur.get("provenance", "off_air"),
            "uk_confidence": cur.get("uk_confidence", "stated"),
            "mixed_channels": item["id"] in MIXED,
            "published": item["published"], "duplicate_of": DUPLICATES.get(item["id"]),
            "shows": cur.get("shows", []), "notes": cur.get("note"),
        }
        if item["source"] == "youtube":
            rec["page_read"] = item.get("page_read")
            if item.get("page_unavailable"):
                rec["notes"] = ((rec["notes"] + " ") if rec["notes"] else "") + "(Video page 'not available' when read: region-blocked or withdrawn; title/length from search listing.)"
        if date and not in_window(date["start"], date["end"]):
            rejected.append({"source": item["source"], "id": item["id"], "title": item["title"],
                             "reason": "outside_window", "how": "reviewed", "note": cur.get("note")})
            continue
        kept.append(rec)
    kept.sort(key=lambda r: (r["air_from"] or "9999", r["source"], r["title"]))
    (ROOT / "recordings.json").write_text(json.dumps(kept, indent=1, ensure_ascii=False) + "\n")
    # Internet Archive search hits whose metadata was never fetched: bucket them by title for the record.
    search = json.loads((RAW / "ia_search.json").read_text())["hits"]
    fetched = set(json.loads((RAW / "ia_metadata.json").read_text()))
    buckets = Counter()
    for ident, h in search.items():
        if ident in fetched:
            continue
        t = " ".join(h["title"]) if isinstance(h.get("title"), list) else str(h.get("title") or "")
        if not re.search(r"fox\s*kids|foxkids|jetix", t, re.I):
            buckets["fox_kids_only_in_description_or_unrelated"] += 1
        elif re.search(r"jetix", t, re.I) and not re.search(r"fox", t, re.I):
            buckets["jetix_other_country_or_post_2004"] += 1
        elif re.search(r"\b(W|K)[A-Z]{2,3}\b|WOC|saturday", t):
            buckets["us_fox_kids"] += 1
        else:
            buckets["fox_kids_title_no_uk_clue (US/other countries/home video/games/music)"] += 1
    summary = {
        "ia_search_hits_total": len(search),
        "ia_search_hits_not_fetched_by_bucket": dict(buckets.most_common()),
        "yt_search_hits_total": len(json.loads((RAW / "yt_search.json").read_text())["videos"]),
        "counts_by_reason": dict(Counter(r["reason"] for r in rejected).most_common()),
        "counts_by_source": dict(Counter(r["source"] for r in rejected)),
        "note": ("YouTube hits never page-read were rejected on title rules (scripts/yt_shortlist.py); "
                 "'search_noise' are Internet Archive search hits whose title/description never named Fox Kids UK "
                 "(games, DVDs, US blocks, other countries) and were not hand-reviewed. 'reviewed' rows were read by hand."),
        "items": sorted(rejected, key=lambda r: (r["how"] != "reviewed", r["reason"], r["title"])),
    }
    (ROOT / "rejected.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False) + "\n")
    print(len(kept), "kept;", len(rejected), "rejected", file=sys.stderr)
    print(Counter((r["source"], r["class"]) for r in kept), file=sys.stderr)
    return kept, rejected


if __name__ == "__main__":
    build()
