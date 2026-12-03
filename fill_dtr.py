"""Fill the Nov-2026 DTR PDF.

  * "As required" on the Saturdays blank of the official-hours header
  * "Saturday" / "Sunday" / "Holiday" in the A.M. Arrival column
  * 12:00 A.M. Departure / 01:00 P.M. Arrival on selected working days
  * individually supplied times for rows the batch rules do not cover
  * an italic note ("On Sick Leave") in the A.M. Arrival cell of chosen rows
  * the employee name replaced in the header and above the signature, plus the
    In Charge name on its rule
"""
import calendar
import os
import re
from datetime import date
from pypdf import PdfWriter
from pypdf.generic import (
    DictionaryObject, NameObject, DecodedStreamObject,
)

SRC = "/Users/jadefbamba/Downloads/Jade Bamba (1).pdf"
OUT = "Jade Bamba (1) - updated.pdf"

YEAR, MONTH = 2026, 11
DAYS = calendar.monthrange(YEAR, MONTH)[1]

# Non-working days on top of the weekends: day -> label written in the same cell
HOLIDAYS = {
    2: "Holiday",    # All Souls' Day
    30: "Holiday",   # Bonifacio Day
}

# Working days that need the lunch break stamped (A.M. out / P.M. in)
# Nov 16 is excluded: sick leave, so the row must stay empty.
BREAK_DAYS = [3, 4, 5, 9, 10, 11, 12, 13, 17, 18, 19, 20, 23, 24, 25, 26, 27]
AM_DEPARTURE = "12:00"
PM_ARRIVAL = "01:00"

# Times given row by row (the 12-hour clock the form uses, zero padded, no
# AM/PM marker). Column keys: am_arrival, am_departure, pm_arrival, pm_departure
# Italic notes written in the A.M. Arrival cell (auto-sized to the cell width,
# because e.g. "On Sick Leave" is 52 pt wide at the form's 8 pt type while the
# cell is only ~40 pt wide).
MANUAL_LABELS = {
    16: "On Sick Leave",
}

# Remarks written across the Late Hours + Late Minutes band.
# One line at 5.8 pt: the phrase is 104 pt wide at 8.025 pt against an 80.64 pt
# band, so it must shrink. Two lines were tried and rejected — each line is then
# ~37 pt wide and runs into the divider at x=246.96 (which looks like clipped
# text). On one line that divider happens to fall exactly between the label and
# the value, so the remark reads as "Official Travel:" | "NCE Retrieval".
LATE_NOTES = {
    6: "Official Travel: NCE Retrieval",
}
# White patch behind a Late -band remark, so the Hours/Minutes divider no longer
# runs through the words. "text": cover just the glyph box; "row": clear the whole
# 12.96 pt row (merges the two cells visually for that day).
LATE_NOTE_PATCH = os.environ.get("LATE_PATCH", "row")   # "text" | "row" | "none"

# The two printed name runs per form copy are DELETED from the template content
# stream (not whited out), so the text layer stays clean. Matched on their text
# matrix: /F2 upright header name, /F3 bold-italic signature name.
NAME_RUNS = [
    (175.36, 104.96), (583.36, 104.96),      # header  "Jade Bamba"
    (172.48, 882.56), (580.48, 882.56),      # signature "Jade Bamba"
]
NAME_NEW = "JADE F. BAMBA"
IN_CHARGE_NAME = "NELVI ROSARY D. CAJES"
NAME_HEADER_CX = {"left": 154.04, "right": 460.04}
NAME_SIGN_CX = {"left": 152.99, "right": 458.99}
IN_CHARGE_CX = {"left": 153.00, "right": 459.00}
NAME_HEADER_BASELINE = 713.28
NAME_SIGN_BASELINE = 130.08
IN_CHARGE_RULE_Y = 61.68
IN_CHARGE_NAME_BASELINE = 65.28          # 3.6 above the rule, like the signature

MANUAL = {
    3: {"am_arrival": "08:11", "pm_departure": "05:29"},
    4: {"am_arrival": "06:59", "pm_departure": "04:51"},
    6: {"pm_arrival": "01:00", "pm_departure": "05:00"},
}

# Helvetica advance widths (AFM, 1/1000 em) for ASCII 32..126 — same table as
# the Apps Script planner, so both implementations compute identical x offsets.
HELVETICA_W = [
    278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278,
    556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556,
    1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778,
    667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556,
    333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556,
    556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584,
]


