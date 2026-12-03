/**
 * Node test for the pure planner layer — runs without Apps Script.
 *   node test/planner.test.js
 *
 * It asserts that the JS planner reproduces exactly the coordinates that were
 * verified against the real PDF (the Python reference run) for Nov 2026.
 */
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');

const root = path.join(__dirname, '..');
const ctx = { console, Logger: { log: () => {} } };
vm.createContext(ctx);
for (const f of ['Profile.js', 'DtrPlanner.js']) {
  vm.runInContext(fs.readFileSync(path.join(root, f), 'utf8'), ctx, { filename: f });
}

const near = (a, b, eps = 0.02) =>
  assert.ok(Math.abs(a - b) < eps, `expected ${b}, got ${a}`);

/* ---------- 1. calendar ---------- */
const plan = ctx.buildPlan(ctx.DEFAULT_PROFILE, 2026, 11, {});
// NB: arrays built inside the sandbox have a different prototype, so compare text
assert.strictEqual(String(plan.summary.saturdays), '7,14,21,28', 'Saturdays');
assert.strictEqual(String(plan.summary.sundays), '1,8,15,22,29', 'Sundays');
assert.strictEqual(plan.summary.daysInMonth, 30);

/* ---------- 2. placement count: 2 "As required" + 9 labels per copy ---------- */
assert.strictEqual(plan.summary.placements, 20);  // 2 copies x (1 + 9)
assert.strictEqual(plan.placements.filter(p => p.role === 'asRequired').length, 2);
assert.strictEqual(plan.placements.filter(p => p.role === 'dayLabel').length, 18);

/* ---------- 3. exact geometry, left copy ---------- */
const sat = plan.placements.filter(p => p.role === 'asRequired');
near(sat[0].x, 200.16); near(sat[0].y, 659.2); near(sat[0].size, 8.025, 0.001);
near(sat[1].x, 506.88); near(sat[1].y, 659.2); assert.strictEqual(sat[1].page, 1);

const labels = plan.placements.filter(p => p.role === 'dayLabel');
const day1 = labels.find(p => p.day === 1);
assert.strictEqual(day1.text, 'Sunday');  near(day1.x, 47.6);  near(day1.y, 600.48);
const day7 = labels.find(p => p.day === 7);
assert.strictEqual(day7.text, 'Saturday'); near(day7.y, 522.72);   // 600.48 - 12.96*6
const day29 = labels.find(p => p.day === 29);
assert.strictEqual(day29.text, 'Sunday'); near(day29.y, 237.6);    // 600.48 - 12.96*28
assert.strictEqual(labels.find(p => p.day === 8).text, 'Sunday');
assert.strictEqual(labels.find(p => p.day === 28).text, 'Saturday');

/* right copy offset */
const right = labels.filter(p => p.x > 300);
assert.strictEqual(right.length, 9);
near(right[0].x, 352.16);

/* ---------- 4. text stays inside the A.M. Arrival cell ---------- */
const cellW = 39.96;
near(ctx.textWidthAtSize('Saturday', 8.025), 32.114);
near(ctx.textWidthAtSize('Sunday', 8.025), 27.215);
near(ctx.textWidthAtSize('As required', 8.025), 41.029);
assert.ok(labels.some(p => ctx.textWidthAtSize(p.text, p.size) + 2.06 * 2 <= cellW));

/* ---------- 5. no double-write on skipped days ---------- */
const skipped = ctx.buildPlan(ctx.DEFAULT_PROFILE, 2026, 11, { skipDays: [14, 28] });
assert.strictEqual(skipped.summary.placements, 16);   // 20 - 2 copies * 2 days
assert.ok(!skipped.placements.some(p => p.day === 14));

/* ---------- 6. 31-day month warns, 28-day month is fine ---------- */
const dec = ctx.buildPlan(ctx.DEFAULT_PROFILE, 2026, 12, {});
assert.ok(dec.warnings.some(w => /only has 30 rows/.test(w)));
assert.strictEqual(dec.summary.saturdays.length, 4);

const feb = ctx.buildPlan(ctx.DEFAULT_PROFILE, 2027, 2, {});
assert.strictEqual(feb.summary.daysInMonth, 28);
assert.strictEqual(feb.warnings.length, 0);

/* ---------- 7. holidays ---------- */
const hol = ctx.buildPlan(ctx.DEFAULT_PROFILE, 2026, 11,
  { holidays: { 2: 'Holiday', 30: 'Holiday' } });
