"""
Transparent scoring (R2.1, R2.2), rule-based suggestions (R2.3) and tailoring (R2.4).

Everything is computed from the user's own document. Each rubric item shows its points and the
reason; each suggestion names the rule that produced it. Nothing here changes a resume by itself
and nothing invents content.
"""
import re
from collections import Counter
from datetime import date
from typing import Any, Dict, List, Optional, Sequence

from app.modules.resumes import taxonomy
from app.modules.resumes.schema import ResumeDocument

RUBRIC_VERSION = "ats-1"

STRONG = set("""accelerated achieved acquired adapted added administered advised analyzed analysed applied architected arranged assembled assessed
attained audited authored automated balanced boosted briefed budgeted built calculated captured cared chaired championed classified cleaned closed
coached coded collaborated compared compiled completed composed computed conceived conducted configured consolidated constructed consulted converted
coordinated counseled created cut debugged decreased defined delivered deployed derived designed detected determined developed devised diagnosed
directed discovered dispensed documented doubled drafted drove earned edited educated eliminated enabled engineered enhanced established evaluated
examined exceeded executed expanded expedited explained exported facilitated forecast forecasted formed formulated fostered found founded gathered
generated grew guided handled headed hired identified implemented improved increased influenced initiated innovated inspected installed instituted
integrated introduced invented investigated launched led leveraged lifted lowered maintained managed mapped marketed measured mentored merged migrated
minimized modeled modelled moderated modernized monitored motivated moved negotiated operated optimized optimised orchestrated organized organised
outperformed overhauled owned partnered performed pioneered planned posted predicted prepared presented prevented prioritized processed produced programmed
promoted proposed prototyped provided published raised ran rebuilt recognised recognized recommended reconciled recovered recruited redesigned reduced
refactored refined released removed reorganized repaired replaced reported represented researched resolved restored restructured revamped reviewed
revised saved scaled scheduled secured selected served shaped shipped simplified sold solved spearheaded standardized started steered streamlined
strengthened supervised supported surpassed synthesized taught tested tracked trained transformed translated tripled troubleshot unified updated
upgraded validated verified won wrote lead manage build run design develop own write train coach manages leads builds translate""".split())
WEAK = {
    "responsible for": ["Led", "Managed", "Owned"], "worked on": ["Built", "Developed", "Delivered"], "helped": ["Supported", "Contributed to", "Assisted"],
    "assisted": ["Supported", "Coordinated", "Contributed to"], "involved in": ["Contributed to", "Delivered", "Executed"],
    "participated in": ["Contributed to", "Collaborated on", "Executed"], "tasked with": ["Led", "Delivered", "Executed"],
    "duties included": ["Managed", "Performed", "Delivered"], "duties include": ["Manage", "Perform", "Deliver"], "in charge of": ["Led", "Directed", "Managed"],
    "did": ["Completed", "Executed", "Delivered"], "made": ["Created", "Built", "Produced"], "handled": ["Managed", "Resolved", "Processed"],
    "used": ["Applied", "Built with", "Implemented"], "utilized": ["Applied", "Implemented"], "worked with": ["Collaborated with", "Partnered with"],
    "worked as": ["Served as"], "got": ["Earned", "Obtained", "Secured"], "was part of": ["Contributed to", "Collaborated on"],
}
PASSIVE = re.compile(r"\b(?:was|were|been|being|is|are)\s+(?:\w+ly\s+)?(\w+(?:ed|en|wn|lt|ught|ade|un))\b(?!\s+(?:to|in)\s+the)", re.I)
PRONOUN = re.compile(r"\b(?:I|me|my|mine|myself|we|our|us)\b(?!\.)")
NUMBER = re.compile(r"\d|\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|dozen|hundred|thousand|million|half|double|twice)\b", re.I)


