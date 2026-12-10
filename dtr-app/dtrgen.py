"""dtrgen — fill a CSC Form No. 48 (Daily Time Record) PDF.

The engine is a pure function of (source PDF bytes, config, geometry):

    result, plan = generate(src_bytes, config, geometry)

Everything the app does to the page is described by the returned plan
(text placements + filled rules + which template runs to strip), so the same
plan can be rendered by another backend or asserted in tests.

No third-party PDF library is used beyond pypdf, which is pure Python.
"""
from __future__ import annotations

import calendar
import copy
import io
import json
import os
import re
from datetime import date

from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

def _resource_dir() -> str:
    """Where ui.html, assets/, profiles/ and schedules/ live.

    Inside a PyInstaller build they are unpacked to sys._MEIPASS, so the usual
    __file__ lookup would point at the bundle instead of the data.
    """
    import sys
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))

HERE = _resource_dir()

# Helvetica advance widths (AFM, 1/1000 em) for ASCII 32..126
WIDTHS = [
    278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278,
    556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556,
    1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778,
    667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556,
    333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556,
    556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584,
]

# Ordered pipeline. Every mark belongs to exactly one step, so the app can show
# the page after step 1, after step 2, ... and you can watch it fill up.
STEPS = [
    ("period",    "Period — the \"For the month of\" line"),
    ("saturdays", "As required — Saturdays line of the official hours"),
    ("weekends",  "Saturday / Sunday — A.M. Arrival of weekend rows"),
    ("holidays",  "Holiday word — A.M. Arrival of non-working days"),
    ("breaks",    "Break times — A.M. out / P.M. in on the listed days"),
    ("manual",    "One-off times — any day, any column"),
    ("notes",     "Notes — A.M. Arrival cell or the Late band"),
    ("blocks",    "Merged block — several rows of a column band, with one comment"),
    ("names",     "Names — header (with its rule) and certification"),
    ("rules",     "Rules — In Charge line restored on the right copy"),
]
STEP_INDEX = {name: i for i, (name, _) in enumerate(STEPS)}


FONTS = {
    "regular": {"res": "/F5", "base": "/Helvetica"},
    # a name of our own, for blanks that already use /F5 for something else
    "plain": {"res": "/PSHF1", "base": "/Helvetica"},
    "italic": {"res": "/F6", "base": "/Helvetica-Oblique"},
    "bold": {"res": "/F8", "base": "/Helvetica-Bold"},
}


def text_width(text: str, size: float) -> float:
    total = 0
    for ch in text:
        c = ord(ch)
        total += WIDTHS[c - 32] if 32 <= c <= 126 else 556
    return total * size / 1000.0


def fit_size(text: str, max_width: float, max_size: float) -> float:
    per_unit = text_width(text, 1.0)
    if per_unit <= 0:
        return max_size
    return min(max_size, max(4.0, int((max_width / per_unit) * 10) / 10.0))


def wrap_text(text: str, size: float, max_width: float) -> list[str]:
    """Wrap on words (and on explicit newlines) to fit max_width at this size."""
    out: list[str] = []
    for para in str(text).split("\n"):
        words, cur = para.split(), ""
        for w in words:
            cand = (cur + " " + w).strip()
            if not cur or text_width(cand, size) <= max_width:
                cur = cand
            else:
                out.append(cur)
                cur = w
        if cur:
            out.append(cur)
    return out or [""]


def days_in_month(year: int, month: int) -> int:
    return calendar.monthrange(year, month)[1]


def weekday(year: int, month: int, day: int) -> int:   # 0 = Monday .. 6 = Sunday
    return date(year, month, day).weekday()


MONTHS = ["JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE", "JULY",
          "AUGUST", "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER"]


def printed_month(src: bytes) -> tuple[int, int] | None:
    """Read the period printed on the form, e.g. '2026 NOVEMBER' -> (2026, 11).

    The blank form is month-specific: the date is printed on the sheet before any
    entries exist. Stamping October rules onto a September form produces a wrong
    DTR, so this is checked rather than assumed.
    """
    import io
    import re as _re

    try:
        text = PdfReader(io.BytesIO(src)).pages[0].extract_text() or ""
    except Exception:                     # noqa: BLE001 - a scan has no text layer
        return None
    flat = " ".join(text.split())
    m = _re.search(r"(\d{4})\s+(" + "|".join(MONTHS) + r")", flat)
    if not m:
        return None
    return int(m.group(1)), MONTHS.index(m.group(2)) + 1


TIME_RE = re.compile(r"^\d{1,2}[:.]\d{2}(\s*[AaPp]\.?[Mm]\.?)?$")
COLUMNS = ["amArrival", "amDeparture", "pmArrival", "pmDeparture"]


def read_entries(src: bytes, geo: dict) -> dict:
    """Read the time entries already printed on the form.

    Returns {"3": {"amArrival": "08:11", ...}, ...} so the app can show which
    cells are already filled instead of stamping a second copy on top.
    """
    import io

    try:
        page = PdfReader(io.BytesIO(src)).pages[0]
    except Exception:                      # noqa: BLE001
        return {}

    runs: list[tuple[float, float, str]] = []

    def visit(text, cm, tm, _fd, _fs):
        t = (text or "").strip()
        if t:
            runs.append((tm[4] * cm[0] + tm[5] * cm[2] + cm[4],
                         tm[4] * cm[1] + tm[5] * cm[3] + cm[5], t))

    page.extract_text(visitor_text=visit)

    step = geo["rowStep"]
    day1 = geo["day1BaselineY"]
    out: dict[str, dict[str, str]] = {}
    for x, y, text in runs:
        if not TIME_RE.match(text):
            continue
        for inst in geo["instances"]:
            day = round((day1 - y) / step) + 1
            if not (1 <= day <= inst.get("rows", 30)):
                continue
            for col in COLUMNS:
                geom = inst["columns"][col]
                if abs(x - geom["cx"]) <= geom["width"] / 2:
                    out.setdefault(str(day), {})[col] = text
                    break
    return out