assert.strictEqual(hol.summary.placements, 24);          // 20 + 2 days x 2 copies
assert.strictEqual(String(hol.summary.holidays), '2,30');
const hd2 = hol.placements.filter(p => p.role === 'dayLabel' && p.day === 2);
const hd30 = hol.placements.filter(p => p.role === 'dayLabel' && p.day === 30);
assert.strictEqual(hd2.length, 2);
assert.strictEqual(hd2[0].text, 'Holiday');
near(hd2[0].size, 8.025, 0.001);
near(hd2[0].x, 47.6);  near(hd2[0].y, 587.52);   // 600.48 - 12.96
near(hd2[1].x, 352.16);
near(hd30[0].y, 224.64);                        // 600.48 - 12.96*29
near(hd30[1].y, 224.64);
assert.ok(ctx.textWidthAtSize('Holiday', 8.025) + 2.06 * 2 <= 39.96);

// a holiday that lands on a weekend is stamped once, as the holiday
const satHol = ctx.buildPlan(ctx.DEFAULT_PROFILE, 2026, 11, { holidays: [7] });
assert.strictEqual(satHol.summary.placements, 20);       // day 7 replaced, not added
const d7 = satHol.placements.filter(p => p.day === 7);
assert.strictEqual(d7.length, 2);
assert.strictEqual(d7[0].text, 'Holiday');
assert.strictEqual(String(satHol.summary.saturdays), '14,21,28');

// labels switch off independently
const noHol = ctx.buildPlan(ctx.DEFAULT_PROFILE, 2026, 11,
  { holidays: { 2: 'Holiday', 30: 'Holiday' }, holidayLabels: false });
assert.strictEqual(noHol.summary.placements, 20);
assert.ok(!noHol.placements.some(p => p.text === 'Holiday'));

// skipDays also applies to holidays (e.g. someone rendered work on Nov 30)
const holSkip = ctx.buildPlan(ctx.DEFAULT_PROFILE, 2026, 11,
  { holidays: { 2: 'Holiday', 30: 'Holiday' }, skipDays: [30] });
assert.strictEqual(holSkip.summary.placements, 22);

/* ---------- 8. lunch break times ---------- */
// Nov 16 is deliberately absent: sick leave, row stays empty
const BREAKS = { days: [3, 4, 5, 9, 10, 11, 12, 13, 17, 18, 19, 20, 23, 24, 25, 26, 27],
                 amDeparture: '12:00', pmArrival: '01:00' };
const full = ctx.buildPlan(ctx.DEFAULT_PROFILE, 2026, 11,
  { holidays: { 2: 'Holiday', 30: 'Holiday' }, breaks: BREAKS });

// 2 copies x (1 asRequired + 9 weekend + 2 holiday + 17 days x 2 times) = 92
assert.strictEqual(full.summary.placements, 92);
assert.strictEqual(String(full.summary.breakDays.length), '17');

const times = full.placements.filter(p => p.role === 'time');
assert.strictEqual(times.length, 68);                       // 17 x 2 x 2 copies
const d3am = times.find(p => p.day === 3 && p.column === 'amDeparture' && p.x < 300);
const d3pm = times.find(p => p.day === 3 && p.column === 'pmArrival' && p.x < 300);
assert.strictEqual(d3am.text, '12:00'); near(d3am.x, 95.89); near(d3am.y, 574.56);
assert.strictEqual(d3pm.text, '01:00'); near(d3pm.x, 136.57);
near(d3am.size, 8.025, 0.001);
// centred: glyph box is symmetric around the column centre
near(d3am.x + ctx.textWidthAtSize('12:00', d3am.size) / 2, 105.93);
near(d3pm.x + ctx.textWidthAtSize('01:00', d3pm.size) / 2, 146.61);
// right-hand copy
const d3amR = times.find(p => p.day === 3 && p.column === 'amDeparture' && p.x > 300);
near(d3amR.x, 401.26);
const d3pmR = times.find(p => p.day === 3 && p.column === 'pmArrival' && p.x > 300);
near(d3pmR.x, 442.03);

// a skipped day loses both of its time entries
const skipBreak = ctx.buildPlan(ctx.DEFAULT_PROFILE, 2026, 11, { breaks: BREAKS, skipDays: [3] });
assert.strictEqual(skipBreak.placements.filter(p => p.role === 'time').length, 64);

// no breaks requested -> nothing added
assert.strictEqual(ctx.buildPlan(ctx.DEFAULT_PROFILE, 2026, 11, {}).placements
  .filter(p => p.role === 'time').length, 0);