def _bullets(doc: ResumeDocument, with_ongoing: bool = False):
    """(path, text, entry name[, entry is ongoing]) for every work and project bullet."""
    for i, w in enumerate(doc.work):
        for j, b in enumerate(w.bullets):
            yield (f"work.{i}.bullets.{j}", b, w.position or w.company) + ((w.current,) if with_ongoing else ())
    for i, p in enumerate(doc.projects):
        ongoing = bool(re.fullmatch(r"in progress|ongoing|current", p.status.strip(), re.I))
        for j, b in enumerate(p.bullets):
            yield (f"projects.{i}.bullets.{j}", b, p.name) + ((ongoing,) if with_ongoing else ())


def _is_content(b: str) -> bool:
    """Link lines and two-word captions are not achievements and are not judged as such."""
    return len(b.split()) >= 4 and not re.match(r"^(?:git ?hub|link|demo|live|url)\s*:", b, re.I)


# roots of the strong verbs: "developed" -> develop, "created" -> create, "built" -> build
_ROOTS = {v[:-3] + "y" if v.endswith("ied") else v[:-2] if v.endswith("ed") else v for v in STRONG}     | {v[:-1] for v in STRONG if v.endswith("ed")} | {"build", "lead", "write", "run", "grow", "drive", "teach", "sell", "win", "cut"}


def _gerund_of_strong(first: str) -> bool:
    if not first.endswith("ing") or len(first) < 6:
        return False
    base = first[:-3]
    return bool({base, base + "e", base[:-1] if len(base) > 2 and base[-1] == base[-2] else base} & _ROOTS)


def _starts_strong(b: str, ongoing: bool = False) -> bool:
    """Past-tense action verb; in a current job or an in-progress project also "Developing …" (Q7.11)."""
    first = re.sub(r"[^a-z-]", "", b.split()[0].lower()) if b.split() else ""
    if any(b.lower().startswith(w) for w in WEAK):
        return first in STRONG
    return first in STRONG or (first.endswith("ed") and len(first) > 4) or (ongoing and _gerund_of_strong(first))


def _share(n: int, total: int, points: int, full_at: float) -> int:
    # one good bullet is not a complete resume: fewer than four bullets cannot earn full points
    return round(points * min(1.0, (n / max(total, 4)) / full_at)) if total else 0


