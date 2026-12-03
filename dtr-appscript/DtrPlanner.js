/**
 * DtrPlanner.js — pure calculation layer (no Google services, no PDF code).
 *
 * Input : profile (layout constants) + year + month + options
 * Output: an ordered list of text placements  {page, text, x, y, size, role}
 *
 * Everything here is deterministic and unit-testable outside Apps Script:
 *   node test/planner.test.js
 */

/** Helvetica advance widths (AFM, 1/1000 em) for ASCII 32..126. */
var HELVETICA_WIDTHS = [
  278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278,
  556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556,
  1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778,
  667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556,
  333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556,
  556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584
];

/** Width of `text` in PDF points at `size` pt, Helvetica metrics. */
function textWidthAtSize(text, size) {
  var total = 0;
  for (var i = 0; i < text.length; i++) {
    var c = text.charCodeAt(i);
    total += (c >= 32 && c <= 126) ? HELVETICA_WIDTHS[c - 32] : 556;
  }
  return total * size / 1000;
}

/** Largest size <= maxSize whose text still fits inside maxWidth. */
function fitSize(text, maxWidth, maxSize) {
  var perUnit = textWidthAtSize(text, 1);           // width of 1 pt of text
  if (perUnit <= 0) return maxSize;
  var fitted = Math.floor((maxWidth / perUnit) * 10) / 10;  // 0.1 pt steps
  return Math.min(maxSize, Math.max(4, fitted));
}

function daysInMonth(year, month) {  // month: 1..12
  return new Date(Date.UTC(year, month, 0)).getUTCDate();
}

function weekdayOf(year, month, day) {  // 0=Sun .. 6=Sat
  return new Date(Date.UTC(year, month - 1, day)).getUTCDay();
}

/**
 * Build the placement list.
 * @param {Object} profile  see Profile.js
 * @param {number} year     2026
 * @param {number} month    11 (1-based)
 * @param {Object} options  see DEFAULT_OPTIONS
 */