def text_width(text: str, size: float) -> float:
    total = 0
    for ch in text:
        c = ord(ch)
        total += HELVETICA_W[c - 32] if 32 <= c <= 126 else 556
    return total * size / 1000.0

# Geometry measured from the PDF (points, bottom-left origin)
FORMS = {
    "left": {
        "am_arr_x": 45.54, "am_arr_w": 39.96, "sat_line_x": 200.16,
        "late_x": 207.54, "late_w": 80.64,
        "column_cx": {                      # column centres, for centred times
            "am_arrival": 65.52, "am_departure": 105.93,
            "pm_arrival": 146.61, "pm_departure": 187.20,
        },
    },
    "right": {
        "am_arr_x": 350.10, "am_arr_w": 40.68, "sat_line_x": 506.88,
        "late_x": 512.10, "late_w": 81.90,
        "column_cx": {
            "am_arrival": 370.44, "am_departure": 411.30,
            "pm_arrival": 452.07, "pm_departure": 492.21,
        },
    },
}
PAD = 2.06                      # inset from the cell's left border
DAY1_BASELINE = 600.48          # baseline y of day 1
ROW_STEP = 12.96                # row height
SAT_LINE_BASELINE = 659.20      # centred between the two header rules
# The form's own text is Tf 10.6997 inside a 0.75 page scale, i.e. 8.025 pt on
# paper. Every addition uses that same size so it is indistinguishable from the
# pre-typed values.
BASE_SIZE = 10.6997 * 0.75      # = 8.024775
LABEL_SIZE = BASE_SIZE          # Saturday / Sunday / Holiday
TIME_SIZE = BASE_SIZE           # 12:00 / 01:00
VALUE_SIZE = BASE_SIZE          # As required


def esc(s: str) -> bytes:
    return s.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)").encode("latin-1")


# The name is printed on a stroked rule that is exactly the old name's width;
# left in place it would cut through a longer name, so it is removed and redrawn.
NAME_RULE_Y = 712.44
NAME_RULE_RUNS = [(175.36, 106.08), (583.36, 106.08)]
NAME_RULE_RE = re.compile(
    r"q\n0\.000000 0\.000000 0\.000000 RG\n0 J\n0 j\n10\.000000 M\n0\.800 w\n"
    r"([\d.]+) ([\d.]+) m\n[\d.]+ [\d.]+ l\nS\nQ\n")

NAME_RUN_RE = re.compile(
    r"q\n0\.000000 0\.000000 0\.000000 rg\nBT\n0 Tr\n/F\d [\d.]+ Tf\n"
    r"1 0 0\.000000 -1 ([\d.]+) ([\d.]+) Tm\n\[[^\]]*\] TJ\nET\nQ\n")


def strip_name_runs(data: bytes) -> bytes:
    """Delete the printed name runs so the new names are the only ones in the
    text layer (an overlay patch would hide the old name but keep it
    extractable)."""
    text = data.decode("latin-1")
    removed = 0

    def drop(m):
        nonlocal removed
        x, y = float(m.group(1)), float(m.group(2))
        for tx, ty in NAME_RUNS:
            if abs(x - tx) < 0.5 and abs(y - ty) < 0.5:
                removed += 1
                return ""
        return m.group(0)

    out = NAME_RUN_RE.sub(drop, text)

    def drop_rule(m):
        nonlocal removed
        x, y = float(m.group(1)), float(m.group(2))
        for tx, ty in NAME_RULE_RUNS:
            if abs(x - tx) < 0.5 and abs(y - ty) < 0.5:
                removed += 1
                return ""
        return m.group(0)

    out = NAME_RULE_RE.sub(drop_rule, out)
    expected = len(NAME_RUNS) + len(NAME_RULE_RUNS)
    if removed != expected:
        raise RuntimeError("expected %d name elements, removed %d"
                           % (expected, removed))
    return out.encode("latin-1")


