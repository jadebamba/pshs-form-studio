"""feedback.py — PSHS-00-F-CID-03, Curriculum Feedback Form.

A landscape sheet (two pages) with one table: each criterion row has a cell for
Quarter 1 to 4, and the reviewer puts a check mark in the quarter where the
curriculum map demonstrates it. This form has no fields, so the check marks are
drawn straight into the cells and the blanks are written on their lines.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import dtrgen  # shared renderer

TEMPLATE = os.path.join(HERE, "assets", "templates", "curriculum-feedback-blank.pdf")

SIZE = 8.6            # the sheet's own type size
PAGE_W, PAGE_H = 792.0, 612.0
A4_W, A4_H = 595.276, 841.890

# the four quarter columns, measured from the header cells
COLUMNS = {"Q1": 531.4, "Q2": 584.9, "Q3": 638.4, "Q4": 691.9}
QUARTERS = ("Q1", "Q2", "Q3", "Q4")

# the printed blanks above the table
FIELDS = {
    # just above the printed rules, not through them
    "campus":     {"x": 357.0, "y": 578.4, "w": 150.0},
    # start where each underline starts, and sit on it
    "subject":    {"x": 114.5, "y": 480.2, "w": 240.0},
    "grade":      {"x": 533.5, "y": 480.2, "w": 150.0},
}

# every row that has quarter cells: (page, cell-centre y, heading?, label)
ROWS = [
    (1, 257.8, True,  "No goals/objectives present"),
    (1, 244.5, True,  "Vague delineation of goals/learner outcomes"),
    (1, 231.2, True,  "States tasks to be performed or skills be learned"),
    (1, 214.8, True,  "States for each objective the what, when (sequence within "
                      "course/grade), how actual standard is performed, and amount of "
                      "time to be spent learning"),
    (1, 178.8, True,  "No assessment approach"),
    (1, 165.5, True,  "Some approach of assessment stated"),
    (1, 152.2, True,  "States skills, knowledge, concepts which will be assessed"),
    (1, 138.9, True,  "Each objective is keyed to district and/or state performance "
                      "assessments"),
    (1, 112.8, True,  "No mention of required skill"),
    (1,  99.5, True,  "States prior general experiences needed"),
    (2, 511.3, True,  "States prior general experience needed in specified grade level"),
    (2, 491.4, True,  "States specific documented prerequisite or description of discrete "
                      "skills/concepts required prior to this learning"),
    (2, 458.0, True,  "No mention of textbook or instructional tools/resources"),
    (2, 444.7, True,  "Names the basic text/instructional resource(s)"),
    (2, 431.4, True,  "Names the basic text/instructional resource(s) and supplementary "
                      "materials to be used"),
    (2, 411.4, True,  "States for each objective the 'match' between the basic "
                      "text/instructional resource(s) and the curriculum objective"),
    (2, 378.7, True,  "No approaches cited for classroom use"),
    (2, 365.4, True,  "Overall, vague statement on approaching subject"),
    (2, 352.1, True,  "Provides general suggestions on approaches"),
    (2, 338.8, True,  "Provides specific examples on how to approach key concepts/skills "
                      "in the classroom"),
]

# the printed section headings, so the grid reads like the sheet
SECTIONS = {
    0: "Clarity and Specificity of Objectives",
    4: "Congruity of the Curriculum to the Assessment Process",
    8: "Delineation of the Prerequisite Essential Skills, Knowledge, and Attitudes",
    10: "Delineation of the Prerequisite Essential Skills (continued)",
    12: "Delineation of the Major Instructional Tools",
    16: "Clear Approaches for Classroom Use",
}


DATE_ROW_Y = 321.9      # the baseline of the printed "Date Accomplished"
DATE_COL_W = 50.0
REVIEW_LINE = {"x0": 112.4, "x1": 267.1, "y": 225.05}   # under "Reviewed by:"
REVIEWED_DEFAULT = "JADE FLORES BAMBA"


def date_text(value) -> str:
    """'2026-12-10' -> 'Dec 10, 2026'; anything else is left as typed."""
    from datetime import date

    raw = str(value or "").strip()
    if not raw:
        return ""
    try:
        d = date.fromisoformat(raw)
    except ValueError:
        return raw
    return f"{d.strftime('%b')} {d.day}, {d.year}"


def _review_placement(cfg: dict) -> list[dict]:
    """The reviewer's name above the printed line under "Reviewed by:"."""
    name = str(cfg.get("reviewedBy") or REVIEWED_DEFAULT).strip()
    if not name:
        return []
    width = REVIEW_LINE["x1"] - REVIEW_LINE["x0"]
    size = dtrgen.fit_size(name, width, 9.0)
    return [{"role": "reviewer", "page": 2, "text": name,
             "x": REVIEW_LINE["x0"] + (width - dtrgen.text_width(name, size)) / 2,
             "y": REVIEW_LINE["y"] + 4.6, "size": size, "font": "plain"}]