def ats_score(doc: ResumeDocument) -> Dict[str, Any]:
    """0-100 from a fixed rubric. There is no keyword part: without a job there is nothing to match."""
    items: List[Dict[str, Any]] = []

    def add(key, label, points, maximum, reason, fix=""):
        items.append({"key": key, "label": label, "points": int(points), "max": maximum, "reason": reason, "fix": "" if points >= maximum else fix})

    b = doc.basics
    low = [k for k, v in doc.confidence.items() if v < 0.5]
    parse_pts = max(0, 15 - 2 * len(low))
    add("parseability", "Machine readability", parse_pts, 15,
        "Every field was read clearly." if not low else f"{len(low)} field(s) could not be read with certainty.",
        "Open Review and confirm the highlighted fields; software that reads resumes will struggle with the same places.")

    have = {"email": b.email, "phone": b.phone, "location": b.location, "name": b.name, "a profile link": b.links}
    missing = [k for k, v in have.items() if not v]
    add("contact", "Contact details", 15 - 3 * len(missing), 15, "All contact details are present." if not missing else "Missing: " + ", ".join(missing) + ".",
        "Add the missing details at the top of the resume.")

    needed = {"summary": b.summary, "experience or projects": doc.work or doc.projects, "education": doc.education, "skills": len(doc.skills) >= 5}
    absent = [k for k, v in needed.items() if not v]
    add("sections", "Standard sections", 20 - 5 * len(absent), 20, "Summary, experience, education and skills are all there." if not absent else
        "Missing or too short: " + ", ".join(absent) + ".", "Add these sections; recruiters and software look for them by name.")

    found = [(t, ongoing) for _, t, _, ongoing in _bullets(doc, with_ongoing=True) if _is_content(t)]
    bullets = [t for t, _ in found]
    n = len(bullets)
    quant = sum(bool(NUMBER.search(t)) for t in bullets)
    add("quantified", "Measurable results", _share(quant, n, 20, 0.6), 20, f"{quant} of {n} bullets contain a number." if n else "There are no bullets to judge yet.",
        "Add a number (how many, how much, how fast) to bullets where you know it. Full points at 60%.")
    strong = sum(_starts_strong(t, ongoing) for t, ongoing in found)
    add("verbs", "Action verbs", _share(strong, n, 10, 0.8), 10, f"{strong} of {n} bullets start with an action verb." if n else "There are no bullets to judge yet.",
        "Start bullets with what you did: Built, Led, Reduced… Full points at 80%.")

    words = len(doc.text().split())
    length = 10 if 250 <= words <= 900 else 6 if 150 <= words < 250 or 900 < words <= 1200 else 2 if words else 0
    add("length", "Length", length, 10, f"{words} words.", "Aim for 250–900 words (one to two pages).")

    problems = date_problems(doc)
    dated = sum(bool(w.start or w.end) for w in doc.work) + sum(bool(e.end or e.start) for e in doc.education)
    pts = max(0, 10 - 3 * len(problems)) if dated else 0
    add("dates", "Dates", pts, 10, "Dates are complete and consistent." if dated and not problems else "; ".join(p["message"] for p in problems) or "There are no dates to check.",
        "Give every job and degree a start and end date and check the order.")
    return {"status": "ok", "engine": "rule_based", "rubric": RUBRIC_VERSION, "score": sum(i["points"] for i in items), "max": 100, "items": items}


def date_problems(doc: ResumeDocument) -> List[Dict[str, str]]:
    out = []
    today = date.today().strftime("%Y-%m")
    for kind, rows in (("work", doc.work), ("education", doc.education)):
        for i, row in enumerate(rows):
            label = (row.position or row.company) if kind == "work" else (row.institution or row.degree)
            path = f"{kind}.{i}.start"
            if kind == "work" and not row.start and not row.end:
                out.append({"path": path, "message": f"No dates for “{label}”"})
            elif kind == "work" and row.start and not row.end and not row.current:
                out.append({"path": path, "message": f"No end date for “{label}” and it is not marked as current"})
            elif row.start and row.end and row.end < row.start[:len(row.end)]:
                out.append({"path": path, "message": f"“{label}” ends before it starts"})
            if kind == "work" and row.start and row.start > today[:len(row.start)]:
                out.append({"path": path, "message": f"“{label}” starts in the future"})
    return out


