"""
Render the golden content into resume files: `python -m eval.build_golden`.

Needs the local PDF service (docker compose -f docker-compose.dev.yml up -d). The rendered files are
committed, so this only runs when content or layouts change.
"""
import html
import io
import json
import sys
from pathlib import Path

import httpx

from eval.golden_content import G

OUT = Path(__file__).resolve().parent.parent / "tests" / "golden"
PDF_URL = "http://127.0.0.1:8090/"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
FULL = "January February March April May June July August September October November December".split()
HEAD = {"summary": "Summary", "skills": "Skills", "work": "Experience", "education": "Education",
        "projects": "Projects", "certs": "Certifications", "awards": "Awards", "langs": "Languages"}
e = html.escape


def fmt(value, style):
    if len(value) < 7:
        return value
    year, month = value.split("-")
    index = int(month) - 1
    return {"mon": f"{MONTHS[index]} {year}", "full": f"{FULL[index]} {year}", "slash": f"{month}/{year}"}[style]


def span(start, end, style):
    left, right = fmt(start, style), fmt(end, style) if end else "Present"
    return f"{left} – {right}" if left else right


def expected(g):
    return {
        "basics": {"name": g["name"], "email": g["email"], "phone": g["phone"], "location": g["location"],
                   "links": g["links"], "headline": g["headline"], "summary": g["summary"]},
        "skills": [s for group in g["skills"].values() for s in group],
        "work": [dict(zip(("position", "company", "location", "start", "end", "bullets"), w)) for w in g["work"]],
        "education": [dict(zip(("degree", "field", "institution", "start", "end", "score"), x)) for x in g["education"]],
        "projects": [dict(zip(("name", "technologies", "bullets"), p)) for p in g["projects"]],
        "certificates": list(g["certs"]), "awards": list(g["awards"]), "languages": list(g["langs"]),
    }


def ul(items):
    return "<ul>" + "".join(f"<li>{e(i)}</li>" for i in items) + "</ul>"


def blocks(g):
    """Section key -> inner HTML, for the record's layout."""
    layout, style, out = g["layout"], g["dates"], {}
    out["summary"] = f"<p>{e(g['summary'])}</p>"
    if layout.startswith("sidebar"):
        out["skills"] = "".join(f"<div>{e(s)}</div>" for v in g["skills"].values() for s in v)
    else:
        out["skills"] = "".join(f"<p>{'<b>' + e(k) + ':</b> ' if k else ''}{e(', '.join(v))}</p>" for k, v in g["skills"].items())
    rows = []
    for position, company, location, start, end, bullets in g["work"]:
        when = e(span(start, end, style))
        if layout == "titlefirst":
            rows.append(f"<div class=row><b>{e(position)}</b><span>{when}</span></div><div><i>{e(company)}, {e(location)}</i></div>{ul(bullets)}")
        elif layout == "leftdates":
            rows.append(f"<table class=ld><tr><td class=d>{when}</td><td><b>{e(position)}</b><br>{e(company)} | {e(location)}{ul(bullets)}</td></tr></table>")
        elif layout.startswith("sidebar"):
            rows.append(f"<div><b>{e(position)}</b></div><div>{e(company)} | {when}</div>{ul(bullets)}")
        else:
            rows.append(f"<div class=row><b>{e(company)}, {e(location)}</b><span>{when}</span></div><div><i>{e(position)}</i></div>{ul(bullets)}")
    out["work"] = "".join(rows)
    if layout == "tableedu":
        out["education"] = "<table class=edu><tr><th>Qualification</th><th>Institution</th><th>Year</th><th>Score</th></tr>" + "".join(
            f"<tr><td>{e(d + (' (' + f + ')' if f else ''))}</td><td>{e(i)}</td><td>{e(b)}</td><td>{e(s)}</td></tr>"
            for d, f, i, a, b, s in g["education"]) + "</table>"
    else:
        rows = []
        for degree, field, school, start, end, score in g["education"]:
            title = f"{degree} in {field}" if field else degree
            when = span(start, end, style)
            tail = f"<div>{e(score)}</div>" if score else ""
            if layout == "leftdates":
                rows.append(f"<table class=ld><tr><td class=d>{e(when)}</td><td><b>{e(title)}</b><br>{e(school)}{tail}</td></tr></table>")
            elif layout.startswith("sidebar"):
                rows.append(f"<div><b>{e(title)}</b></div><div>{e(school)}</div><div>{e(when)}</div>{tail}")
            else:
                rows.append(f"<div class=row><b>{e(school)}</b><span>{e(when)}</span></div><div>{e(title)}</div>{tail}")
        out["education"] = "".join(rows)
    out["projects"] = "".join(f"<div><b>{e(n)}</b> | {e(t)}</div>{ul(b)}" for n, t, b in g["projects"])
    out["certs"], out["awards"] = ul(g["certs"]) if g["certs"] else "", ul(g["awards"]) if g["awards"] else ""
    out["langs"] = f"<p>{e(', '.join(g['langs']))}</p>" if g["langs"] else ""
    return {k: v for k, v in out.items() if v}


