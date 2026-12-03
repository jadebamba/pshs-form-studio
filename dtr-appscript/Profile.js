/**
 * Profile.js — "calibration" for one DTR template.
 *
 * A profile is the ONLY thing that ties the app to a specific PDF layout.
 * All numbers are PDF points with a bottom-left origin (the same numbers a
 * PDF viewer shows, and the same numbers pdf-lib / PDFApp.embedObjects use).
 *
 * This profile was measured from "Jade Bamba (1).pdf" (CSC Form No. 48,
 * Letter 612x792, two identical form copies side by side on page 1).
 *
 * To support another layout: measure 4 x-values and 3 y-values per form copy
 * (see "Calibrating a new template" in DTR_AppScript_Workflow.md).
 */

var DEFAULT_PROFILE = {
  id: 'csc48-nov-letter-2up',
  rows: 30,              // day rows available on the form
  style: {
    // pdf-lib STANDARD fonts, no embedding needed. NB PDFApp looks these up as
    // enum KEYS, so the oblique face is 'HelveticaOblique', not
    // 'Helvetica-Oblique' (that string would resolve to undefined).
    fontFamily: 'Helvetica',
    italicFont: 'HelveticaOblique',
    // The form's own text is "Tf 10.6997" drawn inside a "0.75 ... cm" page
    // scale, so it lands at 8.025 pt on paper. Matching that number keeps the
    // added words indistinguishable from the pre-typed values.
    baseSize: 8.025,
    labelMaxSize: 8.025,       // Saturday / Sunday / Holiday
    valueMaxSize: 8.025,       // "As required" on the Saturdays rule
    timeSize: 8.025,           // 12:00 / 01:00
    cellPadX: 2.06,            // left inset inside the A.M. Arrival cell
    valuePadX: 0.72            // left inset from the Saturdays rule start
  },
  instances: [
    // left-hand form copy
    {
      page: 1,
      amArrivalX: 45.54,        // left border of the A.M. Arrival column
      amArrivalWidth: 39.96,    // 45.54 .. 85.50
      saturdaysRuleX: 199.44,   // start of the blank rule after "Saturdays"
      saturdaysRuleWidth: 89.16,// 199.44 .. 288.60
      day1BaselineY: 600.48,    // baseline of the day "1" numeral
      rowStep: 12.96,           // distance between two day baselines
      saturdaysRuleBaselineY: 659.20, // baseline that sits on the rule
      lateBand: { x: 207.54, width: 80.64 }, // Late Hours + Late Minutes
      // Name slots. These assume the template has had the printed "Jade Bamba"
      // runs (and its 45 pt underline) removed — see "Template surgery" in the
      // workflow doc. The app draws the new names on the blank template.
      names: {
        header:    { cx: 154.04, baseline: 713.28 },
        signature: { cx: 152.99, baseline: 130.08 },
        underline: { y: 712.44, thickness: 0.6, overhang: 1.2 },
        inCharge:  { cx: 153.00, baseline: 65.28 },
        inChargeRule: { x: 18.72, width: 269.88, y: 61.68, thickness: 0.72, draw: true }
      },
      columns: {                      // centre + width of each time column
        amArrival:   { cx: 65.52,  width: 39.96 },
        amDeparture: { cx: 105.93, width: 40.86 },
        pmArrival:   { cx: 146.61, width: 40.50 },
        pmDeparture: { cx: 187.20, width: 40.68 }
      }
    },
    // right-hand form copy
    {
      page: 1,
      amArrivalX: 350.10,
      amArrivalWidth: 40.68,    // 350.10 .. 390.78
      saturdaysRuleX: 506.16,
      saturdaysRuleWidth: 88.56,// 506.16 .. 594.72
      day1BaselineY: 600.48,
      rowStep: 12.96,
      saturdaysRuleBaselineY: 659.20,
      lateBand: { x: 512.10, width: 81.90 },
      names: {
        header:    { cx: 460.04, baseline: 713.28 },
        signature: { cx: 458.99, baseline: 130.08 },
        underline: { y: 712.44, thickness: 0.6, overhang: 1.2 },
        inCharge:  { cx: 459.00, baseline: 65.28 },
        // the source form is missing this rule on its right-hand copy
        inChargeRule: { x: 324.60, width: 270.12, y: 61.68, thickness: 0.72, draw: true }
      },
      columns: {
        amArrival:   { cx: 370.44, width: 40.68 },
        amDeparture: { cx: 411.30, width: 41.04 },
        pmArrival:   { cx: 452.07, width: 40.50 },
        pmDeparture: { cx: 492.21, width: 39.78 }
      }
    }
  ]
};

var DEFAULT_OPTIONS = {
  weekendLabels: true,        // write "Saturday" / "Sunday" in A.M. Arrival
  saturdaysAsRequired: true,  // write "As required" on the Saturdays rule
  saturdayRowsAsRequired: false, // ALSO write "As required" in each Saturday row
  saturdayText: 'Saturday',
  sundayText: 'Sunday',
  asRequiredText: 'As required',
  holidayLabels: true,        // write the holiday word in A.M. Arrival as well
  holidays: {},               // {2:'Holiday', 30:'Holiday'} or [2, 30]
  holidayText: 'Holiday',     // default label for a bare day number
  // Lunch break: a pair of times stamped on selected working days.
  // Example: { days: [3,4,5], amDeparture: '12:00', pmArrival: '01:00' }
  breaks: null,
  // Times supplied row by row, for anything the batch rules do not cover.
  // { 3: {amArrival: '08:11', pmDeparture: '05:29'}, 6: {pmArrival: '01:00'} }
  manual: null,
  // Explicit note, in the A.M. Arrival cell by default or across the Late
  // Hours + Minutes band with area:'late'.
  // { 16: {text: 'On Sick Leave', italic: true},
  //   6: {text: 'Official Travel: NCE Retrieval', area: 'late'} }
  labels: null,
  // Printed names: { employee: 'JADE F. BAMBA', inCharge: 'NELVI ROSARY D. CAJES' }
  names: null,
  nameSize: 8.025,
  // names are upright: regular for the header, bold for the two signature lines
  nameFonts: { upright: 'Helvetica', bold: 'HelveticaBold' },
  skipDays: [],               // day numbers to leave untouched (e.g. worked weekdays)
  uppercase: false
};
