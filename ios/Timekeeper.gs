/**
 * PSHS Form Studio — Timekeeper receiver.
 *
 * Paste this into https://script.google.com in the Google account that should
 * keep your punches, change KEY, then Deploy → New deployment → Web app
 *   Execute as: me
 *   Who has access: anyone with the link
 * and paste the /exec URL plus the same KEY into the iPhone app's Settings.
 */

const KEY = "change-me-to-a-long-random-word";
const FOLDER = "PSHS Timekeeper";        // created inside My Drive

function doPost(e) {
  try {
    const body = JSON.parse(e.postData.contents);
    if (body.key !== KEY) {
      return json({ ok: false, error: "wrong key" }, 403);
    }
    const employee = String(body.employee || "unnamed").trim();
    const folder = folderFor(FOLDER);
    const file = fileFor(folder, employee);

    const before = file.getBlob().getDataAsString();
    const store = before ? JSON.parse(before) : { employee: employee, days: [] };
    store.employee = employee;

    (body.punches || []).forEach(function (p) {
      let day = store.days.filter(function (d) { return d.date === p.day; })[0];
      if (!day) {
        day = { date: p.day };
        store.days.push(day);
      }
      const column = { "in": "amArrival", "break_out": "amDeparture",
                       "break_in": "pmArrival", "out": "pmDeparture" }[p.kind];
      if (column) day[column] = p.clock;        // the latest press wins
    });

    store.days.sort(function (a, b) { return a.date < b.date ? -1 : 1; });
    file.setContent(JSON.stringify(store, null, 2));
    return json({ ok: true, days: store.days.length, file: file.getName() });
  } catch (err) {
    return json({ ok: false, error: String(err) }, 500);
  }
}

function doGet() {
  return json({ ok: true, service: "PSHS Timekeeper" });
}

function folderFor(name) {
  const found = DriveApp.getFoldersByName(name);
  return found.hasNext() ? found.next() : DriveApp.createFolder(name);
}

function fileFor(folder, employee) {
  const name = "timekeeper-" + employee.replace(/[^A-Za-z0-9]+/g, "_") + ".json";
  const found = folder.getFilesByName(name);
  if (found.hasNext()) return found.next();
  return folder.createFile(name, "{}", MimeType.PLAIN_TEXT);
}

function json(obj, code) {
  return ContentService.createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}
