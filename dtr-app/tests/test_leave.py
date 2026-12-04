"""Checks for the Application for Leave module (CS Form No. 6)."""
from __future__ import annotations

import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import leave  # noqa: E402
from pypdf import PdfReader  # noqa: E402

failures: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    print(("  ok   " if ok else "  FAIL ") + label +
          (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        failures.append(label)


def main() -> int:
    cfg = {"office": "SOCCSKSARGEN REGION CAMPUS", "nameLast": "BAMBA",
           "nameFirst": "JADE", "nameMiddle": "F.", "position": "Teacher III",
           "salary": "P 33,000.00", "dateOfFiling": "December 4, 2026",
           "leaveType": "Sick Leave", "leaveDetail": "In Hospital",
           "detailText": "Dengue", "days": "3 days",
           "dates": "December 8-10, 2026", "commutation": "Not Requested"}

    plan = leave.build_plan(cfg)
    texts = [p["text"] for p in plan["placements"]]
    print("fields")
    for probe in ("BAMBA", "JADE", "F.", "Teacher III", "3",
                  "December 8-10, 2026", "Dengue", "December 4, 2026"):
        check(f"{probe!r} is placed", probe in texts)

    print("ticks")
    ticks = [p for p in plan["rects"] if p.get("role") == "tick"]
    check("three boxes are ticked (type, detail, commutation)", len(ticks) == 3,
          str(len(ticks)))
    sick = leave.LEAVE_TYPES["Sick Leave"]
    check("the sick-leave box is the one marked",
          any(abs(t["x"] + t["width"] / 2 - sick[0]) < 0.5 for t in ticks), str(sick))
    check("the boxes are filled solid black", all(t["fill"] == 0 for t in ticks),
          str([t["fill"] for t in ticks]))
    check("each mark is the box itself, shaded",
          all(t.get("fill") is not None and t.get("width", 0) > 4 for t in ticks))
    check("the signature carries the full name",
          "JADE F. BAMBA" in texts, str(texts))

    print("output")
    out, plan2 = leave.generate(leave.template_bytes(), cfg)
    page = PdfReader(io.BytesIO(out)).pages[0]
    check("still A4", abs(float(page.mediabox.width) - 595.3) < 1.5
          and abs(float(page.mediabox.height) - 841.9) < 1.5,
          f"{float(page.mediabox.width):.1f}x{float(page.mediabox.height):.1f}")
    text = page.extract_text()
    for probe in ("BAMBA", "Dengue", "In Hospital"):
        check(f"{probe!r} printed", probe in text)
    check("no warnings for a complete form", plan2["warnings"] == [],
          str(plan2["warnings"]))
    check("6.C carries only the number, as the form asks",
          any(p["text"] == "3" and abs(p["y"] - 355.0) < 0.5
              for p in leave.build_plan({"days": "3 days"})["placements"]))
    fixes = [p for p in plan["placements"] if p.get("role") == "fix" and p["text"]]
    check("the printed slips are repaired (5. SALARY, As of)", len(fixes) == 2,
          str([f["text"] for f in fixes]))
    check("the repair patches what it covers",
          all(f.get("patch") for f in fixes))
    abroad = leave.build_plan({"leaveType": "Vacation Leave", "leaveDetail": "Abroad"})
    check("choosing Abroad without a place is flagged",
          any("Abroad" in w for w in abroad["warnings"]), str(abroad["warnings"]))
    placed = leave.build_plan({"leaveType": "Vacation Leave", "leaveDetail": "Abroad",
                               "detailText": "Singapore"})
    check("with the place written there is no warning", placed["warnings"] == [])
    check("the place is written on the Abroad line",
          any(p["text"] == "Singapore" and p["y"] > 580 for p in placed["placements"]))
    others = leave.build_plan({"leaveType": "Others", "othersText": "Wellness Leave",
                               "commutation": "Requested"})
    others_ticks = [r for r in others["rects"] if r.get("role") == "tick"]
    check("Others is named on its line, its box left unshaded", len(others_ticks) == 1,
          str(len(others_ticks)))
    check("the Others line carries the specific leave",
          any(p["text"] == "Wellness Leave" for p in others["placements"]))
    counted = leave.build_plan({"from": "2026-12-08", "to": "2026-12-14"})
    check("the engine counts working days when none is given",
          any(p["text"] == "5" and abs(p["y"] - 355.0) < 0.5 for p in counted["placements"]))
    skipped = leave.build_plan({"from": "2026-12-08", "to": "2026-12-10",
                                "skipDays": ["2026-12-09"]})
    check("a listed holiday is left out of the count",
          any(p["text"] == "2" and abs(p["y"] - 355.0) < 0.5 for p in skipped["placements"]))
    sign = leave.build_plan({})
    names = {p["text"] for p in sign["placements"]}
    check("7.B defaults to the recommender and their position",
          "FRITZIE MAE V. ORCAJADA" in names
          and "Chief, Curriculum & Instruction Division" in names)
    check("7.A defaults to the credits officer and their position",
          "NELVI ROSARY D. CAJES" in names
          and "Administrative Officer V" in names)
    check("the printed 7.A name is covered before ours is written",
          any(p.get("patch") and 180 < p["y"] < 195 for p in sign["placements"]))
    check("7.C defaults to the approver and their position",
          "ROCHELLE T. PAPASIN, Ph.D." in names and "Director III" in names)
    above = {p["y"] for p in sign["placements"]
             if p["text"] in ("FRITZIE MAE V. ORCAJADA", "ROCHELLE T. PAPASIN, Ph.D.")}
    check("the names sit above their signature lines", above == {196.4, 78.8}, str(above))
    room = {p["text"]: p["y"] for p in sign["placements"]
            if p["text"] in ("Chief, Curriculum & Instruction Division", "Director III")}
    check("7.B designation rests on its line",
          abs(room["Chief, Curriculum & Instruction Division"] - 187.7) < 2.2, str(room))
    check("7.C designation rests on its line",
          abs(room["Director III"] - 70.2) < 2.2, str(room))
    check("an unknown leave type is reported",
          leave.build_plan(dict(cfg, leaveType="Nope"))["warnings"] != [])

    print()
    if failures:
        print(f"{len(failures)} check(s) failed")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