def _date_placements(cfg: dict) -> list[dict]:
    out = []
    dates = cfg.get("dates") or {}
    for quarter in QUARTERS:
        text = date_text(dates.get(quarter))
        if not text:
            continue
        size = dtrgen.fit_size(text, DATE_COL_W, 8.0)
        out.append({"role": "date", "page": 2, "quarter": quarter, "text": text,
                    "x": COLUMNS[quarter] - dtrgen.text_width(text, size) / 2,
                    "y": DATE_ROW_Y, "size": size, "font": "plain"})
    return out


def tick_poly(cx: float, cy: float) -> list[tuple[float, float]]:
    """A check mark that fits a 53 × 13 pt cell."""
    return [(cx - 2.4, cy - 0.2), (cx - 0.8, cy - 2.1), (cx + 2.6, cy + 2.3)]


PRINT_MODES = {
    "form": "The form, with the answers",
    "blank": "The blank form (no marks)",
    "overlay": "Marks only — overprint the sheet you already printed",
    "answers": "Answers on a plain sheet, for reading or filing",
}


def build_overlay(cfg: dict) -> dict:
    """Nothing but the marks, on sheets the same size as the form.

    Print this onto an already-printed blank form and the check marks land in their
    cells — the way a typewriter adds a line to a sheet that is already typed.
    """
    only = str(cfg.get("quarter") or "all").upper()
    if only not in QUARTERS:
        only = ""
    marks = cfg.get("marks") or {}
    rects: list[dict] = []
    count = 0
    for index, (page, cy, tickable, label) in enumerate(ROWS):
        chosen = marks.get(str(index)) or []
        for quarter in QUARTERS:
            if only and quarter != only:
                continue
            if quarter in chosen:
                rects.append({"page": page, "poly": tick_poly(COLUMNS[quarter], cy),
                              "width": 1.0, "role": "mark"})
                count += 1
    # the date for the quarter goes on with its marks; the reviewer signs off on the
    # first quarter — later overprints must not repeat either the name or old dates
    extras = [p for p in _date_placements(cfg)
              if not only or p.get("quarter") == only]
    if not only:
        extras = _date_placements(cfg)
    if (only in ("", "Q1")):
        extras += _review_placement(cfg)
    return {"placements": extras, "rects": rects,
            "warnings": [] if count else ["nothing is ticked for that quarter yet"],
            "steps": [{"index": 0, "name": "marks", "label": "Check marks to overprint",
                       "count": count}],
            "sheets": [], "entries": [], "quarter": only or "all"}


def _answer_rows(cfg: dict, quarter: str) -> list[str]:
    """Lines for the answer sheet: one per criterion marked in that quarter."""
    marks = cfg.get("marks") or {}
    out = []
    for index, (page, cy, tickable, label) in enumerate(ROWS):
        chosen = [q for q in (marks.get(str(index)) or []) if q in QUARTERS]
        if not chosen:
            continue
        if quarter and quarter != "all":
            if quarter not in chosen:
                continue
            out.append(label)
        else:
            out.append(f"{label}  ·  {', '.join(sorted(chosen))}")
    return out


