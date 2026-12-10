"""Checks for the Curriculum Feedback module."""
from __future__ import annotations

import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import feedback  # noqa: E402
from pypdf import PdfReader  # noqa: E402

failures: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    print(("  ok   " if ok else "  FAIL ") + label +
          (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        failures.append(label)


def main() -> int:
    cfg = {"campus": "SOCCSKSARGEN REGION CAMPUS", "subject": "Science 8",
           "grade": "Grade 8",
           "marks": {"0": ["Q1", "Q2"], "3": ["Q1"], "16": ["Q4"]}}
    plan = feedback.build_plan(cfg)

    print("the sheet")
    check("twenty criterion rows", len(feedback.ROWS) == 20, str(len(feedback.ROWS)))
    check("four quarters", len(feedback.COLUMNS) == 4)
    check("campus, subject and grade are written",
          {p["text"] for p in plan["placements"]} >= {"Science 8", "Grade 8"})
    check("the campus is written on both pages",
          {p["page"] for p in plan["placements"] if p["text"].startswith("SOCC")} == {1, 2})

    subject = next(p for p in plan["placements"] if p["text"] == "Science 8")
    check("the subject starts where its underline starts",
          abs(subject["x"] - 114.5) < 0.6, str(subject["x"]))
    check("and sits on the line, not through it",
          478.4 < subject["y"] < 482.5, str(subject["y"]))

    print("check marks")
    marks = [r for r in plan["rects"] if r.get("role") == "mark"]
    check("one mark per ticked cell", len(marks) == 4, str(len(marks)))
    check("each mark is drawn as a tick", all(len(m["poly"]) == 3 for m in marks))
    check("a mark sits inside its column",
          all(any(abs(m["poly"][0][0] + 2.2 - x) < 0.6 for x in feedback.COLUMNS.values())
              for m in marks), str([m["poly"][0][0] for m in marks]))
    check("page-2 rows are marked on page 2",
          any(m["page"] == 2 for m in marks) and any(m["page"] == 1 for m in marks))
    check("nothing ticked is reported",
          feedback.build_plan({})["warnings"] != [])

    print("output")
    out, _ = feedback.generate(feedback.template_bytes(), cfg)
    r = PdfReader(io.BytesIO(out))
    check("still two pages", len(r.pages) == 2, str(len(r.pages)))
    page = r.pages[0]
    check("keeps the sheet's own landscape size",
          abs(float(page.mediabox.width) - 792.0) < 1.5
          and abs(float(page.mediabox.height) - 612.0) < 1.5,
          f"{float(page.mediabox.width):.1f}x{float(page.mediabox.height):.1f}")
    text = page.extract_text()
    for probe in ("Science 8", "Grade 8", "SOCCSKSARGEN"):
        check(f"{probe!r} printed", probe in text)

    print("date accomplished")
    dated = feedback.build_plan(dict(cfg, dates={"Q1": "2026-12-10"}))
    dates = [p for p in dated["placements"] if p.get("role") == "date"]
    check("the date goes under its quarter", len(dates) == 1 and dates[0]["page"] == 2)
    check("written on the Date Accomplished line", abs(dates[0]["y"] - 321.9) < 0.5)
    check("in the quarter's column",
          abs(dates[0]["x"] + 22 < 560 and dates[0]["x"] > 500)
          if dates else False, str(dates[0]["x"]) if dates else "-")
    check("typed dates are kept as typed",
          feedback.date_text("10 December 2026") == "10 December 2026")
    check("the blank form carries no dates",
          not [p for p in feedback.build_plan(dict(cfg, print="blank",
                                                   dates={"Q1": "2026-12-10"}))["placements"]
               if p.get("role") == "date"])

    print("reviewed by")
    rev = [p for p in feedback.build_plan(cfg)["placements"] if p.get("role") == "reviewer"]
    check("the reviewer defaults to JADE FLORES BAMBA",
          len(rev) == 1 and rev[0]["text"] == "JADE FLORES BAMBA", str(rev))
    check("on page 2, over the printed line",
          rev[0]["page"] == 2 and 225.0 < rev[0]["y"] < 232.0, str(rev[0]["y"]))
    check("a different reviewer can be typed",
          feedback.build_plan(dict(cfg, reviewedBy="MARIA S. SANTOS"))["placements"][-1]["text"]
          == "MARIA S. SANTOS")
    check("the blank form carries no name",
          not [p for p in feedback.build_plan(dict(cfg, print="blank"))["placements"]
               if p.get("role") == "reviewer"])

    print("what to print")
    blank = feedback.build_plan(dict(cfg, print="blank"))
    check("the blank form carries no marks",
          not [r for r in blank["rects"] if r.get("role") == "mark"])
    check("and does not complain about it", blank["warnings"] == [],
          str(blank["warnings"]))

    one = feedback.build_plan(dict(cfg, quarter="Q1"))
    marks = [r for r in one["rects"] if r.get("role") == "mark"]
    check("one quarter prints only that quarter's marks", len(marks) == 2,
          str(len(marks)))

    answers, plan = feedback.generate(feedback.template_bytes(),
                                      dict(cfg, print="answers", quarter="Q1"))
    page = PdfReader(io.BytesIO(answers)).pages[0]
    check("the answer sheet is one A4 page",
          abs(float(page.mediabox.width) - 595.3) < 1.5
          and abs(float(page.mediabox.height) - 841.9) < 1.5,
          f"{float(page.mediabox.width):.0f}x{float(page.mediabox.height):.0f}")
    text = page.extract_text()
    check("it names the quarter", "Quarter 1" in text)
    check("it lists the ticked criteria", "No goals/objectives present" in text)
    check("it leaves out the other quarter", "Provides specific examples" not in text)
    check("a tick is drawn for each answer",
          len(plan["rects"]) == plan["steps"][0]["count"])

    print("the typewriter overlay")
    overlay, op = feedback.generate(feedback.template_bytes(),
                                    dict(cfg, print="overlay", quarter="Q1",
                                         reviewedBy="JADE FLORES BAMBA",
                                         dates={"Q1": "2026-12-10"}))
    r = PdfReader(io.BytesIO(overlay))
    check("two pages, the form's own size", len(r.pages) == 2
          and abs(float(r.pages[0].mediabox.width) - 792.0) < 1.5
          and abs(float(r.pages[0].mediabox.height) - 612.0) < 1.5)
    check("only the quarter's marks are drawn", op["steps"][0]["count"] == 2,
          str(op["steps"][0]["count"]))
    raw = r.pages[0]["/Contents"].get_object().get_data()
    check("no form content is reprinted", b"Quarter" not in raw and b"CAMPUS" not in raw)
    check("Quarter 1 overprints the reviewer's name",
          any(p.get("role") == "reviewer" for p in op["placements"]))
    check("and that quarter's date",
          [p["text"] for p in op["placements"] if p.get("role") == "date"]
          == ["Dec 10, 2026"], str([p["text"] for p in op["placements"]]))
    later = feedback.build_overlay(dict(cfg, quarter="Q4", print="overlay",
                                        reviewedBy="JADE FLORES BAMBA",
                                        dates={"Q1": "2026-12-10", "Q4": "2027-03-15"}))
    check("a later quarter adds its date but not the name",
          [p["text"] for p in later["placements"]] == ["Mar 15, 2027"],
          str([p["text"] for p in later["placements"]]))
    composed = io.BytesIO()
    from pypdf import PdfWriter
    form = PdfReader(io.BytesIO(feedback.generate(feedback.template_bytes(),
                                                  dict(cfg, print="blank"))[0]))
    w = PdfWriter(clone_from=form)
    for i, page in enumerate(w.pages):
        page.merge_page(PdfReader(io.BytesIO(overlay)).pages[i])
    w.write(composed)
    merged = PdfReader(io.BytesIO(composed.getvalue()))
    check("the marks land on the printed form", len(merged.pages) == 2)

    print()
    if failures:
        print(f"{len(failures)} check(s) failed")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
