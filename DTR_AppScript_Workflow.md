# DTR Weekend Stamper — Apps Script workflow

**Goal:** reproduce, inside Google Apps Script, the edit that was applied by hand to
`Jade Bamba (1).pdf`:

1. `As required` written on the **Saturdays** blank of the *Official hours for arrival
   and departure* block.
2. `Saturday` / `Sunday` written, left-aligned, in the **A.M. Arrival** cell of every
   weekend row of the form (both form copies on the page).
3. `Holiday` written the same way on declared non-working days (in this file: **Nov 2**,
   All Souls' Day, and **Nov 30**, Bonifacio Day).
4. `12:00` in **A.M. Departure** and `01:00` in **P.M. Arrival** for 17 working days
   (Nov 3, 4, 5, 9-13, 17-20, 23-27), centred in their columns. Nov 16 is deliberately
   excluded — sick leave, so that row carries no times at all.
5. Row-by-row times for the rows the rules above do not cover — Nov 3 `08:11` / `05:29`,
   Nov 4 `06:59` / `04:51`, Nov 6 `01:00` / `05:00` (A.M. Arrival / P.M. Departure, and
   the P.M. Arrival for Nov 6).
6. An **italic** note in the A.M. Arrival cell of Nov 16: `On Sick Leave` (that row carries
   no times at all).
7. A remark across the **Late Hours + Late Minutes** band of Nov 6:
   `Official Travel: NCE Retrieval`, on a **white patch** so the Hours/Minutes divider
   no longer cuts through the phrase.
8. The employee name replaced everywhere it is printed — `Jade Bamba` → `JADE F. BAMBA`
   (header, with its field rule resized, and above the certification signature).
9. `NELVI ROSARY D. CAJES` printed on the **In Charge** line of both copies.

**Short answer: yes, it is possible — entirely inside Apps Script, no server needed.**
The only non-obvious part is that Apps Script has no PDF API of its own, so PDF editing
must be delegated to a JavaScript library that runs in the V8 runtime (`pdf-lib`, usually
through the [PDFApp](https://github.com/tanaikech/PDFApp) wrapper).

---

## 1. Requirements (what "the same" means)

| ID | Requirement | Verified by |
|----|-------------|-------------|
| R1 | Read a DTR PDF from Drive, leave it untouched | output is a **new** file |
| R2 | Compute all Saturdays/Sundays of the form's month | `test/planner.test.js` |
| R3 | Write the weekday word in the A.M. Arrival cell, left-aligned, sized to fit | geometry assertions |
| R4 | Write `As required` on the Saturdays rule of the official-hours header | geometry assertions |
| R5 | Apply to **every** form copy on the page (this template has two) | profile `instances[]` |
| R2b | Write `Holiday` on declared holidays, same cell/style as the weekend words | `options.holidays` |
| R2c | A holiday that falls on a Saturday must be stamped **once**, not twice | holiday precedence in `buildPlan()` |
| R2d | Stamp a lunch break (`12:00` A.M. Departure, `01:00` P.M. Arrival) on selected working days | `options.breaks` |
| R2e | Match the form's own type size and column centring exactly | `style.baseSize` = 8.025 |
| R2f | Accept any single time for any day/column the batch rules miss | `options.manual` |
| R2g | Notes in the A.M. Arrival cell (`area:'amArrival'`) or across the Late band (`area:'late'`), auto-shrunk to fit, italic optional | `options.labels` |
| R3b | Printed names (employee + In Charge) come from data, not the template | `options.names` |
| R6 | Never overflow a cell border, never collide with an existing time entry | `fitSize()` + `skipDays` |
| R7 | Be repeatable / auditable | log row per run in a Sheet |

---

## 2. The one real constraint

Apps Script cannot do three things that a naive plan assumes:

| Assumption | Reality | Workaround |
|---|---|---|
| "Open the PDF and edit text" | A PDF has no editable text objects; a page is a drawing program | **Overlay**: append new text at absolute coordinates (what the manual edit did) |
| "Read the PDF to find the month / row layout" | GAS has no PDF text extraction | Pass month as a parameter, or OCR via Drive (`ocr:true` → Google Doc → read text) |
| "Use the form's own font" | The PDF's fonts are *subsets* that contain only the glyphs already used (`Saturday`/`Sunday` are missing) | Use a **standard-14** font (Helvetica); nothing to embed, viewers always have it |

Consequence to accept up front: **overlay cannot erase.** If a Saturday already has a
time entry, stamping `Saturday` there produces two overlapping texts. That is why the
planner has `skipDays` and why the batch mode should read entries from a Sheet (see §8).

---

## 3. Architecture

```
 Drive PDF ──► fillDtr(fileId, year, month, options)
                    │
                    ├─ getProfile_()              profile = layout calibration (§5)
                    ├─ buildPlan(profile, …)      calendar + coordinates  (pure, testable)
                    │      └─ placements[]  {page,text,x,y,size}
                    ├─ stampPlanOnPdf(blob, plan) pdf-lib appends draw ops to the page
                    └─ Drive createFile + log row
                               │
                               ▼
                    "<name> - DTR 2026-11.pdf"
```

| File | Role | Google APIs |
|---|---|---|
| `Profile.js` | calibration constants only | none |
| `DtrPlanner.js` | calendar + geometry + font fitting (pure functions) | none |
| `PdfOverlay.js` | turns placements into PDF drawing ops | PDFApp / pdf-lib |
| `Code.js` | Drive I/O, queue, web app, profile storage | DriveApp, Properties, SpreadsheetApp |
| `Ui.html` | one-screen web app | — |
| `test/planner.test.js` | Node test for the pure layer | — |

Separation matters: **everything that can be wrong silently (dates, coordinates, font
size) lives in the testable half**, and the half that touches Google services stays thin.

---

## 4. The algorithm, step by step

```
1. resolve template profile      → which x/y anchors, how many rows, how many copies
2. resolve month                 → (year, month) from UI / Sheet row / OCR
3. special days                  → weekdayOf() on Date.UTC (Sun=0..Sat=6)
                                   + declared holidays, which outrank a weekend name
                                   + optional break days (times only, no label)
4. row baseline                  → y = day1BaselineY − rowStep × (day − 1)
5. font size                     → largest size ≤ maxSize whose width fits the cell
6. emit placements               → per form copy: 1 header value + N day labels
7. stamp + save + log            → pdf-lib drawText, new Drive file, audit row
```

Steps 3–6 are `buildPlan()`; it returns a plain array, so the same plan can be printed
(`previewPlan()`), unit-tested, or rendered by a different backend later.

---

## 5. Geometry model (measured from this PDF)

Units are **PDF points, origin bottom-left** — the same numbers pdf-lib uses, and the
same numbers a viewer shows in its measure tool. The page is US Letter, 612 × 792.

| Anchor | Left copy | Right copy | Meaning |
|---|---|---|---|
| `amArrivalX` | 45.54 | 350.10 | left border of the A.M. Arrival column |
| `amArrivalWidth` | 39.96 | 40.68 | usable column width |
| `saturdaysRuleX` | 199.44 | 506.16 | start of the blank rule after "Saturdays" |
| `saturdaysRuleWidth` | 89.16 | 88.56 | rule length |
| `lateBand` | 207.54 + 80.64 wide | 512.10 + 81.90 wide | Late Hours .. Late Minutes |
| `names.header` | cx 154.04, baseline 713.28 | cx 460.04, baseline 713.28 | name under the title |
| `names.signature` | cx 152.99, baseline 130.08 | cx 458.99, baseline 130.08 | name above the certify rule |
| `names.underline` | y 712.44, 0.6 thick | y 712.44, 0.6 thick | the rule the name sits on |
| `names.inCharge` | cx 153.00, baseline 65.28 | cx 459.00, baseline 65.28 | In Charge name |
| `names.inChargeRule` | 18.72 + 269.88 wide @ 61.68 | 324.60 + 270.12 wide @ 61.68 | `draw: true` only on the right |
| `amDepartureCx` | 105.93 | 411.30 | centre of the A.M. Departure column |
| `pmArrivalCx` | 146.61 | 452.07 | centre of the P.M. Arrival column |
| `day1BaselineY` | 600.48 | 600.48 | baseline of the day "1" numeral |
| `rowStep` | 12.96 | 12.96 | vertical distance between rows |
| `saturdaysRuleBaselineY` | 659.20 | 659.20 | baseline that sits on that rule |

Resulting placements for **November 2026** (108 text objects = 2 copies × 54: 9 weekend +
2 holiday + 1 `As required` + 34 break times + 6 manual times + 1 italic note +
1 Late-band remark):

> **Type size trap.** The form's content stream draws at `Tf 10.6997` inside a
> `0.75 0 0 -0.75 0 792 cm` page scale, so on paper its text is **8.025 pt**. Reading
> only the `Tf` size and using 10.7 pt produces text a third too large next to the
> pre-typed values — which is exactly what a first render showed. Everything added here
> uses 8.025 pt.

* `As required` → (200.16, 659.20) and (506.88, 659.20), Helvetica **8.025 pt**, matching
  the `8:00 AM - 5:00 PM` above it; it sits inside the 10.8 pt gap between the rules
* weekend labels → x = 47.60 / 352.16, y = 600.48 − 12.96 · (day − 1), **8.025 pt**
  (`Saturday` is 32.1 pt wide inside a 39.96 pt cell, so it fits at the form's own size
  with no shrinking)
* `Holiday` → same anchors and size: day 2 at y = 587.52, day 30 at y = 224.64
* break times → centred: `12:00` at x = 95.89 / 401.26, `01:00` at x = 136.57 / 442.03,
  y = 600.48 − 12.96 · (day − 1). These line up with the pre-typed `12:00` on day 6
  (96.12) to within 0.25 pt.
* row-level times → same centring rule, from the four column centres
  (65.52/370.44, 105.93/411.30, 146.61/452.07, 187.20/492.21)
* `JADE F. BAMBA` → **upright**, 60.2 pt wide: regular weight in the header (on its
  resized rule) and bold above the certification rule; both centred on the original
  name's centre, so they sit where the printed name sat
* `NELVI ROSARY D. CAJES` → **upright bold**, 99.4 pt wide, centred at 153.00 / 459.00,
  baseline 65.28 (3.6 pt above the rule, same offset as the certification signature)
* Nothing that carries a name is italic — only the form's own labels (`In Charge`,
  `Official hours for …`) and the `On Sick Leave` note are oblique, as intended
* `Official Travel: NCE Retrieval` → x = 209.60 / 514.16, y = 535.68 (day 6),
  **5.8 / 5.9 pt**, with a white patch at (208.80, 531.94) sized 77.01 × 12.76 pt.
  The patch spans the full 12.96 pt row height, not just the glyph box: a glyph-height
  patch leaves two 2–3 pt stubs of the divider above and below the words, which read as
  rendering artifacts. Cleared over the full row, the divider simply stops at the row
  rules, so the remark reads as one merged cell. The phrase is 104.3 pt at 8.025 pt against an 80.64 pt band. Two lines
  were tried **and rejected**: each line is then ~37 pt wide and runs into the divider at
  x = 246.96, which reads as clipped text. On one line that divider falls exactly between
  the label and the value, so the remark reads as `Official Travel:` | `NCE Retrieval`.
* `On Sick Leave` → x = 47.60 / 352.16, y = 406.08 (day 16), **Helvetica-Oblique 5.5 pt**.
  The phrase is 52.2 pt wide at the form's 8.025 pt, but the A.M. Arrival cell is only
  39.96 pt, so it is shrunk to the largest size that fits (5.5 pt, 35.8 pt wide). At 8 pt
  it would have run over the A.M. Departure rule.

### Calibrating a new template

Open the blank form in any viewer and read off, per form copy: the two column borders of
A.M. Arrival, the start/end of the Saturdays rule, the baseline of day 1, and the row
pitch. Six numbers per copy — then add one object to `DEFAULT_PROFILE.instances`.
(For a vector PDF the numbers can also be extracted programmatically; the extraction used
for this profile is the same technique as the Python reference script.)

---

## 6. Code

Install the PDFApp library in the script project: **Libraries → Add a library →**
`1Xmtr5XXEakVql7N6FqwdCNdpdijsJOxgqH173JSB0UOwdb0GJYJbnJLk`, identifier `PDFApp`,
version *latest*. It requires the `drive` + `script.external_request` scopes, which are
already in `appsscript.json`.

Planner (excerpt):

```js
var plan = buildPlan(getProfile_(), 2026, 11, {
  weekendLabels: true,
  saturdaysAsRequired: true,
  holidays: [2, 30],                // or {2:'Holiday', 30:'Holiday'} for custom words
  breaks: {                         // optional lunch-break stamping
    days: [3, 4, 5, 9, 10, 11, 12, 13, 16, 17, 18, 19, 20, 23, 24, 25, 26, 27],
    amDeparture: '12:00', pmArrival: '01:00'
  },
  manual: {                         // anything the rules above do not cover
    3: { amArrival: '08:11', pmDeparture: '05:29' },
    4: { amArrival: '06:59', pmDeparture: '04:51' },
    6: { pmArrival: '01:00', pmDeparture: '05:00' }
  },
  names: {                          // printed once per template, then stamped
    employee: 'JADE F. BAMBA',      // header regular, signature bold — both upright
    inCharge: 'NELVI ROSARY D. CAJES'
  },
  labels: {                         // notes: A.M. Arrival cell, or the Late band
    16: { text: 'On Sick Leave', italic: true },
    6:  { text: 'Official Travel: NCE Retrieval', area: 'late', patch: 'row' }
  }
});
// plan.placements -> [{page:1, role:'asRequired', text:'As required', x:200.16, y:659.2, size:9}, …]
// plan.summary    -> {saturdays:[7,14,21,28], sundays:[1,8,15,22,29],
//                     holidays:[2,30], breakDays:[3,4,5,…],
//                     manualDays:[3,4,6], placements:108, …}
```

Stamping:

```js
function stampPlanOnPdf(pdfBlob, plan, family) {
  var object = placementsToEmbedObject(plan.placements, family || 'Helvetica');
  return PDFApp.setPDFBlob(pdfBlob).embedObjects(object);   // Promise<Blob>
}
```

> **Drawing a white patch.** pdf-lib can, PDFApp cannot: `embedObjects` only draws text
> and images. So any placement carrying a `patch` rectangle is rendered by
> `stampWithPdfLib_()` — which needs the pdf-lib UMD pasted into the project (or a white
> PNG placed over the rule via `embedObjects`'s `imageFileId`). Without one of those, the
> patch is skipped with a warning and the note still prints.

> **Font-name gotcha.** PDFApp looks standard fonts up by pdf-lib enum *key*, so the
> oblique face must be `'HelveticaOblique'` — `'Helvetica-Oblique'` resolves to
> `undefined` and the call fails. The prefilled fonts in a DTR cannot be reused for new
> text either: they are subsets that only contain the glyphs already drawn.

Font fitting (the guard that keeps text inside the cell):

```js
function fitSize(text, maxWidth, maxSize) {
  var perUnit = textWidthAtSize(text, 1);          // Helvetica AFM widths
  var fitted  = Math.floor((maxWidth / perUnit) * 10) / 10;
  return Math.min(maxSize, Math.max(4, fitted));
}
```

Call it:

```js
fillDtr('1AbC…fileId', 2026, 11, { skipDays: [14] })
  .then(function (r) { console.log(r.url, r.summary); });
```

`test/planner.test.js` passes and asserts the exact figures above, i.e. the JS planner
reproduces the coordinates of the already-verified manual edit (including the patch
rectangle behind the Nov 6 remark):

```
$ node dtr-appscript/test/planner.test.js
all planner tests passed
```

---

## 7. Decisions only you can make

| # | Question | Current default | Change in |
|---|---|---|---|
| D1 | Does `As required` belong on the **Saturdays rule** in the header, or in **each Saturday row**? | header rule | `options.saturdaysAsRequired` / `options.saturdayRowsAsRequired` |
| D2 | Which month is "this month" — the form's printed month, or the calendar month? | the month you pass in | caller |
| D3 | If someone worked a Saturday, skip it? | yes, via `skipDays` | options / Sheet column |
| D4 | File naming and destination folder | `<name> - DTR YYYY-MM.pdf` beside source | `Code.js` `CONFIG` / `outName` |
| D5 | Is a copy beside the original acceptable, or must the original be replaced in place? | new copy | `DriveApp` `file.setContent(blob)` variant |
| D9 | How should non-worked weekdays be marked (sick leave, vacation, holiday)? | Nov 16 gets an italic `On Sick Leave`, auto-shrunk to the cell | `options.labels`; any row can take a note, and the same size rule applies |
| D8 | Where do one-off times come from? | `options.manual` / a `manual` JSON column in the queue sheet | `manual`; long term the entries should come from the time data itself |
| D7 | Which days get the lunch break, and are the times always 12:00 / 01:00? | the 18 listed days; both are options | `options.breaks`; a `breaks` sheet column could carry `3,4,5` |
| D6 | Where does the holiday list come from? | typed in the UI, or a `holidays` column in the queue sheet (e.g. `2,30`) | `parseDays_()`; a yearly proclamation list could be a small `HOLIDAYS` table keyed by year |

---

## 8. Batch mode and idempotency

Apps Script has no way to ask a PDF "does this page already contain `Sunday`?".
Three practical answers, in increasing order of robustness:

1. **Queue sheet** (`fillFromSheet()`): one row per DTR — `fileId | year | month | status | output
   | skipDays | holidays | breaks | amDeparture | pmArrival`.
   Status `DONE` rows are skipped, so re-running the job is safe. This is the recommended
   production mode and is already implemented.
2. **Skip list**: a `skipDays` column for weekends that were actually worked.
3. **Source-of-truth mode** (the real fix): keep the time entries in a Sheet and *generate*
   the DTR PDF from the blank form + entries, stamping weekends only where no entry exists.
   Overlay stamping then becomes one step of a pipeline instead of an edit of a finished file.

---

## 9. Limits and when to outgrow Apps Script

| Limit | Impact | Mitigation |
|---|---|---|
| 6-minute execution cap | a few dozen PDFs per run | `maxRunsPerExecution`, time-driven trigger every 5–15 min; if a trigger seems to end early, set it to 1 (one row per run) — the `status` column makes that safe |
| No PDF text extraction | month/layout must be supplied | parameter, Sheet column, or Drive OCR (`Drive.Files.insert(..., {ocr:true})` → Doc → parse `2026 NOVEMBER`) |
| Scanned/raster DTRs | overlay text still works visually, but the page is an image | same approach, or render to image and draw pixels |
| Form variants (31-day months, different agencies) | row count/anchors differ | one profile per template; planner already warns "month has 31 days but form has 30 rows" |
| Truly deleting/moving existing text | not possible with overlay | move to a Cloud Run service that rewrites the content stream (the Python reference did append-only too) |

> **Template surgery (needed for the names).** The source form has `Jade Bamba` printed
> twice per copy, plus a 45 pt stroked rule under the header name that is *exactly* the
> old name's width. An overlay cannot remove either, so this script deletes those runs
> from the template content stream (matched on their text matrix) and redraws the name and
> its rule. Result: the old name is gone from the text layer — `extract_text()` returns
> zero occurrences of `Jade Bamba`. Do this **once**, store the cleaned blank form as the
> app's template, and let the app draw only the new names. If you must stamp the original
> form instead, you are limited to a white patch over the old name (the text stays
> extractable) and a redrawn rule on top.
>
> The same pass revealed another defect: the **right-hand copy has no In Charge rule** at
> all. The script draws the missing rule (324.60 + 270.12 wide at y 61.68, 0.72 thick) so
> both copies match.

> **Deleting is free, erasing is not.** Nov 16's `12:00` / `01:00` had to disappear after
> the fact: because the app always re-stamps the *blank* form from a rule list, "delete"
> is just "remove day 16 from the list and re-run". If the app instead edited an
> already-filled PDF, removing a value would be impossible with an overlay.

If you later need form fields, signatures, or redaction, the same `plan` object can be
handed to a Cloud Run endpoint running the Python `pypdf` reference script — Apps Script
only orchestrates (`UrlFetchApp.fetch`), and the code above barely changes.

---

## 10. Acceptance checklist

- [ ] `node dtr-appscript/test/planner.test.js` → *all planner tests passed*
- [ ] `previewPlan(2026, 11)` prints 20 placements, 24 with `holidays: [2, 30]`, 92 with
      `breaks`, 104 with `breaks` + `manual`, 108 with the two notes added
- [ ] run on the real file; open the output and check: `As required` sits **between** the
      two header rules (not struck through), `Saturday`/`Sunday` sit on the day baselines,
      left edge ~2 pt inside the A.M. Arrival border, right edge clear of the border
- [ ] run twice → two files, no visual doubling (or status guard prevents the second run)
- [ ] month with 31 days → warning raised, no crash
- [ ] a worked Saturday in `skipDays` → that row untouched
- [ ] `Holiday` appears on Nov 2 and Nov 30 only, aligned with the day numeral baseline
- [ ] a holiday declared on a Saturday → one label (`Holiday`), not two overlapping
- [ ] `12:00` / `01:00` on the 18 days sit centred in their columns and are the same
      size as the pre-typed `12:00` on Nov 6 (compare the two side by side)
- [ ] no break time is duplicated on day 6 (its `12:00` was pre-typed) and no time appears
      on weekends or holidays
- [ ] an audit pass finds no working row with an empty A.M. Arrival or P.M. Departure
      (the parser in §8 can do this: map each text run to a day row + column, then list gaps)
- [ ] Nov 16 shows `On Sick Leave` in italics inside the A.M. Arrival cell, clear of the
      rules on both sides, and carries no times
- [ ] Nov 6's remark sits on a white patch: the Late Hours/Minutes divider is gone for that
      row and resumes on the rows above and below, with no stub ends
- [ ] `JADE F. BAMBA` appears in the header (on a rule that spans the whole name) and above
      the certification rule, both **upright**; `extract_text()` finds no `Jade Bamba`
- [ ] no name is italic (the slant check: names vertical, `In Charge` label still oblique)
- [ ] `NELVI ROSARY D. CAJES` sits above an In Charge rule on **both** copies

---

## 11. Deployment

```bash
npm i -g @google/clasp
clasp login
clasp create --type webapp --title "DTR stamper" --rootDir dtr-appscript
clasp push
```

Then in the editor: **Libraries → add PDFApp**, **Deploy → New deployment → Web app**.

---

## 12. Suggested build order

| Milestone | Scope | Effort |
|---|---|---|
| M1 | `Profile.js` + `DtrPlanner.js` + tests (no Google APIs) | ~1 h, done (holidays + breaks included) |
| M2 | `fillDtr()` with PDFApp on one file, run from the editor | ~1 h |
| M3 | Web app UI + logging | ~2 h |
| M4 | Sheet queue + time trigger | ~2 h |
| M5 (optional) | OCR month detection, entries-as-data generation | ~1 day |

---

*Reference artefacts in this workspace: the verified manual output
`Jade Bamba (1) - updated.pdf` (weekend words + `As required` + Nov 2/30 holidays), the
Python script that produced it (`fill_dtr.py`, kept as
the ground truth for the coordinates), and the Apps Script sources in `dtr-appscript/`.*