def suggestions(doc: ResumeDocument) -> List[Dict[str, Any]]:
    """
    Rule-based suggestions. `replacement` is present only when the rewrite keeps every fact (swap a weak
    opening, drop a pronoun); all others are prompts the user answers in their own words.
    """
    out: List[Dict[str, Any]] = []

    def add(rule, path, text, message, where="", options: Sequence[str] = (), severity="improve"):
        out.append({"id": f"{rule}:{path}", "rule": rule, "path": path, "text": text, "where": where, "message": message,
                    "options": list(dict.fromkeys(o for o in options if o != text)), "severity": severity})

    for path, text, where, ongoing in _bullets(doc, with_ongoing=True):
        if not _is_content(text):
            continue
        low = text.lower()
        weak = next((w for w in sorted(WEAK, key=len, reverse=True) if re.match(rf"{re.escape(w)}\b", low)), None)
        if weak:
            rest = text[len(weak):].strip()
            opts = [] if weak in ("did", "made", "got", "used", "handled", "helped", "duties included", "duties include") and not rest else [f"{v} {_keep_gerund(v, weak, rest)}" for v in WEAK[weak]]
            add("weak_verb", path, text, f"“{text[:len(weak)]}” hides what you did. Start with an action verb.", where, opts)
        elif not _starts_strong(text, ongoing) and not PRONOUN.match(text):
            add("no_verb", path, text, "Start with an action verb that says what you did.", where)
        if not NUMBER.search(text):
            add("no_number", path, text, "Add a result if you know one: how many, how much, how fast, how often?", where)
        if len(text.split()) > 34:
            add("too_long", path, text, f"This bullet has {len(text.split())} words. Split it or cut it to about 25.", where)
        elif len(text.split()) < 6:
            add("too_short", path, text, "Say what you did, how, and what came of it.", where)
        m = PASSIVE.search(text)
        if m:
            add("passive", path, text, f"“{m.group()}” is passive. Say who did it: you.", where)
        if PRONOUN.search(text):
            fixed = re.sub(r"^(?:I|We)\s+(?:have\s+|had\s+)?", "", text)
            opts = [fixed[:1].upper() + fixed[1:]] if fixed != text and not PRONOUN.search(fixed) else []
            add("pronoun", path, text, "Leave out I, my and we: a resume is understood to be about you.", where, opts)

    starts = Counter(t.split()[0].lower() for _, t, _ in _bullets(doc) if _is_content(t))
    for verb, count in starts.items():
        if count >= 4:
            add("repeated_verb", "work", verb, f"{count} bullets start with “{verb.capitalize()}”. Vary the verbs.")
    b = doc.basics
    for value, path, message in ((b.summary, "basics.summary", "Add a two or three line summary: who you are, your strongest skills, what you are looking for."),
                                 (b.email, "basics.email", "Add an email address."), (b.phone, "basics.phone", "Add a phone number."),
                                 (b.location, "basics.location", "Add your city and country."),
                                 (doc.skills, "skills", "Add a skills section."), (doc.education, "education", "Add your education."),
                                 (doc.work or doc.projects, "work", "Add work experience, an internship or projects.")):
        if not value:
            add("missing", path, "", message, severity="important")
    if b.summary and len(b.summary.split()) > 90:
        add("too_long", "basics.summary", b.summary, "The summary is long. Two or three lines are enough.")
    if b.summary and PRONOUN.search(b.summary):
        add("pronoun", "basics.summary", b.summary, "Leave out I, my and we in the summary.")
    for w in range(len(doc.work)):
        if not doc.work[w].bullets:
            add("no_bullets", f"work.{w}", "", f"Describe what you did as {doc.work[w].position or 'this role'}.", severity="important")
    for p in date_problems(doc):
        add("dates", p["path"], "", p["message"] + ".", severity="important")
    seen = Counter(s.name.lower() for s in doc.skills)
    for name, count in seen.items():
        if count > 1:
            add("duplicate_skill", "skills", name, f"“{name}” is listed {count} times.")
    return out


def _keep_gerund(verb: str, weak: str, rest: str) -> str:
    """ "Responsible for managing a team" + "Led" -> "Led managing…" reads wrong, so drop a generic gerund."""
    m = re.match(r"(managing|leading|handling|developing|building|creating|designing|maintaining|running)\s+(.*)", rest, re.I)
    if weak in ("responsible for", "tasked with", "involved in", "in charge of", "worked on", "participated in") and m and " to" not in verb and " on" not in verb:
        return m.group(2)
    return rest


# ---------------------------------------------------------------- job description

_REQUIRED = re.compile(r"\b(?:required|requirements?|must[- ]have|you have|you bring|qualifications?|minimum|essential|what you need|what we need)\b", re.I)
_OPTIONAL = re.compile(r"\b(?:nice to have|preferred|bonus|plus|desirable|good to have|optional|advantage)\b", re.I)


