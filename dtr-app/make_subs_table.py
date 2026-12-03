"""Build a printable list of possible substitutes: Day | Schedule | Section | Names."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wsp  # noqa: E402

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "substitutes-by-session.xlsx")
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"]

sched = wsp.load_schedule()
pools = wsp.load_substitutes()["bySession"]

rows = []
for day_index, day in enumerate(DAYS):
    slots = sorted([s for s in sched["slots"]
                    if s["day"] == day_index and s["kind"] == "class"],
                   key=lambda s: s["start"])
    for slot in slots:
        key = f"{day} {slot['start']}"
        names = pools.get(key, [])
        rows.append({
            "day": day,
            "schedule": f"{slot['start']}–{slot['end']}",
            "section": slot["section"],
            "names": names,
        })

wb = Workbook()
ws = wb.active
ws.title = "By session"

head_fill = PatternFill("solid", fgColor="0B1220")
head_font = Font(bold=True, color="FFFFFF", size=11)
thin = Side(style="thin", color="C9D1DE")
border = Border(left=thin, right=thin, top=thin, bottom=thin)

headers = ["Day", "Schedule", "Section", "Names of Substitute"]
ws.append(headers)
for col, width in zip("ABCD", (8, 16, 11, 96)):
    ws.column_dimensions[col].width = width
for cell in ws[1]:
    cell.fill = head_fill
    cell.font = head_font
    cell.alignment = Alignment(vertical="center", horizontal="left")
    cell.border = border
ws.row_dimensions[1].height = 22

for r in rows:
    ws.append([r["day"], r["schedule"], r["section"], "; ".join(r["names"])])
    last = ws.max_row
    for col in range(1, 5):
        cell = ws.cell(row=last, column=col)
        cell.border = border
        cell.alignment = Alignment(vertical="top", wrap_text=True,
                                   horizontal="left")
        cell.font = Font(size=10)
    ws.cell(row=last, column=3).font = Font(size=10, bold=True)
    lines = max(1, (len("; ".join(r["names"])) // 110) + 1)
    ws.row_dimensions[last].height = 15 * lines

ws.freeze_panes = "A2"

# print setup: one page wide, landscape, repeat the header
ws.page_setup.orientation = "landscape"
ws.page_setup.paperSize = ws.PAPERSIZE_A4
ws.page_setup.fitToWidth = 1
ws.page_setup.fitToHeight = 0
ws.sheet_properties.pageSetUpPr.fitToPage = True
ws.print_title_rows = "1:1"
ws.print_options.horizontalCentered = True
ws.page_margins.left = ws.page_margins.right = 0.4
ws.page_margins.top = ws.page_margins.bottom = 0.5

# second sheet: one name per row, for filtering or mail-merging
long = wb.create_sheet("One per row")
long.append(["Day", "Schedule", "Section", "Name"])
for col, width in zip("ABCD", (8, 16, 11, 34)):
    long.column_dimensions[col].width = width
for cell in long[1]:
    cell.fill = head_fill
    cell.font = head_font
    cell.border = border
for r in rows:
    for name in r["names"]:
        long.append([r["day"], r["schedule"], r["section"], name])
long.freeze_panes = "A2"
long.auto_filter.ref = f"A1:D{long.max_row}"

wb.save(OUT)

# a print-only copy of the single four-column table
from openpyxl import load_workbook
print_wb = load_workbook(OUT)
for name in list(print_wb.sheetnames):
    if name != "By session":
        del print_wb[name]
print_wb.save(os.path.join(os.path.dirname(OUT), "substitutes-by-session-print.xlsx"))
print(f"wrote {OUT}")
print(f"{len(rows)} sessions · {long.max_row - 1} name assignments")
for r in rows:
    print(f"  {r['day']} {r['schedule']} {r['section']:6s} {len(r['names']):3d} names")