/* ---------- 9. individually supplied times ---------- */
const MANUAL = {
  3: { amArrival: '08:11', pmDeparture: '05:29' },
  4: { amArrival: '06:59', pmDeparture: '04:51' },
  6: { pmArrival: '01:00', pmDeparture: '05:00' }
};
const withManual = ctx.buildPlan(ctx.DEFAULT_PROFILE, 2026, 11, {
  holidays: { 2: 'Holiday', 30: 'Holiday' }, breaks: BREAKS, manual: MANUAL
});
// 92 from breaks/labels + 3 days x 2 times x 2 copies = 104
assert.strictEqual(withManual.summary.placements, 104);
assert.strictEqual(String(withManual.summary.manualDays), '3,4,6');

const man = withManual.placements.filter(p => p.role === 'time' &&
  (p.day === 3 || p.day === 4 || p.day === 6) && ctx.DEFAULT_PROFILE.instances[0]);
const m3am = man.find(p => p.day === 3 && p.column === 'amArrival' && p.x < 300);
assert.strictEqual(m3am.text, '08:11');
near(m3am.x, 55.48);            // centred on 65.52
near(m3am.y, 574.56);
const m3pm = man.find(p => p.day === 3 && p.column === 'pmDeparture' && p.x < 300);
assert.strictEqual(m3pm.text, '05:29');
near(m3pm.x, 177.16);           // centred on 187.20
const m6 = man.find(p => p.day === 6 && p.column === 'pmArrival' && p.x < 300);
near(m6.y, 535.68);
assert.strictEqual(man.length, 20);   // days 3/4 keep their break pair + 2 manual each; day 6 adds 2

// manual entries obey skipDays like everything else
const manSkip = ctx.buildPlan(ctx.DEFAULT_PROFILE, 2026, 11,
  { manual: MANUAL, skipDays: [3, 4] });
assert.strictEqual(manSkip.placements.filter(p => p.role === 'time').length, 4);  // day 6 only

/* ---------- 10. italic note (On Sick Leave) ---------- */
const sick = ctx.buildPlan(ctx.DEFAULT_PROFILE, 2026, 11, {
  labels: { 16: { text: 'On Sick Leave', italic: true } }
});
assert.strictEqual(sick.placements.length, 22);      // 20 + 1 per form copy
const note = sick.placements.filter(p => p.day === 16);
assert.strictEqual(note.length, 2);
assert.strictEqual(note[0].text, 'On Sick Leave');
assert.strictEqual(note[0].italic, true);
near(note[0].x, 47.6);
near(note[0].y, 406.08);                             // 600.48 - 12.96*15
// "On Sick Leave" is 52.2 pt wide at 8.025 -> must shrink to fit a 39.96 pt cell
assert.strictEqual(note[0].size, 5.5);
assert.ok(ctx.textWidthAtSize(note[0].text, note[0].size) + 2.06 * 2 <= 39.96);
assert.ok(sick.warnings.some(w => /A\.M\. Arrival cell/.test(w)));

// italic placements select the oblique face, everything else stays upright
const emb = ctx.placementsToEmbedObject(sick.placements, 'Helvetica', 'HelveticaOblique');
assert.strictEqual(emb.page1.filter(o => o.standardFont === 'HelveticaOblique').length, 2);
assert.strictEqual(emb.page1.filter(o => o.standardFont === 'Helvetica').length, 20);

// a note on a weekend/holiday row is refused rather than overprinted
const clash = ctx.buildPlan(ctx.DEFAULT_PROFILE, 2026, 11,
  { labels: { 7: { text: 'On Leave', italic: true } } });
assert.strictEqual(clash.placements.filter(p => p.day === 7).length, 2);  // Saturday only
assert.ok(clash.warnings.some(w => /already carries/.test(w)));

/* ---------- 11. note across the Late Hours + Minutes band ---------- */
const travel = ctx.buildPlan(ctx.DEFAULT_PROFILE, 2026, 11, {
  labels: { 6: { text: 'Official Travel: NCE Retrieval', area: 'late' } }
});
const tn = travel.placements.filter(p => p.day === 6);
assert.strictEqual(tn.length, 2);                    // one per form copy
assert.strictEqual(tn[0].area, 'late');
near(tn[0].x, 209.60);                               // 207.54 + 2.06
near(tn[0].y, 535.68);
assert.strictEqual(tn[0].size, 5.8);                 // 104.3 pt phrase in an 80.64 pt band
assert.ok(ctx.textWidthAtSize(tn[0].text, tn[0].size) + 2.06 * 2 <= 80.64);
assert.ok(travel.warnings.some(w => /Late band/.test(w)));
// right-hand copy has a slightly wider band
near(tn[1].x, 514.16);
assert.strictEqual(tn[1].size, 5.9);