def build_answer_sheet(cfg: dict) -> dict:
    """A plain A4 page listing the answers, so the form itself is printed once."""
    quarter = str(cfg.get("quarter") or "all").upper()
    if quarter not in ("ALL", "Q1", "Q2", "Q3", "Q4"):
        quarter = "all"
    title = ("CURRICULUM FEEDBACK — answers for " +
             (f"Quarter {quarter[1]}" if quarter != "all" else "all quarters"))
    lines = _answer_rows(cfg, "all" if quarter == "ALL" else quarter)

    placements: list[dict] = []
    y = A4_H - 80
    placements.append({"text": title, "x": 60, "y": y, "size": 13, "font": "bold"})
    y -= 22
    for label, value in (("Campus", cfg.get("campus")), ("Subject", cfg.get("subject")),
                         ("Grade level", cfg.get("grade"))):
        text = str(value or "").strip()
        if text:
            placements.append({"text": f"{label}:  {text}", "x": 60, "y": y,
                               "size": 9.5, "font": "regular"})
            y -= 15
    y -= 8
    rects: list[dict] = []
    if not lines:
        placements.append({"text": ("Nothing is ticked for this quarter."
                                    if quarter != "ALL" else "Nothing is ticked yet."),
                           "x": 60, "y": y, "size": 9.5, "font": "italic"})
    for label in lines:
        top = y
        for piece in dtrgen.wrap_text(label, 9.5, A4_W - 130):
            if y < 60:
                break
            placements.append({"text": piece, "x": 60, "y": y, "size": 9.5,
                               "font": "regular"})
            y -= 13.5
        rects.append({"poly": [(44.0, top + 2.5), (46.2, top - 0.6),
                               (50.6, top + 6.0)], "width": 1.0})
        y -= 3
    placements.append({"text": "PSHS-00-F-CID-03 · Curriculum Feedback Form",
                       "x": 60, "y": 45, "size": 8, "font": "regular"})
    return {"placements": placements, "rects": rects, "warnings": [],
            "steps": [{"index": 0, "name": "answers", "label": "Answers listed",
                       "count": len(lines)}], "sheets": [], "entries": [],
            "quarter": quarter}


def build_plan(cfg: dict) -> dict:
    warnings: list[str] = []
    placements: list[dict] = []
    rects: list[dict] = []

    for key, spec in FIELDS.items():
        text = str(cfg.get(key) or "").strip()
        if not text:
            continue
        size = dtrgen.fit_size(text, spec["w"], SIZE)
        if size < 6.5:
            warnings.append(f"{key} is long for its line — shortened a little")
        placements.append({"role": "field", "page": 1, "text": text, "x": spec["x"],
                           "y": spec["y"], "size": size, "font": "plain"})
        if key == "campus":                     # the sheet repeats the line on page 2
            placements.append({"role": "field", "page": 2, "text": text,
                               "x": spec["x"], "y": spec["y"], "size": size,
                               "font": "plain"})

    mode = str(cfg.get("print") or "form")
    marks = cfg.get("marks") or {}
    if mode == "blank":                       # the sheet to print once
        marks = {}
    else:
        placements.extend(_date_placements(cfg))   # "Date Accomplished", per quarter
        placements.extend(_review_placement(cfg))  # "Reviewed by:"
    only = str(cfg.get("quarter") or "").upper()
    marked = 0
    for index, (page, cy, tickable, label) in enumerate(ROWS):
        chosen = marks.get(str(index)) or []
        for quarter in QUARTERS:
            if only in QUARTERS and quarter != only:
                continue
            if quarter in chosen:
                cx = COLUMNS[quarter]
                rects.append({"page": page, "poly": tick_poly(cx, cy), "width": 1.0,
                              "role": "mark"})
                marked += 1

    if not marked and mode != "blank":
        warnings.append("no quarter has been ticked yet")

    steps = [
        {"index": 0, "name": "head", "label": "Campus, subject and grade level",
         "count": sum(1 for k in FIELDS if str(cfg.get(k) or "").strip())},
        {"index": 1, "name": "marks", "label": "Criteria ticked per quarter",
         "count": marked},
    ]
    return {"placements": placements, "rects": rects, "warnings": warnings,
            "steps": steps, "sheets": [], "entries": []}