def build_overlay() -> bytes:
    ops = [b"q\n1 1 1 rg\n0 0 0 RG\n"]
    for name, g in FORMS.items():
        # 1) Saturdays official-hours blank -> "As required"
        ops.append(b"BT\n/F5 %0.3f Tf\n0 0 0 rg\n1 0 0 1 %0.2f %0.2f Tm\n(%s) Tj\nET\n"
                   % (VALUE_SIZE, g["sat_line_x"], SAT_LINE_BASELINE,
                      esc("As required")))
        # 2) weekday / holiday words in the A.M. Arrival cell
        for d in range(1, DAYS + 1):
            if d in HOLIDAYS:
                label = HOLIDAYS[d]               # holiday outranks the weekend name
            else:
                wd = date(YEAR, MONTH, d).weekday()   # Mon=0 .. Sun=6
                if wd == 5:
                    label = "Saturday"
                elif wd == 6:
                    label = "Sunday"
                else:
                    continue
            y = DAY1_BASELINE - ROW_STEP * (d - 1)
            x = g["am_arr_x"] + PAD
            ops.append(b"BT\n/F5 %0.3f Tf\n0 0 0 rg\n1 0 0 1 %0.2f %0.2f Tm\n(%s) Tj\nET\n"
                       % (LABEL_SIZE, x, y, esc(label)))

        # 3) lunch break: 12:00 A.M. Departure + 01:00 P.M. Arrival, right-aligned
        #    exactly like the entries already typed on the form
        for d in BREAK_DAYS:
            y = DAY1_BASELINE - ROW_STEP * (d - 1)
            for text, col in ((AM_DEPARTURE, "am_departure"),
                              (PM_ARRIVAL, "pm_arrival")):
                x = g["column_cx"][col] - text_width(text, TIME_SIZE) / 2.0
                ops.append(b"BT\n/F5 %0.3f Tf\n0 0 0 rg\n1 0 0 1 %0.2f %0.2f Tm\n(%s) Tj\nET\n"
                           % (TIME_SIZE, x, y, esc(text)))

        # 4) italic notes in the A.M. Arrival cell, shrunk to the cell width
        for d in sorted(MANUAL_LABELS):
            text = MANUAL_LABELS[d]
            per_pt = text_width(text, 1.0)
            size = min(BASE_SIZE, int((g["am_arr_w"] - 2 * PAD) / per_pt * 10) / 10.0)
            y = DAY1_BASELINE - ROW_STEP * (d - 1)
            x = g["am_arr_x"] + PAD
            ops.append(b"BT\n/F6 %0.3f Tf\n0 0 0 rg\n1 0 0 1 %0.2f %0.2f Tm\n(%s) Tj\nET\n"
                       % (size, x, y, esc(text)))

        # 5) remarks across the Late Hours + Minutes band, shrunk to fit
        for d in sorted(LATE_NOTES):
            text = LATE_NOTES[d]
            usable = g["late_w"] - 2 * PAD
            size = min(BASE_SIZE, int(usable / text_width(text, 1.0) * 10) / 10.0)
            base = DAY1_BASELINE - ROW_STEP * (d - 1)
            x = g["late_x"] + PAD
            w = text_width(text, size)

            if LATE_NOTE_PATCH != "none":
                # white rectangle over the divider, drawn before the text
                padx, pady = 0.8, 0.9
                x0, x1 = x - padx, x + w + padx
                if LATE_NOTE_PATCH == "row":
                    y0, y1 = base - 3.84 + 0.1, base + 9.12 - 0.1   # inside the row
                else:
                    y0, y1 = base - 0.211 * size - pady, base + 0.716 * size + pady
                ops.append(b"q\n1 1 1 rg\n0 0 0 RG\n"
                           b"%0.2f %0.2f %0.2f %0.2f re f\nQ\n"
                           % (x0, y0, x1 - x0, y1 - y0))

            ops.append(b"BT\n/F5 %0.3f Tf\n0 0 0 rg\n1 0 0 1 %0.2f %0.2f Tm\n(%s) Tj\nET\n"
                       % (size, x, base, esc(text)))

        # 6) employee name (header + signature) and the In Charge name
        for cx_map, baseline, font in ((NAME_HEADER_CX, NAME_HEADER_BASELINE, "F5"),
                                       (NAME_SIGN_CX, NAME_SIGN_BASELINE, "F8")):
            w = text_width(NAME_NEW, BASE_SIZE)
            ops.append(b"BT\n/%s %0.3f Tf\n0 0 0 rg\n1 0 0 1 %0.2f %0.2f Tm\n(%s) Tj\nET\n"
                       % (font.encode(), BASE_SIZE, cx_map[name] - w / 2.0, baseline,
                          esc(NAME_NEW)))

        # redraw the header name's rule to match the new (longer) name
        w = text_width(NAME_NEW, BASE_SIZE)
        cx = NAME_HEADER_CX[name]
        ops.append(b"q\n0 0 0 RG\n0.6 w\n%0.2f %0.2f m\n%0.2f %0.2f l\nS\nQ\n"
                   % (cx - w / 2 - 1.2, NAME_RULE_Y, cx + w / 2 + 1.2, NAME_RULE_Y))

        w = text_width(IN_CHARGE_NAME, BASE_SIZE)
        ops.append(b"BT\n/F8 %0.3f Tf\n0 0 0 rg\n1 0 0 1 %0.2f %0.2f Tm\n(%s) Tj\nET\n"
                   % (BASE_SIZE, IN_CHARGE_CX[name] - w / 2.0, IN_CHARGE_NAME_BASELINE,
                      esc(IN_CHARGE_NAME)))

        # 7) individually supplied times, centred the same way
        for d in sorted(MANUAL):
            y = DAY1_BASELINE - ROW_STEP * (d - 1)
            for col, text in MANUAL[d].items():
                x = g["column_cx"][col] - text_width(text, TIME_SIZE) / 2.0
                ops.append(b"BT\n/F5 %0.3f Tf\n0 0 0 rg\n1 0 0 1 %0.2f %0.2f Tm\n(%s) Tj\nET\n"
                           % (TIME_SIZE, x, y, esc(text)))
    # the source form's right copy has no In Charge rule — restore it so both
    # copies look identical
    ops.append(b"q\n0 0 0 rg\n%0.2f %0.2f %0.2f 0.72 re f\nQ\n"
               % (324.60, IN_CHARGE_RULE_Y - 0.36, 594.72 - 324.60))

    ops.append(b"Q\n")
    return b"".join(ops)


