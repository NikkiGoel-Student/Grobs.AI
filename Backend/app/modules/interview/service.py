"""Question selection and self-review helpers (I4.1, I4.2). No AI: nothing here is presented as feedback."""
import hashlib
import random
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.modules.resumes import taxonomy

BANK = Path(__file__).parent / "bank.txt"
CHECKLISTS = {
    "behavioral": [("situation", "I set the scene in one or two sentences"), ("task", "I said what I was responsible for"), ("action", "I described what I did, not only the team"),
                   ("result", "I ended with a result"), ("number", "I gave a number or another concrete detail"), ("length", "I kept it to about two minutes")],
    "technical": [("correct", "I believe the facts are correct (I checked afterwards)"), ("structure", "I structured the answer before going into detail"),
                  ("example", "I gave a concrete example"), ("tradeoffs", "I named trade-offs or limits"), ("clear", "Someone junior could follow it")],
    "hr": [("direct", "I answered the question directly"), ("specific", "I was specific to this company or role"), ("evidence", "I backed it up with an example"),
           ("positive", "I stayed positive about people and employers"), ("length", "I kept it under 90 seconds")],
}
ROLES = {
    "software": "software|developer|engineer|programmer|sde|backend|frontend|full ?stack|web|mobile|android|ios", "data": "data|analyst|analytics|bi |machine learning|ml |scientist",
    "devops": "devops|sre|cloud|infrastructure|platform|systems? admin|reliability", "design": "design|ux|ui ", "product": "product (?:manager|owner)|product", "project": "project|program|scrum|delivery",
    "marketing": "market|seo|content|brand|growth|social media", "sales": "sales|account exec|business development|customer success", "finance": "financ|account|audit|bank|tax",
    "hr": "hr|human resources|recruit|talent|people", "operations": "operation|supply|logistic|warehouse|procurement|manufactur", "support": "support|customer service|help ?desk",
    "security": "security|cyber|soc ", "qa": "qa|test|quality", "healthcare": "nurse|medical|health|pharma|clinic", "education": "teach|tutor|lecturer|professor|education",
}


@lru_cache(maxsize=1)
def bank() -> List[Dict[str, Any]]:
    """bank.txt: "## type role=x level=y" starts a group; each line is "question | points; … | skills | tip"."""
    out: List[Dict[str, Any]] = []
    group: Dict[str, str] = {}
    for line in BANK.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            kind, *attrs = line[3:].split()
            group = {"type": kind, **dict(a.split("=") for a in attrs)}
        elif line.strip():
            question, points, skills, tips = (x.strip() for x in line.split("|"))
            out.append({"id": hashlib.sha1(question.encode()).hexdigest()[:12], "question": question, "outline": [p.strip() for p in points.split(";")],
                        "skills": [x.strip() for x in skills.split(",") if x.strip()], "tips": tips, "role": group.get("role"), "level": group.get("level"),
                        "type": group["type"]})
    return out


def roles_for(title: str) -> List[str]:
    low = f"{title or ''} ".lower()
    found = [r for r, rx in ROLES.items() if re.search(rf"\b(?:{rx})", low)]
    # "security engineer", "QA engineer" and "data engineer" are not general software roles
    special = [r for r in found if r not in ("software",)]
    return special + [r for r in found if r == "software"]


def level_for(title: str, years: Optional[float]) -> str:
    low = (title or "").lower()
    if re.search(r"intern|trainee|junior|graduate|fresher|entry", low) or (years is not None and years < 2):
        return "junior"
    if re.search(r"senior|lead|principal|staff|manager|head|director", low) or (years is not None and years >= 6):
        return "senior"
    return "mid"


