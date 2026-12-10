# PSHS Form Studio

A small local app that fills a **CSC Form No. 48 (Daily Time Record)** PDF with
everything that was worked out by hand for November 2026 — and does it the same way
every month, for any employee.

It reproduces, from a *blank* form:

| # | What it writes | Where |
|---|---|---|
| 1 | `As required` | Saturdays rule of the *Official hours for arrival and departure* block |
| 2 | `Saturday` / `Sunday` | A.M. Arrival cell of every weekend row |
| 3 | a holiday word (e.g. `Holiday`) | A.M. Arrival cell of declared non-working days |
| 4 | lunch break (`12:00` out, `01:00` in) | A.M. Departure / P.M. Arrival of chosen days |
| 5 | one-off times, any day, any column | e.g. `08:11` / `05:29` on a specific date |
| 6 | notes, upright or italic, optionally on a white patch | A.M. Arrival cell, or across Late Hours + Minutes |
| 7 | the employee's name and the In Charge name | header (on its rule), certification block, In Charge line |
| 8 | the missing In Charge rule on the right-hand copy, and a rule resized to the new name | lower signature area |
| 9 | a **merged block**: several days of the Late / Undertime band fused into one cell, words wrapped to fit | Late Hours + Minutes |
| 10 | the **period** ("December 1-31, 2025"), rewriting the line printed on the sheet | "For the month of" |
| 11 | a **block over the four time columns** (A.M. Arrival → P.M. Departure) for several days, with one centred comment | across the row |

Every mark belongs to exactly one **step**, so the app can show the page after
step 1, after step 2, … and you can watch it fill up.

Everything is printed at the form's own **8.025 pt** (the sheet draws at
`Tf 10.6997` inside a `0.75` page scale), centred on the same column centres the
pre-typed values use, so nothing looks pasted on.

## Save data — resume later

**Save data** (under the Preview button) writes the current fill-up to
`~/Library/Application Support/PSHS Form Studio/drafts/<module>.json` and the app puts it back
the next time you open it: every field, the month grid's manual times, day notes, merged
blocks, and the substitution plan's per-class rows. Each module keeps its own draft, so saving
a DTR never disturbs a half-finished plan.

## Reading a plan back

**Import a plan…** loads a PDF the app made earlier and restores what is on it: dates, reason,
substitute names, and every class row. Two ways in:

* Plans saved from now on carry their fill-up in the PDF's metadata, so the restore is exact.
* Older plans have no metadata, so the rows are rebuilt from the printed table (dates, sections,
  rooms, schedules, names). That is best-effort — with very long cell text a row or two may not
  be reconstructed, and the app says what it read so you can check it.

## File names

Saved PDFs use the module and the period:

| Document | Name |
|---|---|
| Daily Time Record | `DTR_2027_01.pdf` (year_month) |
| Substitution Plan, one day | `WSP_2025_12_17.pdf` |
| Substitution Plan, a range | `WSP_2025_12_15_to_2025_12_19.pdf` |

A repeat of the same name gets ` (2)`, ` (3)` rather than overwriting.

## Module 3 — Application for Leave (CS Form No. 6)

The PSHS copy of CS Form No. 6 (Revised 2020), A4, one page. Fill in:

* **Applicant** — office (CID, FAD or SSD) plus the specific unit, so it prints as
  `CID/English Unit`; last/first/middle name; **position** (default *Special Science Teacher V*);
  **salary** (default `Php 102,603.00`; a typed `₱` is still handled by drawing the bars over a P,
  because the PDF's standard fonts carry no ₱ glyph); date of filing
* **The leave** — type (the 14 printed choices), the 6.B detail line with its specification
  (illness, place, purpose), the inclusive dates, working days, and commutation

The card mirrors the form's own numbering, so it is obvious what to fill: **6.A** leave type,
**6.B** details (only the choices that belong to that leave type, with a specification box only
when the form asks for one), **6.C** first/last day plus the working-day count and the inclusive
dates as they will be printed, **6.D** commutation as two choices.

The 6.B details offered follow the leave type — *Within the Philippines / Abroad* for vacation,
*In Hospital / Out Patient* for sick, the master's / BAR lines for study, monetization / terminal
for Others — and the specification box appears only when it applies. Choosing **Others** opens a
line for the specific leave (default *Wellness Leave*).

Ticks are **drawn check marks**, not letters. **Save these details…** writes the whole fill-up to
a small `.json` file you can keep and **Load details…** later. Inclusive dates and
working days are derived from the From/To dates (weekends skipped). **Section 7** — leave
credits, recommendation, approval — is left for the office, as it should be.

Saved as `LEAVE_yyyy_mm_dd.pdf` (or `LEAVE_a_to_b.pdf` for a range) in its own folder.

## Module 4 — Request for Quotation (PSHS-00-F-PRU-06)

The Goods RFQ. This blank is an **interactive PDF**, so every value is written into the
sheet's own form fields — nothing is typed over a drawing.

* **Head of the letter** — office/campus, address and contact details, quotation number,
  date, delivery days, delivery term, delivery time, payment term
* **The items** — up to 20 rows of item, quantity, unit, description, unit cost. The line
  total is worked out (qty × unit cost) and the grand total is added up
* **Who signs** — purchaser and telefax, then the supplier's name, address, telephone,
  T.I.N. and authorised representative

Saved as `RFQ_yyyy_mm_dd.pdf`.

## Module 5 — Curriculum Feedback (PSHS-00-F-CID-03)

The tool for evaluating a Curriculum Map quarter by quarter, on the landscape sheet.

* **The subject** — campus, subject, grade level
* **Evaluation of the curriculum guide** — the sheet's own twenty criterion rows, grouped
  under their printed headings, each with a box for Quarter 1 to 4. Tick a quarter where the
  map demonstrates the criterion; the cut prints a **check mark in that cell** and nothing in
  the rest

The campus line is filled on both pages, as the sheet repeats it. **Date Accomplished** is
written per quarter, and **Save these details…** keeps the whole fill-up (subject, ticks and
dates) in a small file you can load again next quarter.

Three ways to print: the form with its answers, the blank form (header filled, no marks) to
print once, or **marks only** — a sheet the size of the form carrying just that quarter's
check marks, for putting the already-printed form back through the printer.

## Preview first, then keep

Nothing is written until you approve it. **Preview** builds the PDF and shows it page by
page inside the app, with any warnings underneath. From there:

* **Save this PDF** — files it in the archive
  (`~/Library/Application Support/PSHS Form Studio/generated`).
* **Discard** — throws the draft away; nothing is saved.

**Saved PDFs** in the side panel lists everything kept, newest first, with **Open** (view the
PDF) and **Delete** per file — deleting asks for confirmation and cannot be undone.

The list is per module: the card shows the Daily Time Record files while that module is
active and the Substitution Plan files when you switch, so the two never mix. On disk they
live in separate folders:

```
~/Library/Application Support/PSHS Form Studio/generated/
├── daily-time-record/    Daily Time Record 2026-11.pdf
└── substitution-plan/    Work Substitution Plan 2025-12-17.pdf
```

## Module 2 — Work Substitution Plan

The same app fills a second PSHS form: **PSHS-00-F-HRU-34 Work Substitution Plan** (landscape,
six-row table). Switch documents with the control in the top bar.

You pick the **date(s) you are away**; the rows come from your timetable:

* `schedules/jade.json` — the weekly timetable (class slots, breaks, duties) and the
  section→room map (`12-AB → ASTB 103`, `11-GH → ASTB 206`, …).
* Only `kind: "class"` slots become rows; FLAG RAISING, MORNING BREAK, LUNCH BREAK and
  Consultation Period never do.
* **Two dates per plan.** Six rows per sheet, so 6 meetings fit one sheet; more spill onto a
  second sheet automatically (the app says how many). A Friday produces no rows and says so.
* The sheet gets: reason, date (`Dec 17, 2025`), substitute, grade-section, room, schedule,
  activities, expected output, remarks, the campus line (with its rule redrawn), and the
  `Prepared by` name. **`Accomplished?` stays unticked** for the substitute.
* CLI: `python3 wsp.py -c configs/wsp-example.json -o out.pdf`

### Section 3 — schedule and substitutes for a school year

Set up once per year and reuse it all year:

* **School year** — e.g. `2026-2027` (defaults to the current one, June to March).
* **Weekly schedule** — add a row per class: day, start, end, section. Leave it empty to keep
  the built-in timetable.
* **Possible substitutes** — paste the finder output, one block per session.

**Save for this school year** stores both in
`~/Library/Application Support/PSHS Form Studio/setup/<year>.json`. The class table, the
dropdowns and the printed sheet all follow that year's schedule and pools, so changing the
timetable in June does not disturb last year's plans.

### Substitutes per class

The finder at `substituteLookupUrl` (in `schedules/jade.json`) is behind the PSHS Workspace
login, so the app cannot call it on its own. The flow:

1. **Find a substitute…** opens the finder in your browser (already signed in).
2. Select the teacher, click *Find substitute*, and copy the names it shows.
3. Paste them into **Possible substitutes** in the app — either per section
   (`12-AB: DELA CRUZ, JUAN; SANTOS, MARIA`) or as a plain list that applies to every class.
4. Each class row now has a **dropdown** of those names; pick one per row (or leave the
   single *Substitute teacher* field as the default for rows you don't pick).

Different names per row are kept per row on the sheet; the merged-cell rule only merges the
Substitute column when every row names the same teacher.

#### Making it fully automatic

If the finder script is yours, a JSON mode removes the copy-paste. In the script:

```js
function doGet(e) {
  if (e.parameter.format === 'json') {
    return ContentService
      .createTextOutput(JSON.stringify({ substitutes: { '12-AB': ['DELA CRUZ, JUAN'] } }))
      .setMimeType(ContentService.MimeType.JSON);
  }
  return HtmlService.createHtmlOutputFromFile('Index');   // the page you have now
}
```

Deploy it **Execute as: me · Who has access: Anyone with the link** (or domain-only, if the
call is made from a signed-in browser). Tell me once it answers JSON and I'll wire the button
to fetch and fill the dropdowns automatically.

## As a Mac app

`macapp/build-app.sh` compiles a native window (Swift + WKWebView) around the same
engine and produces `build/PSHS Form Studio.app`:

```sh
cd dtr-app/macapp && ./build-app.sh          # or ./build-app.sh /Applications
```

The window is the page; the app starts `server.py` on a free port as a child process and
kills it on quit. On first launch it creates a private venv with pypdf in
`~/Library/Application Support/PSHS Form Studio`, so the bundle stays signed and replaceable.
`DTR_SUPPORT_DIR=/tmp/x` overrides that location (used by the build test).

## Sharing it

* `./make-share.sh` → `dtr-app-share.zip` for a colleague (keeps your names, drops every PDF).
* `./make-share.sh --public` → the same bundle with the names replaced (for anyone outside
  your office). The signed DTR PDFs are never included.
* The recipient needs **Python 3.9+** and nothing else: `./run.sh` (or double-click
  `Start.command`) builds a private `.venv` and installs pypdf. Verified on the stock macOS
  Python 3.9.6.
* To let the whole office use the copy on *your* Mac while it runs:
  `python3 server.py --host 0.0.0.0` → colleagues open `http://<your-ip>:8765/`
  (no login, so keep it to a trusted network; files never leave the machine).

## Quick start

```sh
cd dtr-app
./run.sh                 # creates .venv on first run, opens http://127.0.0.1:8765
```

Or, if you already have pypdf:

```sh
pip3 install -r requirements.txt
python3 server.py                 # add --no-browser, --port 9000 if you like
```

Then, in the page: drop the blank DTR PDF → fill in the period, the people and the
day rules → **Fill the DTR**. The finished PDF downloads; the source file is never
modified. Nothing is preloaded — the sheet's own printed month is read and checked
against the month you type (see *Guarantees*).

### Command line

```sh
python3 dtrgen.py "blank DTR.pdf" -c my-config.json -o out.pdf
```

### Watching it happen, step by step

```sh
# what will be added, in order, with coordinates
python3 dtrgen.py "blank DTR.pdf" -c my-config.json --explain

# 00-blank.pdf, then 01…08 — each cumulative, so you can flip through them
python3 dtrgen.py "blank DTR.pdf" -c my-config.json --steps ./steps
```

`--explain` prints one block per step:

```
✓ 1. As required — Saturdays line of the official hours  (2)
     "As required"  x=200.2 y=659.2 8.0pt
✓ 2. Saturday / Sunday — A.M. Arrival of weekend rows  (18)
     "Sunday"  x=47.6 y=600.5 8.0pt
     ...
```

**Period.** `period: {"text": "December 1-31, 2025"}` rewrites the "For the month of"
line: the printed month is removed (not covered), the new text is centred on the field and
its rule is redrawn to the new width. Leave it out to keep whatever the sheet says — and
note the month check is skipped when you set it deliberately.

**Merged blocks.** `blocks` fuses a run of days in the Late / Undertime band into one
cell: the row rules and the Hours/Minutes divider inside the block are cleared, the text
wraps to the band width, and anything already printed for those days is *removed* — not
covered — so a note that was duplicated per row (or written into the wrong column) does
not survive.

```jsonc
"blocks": [
  { "from": 10, "to": 11, "text": "SO #2026-09-09-A (DSPC 2026)" },           // Late band
  { "from": 28, "to": 30, "text": "LTO 135 (Test Item Development …)" },      // Late band
  { "from": 3,  "to": 5,  "area": "times",
    "text": "Official Business (S.O. # 2025-12-13)" }                          // all four time columns
]
```

`area: "times"` fuses A.M. Arrival, A.M. Departure, P.M. Arrival and P.M. Departure for those
days into one cell: the three dividers between them and the row rules inside the block are
cleared, the comment is **centred** in the merged area, and any time or note those days
already had is dropped (with a warning naming it). The default area, `late`, keeps the
remark inside the Hours/Minutes band, left-aligned.

In the page, **Download the steps as PDFs (.zip)** does the same: the zip holds
`00-blank.pdf` plus one cumulative PDF per step and a `README.txt` listing them.
Open them in order in Preview to see exactly which marks each step added.

## Files

```
dtr-app/
  dtrgen.py                 engine: plan (calendar + geometry) → PDF bytes
  server.py                 stdlib HTTP server (loopback only)
  ui.html                   the single-page app
  profiles/csc48-letter.json  measured layout of this form (edit to retarget)
  tests/fixtures/nov-2026.json  a complete worked example recipe
  tests/test_engine.py      end-to-end checks (20 assertions)
  run.sh, requirements.txt
```

**Engine contract.** `build_plan(config, geometry)` returns a plan — text
placements, filled rules, which template runs to strip, and warnings — and
`render(bytes, plan)` turns that into a PDF. The plan is data, so it can be
asserted in tests or rendered by another backend later.

## Configuration

`configs/nov-2026.json` is the whole recipe; copy it per month or per person:

`tests/fixtures/nov-2026.json` is a complete worked example (November 2026). A
config looks like:

```jsonc
{
  "year": 2026, "month": 11,
  "people": { "employee": "JADE F. BAMBA", "inCharge": "NELVI ROSARY D. CAJES" },
  "replaceNamesInTemplate": true,          // strip the printed name, then draw the new one
  "saturdaysLine":   { "enabled": true, "text": "As required" },
  "weekendLabels":   { "enabled": true, "saturday": "Saturday", "sunday": "Sunday" },
  "holidays":        { "2": "Holiday", "30": "Holiday" },
  "break":           { "days": [3, 4, 5, 9, 10, ...], "amDeparture": "12:00", "pmArrival": "01:00" },
  "manual":          { "3": { "amArrival": "08:11", "pmDeparture": "05:29" } },
  "notes":           { "16": { "text": "On Sick Leave", "italic": true },
                       "6":  { "text": "Official Travel: NCE Retrieval", "area": "late", "patch": "row" } },
  "skipDays":        []
}
```

* `notes[].area` — omit for the A.M. Arrival cell, `"late"` for the Late Hours + Minutes band.
* `notes[].patch` — `"row"` (default for `late`) clears the whole row height so the divider
  behind the words disappears; `"text"` covers only the glyphs (leaves stubs); `"none"` draws nothing.
* `holidays` accepts `{"2": "Holiday"}` (word per day) or `[2, 30]` (word defaults to
  `Holiday`); in the page you can just type `2 Holiday, 30 Holiday`. It wins over a
  weekend word on the same day; `skipDays` wins over everything.
* Times use the sheet's own 12-hour, zero-padded style — `05:29`, not `5:29 PM`.

## Guarantees

* **The month is checked, not trusted.** The form is month-specific — the period is
  printed on the sheet before any entries exist. The app reads that printed text and
  warns when it differs from the run ("the form prints 2026 SEPTEMBER, but this run is
  2026 OCTOBER — the weekend words would fall on the wrong days"). A scan with no text
  layer also warns.

* **Non-destructive** — a new PDF is produced; the source is untouched.
* **No text ever overflows a cell** — every string is measured with Helvetica metrics and
  shrunk to the largest size that fits, and the warnings tell you when that happened.
* **No stale names** — the printed name runs (and their rules) are removed from the
  template's content stream, so `extract_text()` on the output returns the new name only.
* **Reproducible** — the delivered November 2026 file is reproduced bit-for-bit at the
  raster level (identical 200 dpi render hash) from the blank form plus this config; the
  test suite re-asserts all 114 marks against that reviewed PDF.

## Limits

* Geometry is calibrated for **this** form (`profiles/csc48-letter.json`). A different
  agency form, or a 31-day layout, needs new numbers — the profile is the only place to
  change, and the engine warns when a month has more days than the form has rows.
* Overlay can add and cover, it cannot delete: anything printed on the template that must
  disappear (the name) is removed by rewriting the content stream, which only works for
  runs we can identify by their position.
* Scanned/raster DTRs work for printing, but the output keeps the image underneath.
* The same engine exists as an **Apps Script** version in `../dtr-appscript/` (PDFApp +
  pdf-lib, Drive in/out, batch queue) — see `../DTR_AppScript_Workflow.md` for that design
  and the reasoning behind each number used here.

## Tests

```sh
cd dtr-app
./run.sh --no-browser &           # one time, to build .venv with pypdf
./.venv/bin/python tests/test_engine.py
```

* the November 2026 plan is checked against `../Jade Bamba (1) - updated.pdf`: all 114
  marks must exist at the same coordinates (this needs no blank form);
* a full run on whatever blank DTR is on this machine — month detection, the printed
  name being replaced, weekend words landing on that month's real weekends, and the
  month-mismatch warning firing when it should;
* the HTTP endpoints: `/generate`, `/steps` (zip contents), the UI, and the rejection
  path for a non-PDF upload;
* the CLI, including `--steps`.

## On Windows 11

The app is a local web page served by the Python engine, so it runs on Windows without
changes — only the launcher differs.

1. Install **Python 3.9 or newer** from python.org and tick *Add python.exe to PATH*.
2. Copy this folder to the PC (for example `C:\PSHS Form Studio`).
3. Double-click **windows\Start PSHS Form Studio.bat**.
   The first run creates `.venv` and installs the two libraries; it then opens the app in
   your default browser.

Everything else works the same: preview, Save data, drafts, saved PDFs, the Schedule and
substitutes setup, and the A4 output.

### A single .exe (no Python on the target PC)

On any Windows machine with Python, run **windows\Build an EXE.bat**. It produces
`dist\PSHSFormStudio.exe`, which your colleagues can double-click with nothing installed.
Build it once and copy that one file.

### What differs from the Mac build

| | macOS | Windows |
|---|---|---|
| App window | native window (WKWebView) | your browser (Edge, Chrome, Firefox) |
| Saving a PDF | Save panel | normal browser download |
| Opening a saved PDF | in Preview | in the browser tab |
| Preview images | sips, or PyMuPDF | PyMuPDF, else the browser's PDF viewer |

Saved files and drafts live in `%APPDATA%\PSHS Form Studio\` on Windows
(`~/Library/Application Support/PSHS Form Studio` on macOS).

### Building the .exe automatically (GitHub Actions)

The repository includes `.github/workflows/build-windows.yml`. It runs the tests on Linux and
then builds `PSHSFormStudio.exe` on a real Windows runner — so you never need a Windows PC.

1. Create a repository on GitHub and push this project.
2. Open **Actions → Build PSHS Form Studio for Windows → Run workflow**.
3. When it finishes, the exe is under **Artifacts → PSHSFormStudio-windows**.

Pushing a tag (`git tag v1.0 && git push --tags`) also attaches the exe to a GitHub Release,
so colleagues can download it from a plain link.

The workflow looks for the app either at the repository root or in a `dtr-app/` subfolder,
so either layout works.