def main() -> None:
    writer = PdfWriter(clone_from=SRC)
    page = writer.pages[0]
    res = page["/Resources"].get_object()
    fonts = res["/Font"].get_object()
    font = DictionaryObject()
    font[NameObject("/Type")] = NameObject("/Font")
    font[NameObject("/Subtype")] = NameObject("/Type1")
    font[NameObject("/BaseFont")] = NameObject("/Helvetica")
    font[NameObject("/Encoding")] = NameObject("/WinAnsiEncoding")
    fonts[NameObject("/F5")] = writer._add_object(font)

    italic = DictionaryObject()
    italic[NameObject("/Type")] = NameObject("/Font")
    italic[NameObject("/Subtype")] = NameObject("/Type1")
    italic[NameObject("/BaseFont")] = NameObject("/Helvetica-Oblique")
    italic[NameObject("/Encoding")] = NameObject("/WinAnsiEncoding")
    fonts[NameObject("/F6")] = writer._add_object(italic)

    bold_italic = DictionaryObject()
    bold_italic[NameObject("/Type")] = NameObject("/Font")
    bold_italic[NameObject("/Subtype")] = NameObject("/Type1")
    bold_italic[NameObject("/BaseFont")] = NameObject("/Helvetica-BoldOblique")
    bold_italic[NameObject("/Encoding")] = NameObject("/WinAnsiEncoding")
    fonts[NameObject("/F7")] = writer._add_object(bold_italic)

    bold = DictionaryObject()
    bold[NameObject("/Type")] = NameObject("/Font")
    bold[NameObject("/Subtype")] = NameObject("/Type1")
    bold[NameObject("/BaseFont")] = NameObject("/Helvetica-Bold")
    bold[NameObject("/Encoding")] = NameObject("/WinAnsiEncoding")
    fonts[NameObject("/F8")] = writer._add_object(bold)

    contents = page["/Contents"]
    if isinstance(contents, list):
        orig = b"\n".join(s.get_object().get_data() for s in contents)
    else:
        orig = contents.get_object().get_data()

    new_stream = DecodedStreamObject()
    orig = strip_name_runs(orig)
    new_stream.set_data(b"q\n" + orig + b"\nQ\n" + build_overlay())
    page[NameObject("/Contents")] = writer._add_object(new_stream)

    with open(OUT, "wb") as fh:
        writer.write(fh)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
