"""Pick which YouTube search hits deserve a full page read (yt_details.py).

Title-only triage of raw/yt_search.json:
- reject_title(): clear non-UK / out-of-window / fan-made titles -> never read
- UK-titled or plausibly-UK ambiguous titles -> raw/yt_shortlist.txt
The same rules are reused by build.py so rejections are counted with reasons.
"""
import json, re
from pathlib import Path

RAW = Path(__file__).resolve().parent.parent / "raw"

FOX = re.compile(r"fox ?kids|jetix|sky ?(one|2|two|digital)|national geographic|bskyb", re.I)
CALLSIGN = re.compile(r"\b(W|K)[A-Z]{2,3}(-TV)?\b")
UK = re.compile(r"\bUK\b|britain|british|\bsky\b|sky ?(one|2|two|digital)|national geographic|ireland|bskyb|\bGMTV\b|\bITV\b", re.I)

REJECT_RULES = [
    ("fan_made", r"my AU|\bAU\)|mockup|remake|revival|fan.?made|custom|concept|g major|style\)|templates|totally real|"
                 r"jhughes|vision\)|\(MLP\)|recreation|plushlandia|nogland|sunland|porlatia|greecela|my fox kids|"
                 r"20th anniversary|accidentally|branding \(20|evolution of|rizer|loquendo|\bwhy jetix\b|what happened|"
                 r"history of fox kids|complete history|nostalgia critic|every fox kids show|do you remember|how many shows|"
                 r"retro reviews|origins:"),
    ("other_country", r"\bUSA\b|\bUS\b|latin|latinoam|brasil|brazil|polska|polsk|españa|espa[ñn]a|spain|deutsch|german|"
                      r"nederland|\bNL\b|dutch|fran[cç]|\bFR\b|italia|ital|hungar|\bHUN\b|magyar|russia|\bRUS\b|isra|greek|"
                      r"turk|czech|\bCZ\b|romania|australia|japan|\bCEE?\b|norweg|canada|tanda|intervalo|zapowied|reklam|"
                      r"comercial|propaganda|straks|upoutávka|škodíci|karaluchy|za chwil|заставк|wuschpunch|nick uk|cnbc"),
    ("us_fox_kids", r"saturday morning|retro rewind|kids ?wb|countdown|tick watch|split screen|affiliate|kay-bee|"
                    r"\b\d{4}-\d{2} \| Fox Kids \| (?!.*UK)|premiere commercial|nostalgia society|fox 31|"
                    r"woody woodpecker promo usa|upfront|awards spectacular|halloweekend|hallo-weekend|marathon \||"
                    r"6 hours|halloween screams|commercial-free|it's on fox|club episode|"
                    r"\[(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* (\d{1,2}, )?\d{4}\]|"
                    r"\bcommercials?\b(?!.*\bUK\b)|abc family|toon disney|en español|disney radio"),
    ("before_or_after_window", r"\b(199[0-5])\b|\b20(0[6-9]|1\d|2\d)\b|disney xd|\b(2005)\b(?!.*200[0-4])"),
    ("home_video_or_merch", r"\bdvd\b(?!.*promo)|vhs trailer|vhs opening|video logo|home entertainment|20th century fox ?/|"
                            r"saban international|teletoon|toei|happy meal|\bcd\b|annual|soundtrack|theme song|lyrics"),
    ("not_fox_kids", r"^(?!.*fox ?kids)(?!.*jetix).*sky one|impact pictures|^(?!.*fox ?kids).*sky sports|"
                     r"^(?!.*fox ?kids).*national geographic"),
]


def reject_title(title: str):
    t = title or ""
    if not FOX.search(t):
        return "no_fox_kids_in_title"
    for reason, pat in REJECT_RULES:
        if re.search(pat, t, re.I):
            if reason == "other_country" and re.search(r"\bUK\b", t):
                continue
            if reason == "before_or_after_window" and re.search(r"\b(199[6-9]|200[0-4])\b", t) and not re.search(r"disney xd", t, re.I):
                continue
            return reason
    if CALLSIGN.search(t) and not re.search(r"\bUK\b", t):
        return "us_fox_kids"
    return None


def main():
    d = json.loads((RAW / "yt_search.json").read_text())
    short = [i for i, v in d["videos"].items() if reject_title(v["title"]) is None]
    (RAW / "yt_shortlist.txt").write_text("\n".join(short) + "\n")
    print(len(short), "shortlisted of", len(d["videos"]))


if __name__ == "__main__":
    main()