function buildPlan(profile, year, month, options) {
  var opt = {};
  Object.keys(DEFAULT_OPTIONS).forEach(function (k) { opt[k] = DEFAULT_OPTIONS[k]; });
  Object.keys(options || {}).forEach(function (k) { opt[k] = options[k]; });

  var skip = {};
  (opt.skipDays || []).forEach(function (d) { skip[Number(d)] = true; });

  var total = daysInMonth(year, month);
  var style = profile.style;
  var placements = [];
  var warnings = [];

  if (total > profile.rows) {
    warnings.push('Month has ' + total + ' days but the form only has ' +
                  profile.rows + ' rows; day ' + profile.rows + '+ has nowhere to go.');
  }

  // Holidays: {day: label}, [day, ...] or {day: true}. A holiday outranks a
  // weekend name on the same day, so a Saturday holiday is stamped only once.
  var holidayMap = {};
  var raw = opt.holidays || {};
  if (Object.prototype.toString.call(raw) === '[object Array]') {
    raw.forEach(function (d) { holidayMap[Number(d)] = opt.holidayText; });
  } else {
    Object.keys(raw).forEach(function (k) {
      if (raw[k]) holidayMap[Number(k)] = (raw[k] === true ? opt.holidayText : raw[k]);
    });
  }

  var labeledDays = {};
  var markedDays = [];
  for (var d = 1; d <= total; d++) {
    if (holidayMap[d]) {
      markedDays.push({ day: d, label: holidayMap[d], kind: 'holiday' });
      continue;
    }
    var wd = weekdayOf(year, month, d);       // 0 = Sunday, 6 = Saturday
    if (wd === 0) markedDays.push({ day: d, label: opt.sundayText, kind: 'sunday' });
    if (wd === 6) markedDays.push({ day: d, label: opt.saturdayText, kind: 'saturday' });
  }
  markedDays.sort(function (a, b) { return a.day - b.day; });
  markedDays.forEach(function (w) { labeledDays[w.day] = true; });

  profile.instances.forEach(function (inst) {
    // 1) "As required" on the Saturdays blank of the official-hours header
    if (opt.saturdaysAsRequired) {
      var vText = opt.asRequiredText;
      var vMaxW = inst.saturdaysRuleWidth - 2 * style.valuePadX;
      var vSize = fitSize(vText, vMaxW, style.valueMaxSize);
      if (textWidthAtSize(vText, style.valueMaxSize) > vMaxW) {
        warnings.push('"' + vText + '" shrunk from ' + style.valueMaxSize +
                      ' to ' + vSize + ' pt to fit the Saturdays rule.');
      }
      placements.push({
        page: inst.page, text: vText, role: 'asRequired',
        x: inst.saturdaysRuleX + style.valuePadX,
        y: inst.saturdaysRuleBaselineY, size: vSize
      });
    }

    // 2) weekend / holiday labels in the A.M. Arrival cell
    if (opt.weekendLabels || opt.holidayLabels || opt.saturdayRowsAsRequired) {
      var labelMaxW = inst.amArrivalWidth - 2 * style.cellPadX;
      markedDays.forEach(function (w) {
        if (skip[w.day]) return;
        if (w.day > profile.rows) return;
        var text = w.label;
        if (opt.saturdayRowsAsRequired && w.kind === 'saturday') text = opt.asRequiredText;
        if (!opt.weekendLabels && (w.kind === 'sunday' || w.kind === 'saturday')) return;
        if (!opt.holidayLabels && w.kind === 'holiday') return;
        var size = fitSize(text, labelMaxW, style.labelMaxSize);
        if (textWidthAtSize(text, style.labelMaxSize) > labelMaxW) {
          warnings.push('"' + text + '" (day ' + w.day + ') shrunk to ' + size + ' pt.');
        }
        placements.push({
          page: inst.page, text: text, role: 'dayLabel', day: w.day,
          x: inst.amArrivalX + style.cellPadX,
          y: inst.day1BaselineY - inst.rowStep * (w.day - 1),
          size: size
        });
      });
    }
  });

  // 2b) explicit per-day note in the A.M. Arrival cell (e.g. "On Sick Leave").
  // Shrinks to the cell width: the phrase is wider than the column at 8 pt.
  profile.instances.forEach(function (inst) {
    if (!opt.labels) return;
    Object.keys(opt.labels).forEach(function (key) {
      var d = Number(key);
      if (!d || skip[d] || d > profile.rows) return;
      var spec = opt.labels[key] || {};
      var text = spec.text || '';
      if (!text) return;
      var late = spec.area === 'late';
      if (!late && labeledDays[d]) {
        warnings.push('Day ' + d + ' already carries a weekend/holiday word; note skipped.');
        return;
      }
      // Late Hours + Late Minutes is one wide band; the A.M. Arrival cell is narrow.
      var boxX = late ? inst.lateBand.x : inst.amArrivalX;
      var boxW = late ? inst.lateBand.width : inst.amArrivalWidth;
      var usable = boxW - 2 * style.cellPadX;
      var size = fitSize(text, usable, style.labelMaxSize);
      if (size < style.labelMaxSize) {
        warnings.push('"' + text + '" (day ' + d + ') set to ' + size +
                      ' pt to fit the ' + (late ? 'Late band' : 'A.M. Arrival cell') + '.');
      }
      var x = boxX + style.cellPadX;
      var y = inst.day1BaselineY - inst.rowStep * (d - 1);
      var w = textWidthAtSize(text, size);

      // White patch so a rule behind the words is hidden. 'row' clears the whole
      // row height (no stubs left over), 'text' only the glyph box.
      var patchMode = spec.patch || (late ? 'row' : 'none');
      var patch = null;
      if (patchMode !== 'none') {
        var padX = 0.8, padY = 0.9;
        patch = (patchMode === 'row')
          ? { x: x - padX, y: y - inst.rowStep / 2 + 2.74,
              width: w + 2 * padX, height: inst.rowStep - 0.2 }
          : { x: x - padX, y: y - 0.211 * size - padY,
              width: w + 2 * padX, height: 0.927 * size + 2 * padY };
      }

      placements.push({
        page: inst.page, text: text, role: 'dayLabel', day: d,
        italic: !!spec.italic,
        area: late ? 'late' : 'amArrival',
        patch: patch,
        x: x,
        y: y,
        size: size
      });
    });
  });

  // 3) any time value, centred in its column like the pre-typed entries
  function timeFor(inst, col, text, day) {
    var g = inst.columns && inst.columns[col];
    if (!g || !text) return null;
    var usable = g.width - 2 * style.cellPadX;
    var size = fitSize(text, usable, style.timeSize);
    if (textWidthAtSize(text, style.timeSize) > usable) {
      warnings.push('"' + text + '" (day ' + day + ', ' + col + ') shrunk to ' +
                    size + ' pt to fit the column.');
    }
    return {
      page: inst.page, text: text, role: 'time', day: day, column: col,
      x: g.cx - textWidthAtSize(text, size) / 2,
      y: inst.day1BaselineY - inst.rowStep * (day - 1),
      size: size
    };
  }

  // names drawn on the blank template + any rules that go with them
  var nameRects = [];
  if (opt.names && (opt.names.employee || opt.names.inCharge)) {
    profile.instances.forEach(function (inst) {
      var N = inst.names;
      if (!N) return;
      var upright = opt.nameFonts.upright;      // header name
      var bold = opt.nameFonts.bold;            // signature + In Charge (upright bold)
      var sz = opt.nameSize || style.baseSize;

      function put(cx, baseline, text, font) {
        if (!text) return;
        placements.push({
          page: inst.page, text: text, role: 'name', font: font,
          x: cx - textWidthAtSize(text, sz) / 2,
          y: baseline, size: sz
        });
      }

      if (opt.names.employee) {
        put(N.header.cx, N.header.baseline, opt.names.employee, upright);
        put(N.signature.cx, N.signature.baseline, opt.names.employee, bold);
        var w = textWidthAtSize(opt.names.employee, sz);
        nameRects.push({
          page: inst.page,
          x: N.header.cx - w / 2 - N.underline.overhang,
          y: N.underline.y - N.underline.thickness / 2,
          width: w + 2 * N.underline.overhang,
          height: N.underline.thickness
        });
      }
      if (opt.names.inCharge) {
        put(N.inCharge.cx, N.inCharge.baseline, opt.names.inCharge, bold);
      }
      var r = N.inChargeRule;
      if (r && r.draw) {
        nameRects.push({ page: inst.page, x: r.x, y: r.y - r.thickness / 2,
                         width: r.width, height: r.thickness });
      }
    });
  }

  function addTime(inst, col, text, day) {
    if (skip[day]) return;
    if (day > profile.rows) return;
    var p = timeFor(inst, col, text, day);
    if (p) placements.push(p);
  }

  profile.instances.forEach(function (inst) {
    // 3a) lunch break on every listed day
    if (opt.breaks && opt.breaks.days && opt.breaks.days.length) {
      opt.breaks.days.forEach(function (d) {
        addTime(inst, 'amDeparture', opt.breaks.amDeparture, d);
        addTime(inst, 'pmArrival', opt.breaks.pmArrival, d);
      });
    }

    // 3b) individually supplied times (any column, any day)
    if (opt.manual) {
      Object.keys(opt.manual).forEach(function (key) {
        var d = Number(key);
        if (!d) return;
        var map = opt.manual[key] || {};
        Object.keys(map).forEach(function (col) {
          addTime(inst, col, map[col], d);
        });
      });
    }
  });

  return {
    placements: placements,
    rects: nameRects,          // black filled rules (header underline, In Charge line)
    warnings: warnings,
    summary: {
      year: year, month: month, daysInMonth: total,
      saturdays: markedDays.filter(function (w) { return w.kind === 'saturday'; })
                           .map(function (w) { return w.day; }),
      sundays: markedDays.filter(function (w) { return w.kind === 'sunday'; })
                         .map(function (w) { return w.day; }),
      holidays: markedDays.filter(function (w) { return w.kind === 'holiday'; })
                          .map(function (w) { return w.day; }),
      breakDays: (opt.breaks && opt.breaks.days) || [],
      manualDays: opt.manual ? Object.keys(opt.manual).map(Number).sort(function (a, b) { return a - b; }) : [],
      placements: placements.length,
      pages: profile.instances.map(function (i) { return i.page; })
                              .filter(function (v, i, a) { return a.indexOf(v) === i; })
    }
  };
}

/** Convert placements into the object shape PDFApp.embedObjects() expects. */
function placementsToEmbedObject(placements, fontFamily, italicFamily) {
  var upright = fontFamily || 'Helvetica';
  var oblique = italicFamily || 'HelveticaOblique';
  var obj = {};
  placements.forEach(function (p) {
    var key = 'page' + p.page;
    if (!obj[key]) obj[key] = [];
    obj[key].push({
      text: p.text, x: p.x, y: p.y, size: p.size,
      standardFont: p.font || (p.italic ? oblique : upright)
    });
  });
  return obj;
}
