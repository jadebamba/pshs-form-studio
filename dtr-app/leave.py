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
}

# --- the tick boxes, measured from the form (centre x, centre y) ------------------
LEAVE_TYPES = {
    "Vacation Leave":                    (48.6, 613.1),
    "Mandatory/Forced Leave":            (48.6, 597.7),
    "Sick Leave":                        (48.6, 582.9),
    "Maternity Leave":                   (48.6, 568.0),
    "Paternity Leave":                   (48.6, 553.7),
    "Special Privilege Leave":           (48.6, 538.8),
    "Solo Parent Leave":                 (48.6, 524.0),
    "Study Leave":                       (48.6, 509.1),
    "10-Day VAWC Leave":                 (48.6, 494.3),
    "Rehabilitation Privilege":          (48.6, 479.4),
    "Special Leave Benefits for Women":  (48.6, 464.5),
    "Special Emergency (Calamity) Leave": (48.6, 449.7),
    "Adoption Leave":                    (48.6, 434.8),
    "Others":                            (43.2, 397.2),
}

LEAVE_DETAILS = {
    "Within the Philippines":            (334.4, 597.7),
    "Abroad":                            (334.4, 582.9),
    "In Hospital":                       (334.4, 553.7),
    "Out Patient":                       (334.4, 538.8),
    "Completion of Master's Degree":     (334.4, 449.7),
    "BAR/Board Examination Review":      (334.4, 434.3),
    "Monetization of Leave Credits":     (334.4, 404.6),
    "Terminal Leave":                    (334.4, 389.8),
}

COMMUTATION = {"Not Requested": (334.4, 356.1), "Requested": (334.4, 341.2)}


def _fit(text: str, width: float) -> float:
    return dtrgen.fit_size(text, width, SIZE)


def build_plan(cfg: dict) -> dict:
    warnings: list[str] = []
    placements: list[dict] = []

    def field(key: str, text: str) -> None:
        text = (text or "").strip()
        if not text:
            return
        spec = FIELDS[key]
        width = spec.get("w", 120.0)
        size = _fit(text, width)
        if size < 6.0:
            warnings.append(f"{key} had to be set much smaller to fit its line")
        if "cx" in spec:
            x = spec["cx"] - dtrgen.text_width(text, size) / 2
        else:
            x = spec["x"]
        placements.append({"role": "field", "page": 1, "text": text, "x": x,
                           "y": spec["y"], "size": size, "font": "regular"})

    field("office", cfg.get("office", ""))
    field("nameLast", cfg.get("nameLast", ""))
    field("nameFirst", cfg.get("nameFirst", ""))
    field("nameMiddle", cfg.get("nameMiddle", ""))
    field("dateOfFiling", cfg.get("dateOfFiling", ""))
    field("position", cfg.get("position", ""))
    field("salary", cfg.get("salary", ""))
    field("days", cfg.get("days", ""))
    field("dates", cfg.get("dates", ""))
    field("signature", cfg.get("signature") or
          " ".join(p for p in (cfg.get("nameFirst", ""), cfg.get("nameMiddle", ""),
                               cfg.get("nameLast", "")) if p))

    detail = cfg.get("leaveDetail") or ""
    if detail:
        key = {"Within the Philippines": "within", "Abroad": "abroad",
               "In Hospital": "hospital", "Out Patient": "outpatient",
               "Special Leave Benefits for Women": "womenIllness",
               "Study Leave": "studyPurpose"}.get(detail)
        if key:
            field(key, cfg.get("detailText", ""))

    ticks: list[dict] = []
    leave_type = (cfg.get("leaveType") or "").strip()
    if leave_type in LEAVE_TYPES:
        ticks.append({"role": "tick", "page": 1, "text": "X",
                      "x": LEAVE_TYPES[leave_type][0] - TICK / 2,
                      "y": LEAVE_TYPES[leave_type][1] - 1.5,
                      "size": TICK, "font": "bold"})
    else:
        if leave_type:
            warnings.append(f'"{leave_type}" is not one of the printed leave types')
    if detail in LEAVE_DETAILS:
        ticks.append({"role": "tick", "page": 1, "text": "X",
                      "x": LEAVE_DETAILS[detail][0] - TICK / 2,
                      "y": LEAVE_DETAILS[detail][1] - TICK / 2.6,
                      "size": TICK, "font": "bold"})
    commutation = (cfg.get("commutation") or "").strip()
    if commutation in COMMUTATION:
        ticks.append({"role": "tick", "page": 1, "text": "X",
                      "x": COMMUTATION[commutation][0] - TICK / 2,
                      "y": COMMUTATION[commutation][1] - TICK / 2.6,
                      "size": TICK, "font": "bold"})

    placements += ticks
    steps = [
        {"index": 0, "name": "applicant", "label": "Name, office, position",
         "count": sum(1 for p in placements if p["role"] == "field")},
        {"index": 1, "name": "leave", "label": "Leave type and details ticked",
         "count": len(ticks)},
    ]
    return {"placements": placements, "rects": [], "steps": steps, "sheets": [],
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