def job_skills(text: str) -> List[Dict[str, Any]]:
    """Skills in a job description with whether the wording makes them optional."""
    optional, required, section = set(), set(), False
    for line in re.split(r"[\n\r]+|(?<=[.;])\s+", text or ""):
        if _OPTIONAL.search(line):
            section = len(line.split()) <= 6 or section
            optional |= set(taxonomy.find_skills(line))
            continue
        if _REQUIRED.search(line):
            section = False
        (optional if section else required).update(taxonomy.find_skills(line))
    order = taxonomy.find_skills(text)
    return [{"name": n, "required": n in required, "soft": taxonomy.category(n) == "soft"} for n in order]


def job_match(doc: ResumeDocument, job_text: str, similarity: Optional[float] = None) -> Dict[str, Any]:
    """
    Compare the existing resume with a job description. Skills count for 70% (optional ones weigh half),
    text similarity for 30%; without a similarity value the skill part is the whole score.
    """
    wanted = job_skills(job_text)
    have = taxonomy.resume_skills(doc)
    listed = {taxonomy.canonical(s.name) for s in doc.skills}
    matched = [{**w, "listed": w["name"] in listed} for w in wanted if w["name"] in have]
    missing = [w for w in wanted if w["name"] not in have]
    weight = lambda w: 1.0 if w["required"] and not w["soft"] else 0.5
    total = sum(map(weight, wanted))
    if len(wanted) < 2:
        return {"status": "degraded", "engine": "rule_based", "reason": "Too few recognisable skills in this job description to compute a match. "
                "Paste the full text including the requirements.", "score": None, "matched": matched, "missing": missing, "similarity": similarity}
    coverage = sum(map(weight, matched)) / total
    sim = None if similarity is None else max(0.0, min(1.0, (similarity - 0.45) / 0.4))
    score = round(100 * (coverage if sim is None else 0.7 * coverage + 0.3 * sim))
    return {"status": "ok", "engine": "rule_based", "score": score, "skill_coverage": round(100 * coverage),
            "similarity": None if similarity is None else round(similarity, 3), "similarity_points": None if sim is None else round(100 * sim),
            "matched": matched, "missing": missing,
            "explanation": f"{len(matched)} of {len(wanted)} skills named in the job appear in your resume."}


def tailor(doc: ResumeDocument, job_text: str, confirmed: Sequence[str] = ()) -> Dict[str, Any]:
    """
    Reorder skills and bullets by relevance to the job; add only skills the user confirmed they have.
    Returns the proposed document and what changed.
    """
    new = doc.model_copy(deep=True)
    wanted = {w["name"]: i for i, w in enumerate(job_skills(job_text))}
    words = set(re.findall(r"[a-z]{5,}", job_text.lower()))
    changes: List[str] = []

    before = [s.name for s in new.skills]
    new.skills.sort(key=lambda s: wanted.get(taxonomy.canonical(s.name), len(wanted) + 1))
    if [s.name for s in new.skills] != before:
        changes.append("Skills the job mentions are listed first.")

    def relevance(b: str) -> float:
        hits = sum(s in wanted for s in taxonomy.find_skills(b))
        return 3 * hits + len(set(re.findall(r"[a-z]{5,}", b.lower())) & words) / 4 + (0.5 if NUMBER.search(b) else 0)

    for kind, rows in (("work", new.work), ("project", new.projects)):
        for row in rows:
            ordered = sorted(row.bullets, key=relevance, reverse=True)
            if ordered != row.bullets:
                row.bullets = ordered
                changes.append(f"Bullets of {kind} “{(row.position or row.company) if kind == 'work' else row.name}” are ordered by relevance.")
    missing = {m["name"] for m in job_match(doc, job_text)["missing"]}
    added = [c for c in dict.fromkeys(confirmed) if c in missing]
    from app.modules.resumes.schema import Skill
    for name in reversed(added):
        new.skills.insert(0, Skill(name=name, category=""))
    if added:
        changes.append("Added skills you confirmed you have: " + ", ".join(added) + ".")
    return {"document": new, "changes": changes, "added": added}
