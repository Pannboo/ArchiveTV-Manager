"""Air-date parsing from titles/descriptions. Never invents a date: returns
None unless the text states one. UK numeric dates are read day-first.

parse(text) -> dict(date=ISO at its precision, precision=day|month|year,
                    kind=day|month|season|year|range, start=YYYY-MM-DD, end=YYYY-MM-DD, text=matched phrase)
"""
import calendar, re

MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})
MONTHS["sept"] = 9
MON = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
DOW = r"(?:(?:mon|tues|wednes|thurs|fri|satur|sun)day,?\s+)?"
ORD = r"(\d{1,2})(?:st|nd|rd|th)?"
YEAR = r"((?:19|20)\d{2})"
SEASONS = {"spring": (3, 5), "summer": (6, 8), "autumn": (9, 11), "fall": (9, 11), "winter": (12, 2),
           "christmas": (12, 12), "easter": (3, 4), "half term": None}


def _last(y, m):
    return calendar.monthrange(y, m)[1]


def _day(y, m, d, text):
    try:
        if not (1 <= m <= 12 and 1 <= d <= _last(y, m)):
            return None
    except Exception:
        return None
    iso = f"{y:04d}-{m:02d}-{d:02d}"
    return {"date": iso, "precision": "day", "kind": "day", "start": iso, "end": iso, "text": text}


def _month(y, m, text):
    return {"date": f"{y:04d}-{m:02d}", "precision": "month", "kind": "month",
            "start": f"{y:04d}-{m:02d}-01", "end": f"{y:04d}-{m:02d}-{_last(y, m):02d}", "text": text}


def _year(y, text):
    return {"date": f"{y:04d}", "precision": "year", "kind": "year", "start": f"{y}-01-01", "end": f"{y}-12-31", "text": text}


def parse(text: str):
    if not text:
        return None
    t = text.replace("’", "'")
    # 18th October 1996 / Friday 13th September 2002
    m = re.search(DOW + ORD + r"\s+(?:of\s+)?" + MON + r",?\s+" + YEAR, t, re.I)
    if m:
        return _day(int(m.group(3)), MONTHS[m.group(2).lower()[:3]], int(m.group(1)), m.group(0))
    # October 18th 1996 / May 18th, 2002 / Dec 23 1998
    m = re.search(DOW + MON + r"\.?\s+" + ORD + r",?\s+" + YEAR, t, re.I)
    if m:
        return _day(int(m.group(3)), MONTHS[m.group(1).lower()[:3]], int(m.group(2)), m.group(0))
    # 10/10/2002, 1/3/97, 2/5/2000, 06.10.2002 (UK: day first)
    m = re.search(r"\b(\d{1,2})[/.](\d{1,2})[/.](\d{4}|\d{2})\b", t)
    if m:
        y = int(m.group(3)); y = y + (1900 if y > 50 else 2000) if y < 100 else y
        return _day(y, int(m.group(2)), int(m.group(1)), m.group(0))
    # 2002-09-13
    m = re.search(r"\b" + YEAR + r"-(\d{2})-(\d{2})\b", t)
    if m:
        return _day(int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(0))
    # range: 1998-2000, 1998 - 2000, (2002-2004)
    m = re.search(r"\b" + YEAR + r"\s*[-–/]\s*" + r"((?:19|20)\d{2}|\d{1,2})\b(?!-\d)", t)
    if m and not re.search(r"\b" + YEAR + r"-\d{2}\s*\|", t):
        y1 = int(m.group(1)); y2 = m.group(2); y2 = int(y2) if len(y2) == 4 else (y1 // 10) * 10 + int(y2) if len(y2) == 1 else (y1 // 100) * 100 + int(y2)
        if 0 < y2 - y1 <= 12:
            return {"date": f"{y1}/{y2}", "precision": "year", "kind": "range", "start": f"{y1}-01-01",
                    "end": f"{y2}-12-31", "text": m.group(0)}
    # 1996-05 | (yyyy-mm prefix used by some uploaders)
    m = re.search(r"\b" + YEAR + r"-(\d{2})\b", t)
    if m and 1 <= int(m.group(2)) <= 12:
        return _month(int(m.group(1)), int(m.group(2)), m.group(0))
    # February, March 2002
    m = re.search(MON + r"\s*(?:,|and|&|/)\s*" + MON + r",?\s+" + YEAR, t, re.I)
    if m:
        y = int(m.group(3)); a = MONTHS[m.group(1).lower()[:3]]; b = MONTHS[m.group(2).lower()[:3]]
        return {"date": f"{y}-{a:02d}/{b:02d}", "precision": "month", "kind": "range", "start": f"{y}-{a:02d}-01",
                "end": f"{y}-{b:02d}-{_last(y, b):02d}", "text": m.group(0)}
    # (early|late|mid|c.) February 2002
    m = re.search(r"(?:early|late|mid|c\.|circa)?\s*" + MON + r"\.?,?\s+" + YEAR, t, re.I)
    if m:
        r = _month(int(m.group(2)), MONTHS[m.group(1).lower()[:3]], m.group(0).strip())
        return r
    # seasons
    m = re.search(r"\b(spring|summer|autumn|fall|winter|christmas|easter)\s+(?:of\s+)?" + YEAR, t, re.I)
    if m:
        y = int(m.group(2)); a, b = SEASONS[m.group(1).lower()]
        ys, ye = (y, y + 1) if a > b else (y, y)
        return {"date": f"{y} {m.group(1).lower()}", "precision": "year", "kind": "season",
                "start": f"{ys}-{a:02d}-01", "end": f"{ye}-{b:02d}-{_last(ye, b):02d}", "text": m.group(0)}
    # (early|late) 2001 / bare year
    m = re.search(r"(?:early|late|mid|c\.|circa)?\s*\b" + YEAR + r"\b", t, re.I)
    if m:
        return _year(int(m.group(1)), m.group(0).strip())
    m = re.search(r"\((\d{2})\)|'(\d{2})\b", t)
    if m:
        y = int(m.group(1) or m.group(2)); y += 1900 if y > 50 else 2000
        if 1996 <= y <= 2005:
            return _year(y, m.group(0))
    return None


if __name__ == "__main__":
    for s in ["Fox Kids Ads and Continuity Friday 13th September 2002", "Fox Kids UK Pre Launch Continuity October 18th 1996",
              "Saturday May 18th 2002", "Fox Kids UK clips and ads (10/10/2002)", "Fox Kids UK AB (FV) 1st Promo (1/3/97)",
              "Fox Kids UK Schedule 2/5/2000", "Fox Kids UK Closedown National Geographic Start-Up (Dec 23 1998)",
              "(February, March 2002)", "c.Sep/Oct 2002", "clips and ads (summer 2003)", "Promo Compilation - 1998-2000",
              "1996-05 | Fox Kids UK | Zeo", "Fox Kids (UK) // Ident (97)", "Fox Kids UK Ident (2002-2004)", "late December 1998",
              "Adverts & Promos - Early 2001", "Fox Kids UK - Continuity (1st November 2001)", "Handover, Autumn 1999",
              "Jetix: Heroes Don't Get Time Off! (2004-07, UK TV Promos)", "Fox Kids UK promo (1997/8)"]:
        print(s, "->", parse(s))