CSS = """@page{size:A4;margin:14mm}body{font:10.5pt 'Liberation Sans';color:#111}h1{font-size:20pt;margin:0}
h2{font-size:12pt;margin:10px 0 4px;border-bottom:1px solid #999;text-transform:uppercase}ul{margin:2px 0 6px;padding-left:16px}
p{margin:2px 0}.row{display:flex;justify-content:space-between}table{border-collapse:collapse}.ld .d{width:40mm;vertical-align:top}
.edu td,.edu th{border:1px solid #777;padding:3px 8px;text-align:left}.cols td{vertical-align:top}.side{width:58mm;padding-right:8mm}
.right .side{padding:0 0 0 8mm}h3{font-size:11pt;margin:8px 0 3px}"""


def to_html(g):
    heading = {**HEAD, **(g["head"] or {})}
    parts = blocks(g)
    sec = lambda keys: "".join(f"<h2>{e(heading[k])}</h2>{parts[k]}" for k in keys if k in parts)
    contact = [g["email"], g["phone"], g["location"], *g["links"]]
    name = f"<h1>{e(g['name'])}</h1>" + (f"<div>{e(g['headline'])}</div>" if g["headline"] else "")
    layout = g["layout"]
    if layout == "sidebar":
        side = f"<h2>Contact</h2>{''.join(f'<div>{e(c)}</div>' for c in contact)}" + sec(["skills", "langs", "certs"])
        body = f"<table class=cols><tr><td class=side>{side}</td><td>{name}{sec(['summary', 'work', 'education', 'projects', 'awards'])}</td></tr></table>"
    elif layout == "sidebar2":
        side = f"<h2>Contact</h2>{''.join(f'<div>{e(c)}</div>' for c in contact)}" + sec(["education", "skills", "langs", "awards"])
        body = f"{name}<table class='cols right'><tr><td>{sec(['summary', 'work', 'projects', 'certs'])}</td><td class=side>{side}</td></tr></table>"
    elif layout == "tableedu":
        body = name + f"<p>{e(' | '.join(contact))}</p>" + sec(["summary", "education", "work", "projects", "skills", "certs", "awards", "langs"])
    elif layout == "titlefirst":
        body = name + f"<p>{e('  •  '.join(contact))}</p>" + sec(["summary", "work", "education", "skills", "certs", "awards", "langs"])
    else:
        body = name + f"<p>{e(' | '.join(contact))}</p>" + sec(["summary", "skills", "work", "projects", "education", "certs", "awards", "langs"])
    return f"<!doctype html><meta charset=utf-8><style>{CSS}</style><body>{body}"


def to_pdf(g):
    resp = httpx.post(PDF_URL, content=to_html(g).encode(), timeout=60)
    resp.raise_for_status()
    return resp.content


def to_docx(g):
    from docx import Document
    doc, heading = Document(), {**HEAD, **(g["head"] or {})}
    doc.add_heading(g["name"], 0)
    doc.add_paragraph(g["headline"])
    doc.add_paragraph(" | ".join([g["email"], g["phone"], g["location"], *g["links"]]))
    doc.add_heading(heading["summary"], 1)
    doc.add_paragraph(g["summary"])
    doc.add_heading(heading["work"], 1)
    for position, company, location, start, end, bullets in g["work"]:
        doc.add_paragraph().add_run(f"{position}, {company}").bold = True
        doc.add_paragraph(f"{location} | {span(start, end, g['dates'])}")
        for b in bullets:
            doc.add_paragraph(b, style="List Bullet")
    doc.add_heading(heading["education"], 1)
    for degree, field, school, start, end, score in g["education"]:
        doc.add_paragraph().add_run(f"{degree} in {field}" if field else degree).bold = True
        doc.add_paragraph(f"{school}\t{span(start, end, g['dates'])}")
        if score:
            doc.add_paragraph(score)
    if g["projects"]:
        doc.add_heading(heading["projects"], 1)
        for name, tech, bullets in g["projects"]:
            doc.add_paragraph().add_run(f"{name} | {tech}").bold = True
            for b in bullets:
                doc.add_paragraph(b, style="List Bullet")
    doc.add_heading(heading["skills"], 1)
    for k, v in g["skills"].items():
        doc.add_paragraph((f"{k}: " if k else "") + ", ".join(v))
    for key in ("certs", "awards"):
        if g[key]:
            doc.add_heading(heading[key], 1)
            for item in g[key]:
                doc.add_paragraph(item, style="List Bullet")
    if g["langs"]:
        doc.add_heading(heading["langs"], 1)
        doc.add_paragraph(", ".join(g["langs"]))
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def to_scan(g):
    """Image-only PDF: what a scanner produces."""
    import pypdfium2
    page = pypdfium2.PdfDocument(to_pdf(g))[0]
    buf = io.BytesIO()
    page.render(scale=2).to_pil().convert("L").save(buf, "PDF", resolution=144)
    return buf.getvalue()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    wanted = set(sys.argv[1:])
    for g in G:
        if wanted and g["id"] not in wanted:
            continue
        kind = {"docx": ("docx", to_docx), "scanned": ("pdf", to_scan)}.get(g["layout"], ("pdf", to_pdf))
        (OUT / f"{g['id']}.{kind[0]}").write_bytes(kind[1](g))
        meta = {"file": f"{g['id']}.{kind[0]}", "layout": g["layout"], "split": g["split"], "expected": expected(g)}
        (OUT / f"{g['id']}.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{len(list(OUT.glob('*.json')))} golden records in {OUT}")


if __name__ == "__main__":
    main()
