"""
Field-level parsing score on the golden set (ROADMAP F0.5).

    python -m eval.parse_eval                    table per file and field, overall score
    python -m eval.parse_eval --split holdout    only the records never used for tuning
    python -m eval.parse_eval --min 0.85         exit 1 below the threshold (CI)

Scoring: exact (email, phone digits, links), fuzzy (name, headline, summary, location), set F1
(skills, certificates, awards, languages), entry matching (work, education, projects: each expected
entry is paired with its best match and scored on its fields; extra entries lower precision).
A scanned file counts only where an OCR engine is installed; otherwise it is listed as skipped.
"""
import argparse
import json
import re
import shutil
import sys
import time
from pathlib import Path

from rapidfuzz import fuzz

GOLDEN = Path(__file__).resolve().parent.parent / "tests" / "golden"
FIELDS = ["name", "email", "phone", "links", "headline", "location", "summary", "skills",
          "work", "education", "projects", "certificates", "awards", "languages"]
CONTACT = ["name", "email", "phone", "links"]


def norm(s):
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


def fuzzy(a, b):
    a, b = norm(a), norm(b)
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    score = fuzz.ratio(a, b) / 100
    return score if score >= 0.6 else 0.0


def digits(s):
    return re.sub(r"\D", "", str(s or ""))[-9:]


def link(s):
    return re.sub(r"^https?://(www\.)?", "", norm(s)).rstrip("/")


def set_f1(expected, got, key=norm):
    e, g = {key(x) for x in expected}, {key(x) for x in got}
    if not e and not g:
        return 1.0
    if not e or not g:
        return 0.0
    hits = sum(max((fuzz.ratio(x, y) for y in g), default=0) >= 90 for x in e)
    back = sum(max((fuzz.ratio(x, y) for y in e), default=0) >= 90 for x in g)
    p, r = back / len(g), hits / len(e)
    return 2 * p * r / (p + r) if p + r else 0.0


def year_month(s, want):
    """Compare at the precision of the expected value."""
    return 1.0 if str(s or "")[:len(want)] == want else 0.0


def _v2(e, g, keys):
    """Schema v2 values (D-019), scored only where the record states them."""
    return [(1, link(g.get(k)) == link(e[k]) if k == "url" else fuzzy(e[k], g.get(k))) for k in keys if e.get(k)]


def entry_score(e, g, kind):
    if kind == "work":
        parts = [(2, fuzzy(e["position"], g.get("position"))), (2, fuzzy(e["company"], g.get("company"))),
                 (1, year_month(g.get("start"), e["start"])), (1, 1.0 if norm(e["end"]) == norm(g.get("end")) else 0.0),
                 (2, fuzzy(" ".join(e["bullets"]), " ".join(g.get("bullets") or [])))] + _v2(e, g, ["url"])
        return sum(w * s for w, s in parts) / sum(w for w, _ in parts)
    if kind == "education":
        parts = [(2, fuzzy(e["institution"], g.get("institution"))), (2, fuzzy(e["degree"], g.get("degree"))),
                 (1, year_month(g.get("end"), e["end"]))]
        if e["field"]:
            parts.append((1, fuzzy(e["field"], g.get("field"))))
        if e["score"]:
            parts.append((1, 1.0 if re.search(r"[\d.]+", e["score"]).group() in str(g.get("score")) else 0.0))
        parts += _v2(e, g, ["location"])
        return sum(w * s for w, s in parts) / sum(w for w, _ in parts)
    parts = [(2, fuzzy(e["name"], g.get("name"))), (1, fuzzy(" ".join(e["bullets"]), " ".join(g.get("bullets") or [])))]         + _v2(e, g, ["description", "status", "url"])
    return sum(w * s for w, s in parts) / sum(w for w, _ in parts)


def entries(expected, got, kind):
    if not expected and not got:
        return 1.0
    if not expected or not got:
        return 0.0
    left, total = list(range(len(got))), 0.0
    for e in expected:
        if not left:
            break
        best = max(left, key=lambda i: entry_score(e, got[i], kind))
        total += entry_score(e, got[best], kind)
        left.remove(best)
    p, r = total / len(got), total / len(expected)
    return 2 * p * r / (p + r) if p + r else 0.0


