# Timekeeper — the iPhone half of PSHS Form Studio

Two buttons: **Time in** when you arrive, **Time out** when you leave. Each press records the
phone's own date and time, keeps it on the phone, and sends it to your Google Drive as soon as
the phone has a connection. PSHS Form Studio then reads that file and fills the DTR.

Break in/out are optional: press them if you want the form's 12:00 / 01:00 break cells filled
from real punches instead of typing them.

## One-time setup

**1. The Google side (5 minutes)**

1. Open <https://script.google.com> in the Google account that should keep your times.
2. *New project* → paste `Timekeeper.gs` (next to this README) over the starter code.
3. Change `KEY` to a long random word of your own.
4. *Deploy → New deployment → Web app*, set **Execute as: me** and
   **Who has access: anyone with the link**, then Deploy and copy the `/exec` URL.

Punches land in **My Drive → PSHS Timekeeper → timekeeper-<your name>.json**.

**2. The app on the phone**

1. Open `PSHSTimekeeper.xcodeproj` in Xcode.
2. Select the project → *Signing & Capabilities* → choose your Apple ID team. If you have no
   paid account, a free Apple ID works: the app then needs re-installing every 7 days.
3. Connect the iPhone, pick it as the destination, press Run.
4. In the app: ⚙︎ → your full name, the `/exec` URL, and the same `KEY`.

## Day to day

* Swipe in at the guard house, open the app, press **Time in**.
* Press **Time out** when you leave.
* **One press per day per kind.** Pressing the same button again shows the time already
  recorded and asks whether to save the new time instead — choosing *Save the new time*
  replaces today's earlier punch, so the form and Drive always hold one value per cell.
* **Once a punch is uploaded it is frozen.** If the first press already reached Google Drive,
  a second press only reports it: *"Time in at 08:11 is already in Google Drive, so it cannot
  be changed."* The same rule hides the swipe-to-undo on uploaded rows. Correct a punch before
  the phone finds a connection, or keep it — the record stays honest.
* The cloud icon shows a check when everything is uploaded; while offline the punches wait and
  go up by themselves when a connection appears.

## Getting the times into Form Studio

In the app: ⚙︎ → *Save a copy for PSHS Form Studio* → *Share the file* (or leave it in Drive).
In PSHS Form Studio: DTR module → **Import from the phone…** → choose the `.json`.
Times fill the month grid; anything already printed on the form is left alone.

The file looks like this, and Form Studio also accepts it copied by hand:

```json
{ "source": "PSHSTimekeeper", "employee": "JADE F. BAMBA",
  "days": [ { "date": "2026-11-03", "amArrival": "08:11",
              "amDeparture": "12:00", "pmArrival": "01:00",
              "pmDeparture": "05:29" } ] }
```

Afternoon times are written the way the form does it (17:29 → 05:29).