def load_geometry(path: str | None = None) -> dict:
    path = path or os.path.join(HERE, "profiles", "csc48-letter.json")
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def load_config(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


# --------------------------------------------------------------------------- #
# planning
# --------------------------------------------------------------------------- #
def build_plan(cfg: dict, geo: dict) -> dict:
    """Return {"placements": [...], "rects": [...], "strip": [...], "warnings": [...]}."""
    style = geo["style"]
    step = geo["rowStep"]
    day1 = geo["day1BaselineY"]
    pad = style["cellPadX"]
    base_size = style["baseSize"]

    year, month = int(cfg["year"]), int(cfg["month"])
    total_days = days_in_month(year, month)
    skip = {int(d) for d in cfg.get("skipDays", [])}
    warnings: list[str] = []

    placements: list[dict] = []
    rects: list[dict] = []

    # holidays win over the weekend word on the same day.
    # Accepts {"2": "Holiday"} or [2, 30] (the word defaults to "Holiday").
    raw_holidays = cfg.get("holidays") or {}
    if isinstance(raw_holidays, dict):
        holidays = {int(k): str(v).strip() for k, v in raw_holidays.items() if v}
    elif isinstance(raw_holidays, (list, tuple)):
        holidays = {int(d): "Holiday" for d in raw_holidays}
    else:
        raise TypeError('holidays must be {"2": "Holiday"} or [2, 30]')
    marked: list[tuple[int, str, str]] = []
    for d in range(1, total_days + 1):
        if d in holidays:
            marked.append((d, holidays[d], "holidays"))
            continue
        wd = weekday(year, month, d)
        if wd == 5 and cfg.get("weekendLabels", {}).get("enabled", True):
            marked.append((d, cfg["weekendLabels"].get("saturday", "Saturday"), "weekends"))
        elif wd == 6 and cfg.get("weekendLabels", {}).get("enabled", True):
            marked.append((d, cfg["weekendLabels"].get("sunday", "Sunday"), "weekends"))
    marked_days = {d for d, _, _ in marked}

    break_cfg = cfg.get("break") or {}
    manual = cfg.get("manual") or {}
    notes = cfg.get("notes") or {}

    # A row with real entries should never also carry "Saturday"/"Holiday" in the
    # same cell, and a time on a non-working row is usually a mistake worth saying
    # out loud (weekends/holidays are picked by hand in the grid).
    # days owned by a merged block: their cells are one comment, so any time or
    # note for them is dropped (and said out loud)
    times_blocked, late_blocked = set(), set()
    for blk in cfg.get("blocks") or []:
        a = int(blk.get("from") or 0)
        b = max(a, int(blk.get("to") or a))
        if not a:
            continue
        (times_blocked if blk.get("area") == "times" else late_blocked).update(
            range(a, b + 1))

    entry_days = {int(d) for d in (break_cfg.get("days") or [])}
    entry_days |= {int(k) for k, v in manual.items() if v}
    for blk in cfg.get("blocks") or []:
        a = int(blk.get("from") or 0)
        b = int(blk.get("to") or a)
        if a:
            entry_days |= set(range(a, max(a, b) + 1))
    word_days = {d for d, _ in [(m[0], m[1]) for m in marked]}

    for inst in geo["instances"]:
        rows = inst.get("rows", 30)
        page = inst.get("page", 1)

        # 0) rewrite the printed period ("2026 NOVEMBER" -> "December 1-31, 2025")
        per = cfg.get("period") or {}
        per_text = str(per.get("text") or "").strip()
        if per_text and inst.get("period"):
            slot = inst["period"]
            size = min(style["labelMaxSize"],
                       int((slot["maxWidth"] / text_width(per_text, 1.0)) * 10) / 10.0)
            if size < style["labelMaxSize"]:
                size = max(4.0, size)
            placements.append({
                "step": "period", "role": "period", "page": page, "text": per_text,
                "x": slot["cx"] - text_width(per_text, size) / 2,
                "y": slot["baseline"], "size": size, "font": "regular",
            })
            w = text_width(per_text, size)
            rects.append({
                "step": "period", "page": page, "stroke": True,
                "x": slot["cx"] - w / 2 - 1.2, "y": slot["underlineY"],
                "width": w + 2.4, "height": slot["thickness"],
            })

        # 1) "As required" on the Saturdays rule of the official-hours block
        sat = cfg.get("saturdaysLine") or {}
        if sat.get("enabled", True):
            line = inst["saturdaysLine"]
            text = sat.get("text", "As required")
            size = fit_size(text, line["width"] - 2 * style["valuePadX"], style["valueMaxSize"])
            placements.append({
                "step": "saturdays",
                "role": "asRequired", "page": page, "text": text,
                "x": line["x"] + style["valuePadX"], "y": line["baseline"],
                "size": size, "font": "regular",
            })

        # 2) weekend / holiday words in the A.M. Arrival cell
        for d, text, kind in marked:
            if d in skip or d > rows:
                continue
            if d in entry_days:
                warnings.append(f"day {d}: has entries, so \"{text}\" was not printed")
                continue
            usable = inst["amArrival"]["width"] - 2 * pad
            size = fit_size(text, usable, style["labelMaxSize"])
            placements.append({
                "step": kind,
                "role": "dayLabel", "page": page, "text": text, "day": d,
                "x": inst["amArrival"]["x"] + pad, "y": day1 - step * (d - 1),
                "size": size, "font": "regular",
            })

        def time(col: str, text: str, d: int, step_name: str) -> None:
            if not text or d in skip or d > rows:
                return
            if d in times_blocked:
                warnings.append(f"day {d}: inside a merged block — \"{text}\" "
                                f"on the {col} column was skipped")
                return
            geom = inst["columns"][col]
            usable = geom["width"] - 2 * pad
            size = fit_size(text, usable, style["timeSize"])
            placements.append({
                "step": step_name,
                "role": "time", "page": page, "text": text, "day": d,
                "column": col,
                "x": geom["cx"] - text_width(text, size) / 2,
                "y": day1 - step * (d - 1),
                "size": size, "font": "regular",
            })

        # 3) lunch break on the listed days
        for d in break_cfg.get("days", []):
            time("amDeparture", break_cfg.get("amDeparture", ""), int(d), "breaks")
            time("pmArrival", break_cfg.get("pmArrival", ""), int(d), "breaks")

        # 4) row-by-row times
        for key, cols in manual.items():
            for col, value in (cols or {}).items():
                time(col, value, int(key), "manual")

        # 5) notes: A.M. Arrival cell, or across the Late Hours + Minutes band
        for key, spec in notes.items():
            d = int(key)
            text = (spec or {}).get("text") or ""
            if not text or d in skip or d > rows:
                continue
            late = spec.get("area") == "late"
            if d in times_blocked or (late and d in late_blocked):
                warnings.append(f"day {d}: inside a merged block — the note "
                                f"\"{text}\" was skipped")
                continue
            if not late and d in marked_days:
                warnings.append(f"day {d}: already labelled, note skipped")
                continue
            box = inst["lateBand"] if late else inst["amArrival"]
            usable = box["width"] - 2 * pad
            x = box["x"] + pad
            y = day1 - step * (d - 1)

            # A note can be written on two lines. Only the Late band is tall
            # enough for it, and the white patch removes the divider the lines
            # would otherwise run into.
            lines = [ln.strip() for ln in str(text).split("\n") if ln.strip()]
            if late and len(lines) > 1:
                by_width = min(usable / text_width(ln, 1.0) for ln in lines)
                by_height = 11.8 / (1.05 + 0.927)     # leading + ink height
                size = min(style["labelMaxSize"], by_width, by_height)
                size = int(size * 10) / 10.0
                leading = round(1.05 * size, 2)
                centre = y + 2.64                     # vertical centre of the row
                base0 = centre - (leading + 0.505 * size) / 2.0
                w = max(text_width(ln, size) for ln in lines)
                if size < style["labelMaxSize"]:
                    warnings.append(f'{len(lines)}-line note shrunk to {size} pt '
                                    f'to fit the Late band')
                for i, line in enumerate(lines):       # first line on top
                    placements.append({
                        "step": "notes", "role": "note", "page": page, "text": line,
                        "day": d, "x": x, "y": base0 + leading * (len(lines) - 1 - i),
                        "size": size,
                        "font": "italic" if spec.get("italic") else "regular",
                        "patch": {"x": x - 0.8, "y": y - step / 2 + 2.74,
                                  "width": w + 1.6, "height": step - 0.2},
                    })
                continue

            text = " ".join(lines)
            size = fit_size(text, usable, style["labelMaxSize"])
            if size < style["labelMaxSize"]:
                where = "Late band" if late else "A.M. Arrival cell"
                warnings.append(f'"{text}" shrunk to {size} pt to fit the {where}')
            w = text_width(text, size)
            patch = None
            patch_mode = spec.get("patch") or ("row" if late else "none")
            if patch_mode != "none":
                padx, pady = 0.8, 0.9
                patch = (
                    {"x": x - padx, "y": y - step / 2 + 2.74,
                     "width": w + 2 * padx, "height": step - 0.2}
                    if patch_mode == "row" else
                    {"x": x - padx, "y": y - 0.211 * size - pady,
                     "width": w + 2 * padx, "height": 0.927 * size + 2 * pady}
                )
            placements.append({
                "step": "notes",
                "role": "note", "page": page, "text": text, "day": d,
                "x": x, "y": y, "size": size,
                "font": "italic" if spec.get("italic") else "regular",
                "patch": patch,
            })

        # 6) printed names
        names = cfg.get("people") or {}
        slots = inst["names"]
        for slot, font, key in (("header", "regular", "employee"),
                                ("signature", "bold", "employee"),
                                ("inCharge", "bold", "inCharge")):
            value = (names.get(key) or "").strip()
            if not value:
                continue
            s = slots[slot]
            size = style["nameSize"]
            placements.append({
                "step": "names",
                "role": "name", "page": page, "text": value, "slot": slot,
                "x": s["cx"] - text_width(value, size) / 2, "y": s["baseline"],
                "size": size, "font": font,
            })
            if slot == "header":
                u = slots["underline"]
                w = text_width(value, size)
                # a stroked line, exactly like the template's own field rules
                rects.append({
                    "step": "names", "page": page, "stroke": True,
                    "x": s["cx"] - w / 2 - u["overhang"],
                    "y": u["y"],
                    "width": w + 2 * u["overhang"],
                    "height": u["thickness"],
                })

        # 5b) a block merged across several rows of the Late / Undertime band:
        # the interior row rules and the Hours/Minutes divider are erased, then
        # the words are wrapped to the band and centred in the taller cell.
        for blk in cfg.get("blocks") or []:
            a = int(blk.get("from") or 0)
            b = max(a, int(blk.get("to") or a))
            text = str(blk.get("text") or "").strip()
            if not a or not text or a > rows or a in skip:
                continue
            b = min(b, rows)
            # "times" fuses A.M. Arrival .. P.M. Departure; default is the Late band
            over_times = blk.get("area") == "times"
            band = inst["timesBand"] if over_times else inst["lateBand"]
            top = day1 - step * (a - 1) + 0.7037 * step
            bottom = day1 - step * (b - 1) - 0.2963 * step
            avail_w = band["width"] - 2 * pad
            avail_h = (top - bottom) - 3.0

            size = style["labelMaxSize"]
            lines = wrap_text(text, size, avail_w)
            ink = (len(lines) - 1) * 1.15 * size + 0.927 * size
            while size > 4.0 and ink > avail_h:
                size = round(size - 0.1, 1)
                lines = wrap_text(text, size, avail_w)
                ink = (len(lines) - 1) * 1.15 * size + 0.927 * size
            if ink > avail_h:
                warnings.append(f'block {a}-{b}: the text does not fit even at '
                                f'{size} pt — shorten it or merge more rows')

            first = (top + bottom) / 2 + ink / 2 - 0.716 * size
            patch = {"x": band["x"] + 0.6, "y": bottom + 0.6,
                     "width": band["width"] - 1.2,
                     "height": (top - bottom) - 1.2}
            for i, line in enumerate(lines):
                # a comment over the time columns is centred; a Late-band remark
                # stays left-aligned like the values around it
                lx = (band["x"] + (band["width"] - text_width(line, size)) / 2
                      if over_times else band["x"] + pad)
                placements.append({
                    "step": "blocks", "role": "blockLine", "page": page,
                    "text": line, "day": a, "to": b,
                    "area": "times" if over_times else "late",
                    "x": lx,
                    "y": first - i * 1.15 * size,
                    "size": size,
                    "font": "italic" if blk.get("italic") else "regular",
                    "patch": patch if i == 0 else None,
                })

        rule = slots["inChargeRule"]
        if rule.get("draw") and (names.get("inCharge") or "").strip():
            rects.append({"step": "rules", "page": page, "x": rule["x"],
                          "y": rule["y"] - rule["thickness"] / 2,
                          "width": rule["width"], "height": rule["thickness"]})

    for d in sorted(entry_days & word_days):
        label = next(m[1] for m in marked if m[0] == d)
        warnings.append(f"day {d} is marked \"{label}\" but also has times — "
                        f"check that this row should have entries")

    if total_days > geo["instances"][0].get("rows", 30):
        warnings.append(f"month has {total_days} days but the form has "
                        f"{geo['instances'][0].get('rows', 30)} rows")

    people = cfg.get("people") or {}
    strip = geo.get("templateEdits", {}).get("nameRuns", []) \
        if (cfg.get("replaceNamesInTemplate", True) and (people.get("employee") or "").strip()) \
        else []
    strip = list(strip)
    if (cfg.get("period") or {}).get("text"):
        for inst in geo["instances"]:
            strip += (inst.get("period") or {}).get("runs", [])

    warnings = list(dict.fromkeys(warnings))       # one line per distinct message

    areas = []
    block_texts = [" ".join(str(b.get("text") or "").split())
                   for b in (cfg.get("blocks") or []) if b.get("text")]
    for inst in geo["instances"]:
        for blk in cfg.get("blocks") or []:
            band = (inst["timesBand"] if blk.get("area") == "times"
                    else inst["lateBand"])
            a = int(blk.get("from") or 0)
            b = max(a, int(blk.get("to") or a))
            if not a or a > inst.get("rows", 30):
                continue
            step = geo["rowStep"]
            top = geo["day1BaselineY"] - step * (a - 1) + 0.7037 * step
            bottom = geo["day1BaselineY"] - step * (b - 1) - 0.2963 * step
            areas.append({"page": inst.get("page", 1),
                          "x0": band["x"] - 2, "x1": band["x"] + band["width"] + 2,
                          "y0": bottom - 1, "y1": top + 1})

    counts = {name: 0 for name, _ in STEPS}
    for item in placements + rects:
        counts[item["step"]] += 1
    steps = [{"index": i, "name": name, "label": label, "count": counts[name]}
             for i, (name, label) in enumerate(STEPS)]

    return {"placements": placements, "rects": rects, "steps": steps,
            "strip": strip, "blockAreas": areas, "blockTexts": block_texts,
            "warnings": warnings}


# --------------------------------------------------------------------------- #
# rendering
# --------------------------------------------------------------------------- #
# WinAnsi has no em dash / curly quotes; map the usual typography so ordinary
# typing never breaks the render.
TRANSLIT = {
    "\u2014": "-", "\u2013": "-", "\u2212": "-",
    "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
    "\u2026": "...", "\u00b7": "-", "\u2022": "*", "\u00a0": " ",
    "\u20b1": "P", "\u20b2": "P",
}


def _esc(text: str) -> bytes:
    for bad, good in TRANSLIT.items():
        text = text.replace(bad, good)
    text = text.encode("latin-1", "replace").decode("latin-1")
    return (text.replace("\\", r"\\").replace("(", r"\(")
                .replace(")", r"\)").encode("latin-1"))


def _overlay(placements: list[dict], rects: list[dict]) -> bytes:
    ops = [b"q\n1 1 1 rg\n0 0 0 RG\n"]

    for p in placements:
        if p.get("patch"):
            q = p["patch"]
            ops.append(b"q\n1 1 1 rg\n%0.2f %0.2f %0.2f %0.2f re f\nQ\n"
                       % (q["x"], q["y"], q["width"], q["height"]))

    late = [r for r in rects if r.get("late")]
    rects = [r for r in rects if not r.get("late")]

    for r in rects:
        if r.get("fill"):                       # filled rectangle, any shade
            shade = r["fill"]
            if isinstance(shade, (int, float)):
                rgb = (shade, shade, shade)
            else:
                rgb = tuple(shade)
            ops.append(b"q\n%0.3f %0.3f %0.3f rg\n%0.2f %0.2f %0.2f %0.2f re f\nQ\n"
                       % (rgb[0], rgb[1], rgb[2], r["x"], r["y"],
                          r["width"], r["height"]))
        elif r.get("clear"):                     # white patch over the template
            ops.append(b"q\n1 1 1 rg\n%0.2f %0.2f %0.2f %0.2f re f\nQ\n"
                       % (r["x"], r["y"], r["width"], r["height"]))
        elif r.get("vline"):                    # vertical rule
            ops.append(b"q\n0 0 0 RG\n0.7 w\n%0.2f %0.2f m\n%0.2f %0.2f l\nS\nQ\n"
                       % (r["x"], r["y"], r["x"], r["y"] + r["height"]))
        elif r.get("box"):                      # outlined rectangle
            ops.append(b"q\n0 0 0 RG\n0.7 w\n%0.2f %0.2f %0.2f %0.2f re S\nQ\n"
                       % (r["x"], r["y"], r["width"], r["height"]))
        elif r.get("poly"):
            pts = r["poly"]
            path = b"".join(b"%0.2f %0.2f %s\n" % (x, y, b"m" if i == 0 else b"l")
                            for i, (x, y) in enumerate(pts))
            ops.append(b"q\n0 0 0 RG\n%0.2f w\n%0.2f J\n" % (r.get("width", 0.9),
                                                              r.get("cap", 1))
                       + path + b"S\nQ\n")
        elif r.get("stroke"):
            ops.append(b"q\n0 0 0 RG\n%0.2f w\n%0.2f %0.2f m\n%0.2f %0.2f l\nS\nQ\n"
                       % (r["height"], r["x"], r["y"],
                          r["x"] + r["width"], r["y"]))
        else:
            ops.append(b"q\n0 0 0 rg\n%0.2f %0.2f %0.2f %0.2f re f\nQ\n"
                       % (r["x"], r["y"], r["width"], r["height"]))

    for p in placements:
        ops.append(b"BT\n%s %0.3f Tf\n0 0 0 rg\n1 0 0 1 %0.2f %0.2f Tm\n(%s) Tj\nET\n"
                   % (FONTS[p["font"]]["res"].encode(), p["size"], p["x"], p["y"],
                      _esc(p["text"])))

    # rules drawn after the text so nothing can cover them
    for r in late:
        if r.get("vline"):
            ops.append(b"q\n0 0 0 RG\n0.7 w\n%0.2f %0.2f m\n%0.2f %0.2f l\nS\nQ\n"
                       % (r["x"], r["y"], r["x"], r["y"] + r["height"]))
        elif r.get("poly"):
            pts = r["poly"]
            path = b"".join(b"%0.2f %0.2f %s\n" % (x, y, b"m" if i == 0 else b"l")
                            for i, (x, y) in enumerate(pts))
            ops.append(b"q\n0 0 0 RG\n%0.2f w\n%0.2f J\n" % (r.get("width", 0.9),
                                                              r.get("cap", 1))
                       + path + b"S\nQ\n")
        elif r.get("stroke"):
            ops.append(b"q\n0 0 0 RG\n%0.2f w\n%0.2f %0.2f m\n%0.2f %0.2f l\nS\nQ\n"
                       % (r["height"], r["x"], r["y"],
                          r["x"] + r["width"], r["y"]))

    ops.append(b"Q\n")
    return b"".join(ops)


RUN_RE = re.compile(
    r"q\n0\.000000 0\.000000 0\.000000 rg\nBT\n0 Tr\n/F\d [\d.]+ Tf\n"
    r"1 0 0\.000000 -1 ([\d.]+) ([\d.]+) Tm\n\[[^\]]*\] TJ\nET\nQ\n")
BARE_RE = re.compile(
    r"BT\n/F\d [\d.]+ Tf\n0 0 0 rg\n1 0 0 1 ([\d.]+) ([\d.]+) Tm\n"
    r"(?:\((?:[^\\()]|\\.)*\)|<[0-9A-Fa-f]*>) Tj\nET\n")
RULE_RE = re.compile(
    r"q\n0\.000000 0\.000000 0\.000000 RG\n0 J\n0 j\n10\.000000 M\n0\.800 w\n"
    r"([\d.]+) ([\d.]+) m\n[\d.]+ [\d.]+ l\nS\nQ\n")


def runs_in_areas(src: bytes, areas: list[dict],
                  texts: list[str] | None = None) -> list[dict]:
    """Text runs a merged block replaces: anything that starts inside the block,
    plus any copy of the same words drawn elsewhere on the page (a note written
    into the wrong column is still the same note)."""
    import io

    if not areas:
        return []
    try:
        page = PdfReader(io.BytesIO(src)).pages[0]
    except Exception:                      # noqa: BLE001
        return []
    out: list[dict] = []

    wanted = {" ".join(t.split()) for t in (texts or [])}

    def visit(text, cm, tm, _fd, _fs):
        if not (text or "").strip():
            return
        x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
        y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
        if " ".join(text.split()) in wanted:
            out.append({"x": x, "y": y, "space": "page"})
            return
        for a in areas:
            if a["x0"] <= x <= a["x1"] and a["y0"] <= y <= a["y1"]:
                out.append({"x": x, "y": y, "space": "page"})
                return

    page.extract_text(visitor_text=visit)
    return out


def _strip(data: bytes, targets: list[dict]) -> bytes:
    """Remove the template's printed name runs, their rules, and anything a
    merged block replaces."""
    text = data.decode("latin-1")
    removed = 0

    def hit(x, y, items):
        for t in items:
            if t.get("space") == "page":
                # page-space run: the template's own runs are drawn under a
                # 0.75 scale, so accept a match in either space
                if abs(x - t["x"]) < 0.5 and abs(y - t["y"]) < 0.5:
                    return True
                if (abs(x - t["x"] / 0.75) < 0.5 and
                        abs(y - (792 - t["y"]) / 0.75) < 0.5):
                    return True
            elif abs(x - t["x"]) < 0.5 and abs(y - t["y"]) < 0.5:
                return True
        return False

    def drop_run(m):
        nonlocal removed
        if hit(float(m.group(1)), float(m.group(2)), targets):
            removed += 1
            return ""
        return m.group(0)

    def drop_rule(m):
        nonlocal removed
        if hit(float(m.group(1)), float(m.group(2)), targets):
            removed += 1
            return ""
        return m.group(0)

    out = RUN_RE.sub(drop_run, text)
    out = RULE_RE.sub(drop_rule, out)
    out = BARE_RE.sub(drop_run, out)
    return out.encode("latin-1"), removed


def decorate_page(page, writer, placements: list[dict], rects: list[dict],
                  strip_targets: list[dict] | None = None,
                  warnings: list[str] | None = None) -> list[str]:
    """Add the texts / rules / patches to one already-written page."""
    warnings = list(warnings or [])
    contents = page["/Contents"]
    if isinstance(contents, list):
        orig = b"\n".join(c.get_object().get_data() for c in contents)
    else:
        orig = contents.get_object().get_data()

    strip = list(strip_targets or [])
    if strip:
        orig, removed = _strip(orig, strip)
        if removed == 0:
            warnings.append(f"template: none of the {len(strip)} printed runs to "
                            f"replace were found — is this the usual form?")

    fonts = page["/Resources"].get_object()["/Font"].get_object()
    for key, spec in FONTS.items():
        if spec["res"] in fonts:
            continue
        font = DictionaryObject()
        font[NameObject("/Type")] = NameObject("/Font")
        font[NameObject("/Subtype")] = NameObject("/Type1")
        font[NameObject("/BaseFont")] = NameObject(spec["base"])
        font[NameObject("/Encoding")] = NameObject("/WinAnsiEncoding")
        fonts[NameObject(spec["res"])] = writer._add_object(font)

    stream = DecodedStreamObject()
    stream.set_data(b"q\n" + orig + b"\nQ\n" + _overlay(placements, rects))
    page[NameObject("/Contents")] = writer._add_object(stream)
    return warnings


def render_pdf(src: bytes, placements: list[dict], rects: list[dict],
               strip_targets: list[dict] | None = None,
               warnings: list[str] | None = None,
               a4: bool = True) -> tuple[bytes, list[str]]:
    """Draw these texts and rules on `src`; a placement with "page": 2 lands on
    the second page, and so on (the DTR and WSP only ever use the first)."""
    import io

    reader = PdfReader(io.BytesIO(src))
    writer = PdfWriter(clone_from=reader)
    pages = sorted({int(p.get("page") or 1) for p in placements}
                   | {int(r.get("page") or 1) for r in rects})
    warnings = []
    for number in pages or [1]:
        if number > len(writer.pages):
            continue
        on_page = [p for p in placements if int(p.get("page") or 1) == number]
        rules = [r for r in rects if int(r.get("page") or 1) == number]
        strip_here = [t for t in (strip_targets or [])
                      if int(t.get("page") or 1) == number]
        warnings = decorate_page(writer.pages[number - 1], writer, on_page, rules,
                                 strip_here, warnings)
    buf = io.BytesIO()
    writer.write(buf)
    out = buf.getvalue()
    if a4:                     # only the DTR blank needs bringing to A4
        try:
            out = to_a4(out)
        except Exception:                               # noqa: BLE001
            pass
    return out, warnings


def render_pages(src: bytes, sheets: list[dict],
                 warnings: list[str] | None = None) -> tuple[bytes, list[str]]:
    """Repeated copies of the blank page, each with its own overlay.

    `sheets` is a list of {"placements": [...], "rects": [...]} — one per sheet.
    """
    import io

    reader = PdfReader(io.BytesIO(src))
    blank = reader.pages[0]
    writer = PdfWriter()
    all_warnings = list(warnings or [])
    for sheet in sheets:
        page = writer.add_page(blank)
        all_warnings += decorate_page(page, writer, sheet["placements"],
                                      sheet["rects"], sheet.get("strip"),
                                      sheet.get("warnings"))
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue(), all_warnings


def render(src: bytes, plan: dict, upto: str | None = None) -> tuple[bytes, list[str]]:
    """Render the plan. With `upto`, only the steps up to that one are drawn, so
    the intermediate file shows exactly what that step contributed."""
    import io

    limit = len(STEPS) - 1 if upto is None else STEP_INDEX[upto]
    placements = [p for p in plan["placements"] if STEP_INDEX[p["step"]] <= limit]
    rects = [r for r in plan["rects"] if STEP_INDEX[r["step"]] <= limit]
    strip = plan["strip"] if limit >= STEP_INDEX["names"] else []

    warnings = list(plan["warnings"])
    reader = PdfReader(io.BytesIO(src))
    writer = PdfWriter(clone_from=reader)
    page = writer.pages[0]

    contents = page["/Contents"]
    if isinstance(contents, list):
        orig = b"\n".join(c.get_object().get_data() for c in contents)
    else:
        orig = contents.get_object().get_data()

    strip = list(strip) + runs_in_areas(src, plan.get("blockAreas") or [],
                                       plan.get("blockTexts") or [])
    if strip:
        orig, removed = _strip(orig, strip)
        if removed == 0:
            warnings.append(f"template: none of the {len(strip)} printed runs to "
                            f"replace were found — is this the usual form?")

    fonts = page["/Resources"].get_object()["/Font"].get_object()
    for key, spec in FONTS.items():
        if spec["res"] in fonts:
            continue
        font = DictionaryObject()
        font[NameObject("/Type")] = NameObject("/Font")
        font[NameObject("/Subtype")] = NameObject("/Type1")
        font[NameObject("/BaseFont")] = NameObject(spec["base"])
        font[NameObject("/Encoding")] = NameObject("/WinAnsiEncoding")
        fonts[NameObject(spec["res"])] = writer._add_object(font)

    stream = DecodedStreamObject()
    stream.set_data(b"q\n" + orig + b"\nQ\n" + _overlay(placements, rects))
    page[NameObject("/Contents")] = writer._add_object(stream)

    buf = io.BytesIO()
    writer.write(buf)
    out = buf.getvalue()
    try:
        out = to_a4(out)
    except Exception:                                   # noqa: BLE001
        pass
    return out, warnings


A4 = (595.276, 841.890)          # points, portrait; landscape swaps them


def to_a4(pdf_bytes: bytes) -> bytes:
    """Fit every page onto A4 without stretching it: uniform scale, centred.

    The forms are drawn on US Letter, so the artwork shrinks to 97.3% and gains a small
    even margin — the proportions and the measured coordinates stay correct.
    """
    from pypdf import Transformation

    reader = PdfReader(io.BytesIO(pdf_bytes))
    writer = PdfWriter(clone_from=reader)      # pages must belong to a writer
    for page in writer.pages:
        box = page.mediabox
        width, height = float(box.width), float(box.height)
        if width <= 0 or height <= 0:
            continue
        target_w, target_h = (A4[1], A4[0]) if width > height else A4
        scale = min(target_w / width, target_h / height)
        dx = (target_w - width * scale) / 2
        dy = (target_h - height * scale) / 2
        page.add_transformation(Transformation().scale(scale).translate(dx, dy))
        page.mediabox.lower_left = (0, 0)
        page.mediabox.upper_right = (round(target_w, 3), round(target_h, 3))
        page.cropbox.lower_left = (0, 0)
        page.cropbox.upper_right = (round(target_w, 3), round(target_h, 3))
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def stamp_config(pdf_bytes: bytes, config: dict) -> bytes:
    """Write the fill-up into the PDF's metadata so the app can read it back.

    A text-only reader would have to guess columns and merged cells; the metadata is
    exact and costs a few hundred bytes.
    """
    import io

    try:
        payload = json.dumps(config, ensure_ascii=False)
    except (TypeError, ValueError):
        return pdf_bytes
    reader = PdfReader(io.BytesIO(pdf_bytes))
    writer = PdfWriter(clone_from=reader)
    writer.add_metadata({"/PSHSFillUp": payload})
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def read_stamped(src: bytes) -> dict | None:
    """The fill-up stored by stamp_config, if this PDF carries one."""
    try:
        reader = PdfReader(io.BytesIO(src))
        meta = reader.metadata or {}
        raw = meta.get("/PSHSFillUp")
        return json.loads(raw) if raw else None
    except Exception:                                  # noqa: BLE001
        return None


def check_period(src: bytes, cfg: dict) -> list[str]:
    if (cfg.get("period") or {}).get("text"):
        return []                       # the line is rewritten on purpose
    found = printed_month(src)
    if not found:
        return ["could not read the month printed on the form (scanned copy?) — "
                "make sure the dates match before signing"]
    if found != (int(cfg["year"]), int(cfg["month"])):
        return [f"the form prints {found[0]} {MONTHS[found[1] - 1]}, but this run is "
                f"{cfg['year']} {MONTHS[int(cfg['month']) - 1]} — the weekend words "
                f"would fall on the wrong days"]
    return []


def generate(src: bytes, cfg: dict, geo: dict) -> tuple[bytes, dict]:
    plan = build_plan(cfg, geo)

    # Never overprint something the form already says. Any time requested for a
    # cell that already carries a value is dropped (and reported), including
    # values the user typed by mistake on top of a yellow cell.
    existing = read_entries(src, geo)
    kept, blocked = [], []
    for pl in plan["placements"]:
        if pl["role"] == "time" and existing.get(str(pl["day"]), {}).get(pl["column"]):
            blocked.append(pl)
            continue
        kept.append(pl)
    if blocked:
        plan["placements"] = kept
        for pl in blocked:
            label = {"amArrival": "A.M. Arrival", "amDeparture": "A.M. Departure",
                     "pmArrival": "P.M. Arrival", "pmDeparture": "P.M. Departure"
                     }.get(pl["column"], pl["column"])
            plan["warnings"].append(
                f'day {pl["day"]} {label} already reads '
                f'{existing[str(pl["day"])][pl["column"]]} — "{pl["text"]}" was '
                f'not added')
        plan["warnings"] = list(dict.fromkeys(plan["warnings"]))
        counts = {name: 0 for name, _ in STEPS}
        for item in plan["placements"] + plan["rects"]:
            counts[item["step"]] += 1
        for st in plan["steps"]:
            st["count"] = counts[st["name"]]

    plan["blocked"] = blocked
    plan["warnings"] = plan["warnings"] + check_period(src, cfg)
    out, warnings = render(src, plan)
    plan["warnings"] = list(dict.fromkeys(warnings))
    return out, plan


def generate_steps(src: bytes, cfg: dict, geo: dict) -> tuple[dict, list[dict]]:
    """One PDF per step, each cumulative: step k contains steps 1..k."""
    plan = build_plan(cfg, geo)
    out = [{"step": "blank", "label": "The blank form (nothing added)",
            "filename": "00-blank.pdf", "pdf": src, "warnings": []}]
    for i, (name, label) in enumerate(STEPS):
        if plan["steps"][i]["count"] == 0:
            continue
        pdf, warnings = render(src, plan, upto=name)
        out.append({"step": name, "label": label,
                    "filename": f"{i + 1:02d}-{name}.pdf",
                    "pdf": pdf, "warnings": warnings})
    return plan, out


def explain(plan: dict) -> str:
    """Human-readable account of what the plan will add, step by step."""
    lines = [f"{len(plan['placements'])} text items, {len(plan['rects'])} rules", ""]
    for step in plan["steps"]:
        items = [p for p in plan["placements"] + plan["rects"]
                 if p["step"] == step["name"]]
        mark = "✓" if step["count"] else "·"
        lines.append(f"{mark} {step['index'] + 1}. {step['label']}  ({step['count']})")
        for item in items[:4]:
            if "text" in item:
                where = (f"x={item['x']:.1f} y={item['y']:.1f} "
                         f"{item['size']:.1f}pt")
                lines.append(f"     “{item['text']}”  {where}")
            else:
                kind = "line" if item.get("stroke") else "rule"
                lines.append(f"     {kind}: x={item['x']:.1f} y={item['y']:.1f} "
                             f"w={item['width']:.1f} h={item['height']:.2f}")
        if len(items) > 4:
            lines.append(f"     … and {len(items) - 4} more")
    if plan["strip"]:
        lines.append("")
        lines.append(f"· template: {len(plan['strip'])} printed name runs removed"
                     " (when the names step applies)")
    if plan["warnings"]:
        lines.append("")
        for w in plan["warnings"]:
            lines.append("  warning: " + w)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="Fill a CSC Form No. 48 DTR PDF")
    ap.add_argument("pdf", help="source (blank) DTR pdf")
    ap.add_argument("-c", "--config", required=True, help="config json")
    ap.add_argument("-o", "--out", help="output pdf")
    ap.add_argument("--profile", help="geometry json (default: bundled profile)")
    ap.add_argument("--explain", action="store_true",
                    help="print every step and what it adds, then stop")
    ap.add_argument("--steps", metavar="DIR",
                    help="also write one cumulative PDF per step into DIR")
    args = ap.parse_args(argv)

    cfg = load_config(args.config)
    geo = load_geometry(args.profile)
    with open(args.pdf, "rb") as fh:
        src = fh.read()
    if args.explain:
        print(explain(build_plan(cfg, geo)))
        return 0

    out, plan = generate(src, cfg, geo)

    if args.steps:
        os.makedirs(args.steps, exist_ok=True)
        _, step_files = generate_steps(src, cfg, geo)
        for item in step_files:
            with open(os.path.join(args.steps, item["filename"]), "wb") as fh:
                fh.write(item["pdf"])
            print(f"  {item['filename']}  ← {item['label']}")

    dest = args.out or os.path.splitext(args.pdf)[0] + " - filled.pdf"
    with open(dest, "wb") as fh:
        fh.write(out)

    print(f"wrote {dest}  ({len(plan['placements'])} texts, "
          f"{len(plan['rects'])} rules)")
    for w in plan["warnings"]:
        print("  warning:", w)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
