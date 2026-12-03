/**
 * Code.js — orchestration: Drive input/output, profile storage, UI, batch queue.
 *
 * Happy path (one DTR):
 *   1. buildPlan(profile, year, month, options)        -> placements
 *   2. DriveApp.getFileById(id).getBlob()              -> source PDF
 *   3. stampPlanOnPdf(blob, plan)                      -> stamped PDF
 *   4. folder.createFile(newBlob) + optional log row
 */

var CONFIG = {
  outputFolderId: '',   // '' = place the copy next to the source file
  logSheetId: '',       // optional: spreadsheet id used by fillFromSheet()
  logTab: 'Queue',
  maxRunsPerExecution: 8, // stay well inside the 6-minute execution limit
  timeZone: 'Asia/Manila'
};

/* ------------------------------------------------------------------ *
 * Entry point 1 — call from the editor / triggers / another script
 * ------------------------------------------------------------------ */

/**
 * @param {string} fileId   Drive file id (or full Drive URL) of the DTR PDF
 * @param {number} year     e.g. 2026
 * @param {number} month    1..12
 * @param {Object} options  overrides for DEFAULT_OPTIONS
 * @return {Promise<Object>} {fileId, url, summary, warnings}
 */
async function fillDtr(fileId, year, month, options) {
  var id = extractFileId_(fileId);
  var profile = getProfile_();
  var plan = buildPlan(profile, year, month, options || {});
  plan.warnings.forEach(function (w) { console.warn(w); });

  var src = DriveApp.getFileById(id);
  var target = CONFIG.outputFolderId
    ? DriveApp.getFolderById(CONFIG.outputFolderId)
    : firstParent_(src);
  var outName = baseName_(src.getName()) + ' - DTR ' +
                year + '-' + pad2_(month) + '.pdf';

  var start = Date.now();
  var newBlob = await stampPlanOnPdf(src.getBlob(), plan, profile.style.fontFamily,
                                     profile.style.italicFont);
  var file = target.createFile(newBlob.setName(outName));
  var result = {
    fileId: file.getId(),
    url: file.getUrl(),
    summary: plan.summary,
    warnings: plan.warnings,
    ms: Date.now() - start
  };
  logRun_(id, year, month, file, result);
  return result;
}

/** Dry run: returns the placement table without touching Drive. */
function previewPlan(year, month, options) {
  var plan = buildPlan(getProfile_(), year, month, options || {});
  return plan.placements.map(function (p) {
    return [p.page, p.role, p.day || '', JSON.stringify(p.text),
            p.x.toFixed(2), p.y.toFixed(2), p.size.toFixed(1)].join('\t');
  }).join('\n');
}

/* ------------------------------------------------------------------ *
 * Entry point 2 — batch from a Sheet (fileId | year | month | status)
 * ------------------------------------------------------------------ */

async function fillFromSheet() {
  if (!CONFIG.logSheetId) throw new Error('Set CONFIG.logSheetId first');
  var sh = SpreadsheetApp.openById(CONFIG.logSheetId)
                          .getSheetByName(CONFIG.logTab);
  var values = sh.getDataRange().getValues();
  var header = values.shift();
  var col = headerIndex_(header);

  var done = 0;
  for (var i = 0; i < values.length && done < CONFIG.maxRunsPerExecution; i++) {
    var row = values[i];
    var rowNo = i + 2;
    if (String(row[col.status] || '').toUpperCase() === 'DONE') continue;
    if (!row[col.fileId]) continue;

    try {
      sh.getRange(rowNo, col.status + 1).setValue('RUNNING');
      var res = await fillDtr(row[col.fileId], row[col.year], row[col.month],
                              optionsFromRow_(row, col));
      sh.getRange(rowNo, col.status + 1).setValue('DONE');
      if (col.output) sh.getRange(rowNo, col.output + 1).setValue(res.url);
      done++;
    } catch (e) {
      sh.getRange(rowNo, col.status + 1).setValue('ERROR: ' + e.message);
    }
  }
  return done;
}

/* ------------------------------------------------------------------ *
 * Entry point 3 — web app
 * ------------------------------------------------------------------ */

function doGet() {
  return HtmlService.createHtmlOutputFromFile('Ui')
    .setTitle('DTR stamper')
    .addMetaTag('viewport', 'width=device-width, initial-scale=1');
}

