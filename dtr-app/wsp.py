"""wsp.py — Work Substitution Plan (PSHS-00-F-HRU-34-Ver02-Rev0).

Fills the six-row substitution table from the teacher's weekly timetable: pick
the date(s) of absence and the app lays out that day's classes as rows.

Everything here is measured from the blank form (landscape letter, 792 × 612 pt).
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import date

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
sys.path.insert(0, HERE)

import dtrgen  # shared renderer: fonts, patches, strip, standard-14

TEMPLATE = os.path.join(HERE, "assets", "templates", "wsp-blank.pdf")
SCHEDULE = os.path.join(HERE, "schedules", "jade.json")

# --- measured geometry ------------------------------------------------------
COLS = {
    "reason":     (49.9, 109.4),
    "date":       (109.4, 168.7),
    "substitute": (168.7, 228.0),
    "grade":      (228.0, 287.5),
    "room":       (287.5, 346.8),
    "schedule":   (346.8, 406.1),
    "activities": (406.1, 465.6),
    "expected":   (465.6, 524.9),
    "accomplished": (524.9, 594.2),
    "remarks":    (594.2, 741.8),
}
ROWS = [                      # (bottom, top) of the six body rows
    (439.70, 452.20), (427.20, 439.70), (415.20, 427.20),
    (402.70, 415.20), (390.20, 402.70), (378.00, 390.20),
]
CELL_PAD = 3.0
CELL_SIZE = 8.0        # the form's own type size — never print smaller
MIN_SIZE = 8.0
BASELINE_LIFT = 3.3

CAMPUS = {"x": 357.0, "baseline": 537.2, "size": 8.6, "ruleY": 533.4}

# measured from the blank form: the column headings, re-drawn because the whole
# table area below the title is cleared (otherwise the printed rules double ours)
HEAD_TOP = 484.30
HEAD_RULE = 452.20
HEAD_LABELS = [
    (57.43, 470.35, "Reason for"), (54.81, 459.77, "Substitution"),
    (129.96, 465.06, "Date"),
    (177.60, 470.35, "Substitute"), (182.46, 459.77, "Teacher"),
    (236.72, 470.35, "Grade and"), (242.46, 459.77, "Section"),
    (303.99, 470.35, "Room/"), (304.70, 459.77, "Venue"),
    (357.60, 465.06, "Schedule"),
    (416.96, 475.64, "Activities"), (428.45, 465.06, "and"),
    (414.08, 454.48, "Resources"),
    (476.32, 470.35, "Expected"), (481.36, 459.77, "Output"),
    (527.76, 465.06, "Accomplished?"),
    (611.78, 470.35, "Remarks (for the Substitute"), (650.64, 459.77, "Teacher)"),
]

# the signature block, drawn by us rather than left from the template
SIGN_LABELS = [
    (52.31, 330.47, "Prepared by:", 7.8),
    (130.41, 319.30, "Teacher's Signature over Printed Name", 7.8),
    (349.13, 330.47, "Approved by:", 7.8),
    (427.44, 319.30, "Supervisor's Signature over Printed Name", 7.8),
]
SIGN_RULES = [(109.90, 288.00, 328.0), (406.30, 594.50, 328.0)]
PREPARED = {"x0": 109.9, "x1": 288.0, "baseline": 331.3}
APPROVED = {"x0": 406.3, "x1": 594.5, "baseline": 331.3}

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


# --- timetable --------------------------------------------------------------
def load_schedule(path: str | None = None) -> dict:
    with open(path or SCHEDULE, "r", encoding="utf-8") as fh:
        return json.load(fh)


def classes_on(schedule: dict, day: date) -> list[dict]:
    """Teaching slots for that weekday, in time order."""
    if day.weekday() > 4:
        return []
    slots = [s for s in schedule["slots"]
             if s["day"] == day.weekday() and s["kind"] == "class"]
    return sorted(slots, key=lambda s: s["start"])


def fmt_time(hhmm: str) -> str:
    h, m = hhmm.split(":")
    return f"{h}:{m}"


def fmt_schedule(slot: dict) -> str:
    return f"{fmt_time(slot['start'])}-{fmt_time(slot['end'])}"


def fmt_date(d: date, pattern: str) -> str:
    # %-d is a Unix extension; macOS Python supports it
    return d.strftime(pattern)


# --- plan -------------------------------------------------------------------
BODY_TOP = 452.20          # the table's inner top
BODY_BOTTOM = 378.00       # where the printed table ends
EXT_BOTTOM = 108.00        # how far the table may run down a continuation sheet
SIG_BOTTOM = 340.00        # where the signature block sits by default
SIGN_ROOM = 52.00          # space kept under the table: a gap, then the block
SIGN_GAP = 34.00           # clear paper between the table and the signatories
TABLE_X = (49.9, 741.8)
ORIGINAL_RULES = [439.70, 427.20, 415.20, 402.70, 390.20]   # to be replaced
MIN_ROW = 12.4
LEADING = 1.18


def date_range(cfg: dict) -> list[date]:
    """Every day the absence covers: From/To inclusive, or an explicit list."""
    start = str(cfg.get("from") or "").strip()
    end = str(cfg.get("to") or "").strip() or start
    if start:
        try:
            a, b = date.fromisoformat(start), date.fromisoformat(end)
        except ValueError:
            return []
        if b < a:
            a, b = b, a
        return [date.fromordinal(o) for o in range(a.toordinal(), b.toordinal() + 1)]
    out = []
    for raw in (cfg.get("dates") or []):
        try:
            out.append(date.fromisoformat(str(raw).strip()))
        except ValueError:
            continue
    return out


def plan_rows(cfg: dict, sched: dict) -> list[dict]:
    """The class rows for the chosen dates, with per-row text (editable)."""
    dates = date_range(cfg)
    out: list[dict] = []
    for d in dates:
        for slot in classes_on(sched, d):
            out.append({
                "date": d.isoformat(),
                "schedule": fmt_schedule(slot),
                "section": slot["section"],
                "room": (sched.get("rooms") or {}).get(slot["section"], ""),
                "reason": str(cfg.get("reason") or "").strip(),
                "substitute": str(cfg.get("substitute") or "").strip(),
                "activities": str(cfg.get("activities") or "").strip(),
                "expected": str(cfg.get("expectedOutput") or "").strip(),
                "remarks": str(cfg.get("remarks") or "").strip(),
            })
    return out


def _row_text(row: dict, pattern: str) -> dict:
    d = row.get("date") or ""
    pretty = d
    try:
        pretty = fmt_date(date.fromisoformat(d), pattern)
    except ValueError:
        pass
    return {
        "reason": row.get("reason") or "",
        "date": pretty,
        "substitute": row.get("substitute") or "",
        "grade": row.get("section") or "",
        "room": row.get("room") or "",
        "schedule": row.get("schedule") or "",
        "activities": row.get("activities") or "",
        "expected": row.get("expected") or "",
        "remarks": row.get("remarks") or "",
    }


def _wrap_cell(col: str, text: str, size: float) -> list[str]:
    """Wrap to the column, breaking a word that is wider than the cell — at 8 pt a
    word like "Seminar-Training" no longer fits the narrow Reason column."""
    if not text:
        return [""]
    usable = (COLS[col][1] - COLS[col][0]) - 2 * CELL_PAD
    out: list[str] = []
    for line in dtrgen.wrap_text(text, size, usable):
        while dtrgen.text_width(line, size) > usable and len(line) > 1:
            cut = len(line)
            while cut > 1 and dtrgen.text_width(line[:cut], size) > usable:
                cut -= 1
            hyphen = line.rfind("-", 1, cut) + 1     # break at a hyphen if there is one
            if hyphen > 1:
                cut = hyphen
            out.append(line[:cut])
            line = line[cut:]
        out.append(line)
    return out


def sort_names(names: list[str]) -> list[str]:
    """Alphabetical by surname, which is how the sheet reads."""
    return sorted(names, key=lambda n: (n.upper().replace("Ñ", "N"), n))


# any column that reads the same all the way down becomes one cell: it is the same
# information, and repeating it was what made every row tall
MERGEABLE = ("reason", "substitute")


def merged_columns(texts: list[dict]) -> set[str]:
    """Columns whose value is identical on every row (they become one cell)."""
    if len(texts) < 2:
        return set()
    return {c for c in MERGEABLE
            if texts[0].get(c) and len({t.get(c) for t in texts}) == 1}


def _heights(texts: list[dict], size: float) -> list[float]:
    """Height each row needs at this font size (at least MIN_ROW).

    Merged columns are ignored: their text is centred over the whole table and
    must not make every row taller.
    """
    skip = merged_columns(texts)
    out = []
    for t in texts:
        cells = [v for c, v in t.items() if c not in skip and v]
        lines = max((len(_wrap_cell(c, v, size))
                     for c, v in t.items() if c not in skip and v), default=1)
        out.append(max(MIN_ROW, 2.6 + lines * size * LEADING + size * 0.25))
    return out


PREFERRED = 6.6
TOL = 0.6
FULL_AVAILABLE = BODY_TOP - EXT_BOTTOM + TOL        # a sheet that continues the table
SIG_AVAILABLE = BODY_TOP - (EXT_BOTTOM + SIGN_ROOM) + TOL   # signed sheet: paper too


def _fits(texts: list[dict], size: float, available: float = FULL_AVAILABLE) -> bool:
    return sum(_heights(texts, size)) <= available


def _fit(texts: list[dict], available: float = FULL_AVAILABLE) -> tuple[float, list[float]]:
    # one size, the same as the form's own type; running out of room means another
    # page, never smaller print
    return CELL_SIZE, _heights(texts, CELL_SIZE)


def _take(pending: list[dict], pattern: str, available: float) -> list[dict]:
    take: list[dict] = []
    for row in pending:
        trial = take + [row]
        if not _fits([_row_text(r, pattern) for r in trial], CELL_SIZE, available):
            break
        take = trial
    return take


def _pack(rows: list[dict], pattern: str, warnings: list[str],
          day: str | None) -> list[list[dict]]:
    """Fill each sheet to the bottom of the paper; the last sheet keeps room for
    the signature block."""
    sheets: list[list[dict]] = []
    pending = list(rows)
    while pending:
        if _fits([_row_text(r, pattern) for r in pending], CELL_SIZE, SIG_AVAILABLE):
            sheets.append(pending)          # the rest fits, signatures included
            break
        take = _take(pending, pattern, FULL_AVAILABLE)
        if not take:                        # one row taller than a whole sheet
            take = [pending[0]]
            warnings.append(f'{take[0].get("schedule", "")}: the text is longer '
                            f'than one row can hold — it will be shortened')
        sheets.append(take)
        pending = pending[len(take):]

    # the last sheet carries the signatures: if its table reaches too near the
    # foot of the paper, hand the last row to a new sheet instead
    while sheets and len(sheets[-1]) > 1:
        heights = _heights([_row_text(r, pattern) for r in sheets[-1]], CELL_SIZE)
        if BODY_TOP - sum(heights) >= EXT_BOTTOM + SIGN_ROOM:
            break
        sheets.append([sheets[-1].pop()])
    if day and len(sheets) > 1:
        warnings.append(f"{day} needs {len(sheets)} sheets — its classes do not fit one")
    return sheets


def _paginate(rows: list[dict], pattern: str) -> tuple[list[list[dict]], list[str]]:
    """One document: fill a sheet, continue on the next, sign once at the end."""
    warnings: list[str] = []
    return _pack(rows, pattern, warnings, None), warnings


def build_plan(cfg: dict, schedule: dict | None = None) -> dict:
    sched = schedule or load_schedule(cfg.get("schedule"))
    warnings: list[str] = []
    pattern = cfg.get("dateFormat") or "%b %-d, %Y"

    span = date_range(cfg)
    rows = cfg.get("rows")
    if rows is None:
        rows = plan_rows(cfg, sched)
        if not span:
            warnings.append("no valid dates — check the From and To fields")
        teaching = [d for d in span if classes_on(sched, d)]
        quiet = [d for d in span if not classes_on(sched, d)]
        if span and not teaching:
            warnings.append(f"no classes from {span[0].isoformat()} to "
                            f"{span[-1].isoformat()}")
        elif quiet and len(quiet) < len(span):
            warnings.append("skipped " + ", ".join(
                d.strftime("%a %d") for d in quiet) + " — no classes")
    pages, page_warnings = _paginate(rows, pattern)
    warnings += page_warnings

    chunks = pages or [[]]

    if len(chunks) > 1:
        span_txt = ""
        if span:
            span_txt = (f"{span[0].strftime('%d %b')}–{span[-1].strftime('%d %b')}, "
                        if len(span) > 1 else "")
        warnings.append(f"{span_txt}{len(rows)} class meetings over {len(chunks)} "
                        f"sheet(s) — the table continues, signed once at the end")

    sheets: list[dict] = []
    for index, chunk in enumerate(chunks):
        last = index == len(chunks) - 1
        sheets.append(_lay_out(chunk, cfg, sched, pattern, warnings,
                               campus_ok=True, sign_ok=last,
                               bottom=SIG_BOTTOM if last else EXT_BOTTOM))
    first = sheets[0]
    texts = [_row_text(r, pattern) for r in chunks[0]]
    steps = [
        {"index": 0, "name": "campus", "label": "Campus line",
         "count": 1 if (cfg.get("campus") or sched.get("campus")) else 0},
        {"index": 1, "name": "rows", "label": "Substitution rows from the timetable",
         "count": len(rows)},
        {"index": 2, "name": "merged", "label": "Merged cells (same on every row)",
         "count": sum(1 for sh in sheets for p in sh["placements"]
                      if p["role"] == "merged")},
        {"index": 3, "name": "signatures", "label": "Prepared by / Approved by",
         "count": sum(1 for p in first["placements"]
                      if p["role"] in ("prepared", "approved"))},
    ]
    return {"placements": first["placements"], "rects": first["rects"],
            "steps": steps, "sheets": sheets, "strip": [], "entries": rows,
            "layout": first.get("layout"),
            "warnings": list(dict.fromkeys(warnings))}


def _lay_out(rows: list[dict], cfg: dict, sched: dict, pattern: str,
             warnings: list[str], campus_ok: bool = True,
             sign_ok: bool = True, bottom: float = EXT_BOTTOM) -> dict:
    """One sheet of the plan. The campus line is printed once, at the top of the
    first sheet, and the single signatory block lands on the last one."""
    texts = [_row_text(r, pattern) for r in rows]
    available = BODY_TOP - bottom + TOL
    size, heights = _fit(texts, available) if texts else (CELL_SIZE, [])


    # where each row sits now
    bounds, y = [], BODY_TOP
    for h in heights:
        bounds.append((y - h, y))          # (bottom, top)
        y -= h
    table_bottom = bounds[-1][0] if bounds else BODY_TOP


    placements: list[dict] = []
    rects: list[dict] = []


    strips: list[dict] = []

    # everything from just under the title downwards is ours: clearing it removes
    # the printed rules so none of them can double ours
    rects.append({"page": 1, "clear": True, "x": 45.0, "y": 296.0,
                  "width": 702.0, "height": HEAD_TOP - 296.0 + 1.0})


    # the printed row rules are replaced by the new ones
    for y0 in ORIGINAL_RULES:
        # a little wider than the table so no sliver of the old rule survives
        rects.append({"page": 1, "clear": True, "x": TABLE_X[0] - 0.8,
                      "y": y0 - 0.9,
                      "width": (TABLE_X[1] - TABLE_X[0]) + 1.6, "height": 1.8})

    # the clears cut the column borders; redraw them full height
    for col in COLS.values():
        for xb in col:
            rects.append({"page": 1, "vline": True, "late": True, "x": xb,
                          "y": table_bottom,
                          "height": HEAD_TOP - table_bottom})   # through the headings
    rects.append({"page": 1, "stroke": True, "late": True, "x": TABLE_X[0],
                  "y": table_bottom, "width": TABLE_X[1] - TABLE_X[0], "height": 0.7})
    # the rule under the column headings is part of the cleared area, so redraw it
    rects.append({"page": 1, "stroke": True, "late": True, "x": TABLE_X[0],
                  "y": BODY_TOP, "width": TABLE_X[1] - TABLE_X[0], "height": 0.7})
    # the table's own head: top rule, headings, and the rule under them
    rects.append({"page": 1, "stroke": True, "late": True, "x": TABLE_X[0],
                  "y": HEAD_TOP, "width": TABLE_X[1] - TABLE_X[0], "height": 0.7})
    for x, y, text in HEAD_LABELS:
        placements.append({"role": "head", "page": 1, "text": text, "x": x, "y": y,
                           "size": 8.6, "font": "bold"})
    # the signature block sits right under the table, wherever the table ends
    # keep the block in the form's own signature area when the table ends above it;
    # only when the table runs lower does the block follow the table down
    rule_y = SIGN_RULES[0][2]
    shift = min(0.0, (table_bottom - SIGN_GAP) - rule_y) if sign_ok else 0.0
    if sign_ok:
        for x, y, text, label_size in SIGN_LABELS:   # never shadow `size`
            placements.append({"role": "sign", "page": 1, "text": text, "x": x,
                               "y": y + shift, "size": label_size,
                               "font": "regular"})
        for x0, x1, y in SIGN_RULES:
            rects.append({"page": 1, "stroke": True, "late": True, "x": x0,
                          "y": y + shift, "width": x1 - x0, "height": 0.7})



    # a column whose value is the same on every row becomes one merged cell:
    # the reason and the substitute teacher are the usual cases
    merged = merged_columns(texts)
    merged_reason = "reason" in merged

    # interior rules, per column, skipping the merged ones
    for i in range(len(bounds) - 1):
        yb = bounds[i][0]
        for col in COLS:
            if col in merged:
                continue
            x0, x1 = COLS[col]
            rects.append({"page": 1, "stroke": True, "late": True, "x": x0, "y": yb,
                          "width": x1 - x0, "height": 0.7})

    for i, (t, (bottom, top)) in enumerate(zip(texts, bounds)):
        for col, value in t.items():
            if not value:
                continue
            if col in merged:
                continue
            lines = _wrap_cell(col, value, size)
            room = max(1, int((top - bottom - 1.2) / (size * LEADING)) + 1)
            if len(lines) > room:
                lines = lines[:room]
                lines[-1] = lines[-1].rstrip(" ,;:") + "…"
            ink = (len(lines) - 1) * size * LEADING + 0.927 * size
            centre = (top + bottom) / 2
            first = centre + ink / 2 - 0.716 * size
            for j, line in enumerate(lines):
                placements.append({
                    "role": "cell", "page": 1, "text": line,
                    "x": COLS[col][0] + CELL_PAD,
                    "y": first - j * size * LEADING,
                    "size": size, "font": "regular",
                })

    # a box per row, vertically centred in its band
    for bottom, top in bounds:
        rects.append({"page": 1, "box": True, "x": 555.1,
                      "y": (top + bottom) / 2 - 4.7,
                      "width": 9.4, "height": 9.4})

    for col in merged:
        value = texts[0][col]
        top, bottom = bounds[0][1], bounds[-1][0]
        height = top - bottom
        # a merged cell has the whole table height to itself, so it can use a
        # larger size than a single row would allow
        size_m = max(size, MIN_SIZE)
        lines = _wrap_cell(col, value, size_m)
        room = max(1, int((height - 1.2) / (size_m * LEADING)) + 1)
        if len(lines) > room:
            # the cell cannot hold it all at 8 pt; keep the size and say so
            lines = lines[:room]
            lines[-1] = lines[-1].rstrip(" ,;:") + "…"
            warnings.append(f'"{col}" is longer than its merged cell — shortened at '
                            f'{size_m:.1f} pt')
        ink = (len(lines) - 1) * size_m * LEADING + 0.927 * size_m
        centre = (top + bottom) / 2
        first = centre + ink / 2 - 0.716 * size_m
        for j, line in enumerate(lines):
            placements.append({
                "role": "merged", "page": 1, "text": line, "column": col,
                "x": COLS[col][0] + CELL_PAD,
                "y": first - j * size_m * LEADING,
                "size": size_m, "font": "regular",
            })

    campus = str(cfg.get("campus") or sched.get("campus") or "").strip()
    if campus and campus_ok:
        w = dtrgen.text_width(campus, CAMPUS["size"])
        placements.append({
            "role": "campus", "page": 1, "text": campus, "x": CAMPUS["x"],
            "y": CAMPUS["baseline"], "size": CAMPUS["size"], "font": "regular",
            "patch": {"x": CAMPUS["x"] - 1, "y": CAMPUS["ruleY"] - 1.4,
                      "width": w + 2, "height": 8.4},
        })
        rects.append({"page": 1, "stroke": True, "x": CAMPUS["x"],
                      "y": CAMPUS["ruleY"], "width": w, "height": 0.6})

    teacher = str(cfg.get("teacher") or sched.get("teacher") or "").strip()
    approved = str(cfg.get("approvedBy") or
                   sched.get("approvedBy") or "").strip()
    for slot, name, role in (((PREPARED, teacher, "prepared"),
                              (APPROVED, approved, "approved"))
                             if sign_ok else ()):
        if not name:
            continue
        width = slot["x1"] - slot["x0"]
        s = dtrgen.fit_size(name, width, 8.0)
        placements.append({
            "role": role, "page": 1, "text": name,
            "x": slot["x0"] + (width - dtrgen.text_width(name, s)) / 2,
            "y": slot["baseline"] + shift, "size": s, "font": "regular",
        })

    return {"placements": placements, "rects": rects,
            "layout": {"size": size, "bounds": bounds}}


def generate(src: bytes, cfg: dict, schedule: dict | None = None) -> tuple[bytes, dict]:
    plan = build_plan(cfg, schedule)
    out, warnings = dtrgen.render_pages(src, plan["sheets"], plan["warnings"])
    out = dtrgen.to_a4(out)
    # stamp the resolved rows too, so re-opening the PDF restores exactly what was printed
    stamped = dict(cfg, doc="wsp", rows=plan["entries"])
    dates = sorted({r["date"] for r in plan["entries"] if r.get("date")})
    if dates:
        stamped["from"] = stamped.get("from") or dates[0]
        stamped["to"] = stamped.get("to") or dates[-1]
    out = dtrgen.stamp_config(out, stamped)
    plan["warnings"] = warnings
    return out, plan


SUBS_FILE = os.path.join(HERE, "schedules", "substitutes.json")
import re  # noqa: E402  (used by pretty_name / JUNK)


def _support_subs() -> str:
    base = os.environ.get("DTR_SUPPORT_DIR")
    if not base:
        base = os.path.join(os.path.expanduser("~"), "Library",
                            "Application Support", "PSHS Form Studio")
    return os.path.join(base, "substitutes.json")


NO_SUBSTITUTE = "N/A"


def pretty_name(raw: str) -> str:
    """'ABPanaguiton' -> 'PANAGUITON, A.B.'; anything else is left alone."""
    raw = str(raw).strip()
    if raw.upper() == NO_SUBSTITUTE:
        return NO_SUBSTITUTE
    m = re.match(r"^([A-Z]{1,4})([A-Z][a-z].*)$", raw)
    if not m or " " in raw:
        return raw
    initials, surname = m.group(1), m.group(2)
    return f"{surname.upper()}, {'.'.join(initials)}."


JUNK = re.compile(r"(available substitutes|^[×x]$|^[A-Za-z]{1,2}$)", re.I)
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
SESSION = re.compile(r"^.*?•\s*([A-Za-z]+day)\s*@\s*(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})")


def session_key(line: str) -> str | None:
    """'ENG 6 • Monday @ 08:10 - 09:00' -> 'Mon 08:10'."""
    m = SESSION.match(line)
    if not m:
        return None
    day = m.group(1).title()[:3]
    return f"{day} {m.group(2)}"


def parse_substitutes(text: str) -> dict:
    """'12-AB: A; B' / bare names -> {"bySection": {...}, "general": [...]}."""
    import re as _re
    by_section: dict[str, list[str]] = {}
    by_session: dict[str, list[str]] = {}
    general: list[str] = []
    current: str | None = None
    for line in str(text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        key = session_key(line)
        if key:
            current = key
            by_session.setdefault(key, [])
            continue
        if JUNK.search(line):
            continue
        line = _re.sub(r"^(general|all|any)\s*[:\-–]\s*", "", line, flags=_re.I)
        m = _re.match(r"^(\d{2}-[A-Za-z]{2})\s*[:\-–]\s*(.+)$", line)
        names = [n.strip() for n in _re.split(r"[;|]|\t{2,}", m.group(2) if m else line)]
        names = [pretty_name(n) for n in names
                 if len(n) > 2 and not _re.match(r"^\d{2}-[a-z]{2}$", n, _re.I)]
        if not names:
            continue
        if m:
            key = m.group(1).upper()
            bucket = by_section.setdefault(key, [])
            for n in names:
                if n not in bucket:
                    bucket.append(n)
        elif current:
            bucket = by_session[current]
            for n in names:
                if n not in bucket:
                    bucket.append(n)
        else:
            for n in names:
                if n not in general:
                    general.append(n)
    return {"bySection": {k: sort_names(v) for k, v in by_section.items()},
            "bySession": {k: sort_names(v) for k, v in by_session.items()},
            "general": sort_names(general)}


def load_substitutes() -> dict:
    for path in (_support_subs(), SUBS_FILE):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                sessions = {}
                for key, names in (data.get("bySession") or {}).items():
                    sessions[normalize_key(key)] = sort_names(names)
                return {"bySection": {k: sort_names(v)
                                      for k, v in (data.get("bySection") or {}).items()},
                        "bySession": sessions,
                        "general": sort_names(data.get("general") or [])}
        except (OSError, ValueError):
            continue
    return {"bySection": {}, "bySession": {}, "general": []}


def save_substitutes(text: str) -> dict:
    parsed = parse_substitutes(text)
    current = load_substitutes()
    for key, names in parsed["bySession"].items():
        if names:
            current["bySession"][key] = names
    for key, names in parsed["bySection"].items():
        if names:
            current["bySection"][key] = names
    for name in parsed["general"]:
        if name not in current["general"]:
            current["general"].append(name)
    parsed = current
    for path in (_support_subs(), SUBS_FILE):
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(parsed, fh, indent=2)
            return parsed
        except OSError:
            continue
    raise OSError("could not write the substitute list")


def normalize_key(key: str, schedule: dict | None = None) -> str:
    """The finder prints 02:30 where the timetable says 14:30 — align them."""
    sched = schedule or load_schedule()
    try:
        day, hhmm = key.split()
    except ValueError:
        return key
    if day not in DAYS:
        return key
    day_index = DAYS.index(day)
    starts = {s["start"] for s in sched["slots"] if s["day"] == day_index}
    if hhmm in starts:
        return key
    h, m = hhmm.split(":")
    later = f"{(int(h) + 12) % 24:02d}:{m}"
    if later in starts:
        return f"{day} {later}"
    return key


def substitutes_text() -> str:
    data = load_substitutes()
    lines = [f"{k}: {'; '.join(v)}" for k, v in sorted(data["bySection"].items())]
    for key, names in sorted(data.get("bySession", {}).items()):
        lines.append(f"{key} • session")
        lines.extend(names)
    if data["general"]:
        lines.append("")
        lines.extend(data["general"])
    return "\n".join(lines)


def template_bytes() -> bytes:
    with open(TEMPLATE, "rb") as fh:
        return fh.read()


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="Fill a Work Substitution Plan")
    ap.add_argument("pdf", nargs="?", default=TEMPLATE)
    ap.add_argument("-c", "--config", required=True)
    ap.add_argument("-o", "--out", default="wsp-filled.pdf")
    args = ap.parse_args(argv)

    cfg = dtrgen.load_config(args.config)
    out, plan = generate(open(args.pdf, "rb").read(), cfg)
    with open(args.out, "wb") as fh:
        fh.write(out)
    print(f"wrote {args.out} — {len(plan['entries'])} row(s)")
    for w in plan["warnings"]:
        print("  warning:", w)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