def score(expected, got):
    eb, gb = expected["basics"], got.get("basics") or {}
    s = {
        "name": fuzzy(eb["name"], gb.get("name")),
        "email": float(norm(eb["email"]) == norm(gb.get("email"))),
        "phone": float(digits(eb["phone"]) == digits(gb.get("phone"))),
        "links": set_f1(eb["links"], gb.get("links") or [], link),
        "headline": fuzzy(eb["headline"], gb.get("headline")),
        "location": fuzzy(eb["location"], gb.get("location")),
        "summary": fuzzy(eb["summary"], gb.get("summary")),
    }
    for f in ("skills", "certificates", "awards", "languages"):
        s[f] = set_f1(expected[f], got.get(f) or [])
    for f in ("work", "education", "projects"):
        s[f] = entries(expected[f], got.get(f) or [], f)
    return s


def flat(doc):
    """ResumeDocument (dict) -> the plain shape used by the expected JSON."""
    b = doc.get("basics") or {}
    return {"basics": {**b, "links": [x["url"] if isinstance(x, dict) else x for x in b.get("links") or []]},
            "skills": [x["name"] for x in doc.get("skills") or []],
            "work": doc.get("work") or [], "education": doc.get("education") or [], "projects": doc.get("projects") or [],
            "certificates": [x["name"] for x in doc.get("certificates") or []],
            "awards": [x["title"] for x in doc.get("awards") or []],
            "languages": [x["name"] for x in doc.get("languages") or []]}


def current_parser(path):
    from app.modules.resumes.extract import extract
    from app.modules.resumes.parse import parse
    return flat(parse(extract(path)).model_dump())


def main(parse=current_parser, argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "holdout", "wild", "all"], default="all")
    ap.add_argument("--min", type=float)
    args = ap.parse_args(argv)
    rows, times, skipped = [], [], []
    for meta_path in sorted(GOLDEN.glob("*.json")):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if args.split != "all" and meta["split"] != args.split:
            continue
        if meta["layout"] == "scanned" and not shutil.which("tesseract"):
            skipped.append(meta["file"])
            continue
        t = time.perf_counter()
        got = parse(GOLDEN / meta["file"])
        times.append(time.perf_counter() - t)
        rows.append((meta, score(meta["expected"], got)))

    print("file".ljust(10) + "layout".ljust(12) + " ".join(f[:6].rjust(6) for f in FIELDS) + "   mean")
    for meta, s in rows:
        print(meta["file"].ljust(10) + meta["layout"].ljust(12) + " ".join(f"{s[f]:6.2f}" for f in FIELDS)
              + f"  {sum(s.values()) / len(s):.3f}")
    avg = lambda rs, fs=FIELDS: sum(s[f] for _, s in rs for f in fs) / (len(rs) * len(fs)) if rs else float("nan")
    print("mean".ljust(22) + " ".join(f"{avg(rows, [f]):6.2f}" for f in FIELDS) + f"  {avg(rows):.3f}")
    one = [x for x in rows if not x[0]["layout"].startswith("sidebar")]
    for label, rs, fs in (("overall", rows, FIELDS), ("one-column", one, FIELDS), ("contact", rows, CONTACT),
                          ("dev", [x for x in rows if x[0]["split"] == "dev"], FIELDS),
                          ("holdout", [x for x in rows if x[0]["split"] == "holdout"], FIELDS),
                          ("wild", [x for x in rows if x[0]["split"] == "wild"], FIELDS)):
        if rs:
            print(f"{label:11} {100 * avg(rs, fs):5.1f}%  ({len(rs)} files)")
    print(f"time: mean {sum(times) / len(times):.2f}s  max {max(times):.2f}s" + (f"  | skipped (no OCR engine): {skipped}" if skipped else ""))
    if args.min and avg(rows) < args.min:
        print(f"FAIL: {avg(rows):.3f} < {args.min}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