/** Called from Ui.html via google.script.run */
function runFromUi(payload) {
  return fillDtr(payload.fileId, Number(payload.year), Number(payload.month), {
    weekendLabels: !!payload.weekendLabels,
    saturdaysAsRequired: !!payload.asRequired,
    skipDays: parseDays_(payload.skipDays),
    holidays: parseDays_(payload.holidays),
    breaks: breaksFrom_(payload.breaks, payload.amDeparture, payload.pmArrival),
    manual: parseJson_(payload.manual),
    labels: parseJson_(payload.labels)
  });
}

/* ------------------------------------------------------------------ *
 * Profile storage (Script Properties, overridable without redeploying)
 * ------------------------------------------------------------------ */

function getProfile_() {
  var raw = PropertiesService.getScriptProperties().getProperty('DTR_PROFILE');
  if (!raw) return DEFAULT_PROFILE;
  try { return JSON.parse(raw); } catch (e) {
    console.warn('Bad DTR_PROFILE, using DEFAULT_PROFILE: ' + e.message);
    return DEFAULT_PROFILE;
  }
}

function saveProfile_(profile) {
  PropertiesService.getScriptProperties()
    .setProperty('DTR_PROFILE', JSON.stringify(profile));
}

/* ------------------------------------------------------------------ *
 * Helpers
 * ------------------------------------------------------------------ */

function extractFileId_(v) {
  var m = /\/d\/([a-zA-Z0-9_-]{20,})/.exec(String(v));
  return m ? m[1] : String(v).trim();
}

function pad2_(n) { return ('0' + n).slice(-2); }

/**
 * "3, 4, 5" + "12:00" + "01:00" -> {days:[3,4,5], amDeparture:'12:00', pmArrival:'01:00'}
 * Returns null when no days are given, so nothing is stamped.
 */
function breaksFrom_(daysVal, amDeparture, pmArrival) {
  var days = parseDays_(daysVal);
  if (!days.length) return null;
  return {
    days: days,
    amDeparture: String(amDeparture || '12:00').trim(),
    pmArrival: String(pmArrival || '01:00').trim()
  };
}

/** JSON text -> object, or null when blank/invalid. */
function parseJson_(v) {
  var t = String(v || '').trim();
  if (!t) return null;
  try { return JSON.parse(t); } catch (e) {
    throw new Error('manual times: invalid JSON (' + e.message + ')');
  }
}

/** "2, 30" -> [2, 30]  (empty -> []) */
function parseDays_(v) {
  return String(v || '').split(',')
    .map(function (s) { return Number(String(s).trim()); })
    .filter(function (n) { return n > 0; });
}

function baseName_(name) { return name.replace(/\.pdf$/i, ''); }

function firstParent_(file) {
  var it = file.getParents();
  return it.hasNext() ? it.next() : DriveApp.getRootFolder();
}

function headerIndex_(header) {
  var map = {};
  header.forEach(function (h, i) { map[String(h).trim().toLowerCase()] = i; });
  return {
    fileId: map.fileid !== undefined ? map.fileid : 0,
    year: map.year !== undefined ? map.year : 1,
    month: map.month !== undefined ? map.month : 2,
    status: map.status !== undefined ? map.status : 3,
    output: map.output !== undefined ? map.output : 4,
    skipDays: map.skipdays,
    holidays: map.holidays,
    breaks: map.breaks,
    amDeparture: map.amdeparture,
    pmArrival: map.pmarrival,
    manual: map.manual,
    labels: map.labels
  };
}

function optionsFromRow_(row, col) {
  var o = {};
  if (col.skipDays !== undefined) o.skipDays = parseDays_(row[col.skipDays]);
  if (col.holidays !== undefined) o.holidays = parseDays_(row[col.holidays]);
  if (col.breaks !== undefined) {
    o.breaks = breaksFrom_(row[col.breaks],
                           col.amDeparture !== undefined ? row[col.amDeparture] : '',
                           col.pmArrival !== undefined ? row[col.pmArrival] : '');
  }
  if (col.manual !== undefined) o.manual = parseJson_(row[col.manual]);
  if (col.labels !== undefined) o.labels = parseJson_(row[col.labels]);
  return o;
}

function logRun_(srcId, year, month, file, result) {
  if (!CONFIG.logSheetId) return;
  try {
    var sh = SpreadsheetApp.openById(CONFIG.logSheetId)
                            .getSheetByName(CONFIG.logTab);
    sh.appendRow([new Date(), srcId, year, month, 'DONE', file.getId(),
                  file.getUrl(), result.summary.placements,
                  result.warnings.join(' | ')]);
  } catch (e) {
    console.warn('log failed: ' + e.message);
  }
}
