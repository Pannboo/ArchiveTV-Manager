"""Strip personal e-mail addresses from the raw collections before committing.

Internet Archive metadata exposes each uploader's account e-mail. They are
replaced by the same anonymised key build.py uses ("ia-uploader-<sha1[:8]>"),
and any other e-mail-looking string in titles/descriptions is redacted.
Idempotent: safe to run again after re-collecting.
"""
import hashlib, json, re
from pathlib import Path

RAW = Path(__file__).resolve().parent.parent / "raw"
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def anon(s):
    if not s or str(s).startswith("ia-uploader-"):
        return s
    return "ia-uploader-" + hashlib.sha1(str(s).encode()).hexdigest()[:8]


def scrub(o, ia):
    """ia=True: also anonymise 'uploader' fields (IA puts account e-mails there; YouTube has public channel names)."""
    if isinstance(o, dict):
        return {(anon(k) if EMAIL.fullmatch(k) else k): (anon(v) if ia and k == "uploader" and isinstance(v, str) else scrub(v, ia))
                for k, v in o.items()}
    if isinstance(o, list):
        return [scrub(x, ia) for x in o]
    if isinstance(o, str):
        return EMAIL.sub("[email removed]", o)
    return o


for name in ["ia_metadata.json", "ia_search.json", "ia_uploader_search.json", "yt_search.json", "yt_details.json"]:
    p = RAW / name
    if p.exists():
        p.write_text(json.dumps(scrub(json.loads(p.read_text()), name.startswith("ia_")), indent=1, ensure_ascii=False))
        print("sanitised", name)