// white patch behind the words: clears the whole row so the Hours/Minutes
// divider leaves no stubs (matches the reference PDF exactly)
assert.ok(tn[0].patch, 'late note should carry a patch');
near(tn[0].patch.x, 208.80);
near(tn[0].patch.y, 531.94);
near(tn[0].patch.width, 77.01);
near(tn[0].patch.height, 12.76);
assert.ok(tn[0].patch.x > 207.54, 'patch must not eat the left border');
assert.ok(tn[0].patch.x + tn[0].patch.width < 288.18, 'patch must stop inside the band');
assert.ok(tn[0].patch.x < 246.96 && tn[0].patch.x + tn[0].patch.width > 246.96,
  'patch must actually cover the divider');

// opt out, and no patch on an A.M. Arrival note
const noPatch = ctx.buildPlan(ctx.DEFAULT_PROFILE, 2026, 11, {
  labels: { 6: { text: 'Official Travel: NCE Retrieval', area: 'late', patch: 'none' } }
});
assert.strictEqual(noPatch.placements.filter(p => p.patch).length, 0);
assert.strictEqual(sick.placements.filter(p => p.patch).length, 0);

// full November file, everything switched on
const all = ctx.buildPlan(ctx.DEFAULT_PROFILE, 2026, 11, {
  holidays: { 2: 'Holiday', 30: 'Holiday' },
  breaks: BREAKS,
  manual: MANUAL,
  labels: { 16: { text: 'On Sick Leave', italic: true },
            6: { text: 'Official Travel: NCE Retrieval', area: 'late' } }
});
assert.strictEqual(all.summary.placements, 108);

/* ---------- 12. printed names + In Charge ---------- */
const named = ctx.buildPlan(ctx.DEFAULT_PROFILE, 2026, 11, {
  names: { employee: 'JADE F. BAMBA', inCharge: 'NELVI ROSARY D. CAJES' }
});
const nm = named.placements.filter(p => p.role === 'name');
assert.strictEqual(nm.length, 6);            // 3 per form copy
assert.strictEqual(nm.filter(p => p.text === 'JADE F. BAMBA').length, 4);
assert.strictEqual(nm.filter(p => p.text === 'NELVI ROSARY D. CAJES').length, 2);

const hdr = nm.find(p => p.text === 'JADE F. BAMBA' && p.y > 700 && p.x < 300);
assert.strictEqual(hdr.font, 'Helvetica');   // header name is upright
near(hdr.size, 8.025, 0.001);
near(hdr.x + ctx.textWidthAtSize(hdr.text, hdr.size) / 2, 154.04);   // centred
near(hdr.y, 713.28);

const sig = nm.find(p => p.text === 'JADE F. BAMBA' && p.y < 200 && p.x < 300);
assert.strictEqual(sig.font, 'HelveticaBold');          // bold, but upright
near(sig.y, 130.08);

const ic = nm.find(p => p.text.startsWith('NELVI') && p.x < 300);
assert.strictEqual(ic.font, 'HelveticaBold');
near(ic.y, 65.28);
near(ic.x + ctx.textWidthAtSize(ic.text, ic.size) / 2, 153.0);

// rules: a header underline per copy, plus the In Charge rule, which the source
// form has only on its left copy
assert.strictEqual(named.rects.length, 4);
const under = named.rects.filter(r => r.height === 0.6);
assert.strictEqual(under.length, 2);
near(under[0].y, 712.14);                    // 712.44 - 0.3
assert.ok(under[0].x < 123.9 && under[0].x + under[0].width > 184.1,
  'underline must span the longer name plus overhang');
const icLines = named.rects.filter(r => r.height === 0.72);
assert.strictEqual(icLines.length, 2);
assert.ok(icLines.some(r => r.x > 300), 'right copy gets the missing rule');

// nothing emitted when names are not requested
assert.strictEqual(ctx.buildPlan(ctx.DEFAULT_PROFILE, 2026, 11, {}).rects.length, 0);

/* ---------- 13. embed object shape ---------- */
const obj = ctx.placementsToEmbedObject(plan.placements, 'Helvetica');
assert.strictEqual(Object.keys(obj).join(), 'page1');
assert.strictEqual(obj.page1.length, 20);
assert.deepStrictEqual(Object.keys(obj.page1[0]).sort(),
  ['size', 'standardFont', 'text', 'x', 'y']);

console.log('all planner tests passed');
