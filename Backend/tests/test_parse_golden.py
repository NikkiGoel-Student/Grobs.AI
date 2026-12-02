"""The golden set is the accuracy contract (F0.5, R1.4): these thresholds must never be lowered."""
import json
import time

import pytest

from app.modules.resumes.extract import ExtractionError, extract
from app.modules.resumes.parse import parse
from eval.parse_eval import CONTACT, FIELDS, GOLDEN, flat, score

RECORDS = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(GOLDEN.glob("*.json"))]
TEXT = [m for m in RECORDS if m["layout"] != "scanned"]


@pytest.fixture(scope="module")
def results():
    return [(m, score(m["expected"], flat(parse(extract(GOLDEN / m["file"])).model_dump()))) for m in TEXT]


def mean(rows, fields=FIELDS):
    return sum(s[f] for _, s in rows for f in fields) / (len(rows) * len(fields))


def test_set_is_large_enough():
    assert len(RECORDS) >= 25


@pytest.mark.parametrize("group,keep,minimum", [
    ("overall", lambda m: True, 0.97), ("one column", lambda m: not m["layout"].startswith("sidebar"), 0.97),
    ("holdout", lambda m: m["split"] == "holdout", 0.97), ("wild", lambda m: m["split"] == "wild", 0.95)])
def test_accuracy(results, group, keep, minimum):
    assert mean([r for r in results if keep(r[0])]) >= minimum


def test_contact_fields(results):
    assert mean(results, CONTACT) >= 0.95


@pytest.mark.parametrize("field", FIELDS)
def test_no_field_is_weak(results, field):
    assert mean(results, [field]) >= 0.90


@pytest.mark.parametrize("meta", TEXT, ids=lambda m: m["file"])
def test_extraction_is_clean_and_fast(meta):
    t = time.perf_counter()
    out = extract(GOLDEN / meta["file"])
    assert time.perf_counter() - t < 1.5
    assert "(cid:" not in out.text


def test_scanned_file_without_ocr_has_a_clear_message(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda name: None)
    with pytest.raises(ExtractionError, match="scanned image"):
        extract(GOLDEN / "g15.pdf")


@pytest.mark.parametrize("data", [b"%PDF-1.4 broken", b"%PDF-1.7\n" + b"\x00" * 500])
def test_damaged_pdf(tmp_path, data):
    f = tmp_path / "x.pdf"
    f.write_bytes(data)
    with pytest.raises(ExtractionError):
        extract(f)


def test_parser_never_adds_facts(results):
    """Every value in the output must come from the file's text."""
    for m in TEXT:
        src = extract(GOLDEN / m["file"])
        squeeze = lambda s: "".join(ch for ch in s.lower() if ch.isalnum())
        text = squeeze(src.text + " ".join(src.links))
        doc = parse(src)
        for value in [*(s.name for s in doc.skills), *(w.company for w in doc.work), *(e.institution for e in doc.education), doc.basics.email, doc.basics.headline]:
            for word in value.split():
                assert squeeze(word) in text, (m["file"], value)