def _blank_pages(pages: int, width: float, height: float, plan: dict) -> bytes:
    """A blank PDF of the form's size, carrying only what the plan draws."""
    import io

    from pypdf import PdfWriter
    from pypdf.generic import DictionaryObject, DecodedStreamObject, NameObject

    writer = PdfWriter()
    for _ in range(pages):
        page = writer.add_blank_page(width=width, height=height)
        fonts = DictionaryObject()
        for spec in dtrgen.FONTS.values():
            font = DictionaryObject()
            font[NameObject("/Type")] = NameObject("/Font")
            font[NameObject("/Subtype")] = NameObject("/Type1")
            font[NameObject("/BaseFont")] = NameObject(spec["base"])
            font[NameObject("/Encoding")] = NameObject("/WinAnsiEncoding")
            fonts[NameObject(spec["res"])] = writer._add_object(font)
        resources = DictionaryObject()
        resources[NameObject("/Font")] = fonts
        page[NameObject("/Resources")] = resources

    for number in range(1, pages + 1):
        on_page = [p for p in plan["placements"] if int(p.get("page") or 1) == number]
        rules = [r for r in plan["rects"] if int(r.get("page") or 1) == number]
        stream = DecodedStreamObject()
        stream.set_data(b"q\n" + dtrgen._overlay(on_page, rules) + b"Q\n")
        writer.pages[number - 1][NameObject("/Contents")] = writer._add_object(stream)

    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _answer_pdf(plan: dict) -> bytes:
    """A fresh A4 page, drawn by the same overlay the forms use."""
    import io

    from pypdf import PdfWriter
    from pypdf.generic import (ArrayObject, DictionaryObject, DecodedStreamObject,
                               NameObject)

    writer = PdfWriter()
    page = writer.add_blank_page(width=A4_W, height=A4_H)

    fonts = DictionaryObject()
    for spec in dtrgen.FONTS.values():
        font = DictionaryObject()
        font[NameObject("/Type")] = NameObject("/Font")
        font[NameObject("/Subtype")] = NameObject("/Type1")
        font[NameObject("/BaseFont")] = NameObject(spec["base"])
        font[NameObject("/Encoding")] = NameObject("/WinAnsiEncoding")
        fonts[NameObject(spec["res"])] = writer._add_object(font)
    resources = DictionaryObject()
    resources[NameObject("/Font")] = fonts
    page[NameObject("/Resources")] = resources

    stream = DecodedStreamObject()
    stream.set_data(dtrgen._overlay(plan["placements"], plan["rects"]))
    page[NameObject("/Contents")] = writer._add_object(stream)

    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def generate(src: bytes, cfg: dict) -> tuple[bytes, dict]:
    mode = str(cfg.get("print") or "form")
    if mode == "overlay":
        plan = build_overlay(cfg)
        out = _blank_pages(2, PAGE_W, PAGE_H, plan)
        try:
            out = dtrgen.stamp_config(out, dict(cfg, doc="feedback"))
        except Exception:
            pass
        return out, plan
    if mode == "answers":
        plan = build_answer_sheet(cfg)
        out = _answer_pdf(plan)
        try:
            out = dtrgen.stamp_config(out, dict(cfg, doc="feedback"))
        except Exception:
            pass
        return out, plan
    plan = build_plan(cfg)
    out, warnings = dtrgen.render_pdf(src, plan["placements"], plan["rects"], [],
                                      plan["warnings"], a4=False)
    try:
        out = dtrgen.stamp_config(out, dict(cfg, doc="feedback"))
    except Exception:
        pass
    plan["warnings"] = warnings
    return out, plan


def template_bytes() -> bytes:
    with open(TEMPLATE, "rb") as fh:
        return fh.read()


def grid() -> list[dict]:
    """What the app needs to draw the table: rows, headings and columns."""
    out = []
    for index, (page, cy, tickable, label) in enumerate(ROWS):
        out.append({"index": index, "page": page, "label": label,
                    "section": SECTIONS.get(index, "")})
    return out


def main(argv: list[str] | None = None) -> int:
    import argparse
    import json

    ap = argparse.ArgumentParser(description="Fill the Curriculum Feedback Form")
    ap.add_argument("pdf", nargs="?", default=TEMPLATE)
    ap.add_argument("-c", "--config", required=True)
    ap.add_argument("-o", "--out", default="feedback-filled.pdf")
    args = ap.parse_args(argv)

    with open(args.config) as fh:
        cfg = json.load(fh)
    out, plan = generate(open(args.pdf, "rb").read(), cfg)
    with open(args.out, "wb") as fh:
        fh.write(out)
    print(f"wrote {args.out}")
    for w in plan["warnings"]:
        print("  warning:", w)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
