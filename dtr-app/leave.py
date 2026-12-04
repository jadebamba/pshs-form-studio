"""leave.py — CS Form No. 6, Revised 2020 (Application for Leave).

The PSHS copy of the form, A4, one page. The blanks are printed lines, so a value is
written just above the line it belongs to; leave types are ticked in their box.
Section 7 (leave credits, recommendation, approval) is left for the office.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import dtrgen  # shared renderer

TEMPLATE = os.path.join(HERE, "assets", "templates", "cs-form-6-blank.pdf")

SIZE = 8.2          # the form's own type size
TICK = 5.2

# --- where each value goes (x is the left edge unless centred) --------------------
FIELDS = {
    "office":        {"x": 43.0, "y": 691.0, "w": 140.0},
    "nameLast":      {"cx": 288.3 + 20.0, "y": 691.0, "w": 62.0},
    "nameFirst":     {"cx": 357.1 + 28.0, "y": 691.0, "w": 66.0},
    "nameMiddle":    {"cx": 428.7 + 35.0, "y": 691.0, "w": 78.0},
    "dateOfFiling":  {"x": 120.7, "y": 668.0, "w": 96.0},
    "position":      {"x": 274.2, "y": 668.0, "w": 84.0},
    "salary":        {"x": 468.0, "y": 668.0, "w": 60.0},
    "days":          {"x": 58.0, "y": 355.0, "w": 250.0},
    "dates":         {"x": 58.0, "y": 325.0, "w": 250.0},
    "signature":     {"cx": 449.4, "y": 323.5, "w": 200.0},
    # 6.B — the line that follows each printed label
    "within":        {"x": 426.0, "y": 596.5, "w": 120.0},
    "abroad":        {"x": 408.6, "y": 581.6, "w": 138.0},
    "hospital":      {"x": 448.6, "y": 552.0, "w": 100.0},
    "outpatient":    {"x": 451.0, "y": 537.2, "w": 95.0},
    "womenIllness":  {"x": 400.0, "y": 492.8, "w": 145.0},
    "studyPurpose":  {"x": 400.0, "y": 423.0, "w": 145.0},
    "othersText":    {"x": 48.0, "y": 388.6, "w": 160.0},
    # section 7 — the people who sign, on their printed lines
    "creditsOfficer":         {"cx": 178.3, "y": 193.3, "w": 190.0, "size": 7.0},
    "creditsOfficerPosition": {"cx": 178.3, "y": 186.5, "w": 190.0, "size": 5.8},
    # set small and high, so the line itself stays free for a real signature
    "recommender":         {"cx": 443.3, "y": 196.4, "w": 190.0, "size": 7.0},
    "recommenderPosition": {"cx": 443.3, "y": 189.4, "w": 190.0, "size": 5.8},
    "approver":            {"cx": 295.1, "y": 78.8, "w": 150.0, "size": 7.0},
    "approverPosition":    {"cx": 295.1, "y": 71.8, "w": 150.0, "size": 5.8},
}

# --- the tick boxes, measured from the form (centre x, centre y) ------------------
LEAVE_TYPES = {
    "Vacation Leave": (47.7, 614.2),
    "Mandatory/Forced Leave": (47.7, 598.8),
    "Sick Leave": (47.7, 584.0),
    "Maternity Leave": (47.7, 569.1),
    "Paternity Leave": (47.7, 554.8),
    "Special Privilege Leave": (47.7, 539.9),
    "Solo Parent Leave": (47.7, 525.1),
    "Study Leave": (47.7, 510.2),
    "10-Day VAWC Leave": (47.7, 495.4),
    "Rehabilitation Privilege": (47.7, 480.5),
    "Special Leave Benefits for Women": (47.7, 465.6),
    "Special Emergency (Calamity) Leave": (47.7, 450.8),
    "Adoption Leave": (47.7, 435.9),
    "Others": (43.2, 397.8),
}

LEAVE_DETAILS = {
    "Within the Philippines": (334.0, 598.8),
    "Abroad": (334.0, 584.0),
    "In Hospital": (334.0, 554.8),
    "Out Patient": (334.0, 539.9),
    "Completion of Master's Degree": (334.0, 450.8),
    "BAR/Board Examination Review": (334.0, 435.4),
    "Monetization of Leave Credits": (334.0, 405.7),
    "Terminal Leave": (334.0, 390.9),
}

COMMUTATION = {"Not Requested": (334.0, 357.2), "Requested": (334.0, 342.3)}


def _fit(text: str, width: float) -> float:
    return dtrgen.fit_size(text, width, SIZE)


DEFAULTS = {
    "position": "Special Science Teacher V",
    "salary": "Php 102,603.00",
    "creditsOfficer": "NELVI ROSARY D. CAJES",
    "creditsOfficerPosition": "Administrative Officer V",
    "recommender": "FRITZIE MAE V. ORCAJADA",
    "recommenderPosition": "Chief, Curriculum & Instruction Division",
    "approver": "ROCHELLE T. PAPASIN, Ph.D.",
    "approverPosition": "Director III",
    "officeGroup": "CID",
    "officeUnit": "English Unit",
}


DETAILS_FOR = {
    "Vacation Leave": ["Within the Philippines", "Abroad"],
    "Special Privilege Leave": ["Within the Philippines", "Abroad"],
    "Sick Leave": ["In Hospital", "Out Patient"],
    "Special Leave Benefits for Women": ["Special Leave Benefits for Women"],
    "Study Leave": ["Completion of Master's Degree", "BAR/Board Examination Review"],
    "Others": ["Monetization of Leave Credits", "Terminal Leave"],
}


def _count_days(start, end, skip=None) -> str:
    """Working days between two ISO dates: weekends and listed days left out."""
    from datetime import date, timedelta

    try:
        a = date.fromisoformat(str(start))
        b = date.fromisoformat(str(end or start))
    except (TypeError, ValueError):
        return ""
    if b < a:
        a, b = b, a
    closed = set()
    for item in (skip or []):
        try:
            closed.add(date.fromisoformat(str(item).strip()))
        except (TypeError, ValueError):
            continue
    n, day = 0, a
    while day <= b:
        if day.weekday() < 5 and day not in closed:
            n += 1
        day += timedelta(days=1)
    return str(n) if n else ""


def tick_marks() -> list[list[tuple[float, float]]]:
    """A tick drawn inside a 6 pt box, so no font glyph is needed."""
    return [[(-1.7, 0.1), (-0.2, -1.8), (2.0, 2.0)]]


SHADE = 0.0           # solid black: the box is filled, not tinted
BOX_W, BOX_H = 6.2, 5.6   # the printed square around the choice


def _tick(cx: float, cy: float) -> dict:
    """The box is shaded rather than ticked: fill the square it prints."""
    return {"role": "tick", "page": 1, "fill": SHADE,
            "x": cx - BOX_W / 2, "y": cy - BOX_H / 2,
            "width": BOX_W, "height": BOX_H}


def build_plan(cfg: dict) -> dict:
    cfg = dict(DEFAULTS, **{k: v for k, v in (cfg or {}).items() if v not in (None, "")})
    warnings: list[str] = []
    placements: list[dict] = []
    extra: list[dict] = []

    def field(key: str, text: str) -> None:
        text = (text or "").strip()
        if not text:
            return
        spec = FIELDS[key]
        width = spec.get("w", 120.0)
        size = _fit(text, width) if not spec.get("size") else min(spec["size"],
                                                                  dtrgen.fit_size(text, width, spec["size"]))
        intended = spec.get("size") or SIZE
        if size < min(intended, 6.0) - 0.05:
            warnings.append(f"{key} had to be set much smaller to fit its line")
        if "cx" in spec:
            x = spec["cx"] - dtrgen.text_width(text, size) / 2
        else:
            x = spec["x"]
        placements.append({"role": "field", "page": 1, "text": text, "x": x,
                           "y": spec["y"], "size": size, "font": "regular"})

    group = str(cfg.get("officeGroup") or "").strip()
    unit = str(cfg.get("officeUnit") or "").strip()
    office = str(cfg.get("office") or "").strip()
    if not office and group:
        office = f"{group}/{unit}" if unit else group
    field("office", office)
    field("nameLast", cfg.get("nameLast", ""))
    field("nameFirst", cfg.get("nameFirst", ""))
    field("nameMiddle", cfg.get("nameMiddle", ""))
    field("dateOfFiling", cfg.get("dateOfFiling", ""))
    field("position", cfg.get("position", ""))
    salary = str(cfg.get("salary") or "").strip()
    field("salary", salary)
    if salary.startswith("\u20b1") and placements:
        # Helvetica has no peso glyph: cross the P with two short strokes
        placed = placements[-1]
        px, py, ps = placed["x"], placed["y"], placed["size"]
        for dy in (0.42, 0.62):
            extra.append({"page": 1, "poly": [(px + 0.1, py + ps * dy),
                                             (px + ps * 0.52, py + ps * dy)],
                          "width": 0.55})
    days = str(cfg.get("days") or "").strip()
    if not days:
        days = _count_days(cfg.get("from"), cfg.get("to"), cfg.get("skipDays"))
    days = days.replace("working days", "").replace("working day", "")
    days = days.replace("days", "").replace("day", "").strip()
    field("days", days)
    field("dates", cfg.get("dates", ""))
    # 7.A: the blank form has a name printed there — cover it and print ours
    placements.append({"role": "fix", "page": 1, "text": "",
                       "x": 100.0, "y": 186.6, "size": SIZE, "font": "regular",
                       "patch": {"x": 98.0, "y": 186.2, "width": 204.0,
                                 "height": 16.6}})
    field("creditsOfficer", cfg.get("creditsOfficer", DEFAULTS["creditsOfficer"]))
    field("creditsOfficerPosition",
          cfg.get("creditsOfficerPosition", DEFAULTS["creditsOfficerPosition"]))
    field("recommender", cfg.get("recommender", DEFAULTS["recommender"]))
    field("recommenderPosition", cfg.get("recommenderPosition",
                                         DEFAULTS["recommenderPosition"]))
    field("approver", cfg.get("approver", DEFAULTS["approver"]))
    field("approverPosition", cfg.get("approverPosition", DEFAULTS["approverPosition"]))
    field("signature", cfg.get("signature") or
          " ".join(p for p in (cfg.get("nameFirst", ""), cfg.get("nameMiddle", ""),
                               cfg.get("nameLast", "")) if p))

    leave_type = (cfg.get("leaveType") or "").strip()
    detail = cfg.get("leaveDetail") or ""
    allowed = DETAILS_FOR.get(leave_type, [])
    if detail and detail not in allowed and detail not in LEAVE_DETAILS:
        warnings.append(f'"{detail}" does not belong to {leave_type}')
        detail = ""
    elif detail and leave_type in DETAILS_FOR and detail not in allowed:
        warnings.append(f'"{detail}" is not used with {leave_type}')
        detail = ""
    if detail:
        key = {"Within the Philippines": "within", "Abroad": "abroad",
               "In Hospital": "hospital", "Out Patient": "outpatient",
               "Special Leave Benefits for Women": "womenIllness",
               "Study Leave": "studyPurpose"}.get(detail)
        if key:
            field(key, cfg.get("detailText", ""))

    ticks: list[dict] = []
    if leave_type in LEAVE_TYPES:
        if leave_type != "Others":        # "Others" is named on its own line instead
            ticks.append(_tick(*LEAVE_TYPES[leave_type]))
        if leave_type == "Others":
            field("othersText", cfg.get("othersText") or "Wellness Leave")
    else:
        if leave_type:
            warnings.append(f'"{leave_type}" is not one of the printed leave types')
    if detail in LEAVE_DETAILS:
        ticks.append(_tick(*LEAVE_DETAILS[detail]))
        needs = {"Abroad": "where abroad", "In Hospital": "the illness",
                 "Out Patient": "the illness",
                 "Special Leave Benefits for Women": "the illness"}
        if detail in needs and not str(cfg.get("detailText") or "").strip():
            warnings.append(f'"{detail}" is marked but {needs[detail]} is not written')
    commutation = (cfg.get("commutation") or "").strip()
    if commutation in COMMUTATION:
        ticks.append(_tick(*COMMUTATION[commutation]))

    # --- two printed defects on the official form, repaired on the page -------
    # 5.  SALARY  ->  5. SALARY   (an extra space shifted the number)
    placements.append({"role": "fix", "page": 1, "text": "5. SALARY",
                       "x": 417.8, "y": 666.8, "size": SIZE, "font": "regular",
                       "patch": {"x": 415.0, "y": 664.4, "width": 52.0, "height": 9.0}})
    # "As of" was printed without its f — the glyph is missing from that font
    placements.append({"role": "fix", "page": 1, "text": "As of",
                       "x": 109.0, "y": 260.4, "size": SIZE, "font": "regular",
                       "patch": {"x": 106.0, "y": 257.8, "width": 27.0, "height": 9.6}})

    placements += ticks
    steps = [
        {"index": 0, "name": "applicant", "label": "Name, office, position",
         "count": sum(1 for p in placements if p["role"] == "field")},
        {"index": 1, "name": "leave", "label": "Leave type and details ticked",
         "count": len(ticks)},
    ]
    drawn = (lambda p: p.get("poly") or p.get("fill") is not None)
    shapes = [p for p in placements if drawn(p)]
    placements = [p for p in placements if not drawn(p)]
    return {"placements": placements, "rects": shapes + extra, "steps": steps,
            "sheets": [],
            "strip": [], "entries": [], "warnings": warnings}


def generate(src: bytes, cfg: dict) -> tuple[bytes, dict]:
    plan = build_plan(cfg)
    out, warnings = dtrgen.render_pdf(src, plan["placements"], plan["rects"],
                                      plan["strip"], plan["warnings"])
    out = dtrgen.stamp_config(out, dict(cfg, doc="leave"))
    plan["warnings"] = warnings
    return out, plan


def template_bytes() -> bytes:
    with open(TEMPLATE, "rb") as fh:
        return fh.read()


def main(argv: list[str] | None = None) -> int:
    import argparse
    import json

    ap = argparse.ArgumentParser(description="Fill CS Form No. 6")
    ap.add_argument("pdf", nargs="?", default=TEMPLATE)
    ap.add_argument("-c", "--config", required=True)
    ap.add_argument("-o", "--out", default="leave-filled.pdf")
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