def select(role: str = "", kinds: Optional[List[str]] = None, level: str = "", skills: Optional[set] = None, count: int = 8, exclude: Optional[set] = None,
           rng: Optional[random.Random] = None) -> List[Dict[str, Any]]:
    """
    Questions ranked by fit; each carries `why`. Randomness only breaks ties between equally fitting ones.
    Tiers: questions of the target role first, then general ones; another role's question that matches a resume
    skill only fills slots the first two cannot (a Data Analyst who knows Java is not asked Java first, Q7.1).
    """
    rng = rng or random.Random()
    roles, kinds, skills, exclude = roles_for(role), kinds or ["behavioral", "technical", "hr"], skills or set(), exclude or set()
    pools: Dict[str, list] = {k: [] for k in kinds}
    for q in bank():
        if q["type"] not in pools or q["id"] in exclude:
            continue
        if q.get("level") and level and q["level"] != level:
            continue
        score, why = 0.0, "General question, asked in most interviews"
        hit = next((s for s in q.get("skills", []) if s in skills), None)
        in_role = q.get("role") in roles if q.get("role") else False
        if q.get("role") and not in_role and not hit:
            continue
        tier = 0 if roles and q.get("role") and not in_role else 2 if in_role else 1
        if hit:
            score, why = 3, f"Your resume or the job mentions {hit}"
        elif q.get("skills") and q["type"] == "technical":
            score, why = (0.6, f"Common for {role}") if in_role else (-1, "")
        elif in_role:
            score, why = 2 - 0.1 * roles.index(q["role"]), f"Asked for {role}"
        elif q["type"] == "technical":
            score, why = 0.3, "General technical question"
        else:
            score = 1
        if score >= 0:
            pools[q["type"]].append(((tier, score + rng.random() * 0.9), {**q, "why": why}))
    for pool in pools.values():
        pool.sort(key=lambda x: x[0], reverse=True)
    out: List[Dict[str, Any]] = []
    while len(out) < count and any(pools.values()):
        for k in kinds:                      # one of each kind in turn
            if pools[k] and len(out) < count:
                out.append(pools[k].pop(0)[1])
    return out


_STOP = set("the and for with that this from your you what how why when which into about have has are was were will can could should would their them they "
            "than then also each any other more most some such only very use used using make made give given tell say said one two".split())


def _stem(word: str) -> str:
    for suffix in ("ization", "isation", "ations", "ation", "ingly", "ments", "ment", "ings", "ing", "ies", "ied", "ed", "es", "ly", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[:-len(suffix)]
    return word


def _terms(value: str) -> set:
    return {_stem(w) for w in re.findall(r"[a-z][a-z0-9+#.-]{2,}", value.lower()) if w not in _STOP}


def coverage(answer: str, outline: List[str]) -> Dict[str, Any]:
    """Which outline points the answer touches, by shared words. A reading aid, not a grade."""
    have = _terms(answer)
    points = []
    for p in outline or []:
        want = _terms(p)
        points.append({"point": p, "touched": bool(want) and len(want & have) >= max(1, round(0.34 * len(want)))})
    words = len(answer.split())
    fillers = {f: n for f in ("um", "uh", "like", "basically", "actually", "you know", "sort of", "kind of", "literally")
               if (n := len(re.findall(rf"\b{f}\b", answer.lower()))) >= 2}
    return {"kind": "self_review", "points": points, "touched": sum(p["touched"] for p in points), "total": len(points), "words": words,
            "spoken_seconds": round(words / 2.3), "has_number": bool(re.search(r"\d", answer)), "first_person": len(re.findall(r"\b(?:I|my)\b", answer)), "fillers": fillers}


def skills_from(doc, job_text: str) -> set:
    return (taxonomy.resume_skills(doc) if doc else set()) | set(taxonomy.find_skills(job_text or ""))


def years_of(doc) -> Optional[float]:
    starts = [w.start for w in (doc.work if doc else []) if w.start and "intern" not in w.position.lower()]
    if not starts:
        return 0.0 if doc else None
    from datetime import date
    s = min(starts)
    return (date.today() - date(int(s[:4]), int(s[5:7] or 1), 1)).days / 365.25
