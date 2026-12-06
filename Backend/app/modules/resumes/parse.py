"""
Rule-based resume parser (R1.4): Extracted lines -> ResumeDocument.

Deterministic and needs no AI key. It copies what the resume says and never adds facts; fields it
is unsure about get a low confidence so the review screen can ask the user.
"""
import re
import unicodedata
from datetime import date
from typing import Dict, List, Optional, Tuple

import phonenumbers

from app.modules.resumes import taxonomy
from app.modules.resumes.extract import Extracted, Line
from app.modules.resumes.schema import (
    Award, Basics, Certificate, Education, Extra, Language, Link, Project, ResumeDocument, Skill, Work,
)
from app.modules.resumes.vocabulary import SCORE, TITLE, find_degree, heading_key, is_institution, is_location

PARSER_VERSION = "rules-1"

EMAIL = re.compile(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
URL = re.compile(r"(?:https?://)?(?:www\.)?(?:[a-z0-9-]+\.)+(?:com|org|net|io|dev|me|in|co|ai|app|tech|site|info|uk|de|fr|eu|us|xyz|edu|page|design|sh)"
                 r"(?:/[^\s|,;<>()]*)?", re.I)
PROFILE = re.compile(r"(?:linkedin|github|gitlab|behance|dribbble|kaggle|leetcode|medium|stackoverflow|hackerrank|codechef|codeforces)\.(?:com|net)", re.I)
MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
ONE = rf"(?:{MONTH}\.?,?\s*['’]?\d{{2,4}}|(?:0?[1-9]|1[0-2])\s?[/.]\s?(?:19|20)\d\d|(?:19|20)\d\d[-/](?:0[1-9]|1[0-2])|(?:19|20)\d\d)"
NOW = r"(?:present|current(?:ly)?|now|ongoing|till date|to date|till now|today|date)"
RANGE = re.compile(rf"\(?\b({ONE})\s*(?:[-–—−~]+|to|until|till)\s*({ONE}|{NOW}|(?:19|20)?\d\d(?!\d))(?![\w])\)?", re.I)
RANGE_SHORT = re.compile(rf"\(?\b({MONTH})\.?\s*(?:[-–—]|to)\s*({MONTH}\.?,?\s*(?:19|20)\d\d)\)?", re.I)
SINCE = re.compile(rf"\b(?:since|from)\s+({ONE})", re.I)
SINGLE = re.compile(rf"\(?\b({ONE})(?![\w/])\)?", re.I)
MONTH_NO = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
LINK_LINE = re.compile(r"^(?:(?:git ?hub|live|demo|link|url|website|repo(?:sitory)?|source(?: code)?|project link)\s*(?:link)?\s*[:\-–|]?\s*)?"
                       r"(?:https?://)?(?:www\.)?(?:[a-z0-9-]+\.)+[a-z]{2,6}(?:/\S*)?$", re.I)
STATUS = re.compile(r"^\(?(?:in progress|completed|ongoing|live|deployed)\)?$", re.I)
SEP = re.compile(r"\s*[|•·●]\s*|\t|\s+[–—]\s+|\s+-\s+|\s+@\s+")


def parse(doc: Extracted) -> ResumeDocument:
    out = ResumeDocument(source="rule_based")
    sections, extras = _sections(doc.lines)
    _basics(out, sections.get("header", []) + sections.get("contact", []), doc)
    if sections.get("summary"):
        out.basics.summary = _paragraph(sections["summary"])
        _conf(out, "basics.summary", 0.9 if len(out.basics.summary) > 30 else 0.6)
    _work(out, sections.get("work", []))
    _education(out, sections.get("education", []))
    _projects(out, sections.get("projects", []))
    _skills(out, sections.get("skills", []))
    _items(out, sections)
    for title, lines in extras:
        texts = _items_of(lines)
        if texts:
            out.extra.append(Extra(title=title[:300], lines=[t[:2000] for t in texts][:200]))
    return out


def _conf(out: ResumeDocument, path: str, value: float) -> None:
    out.confidence[path] = round(value, 2)


# ---------------------------------------------------------------- sections

def _sections(lines: List[Line]) -> Tuple[Dict[str, List[Line]], List[Tuple[str, List[Line]]]]:
    sections: Dict[str, List[Line]] = {}
    extras: List[Tuple[str, List[Line]]] = []
    current = "header"
    named: Optional[List[Line]] = None
    sizes = sorted(l.size for l in lines)
    body = sizes[len(sizes) // 2] if sizes else 0
    seen_name = False
    biggest = max(sizes, default=0)
    for l in lines:
        key = l.heading
        if not key and not l.bullet:
            key, rest = _inline_heading(l)
            if key:
                current, named = key, None
                if key == "extra":
                    named = []
                    extras.append((l.text.split(":")[0], named))
                if rest:
                    (named if named is not None else sections.setdefault(key, [])).append(
                        Line(rest, l.x0, l.top, l.size, False, l.bullet))
                continue
        if key:
            current, named = key, None
            if key == "extra":
                named = []
                extras.append((l.text, named))
            continue
        if l.new_column:
            # the header usually ends with the first column; only a bigger font brings it back
            current, named = "header", None
        if current != "header" and not seen_name and l.size == biggest and l.size > body * 1.35:
            current, named = "header", None
        if l.size == biggest:
            seen_name = True
        if current not in ("header",) and _unknown_heading(l, body):
            named = []
            current = "extra"
            extras.append((l.text, named))
            continue
        (named if named is not None else sections.setdefault(current, [])).append(l)
    return sections, extras


def _inline_heading(l: Line):
    """ "Languages: English, Hindi" at the start of a line, bold or not. """
    m = re.match(r"^([A-Za-z &/]{4,32})\s*:\s*(.*)$", l.text)
    if m:
        key = heading_key(m.group(1))
        # these words are also common skill-group labels, so they only count as a section outside lists
        if key in ("languages", "certificates", "awards", "extra", "summary") and (l.bold or key in ("summary", "extra")) \
                and m.group(1).strip().lower() not in ("languages", "language", "technologies"):
            return key, m.group(2).strip()
    return None, ""


def _unknown_heading(l: Line, body: float) -> bool:
    t = l.text
    return (not l.bullet and t.isupper() and 4 <= len(t) <= 40 and len(t.split()) <= 4 and not re.search(r"\d|[,|\t:@]", t)
            and (l.bold and l.size > body + 0.9) and not TITLE.search(t) and not is_institution(t))


def _joined(lines: List[Line]) -> List[Line]:
    """Attach wrapped continuation lines to the bullet they belong to."""
    out: List[Line] = []
    bullet_x: Optional[float] = None
    for l in lines:
        prev = out[-1] if out else None
        if l.bullet:
            bullet_x = l.x0
        elif prev is not None and prev.bullet and "\t" not in l.text and not RANGE.search(l.text) and bullet_x is not None \
                and l.x0 > bullet_x + 3 and not (l.bold and not prev.bold):
            prev.text = prev.text[:-1] + l.text if re.search(r"[a-z]-$", prev.text) else f"{prev.text} {l.text}"
            continue
        elif prev is not None and prev.bullet and re.match(r"^[a-z(]", l.text) and not prev.text.rstrip().endswith("."):
            prev.text = f"{prev.text} {l.text}"
            continue
        out.append(Line(l.text, l.x0, l.top, l.size, l.bold, l.bullet, None, l.new_column))
    return out


def _paragraph(lines: List[Line]) -> str:
    return " ".join(l.text.replace("\t", " ") for l in lines).strip()[:5000]


# ---------------------------------------------------------------- dates

def _date(s: str) -> str:
    s = s.strip().lower()
    m = re.match(rf"({MONTH})\.?,?\s*['’]?(\d{{2,4}})$", s)
    if m:
        y = int(m.group(2))
        y = y if y > 99 else (2000 + y if y <= date.today().year % 100 + 8 else 1900 + y)
        return f"{y:04d}-{MONTH_NO[m.group(1)[:3]]:02d}"
    m = re.match(r"(\d{1,2})\s?[/.]\s?(\d{4})$", s)
    if m:
        return f"{m.group(2)}-{int(m.group(1)):02d}"
    m = re.match(r"(\d{4})[-/](\d{2})$", s)
    if m:
        return f"{m.group(1)}-{m.group(2)}"
    return s if re.fullmatch(r"(?:19|20)\d\d", s) else ""


def _take_range(text: str):
    """(start, end, current, text without the dates) or None."""
    m = RANGE.search(text)
    if m:
        start, raw = _date(m.group(1)), m.group(2)
        current = bool(re.fullmatch(NOW, raw.strip(), re.I))
        end = "" if current else _date(raw)
        if not current and not end and re.fullmatch(r"\d\d", raw.strip()) and start:
            end = start[:2] + raw.strip()
        return start, end, current, (text[:m.start()] + "\t" + text[m.end():])
    m = RANGE_SHORT.search(text)
    if m:
        end = _date(m.group(2))
        return f"{end[:4]}-{MONTH_NO[m.group(1).lower()[:3]]:02d}", end, False, text[:m.start()] + "\t" + text[m.end():]
    m = SINCE.search(text)
    if m:
        return _date(m.group(1)), "", True, text[:m.start()] + "\t" + text[m.end():]
    return None


def _tidy(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip(" \t,;|–—-•·").strip()


# ---------------------------------------------------------------- basics

def _basics(out: ResumeDocument, lines: List[Line], doc: Extracted) -> None:
    b = Basics()
    text = "\n".join(l.text for l in lines)
    whole = doc.text
    m = EMAIL.search(text) or EMAIL.search(whole)
    if m:
        b.email = m.group()
        _conf(out, "basics.email", 0.98)
    else:
        _conf(out, "basics.email", 0.0)
    phone, raw = _phone(text) or _phone(whole[:3000]) or ("", "")
    b.phone = phone
    _conf(out, "basics.phone", 0.95 if phone else 0.0)

    links = []
    for m in URL.finditer(EMAIL.sub(" ", text)):
        u = m.group().rstrip("/.")
        if PROFILE.search(u) or ("/" in u) or not re.search(r"\.(?:js|net|io)$", u, re.I) or u.lower().startswith(("http", "www")):
            links.append(u)
    for m in URL.finditer(EMAIL.sub(" ", whole)):
        if PROFILE.search(m.group()) and "linkedin.com/in" in m.group().lower():
            links.append(m.group().rstrip("/."))
    for uri in doc.links:
        path = re.sub(r"^https?://", "", uri).rstrip("/").split("/")[1:]
        if PROFILE.search(uri) and (len(path) == 1 or path[:1] == ["in"]):      # a profile, not a project repository
            links.append(uri.rstrip("/"))
    seen = set()
    for u in links:
        k = re.sub(r"^https?://(?:www\.)?|^www\.", "", u.lower()).rstrip("/")
        if k not in seen:
            seen.add(k)
            label = next((n for n in ("LinkedIn", "GitHub", "GitLab", "Behance", "Dribbble", "Kaggle", "LeetCode", "Medium") if n.lower() in k), "Website")
            try:
                b.links.append(Link(label=label, url=u))
            except ValueError:
                pass
    b.links = b.links[:20]

    # What is left of the header after contact details: name, headline, location
    big = max((l.size for l in lines), default=0)
    parts: List[Tuple[Line, str]] = []
    for l in lines:
        t = URL.sub("\t", EMAIL.sub("\t", l.text))
        t = "".join("\t" if unicodedata.category(c) in ("So", "Sk") else c for c in t)     # icons
        if raw:
            t = t.replace(raw, "\t")
        t = re.sub(r"\b(?:e-?mail|phone|mobile|mob|tel|contact|address|location|linkedin|github|portfolio|website)\s*[:\-]", "\t", t, flags=re.I)
        for p in re.split(r"\s*[|•·●]\s*|\t|\s{3,}", t):
            p = _tidy(p)
            if p and not re.fullmatch(r"[\W\d]+", p) and not re.fullmatch(r"(?:linkedin|github|portfolio|website|email|phone|leetcode|kaggle)", p, re.I):
                parts.append((l, p))
    name_i = None
    for i, (l, p) in enumerate(parts):
        words = p.split()
        if l.size >= big - 0.1 and 1 <= len(words) <= 5 and not re.search(r"\d", p) and not heading_key(p):
            name_i = i
            break
    if name_i is None:
        name_i = next((i for i, (_, p) in enumerate(parts) if 2 <= len(p.split()) <= 4 and not re.search(r"\d", p) and not is_location(p)
                       and not TITLE.search(p)), None)
    if name_i is not None:
        name = parts[name_i][1]
        b.name = name.title() if name.isupper() else name
        distinct = parts[name_i][0].size > 1.2 * (sorted(l.size for l in doc.lines)[len(doc.lines) // 2] or 1)
        _conf(out, "basics.name", 0.95 if distinct and 2 <= len(name.split()) <= 4 else 0.55)
        parts.pop(name_i)
    else:
        _conf(out, "basics.name", 0.0)

    for i, (_, p) in enumerate(parts):
        if is_location(p) and not TITLE.search(p):
            b.location = p
            parts.pop(i)
            break
    _conf(out, "basics.location", 0.85 if b.location else 0.3)

    rest = [(l, p) for l, p in parts if 2 <= len(p)]
    for i, (_, p) in enumerate(rest):
        if len(p.split()) <= 8 and (TITLE.search(p) or (i == 0 and len(p.split()) <= 5 and not p.endswith("."))) and not re.search(r"\d{4,}", p):
            b.headline = p
            rest.pop(i)
            break
    if b.headline:
        _conf(out, "basics.headline", 0.85 if TITLE.search(b.headline) else 0.5)
    long = [p for _, p in rest if len(p.split()) > 8]
    if long:
        b.summary = " ".join(long)
        _conf(out, "basics.summary", 0.6)
    out.basics = b


def _phone(text: str) -> Optional[Tuple[str, str]]:
    for region in ("US", "IN", "GB"):
        for m in phonenumbers.PhoneNumberMatcher(text, region, leniency=phonenumbers.Leniency.POSSIBLE):
            raw = m.raw_string
            digits = re.sub(r"\D", "", raw)
            if not 8 <= len(digits) <= 15 or re.fullmatch(r"(?:19|20)\d\d\D+(?:19|20)\d\d", raw.strip()):
                continue
            if phonenumbers.is_valid_number(m.number) or raw.strip().startswith(("+", "(")) or len(digits) == 10:
                return raw.strip(), raw
    return None


# ---------------------------------------------------------------- work

def _work(out: ResumeDocument, lines: List[Line]) -> None:
    lines = _joined(lines)
    entries: List[dict] = []
    cur: Optional[dict] = None
    pending_month = ""
    for l in lines:
        text = l.text
        found = None if l.bullet else _take_range(text)
        if cur is not None and not l.bullet and LINK_LINE.match(text.strip()):
            u = URL.search(text)
            if u and not cur.get("url"):
                cur["url"] = u.group().rstrip("/")      # "GitHub: github.com/x/y" under a job is its link (Q7.6)
            else:
                cur["bullets"].append(text)
            cur["open"] = False
            continue
        if cur is not None and cur["para"] and cur["open"] and not l.bullet and not found and not l.bold:
            cur["bullets"][-1] += " " + text
            cur["open"] = not text.rstrip().endswith((".", "!", "?"))
            continue
        is_desc = l.bullet or (not found and cur is not None and _is_sentence(text) and not l.bold)
        if is_desc and cur is not None:
            if not l.bullet and cur["bullets"] and cur["open"]:
                cur["bullets"][-1] += " " + text
            else:
                cur["bullets"].append(text)
            cur["para"] = not l.bullet
            cur["open"] = not text.rstrip().endswith((".", "!", "?"))
            continue
        if is_desc and cur is None:
            cur = _new_entry(l)
            entries.append(cur)
            cur["bullets"].append(text)
            continue
        if cur is None or cur["bullets"] or (found and cur["dates"]):
            carried: List[Tuple[str, bool]] = []
            if cur is not None and found and cur["dates"] and not cur["bullets"] and len(cur["head"]) > 2:
                # two entries without bullets: the line above this date range starts the new one
                carried = cur["head"][2:]
                cur["head"] = cur["head"][:2]
            # a date left dangling in a narrow date column ("September 2019 –" / "Present")
            cur = _new_entry(l)
            cur["head"] = carried
            entries.append(cur)
        if found:
            cur["dates"] = found[:3]
            text = found[3]
        else:
            m = re.search(rf"({ONE})\s*[-–—]\s*({MONTH})?\s*(?=\t|$)", text, re.I)
            if m and not cur["dates"]:
                pending_month = m.group(2) or ""
                text = text[:m.start()] + "\t" + text[m.end():]
                cur["dates"] = (_date(m.group(1)), "", False)
                cur["pending"] = True
            elif cur.get("pending"):
                m = re.match(rf"\s*({ONE}|{NOW})\s*(?=\t|$)", text, re.I)
                if m:
                    now = bool(re.fullmatch(NOW, m.group(1), re.I))
                    cur["dates"] = (cur["dates"][0], "" if now else _date(f"{pending_month} {m.group(1)}".strip()), now)
                    cur["pending"] = False
                    text = text[m.end():]
        if _tidy(text):
            cur["head"].append((text, l.bold))
    for cur in entries:
        if not cur["head"] and not cur["bullets"]:
            continue
        n = len(out.work)
        position, company, location, sure = _split_head(cur["head"])
        dates = cur["dates"]
        if position and not company and out.work:
            # several positions under one company heading
            company, location = out.work[-1].company, location or out.work[-1].location
        if not dates:
            joined = " ".join(t for t, _ in cur["head"])
            m = SINGLE.search(joined)
            dates = (_date(m.group(1)), _date(m.group(1)), False) if m else ("", "", False)
            if m:
                position, company, location = (_tidy(SINGLE.sub("", x)) for x in (position, company, location))
        out.work.append(Work(position=position[:300], company=company[:300], location=location[:300], url=cur.get("url", "")[:500],
                             start=dates[0], end=dates[1], current=dates[2], bullets=[x[:2000] for x in cur["bullets"]][:60]))
        _conf(out, f"work.{n}.position", 0.9 if sure and position else 0.4 if position else 0.0)
        _conf(out, f"work.{n}.company", 0.85 if sure and company else 0.4 if company else 0.0)
        _conf(out, f"work.{n}.start", 0.95 if dates[0] else 0.0)
        if len(out.work) >= 60:
            break


def _new_entry(l: Line) -> dict:
    return {"head": [], "bullets": [], "dates": None, "open": False, "para": False}


def _is_sentence(text: str) -> bool:
    return "	" not in text and (len(text) > 75 or (len(text.split()) > 7 and text.rstrip().endswith(".")))


def _split_head(head: List[Tuple[str, bool]]) -> Tuple[str, str, str, bool]:
    """Header lines of a job -> (position, company, location, confident)."""
    parts = [p for text, _ in head for p in (_tidy(x) for x in SEP.split(re.sub(r"\s+at\s+(?=[A-Z])", " | ", text))) if p]
    position = company = location = ""
    pieces: List[str] = []
    title_i = next((i for i, p in enumerate(parts) if TITLE.search(p.split(",")[0])), None)
    if title_i is None:
        title_i = next((i for i, p in enumerate(parts) if TITLE.search(p)), None)
    sure = title_i is not None
    if title_i is None and parts:
        # no known job title: "Company, City" first is the usual order when two header lines exist
        title_i = 1 if len(parts) > 1 and not is_location(parts[1]) else 0
    for i, p in enumerate(parts):
        if i == title_i:
            chunks = [c.strip() for c in p.split(",")]
            k = next((j for j, c in enumerate(chunks) if TITLE.search(c)), 0)
            position = chunks[k]
            if k:                                   # "Company, Title"
                pieces[:0] = chunks[:k]
            pieces += chunks[k + 1:]
        else:
            pieces += [c.strip() for c in p.split(",")]
    pieces = [p for p in pieces if p and not re.fullmatch(r"(?:full|part)[- ]time|internship|contract|freelance|remote|hybrid|on-?site", p, re.I)] \
        + [p for p in pieces if re.fullmatch(r"remote|hybrid", p, re.I)]
    suffix = re.compile(r"^(?:inc|llc|ltd|llp|corp|co|gmbh|plc|pvt ltd|pvt\. ltd|limited)\.?$", re.I)
    if pieces:
        first = 0
        if len(pieces) > 1 and is_location(pieces[0]) and not is_location(pieces[1]):
            first = 1
        company = pieces.pop(first)
        while pieces and suffix.match(pieces[0]):
            company += ", " + pieces.pop(0)
        location = ", ".join(pieces)
        if not location and not company and parts:
            sure = False
    if not company and is_location(location):
        sure = False
    return position, company, location, sure and bool(company)


# ---------------------------------------------------------------- education

_TABLE_HEAD = re.compile(r"\b(?:qualification|degree|course|institut\w*|college|school|board|university|year|percentage|cgpa|score|grade|marks|"
                         r"specialization|passing|class|examination|stream)\b", re.I)


def _education(out: ResumeDocument, lines: List[Line]) -> None:
    lines = _joined(lines)
    entries: List[dict] = []
    cur: Optional[dict] = None

    def fresh():
        nonlocal cur
        cur = {"degree": "", "field": "", "institution": "", "location": "", "start": "", "end": "", "score": "", "bullets": [], "sure": True, "loose": []}
        entries.append(cur)

    in_table = False
    for l in lines:
        cells = [c for c in l.text.split("\t") if c.strip()]
        if len(cells) >= 2 and sum(bool(_TABLE_HEAD.search(c)) and len(c.split()) <= 4 for c in cells) >= len(cells) - 0 and not RANGE.search(l.text) \
                and not any(SINGLE.search(c) for c in cells):
            in_table = True
            continue
        text = l.text
        has_degree, has_inst = bool(find_degree(text)), is_institution(text)
        if in_table and len(cells) >= 3:
            fresh()
        elif l.bullet and cur is not None and not has_degree and not has_inst:
            m = SCORE.search(text)
            if m and not cur["score"] and len(text) < 40:
                cur["score"] = _tidy(text)
            else:
                cur["bullets"].append(text)
            continue
        elif cur is None or (has_degree and cur["degree"] and not (in_table and len(cells) < 2)) or (has_inst and cur["institution"] and (cur["degree"] or has_degree)) \
                or (_take_range(text) and (cur["start"] or cur["end"]) and (has_degree or has_inst or cur["degree"])):
            fresh()
        found = _take_range(text)
        if found and not cur["end"]:
            cur["start"], cur["end"], text = found[0], found[1], found[3]
        m = SCORE.search(text)
        if m and not cur["score"] and not (find_degree(m.group()) and "%" not in m.group()):
            cur["score"] = _tidy(m.group())
            text = text[:m.start()] + "\t" + text[m.end():]
            text = re.sub(r"\(\s*\t\s*\)", "\t", text)
        if not cur["end"] and not found:
            m = re.search(rf"(?:graduat\w+|expected|passed|completed)?\s*:?\s*\(?\b({ONE})\)?(?=\s*(?:\t|$|\||,|\)|[-–—]\s*(?:\t|$)))", text, re.I)
            if m:
                cur["end"] = _date(m.group(1))
                text = text[:m.start()] + "\t" + text[m.end():]
        for part in (_tidy(p) for p in re.split(r"\t|\s*[|•·]\s*|\s+[–—]\s+|\s+-\s+", text)):
            if not part:
                continue
            d = find_degree(part)
            inst = is_institution(part)
            if d and not cur["degree"] and not (inst and d.start() > 0 and not re.search(r",\s*$", part[:d.start()])):
                degree, field, rest = _degree(part, d)
                cur["degree"], cur["field"] = degree, field or cur["field"]
                if rest and not cur["institution"]:
                    cur["institution"] = rest
            elif inst and not cur["institution"]:
                cur["institution"] = part
            else:
                cur["loose"].append(part)
    for cur in entries:
        for part in cur["loose"]:
            if re.fullmatch(r"(?:expected|graduated|graduation|year|passing|coursework)\b.*", part, re.I):
                continue
            if is_location(part):
                cur["location"] = cur["location"] or part      # "Noida, Uttar Pradesh" beside the school (Q7.9)
                continue
            if not cur["institution"]:
                cur["institution"], cur["sure"] = part, False
            elif not cur["degree"]:
                cur["degree"], cur["sure"] = part, False
            elif not cur["field"] and len(part.split()) <= 5 and not re.search(r"\d", part):
                cur["field"] = part
            else:
                cur["bullets"].append(part)
        if not (cur["degree"] or cur["institution"]):
            continue
        n = len(out.education)
        out.education.append(Education(institution=cur["institution"][:300], degree=cur["degree"][:300], field=cur["field"][:300],
                                       location=cur["location"][:300], start=cur["start"], end=cur["end"], score=cur["score"][:100], bullets=[b[:2000] for b in cur["bullets"]][:30]))
        _conf(out, f"education.{n}.institution", 0.9 if cur["institution"] and cur["sure"] else 0.4 if cur["institution"] else 0.0)
        _conf(out, f"education.{n}.degree", 0.9 if cur["degree"] and cur["sure"] else 0.4 if cur["degree"] else 0.0)
        _conf(out, f"education.{n}.end", 0.95 if cur["end"] or cur["start"] else 0.3)
        if len(out.education) >= 30:
            break


def _degree(part: str, m) -> Tuple[str, str, str]:
    """ "B.Tech in X, College" -> (degree, field, rest). """
    before, degree, after = part[:m.start()], m.group().strip(), part[m.end():]
    rest = ""
    if before.strip(" ,"):
        rest = _tidy(before)
    p = re.match(r"^\s*\(([^)]+)\)\s*(.*)$", after)
    if p:
        field, tail = p.group(1), p.group(2)
    else:
        q = re.match(r"^\s*(?:degree\s+)?(?:(?:in|of)\b|,|:|-|–)?\s*(.*)$", after, re.I)
        chunks = [c.strip() for c in q.group(1).split(",")]
        cut = next((i for i, c in enumerate(chunks) if is_institution(c)), len(chunks))
        field, tail = ", ".join(chunks[:cut]), ", ".join(chunks[cut:])
    if tail and not rest:
        rest = _tidy(tail)
    return degree, _tidy(field), rest


# ---------------------------------------------------------------- projects, skills, lists

def _projects(out: ResumeDocument, lines: List[Line]) -> None:
    lines = _joined(lines)
    has_heads = any(not l.bullet and not _is_sentence(l.text) for l in lines)
    cur: Optional[dict] = None
    entries: List[dict] = []
    for l in lines:
        desc = _is_sentence(l.text) and not l.bold
        if cur and LINK_LINE.match(l.text.strip()):
            u = URL.search(l.text)
            if u and not cur["url"]:
                cur["url"] = u.group().rstrip("/")
            else:
                cur["bullets"].append(l.text)
            cur["second"] = True
            continue
        if has_heads and (l.bullet or (desc and cur)):
            if cur is None:
                cur = {"name": "", "tech": "", "bullets": [], "dates": ("", "", False), "url": ""}
                entries.append(cur)
            m = re.match(r"^(?:tech(?:nologies|nology)?(?: stack| used)?|tools(?: used)?|stack|built with)\s*[:\-–]\s*(.+)$", l.text, re.I)
            if m and not cur["tech"]:
                cur["tech"] = m.group(1)
            elif not l.bullet and cur["bullets"] and not cur["bullets"][-1].rstrip().endswith("."):
                cur["bullets"][-1] += " " + l.text
            else:
                cur["bullets"].append(l.text)
            continue
        m = re.match(r"^(?:tech(?:nologies|nology)?(?: stack| used)?|tools(?: used)?|stack|built with)\s*[:\-–]\s*(.+)$", l.text, re.I)
        if m and cur:
            cur["tech"] = cur["tech"] or m.group(1)
            continue
        if cur and not cur["bullets"] and not l.bold and has_heads and "|" not in l.text and not cur.get("second"):
            # second header line: "Web application <tab> React, CSS"
            cur["second"] = True
            sub, *more = [c.strip() for c in l.text.split("\t")]
            cur["tech"] = cur["tech"] or next((c for c in more if not SINGLE.search(c)), "")
            cur["desc"] = sub                       # "Web Application" is a sub-title, not a bullet (Q7.6)
            continue
        cur = {"name": "", "tech": "", "bullets": [], "dates": ("", "", False), "url": ""}
        entries.append(cur)
        text = l.text
        u = URL.search(text)
        if u and ("/" in u.group() or PROFILE.search(u.group())):
            cur["url"] = u.group()
            text = text[:u.start()] + "\t" + text[u.end():]
        found = _take_range(text)
        if found:
            cur["dates"], text = found[:3], found[3]
        if not has_heads:
            m = re.match(r"^([^:–—]{3,60}?)\s*[:–—]\s*(.+)$", text)
            cur["name"], body = (m.group(1), m.group(2)) if m else (text[:80], text if len(text) > 80 else "")
            if body:
                cur["bullets"].append(body)
            continue
        bits = [b for b in (_tidy(x) for x in re.split(r"\t|\s*[|•·]\s*", text)) if b]
        cur["status"] = next((b.strip("()") for b in bits if STATUS.match(b)), "")
        bits = [b for b in bits if not STATUS.match(b)]
        if len(bits) > 1 and re.fullmatch(ONE, bits[-1], re.I):
            cur["dates"] = (cur["dates"][0], _date(bits.pop()), False)
        if not bits:
            continue
        m = re.match(r"^(.+?)\s*\(([^()]+)\)$", bits[0])
        cur["name"], cur["tech"] = (m.group(1), m.group(2)) if m else (bits[0], "")
        more = bits[1:]
        if more:
            cur["tech"] = ", ".join(filter(None, [cur["tech"], *more]))
    for cur in entries:
        if not cur["name"] and not cur["bullets"]:
            continue
        n = len(out.projects)
        extra = {"description": cur.get("desc", "")[:300], "status": cur.get("status", "")[:40]}
        try:
            out.projects.append(Project(name=cur["name"][:300], technologies=cur["tech"][:500], url=cur["url"], start=cur["dates"][0],
                                        end=cur["dates"][1], bullets=[b[:2000] for b in cur["bullets"]][:60], **extra))
        except ValueError:
            out.projects.append(Project(name=cur["name"][:300], technologies=cur["tech"][:500], bullets=[b[:2000] for b in cur["bullets"]][:60], **extra))
        _conf(out, f"projects.{n}.name", 0.85 if cur["name"] and cur["bullets"] else 0.45)
        if len(out.projects) >= 60:
            break


def split_list(text: str) -> List[str]:
    """Split on , ; | • and tabs, but not inside brackets."""
    out, depth, buf = [], 0, ""
    for i, ch in enumerate(text):
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        if depth == 0 and (ch in ",;|•·\t●▪"):
            out.append(buf)
            buf = ""
        else:
            buf += ch
    out.append(buf)
    return [s for s in (x.strip(" .–-") if not x.strip().startswith(".") else x.strip() for x in out) if s]


def _skills(out: ResumeDocument, lines: List[Line]) -> None:
    category, seen, prev = "", set(), ""
    merged: List[str] = []
    for l in lines:
        # a list that wraps in the middle: the previous line ended with a comma or an open bracket
        if merged and (prev.rstrip().endswith((",", "&", "/")) or prev.count("(") > prev.count(")")):
            merged[-1] += " " + l.text
        else:
            merged.append(l.text)
        prev = merged[-1]
    single = [t for t in merged if ":" not in t and len(split_list(t)) == 1]
    stacked = len(single) >= 0.6 * len(merged)
    for t in merged:
        m = re.match(r"^([A-Za-z][\w &/+.-]{1,40}?)\s*[:–]\s+(.*)$", t) or re.match(r"^([A-Za-z][\w &/+-]{1,40}):\s*$", t)
        if m:
            category = m.group(1).strip()
            t = m.group(2) if m.lastindex and m.lastindex > 1 else ""
        elif not stacked and len(split_list(t)) == 1 and len(t.split()) <= 3 and len(merged) > 2 and t != merged[-1]:
            category = t
            continue
        for item in split_list(t):
            b = re.match(r"^(.*?)\s*\(([^()]*[,;/][^()]*)\)$", item)
            inner = split_list(b.group(2)) if b else []
            # "Excel (Pivot Tables, VLOOKUP)" lists skills; "Supabase (Database, Authentication, Storage)" lists features
            # of one tool and stays one skill, as written (Q7.7)
            names = [b.group(1), *inner] if b and any(taxonomy.category(taxonomy.canonical(x)) for x in inner) else [item]
            for name in names:
                name = re.sub(r"^and\s+", "", name.strip())
                if not name or len(name) > 80 or len(name.split()) > 8 or name.lower() in seen:
                    continue
                seen.add(name.lower())
                if len(out.skills) < 300:
                    out.skills.append(Skill(name=name, category=category[:80]))
    _conf(out, "skills", 0.9 if len(out.skills) >= 4 else 0.5 if out.skills else 0.0)


def _items_of(lines: List[Line]) -> List[str]:
    """One entry per bullet, or per line when the section has no bullets."""
    joined = _joined(lines)
    out: List[str] = []
    bullets = any(l.bullet for l in joined)
    for i, l in enumerate(joined):
        if out and not l.bullet and (re.match(r"^[a-z(&]", l.text) or out[-1].rstrip().endswith((",", " -", " –", "&"))
                                     or out[-1].count("(") > out[-1].count(")")):
            out[-1] += " " + l.text
        elif bullets and not l.bullet and out and i and joined[i - 1].bullet and l.x0 > joined[i - 1].x0 + 3:
            out[-1] += " " + l.text
        else:
            out.append(l.text.replace("\t", "  "))
    return [t for t in (x.strip() for x in out) if t]


def _trailing_date(text: str) -> Tuple[str, str]:
    m = re.search(rf"\s*(?:\(|[|,–—-]\s*|\s{{2,}})\s*({MONTH}\.?,?\s*\d{{4}}|(?:0?[1-9]|1[0-2])/\d{{4}}|\((?:19|20)\d\d\)|(?:19|20)\d\d(?=\)))\)?\s*$", text, re.I)
    if m and text[:m.start()].count("(") <= text[:m.start()].count(")"):
        return text[:m.start()].strip(), _date(m.group(1).strip("()"))
    return text, ""


# "Technical Certifications: …" — a label that only names the section; "LeetCode Achievements: …" says more and stays
GENERIC_LABEL = re.compile(r"^(?:(?:technical|professional|key|other|academic|notable|major)\s+)?(?:certifications?|certificates?|licen[cs]es?"
                           r"|achievements?|awards?|honou?rs?|accomplishments?)\s*:\s*", re.I)
ISSUER_YEAR = re.compile(r"\s*\(([^()]*?[A-Za-z][^()]*?),\s*((?:19|20)\d\d)\)\s*$")
YEAR_IN_BRACKETS = re.compile(r"\s*\(((?:19|20)\d\d)\)")


def _certificate(text: str) -> Certificate:
    text = GENERIC_LABEL.sub("", text.strip())
    m = ISSUER_YEAR.search(text)                     # "… Certification (HackerRank, 2025)" (Q7.8)
    if m:
        return Certificate(name=text[:m.start()].strip()[:300], issuer=m.group(1).strip()[:300], date=_date(m.group(2)))
    name, when = _trailing_date(text)
    bits = re.split(r"\s+[|–—]\s+|\s{2,}", name, maxsplit=1)
    return Certificate(name=bits[0][:300], issuer=(bits[1] if len(bits) > 1 else "")[:300], date=when)


def _award(text: str) -> Award:
    title, when = _trailing_date(GENERIC_LABEL.sub("", text.strip()))
    m = None if when else YEAR_IN_BRACKETS.search(title)
    if m:                                            # "… Completion (2025) — 30-day streak"
        title, when = (title[:m.start()] + title[m.end():]).strip(), _date(m.group(1))
    return Award(title=title[:300], date=when)


def _items(out: ResumeDocument, sections: Dict[str, List[Line]]) -> None:
    mixed = _items_of(sections.get("mixed", []))
    is_cert = [bool(re.search(r"certif|licen[sc]e|course|coursera|udemy|nptel|hackerrank", t, re.I)) for t in mixed]
    for text in (_items_of(sections.get("certificates", [])) + [t for t, c in zip(mixed, is_cert) if c])[:100]:
        out.certificates.append(_certificate(text))
    for text in (_items_of(sections.get("awards", [])) + [t for t, c in zip(mixed, is_cert) if not c])[:100]:
        out.awards.append(_award(text))
    for l in sections.get("languages", []):
        for item in split_list(re.sub(r"^\s*languages?\s*(?:known)?\s*:\s*", "", l.text, flags=re.I)):
            m = re.match(r"^([A-Za-zÀ-ÿ ]{2,40}?)\s*(?:\(([^)]+)\)|[-–:]\s*(.+))?$", item)
            if m and len(m.group(1).split()) <= 3 and len(out.languages) < 40:
                level = (m.group(2) or m.group(3) or "").strip()
                out.languages.append(Language(name=m.group(1).strip(), level=level[:80]))
