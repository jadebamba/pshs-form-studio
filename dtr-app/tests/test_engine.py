"""End-to-end checks for the DTR app.

    ./.venv/bin/python tests/test_engine.py

Two kinds of check:

1. the plan for November 2026 is compared against the reference PDF that was
   reviewed line by line (``../Jade Bamba (1) - updated.pdf``) — this validates
   every coordinate and string without needing the blank form;
2. a full generate-and-inspect run on whatever blank DTR is available locally,
   plus the HTTP endpoints (including the step-by-step zip).
"""
from __future__ import annotations

import base64
import collections
import io
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))   # .../dtr-app/tests
APP = os.path.dirname(HERE)                          # .../dtr-app
ROOT = os.path.dirname(APP)                          # workspace
sys.path.insert(0, APP)

import dtrgen          # noqa: E402
import server          # noqa: E402

# the reviewed November 2026 output, kept inside the project so the suite never
# depends on files in ~/Downloads
REFERENCE = os.path.join(HERE, "fixtures", "reference-nov-2026.pdf")
if not os.path.exists(REFERENCE):
    REFERENCE = os.path.join(ROOT, "Jade Bamba (1) - updated.pdf")
# a blank form (any month) so the pipeline can be exercised end to end
BLANK_CANDIDATES = [
    "/Users/jadefbamba/Downloads/Jade Bamba (3).pdf",
    "/Users/jadefbamba/Downloads/Jade Bamba (1).pdf",
]

failures: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    print(("  ok   " if ok else "  FAIL ") + label +
          (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        failures.append(label)


def runs(pdf: bytes | str):
    from pypdf import PdfReader
    src = io.BytesIO(pdf) if isinstance(pdf, bytes) else pdf
    page = PdfReader(src).pages[0]
    out = []
    def visit(t, cm, tm, fd, fs):
        if t.strip():
            x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
            y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
            out.append((round(x, 1), round(y, 1), t.strip()))
    page.extract_text(visitor_text=visit)
    return out


def main() -> int:
    cfg_path = os.path.join(HERE, "fixtures", "nov-2026.json")
    if not os.path.exists(cfg_path):
        print("skip: tests/fixtures/nov-2026.json is not present "
              "(it is personal example data), nothing to check")
        return 0
    cfg = dtrgen.load_config(cfg_path)
    geo = dtrgen.load_geometry()

    blank_path = next((p for p in BLANK_CANDIDATES if os.path.exists(p)), None)
    blank = open(blank_path, "rb").read() if blank_path else None

    # ---------------------------------------------------------------- plan ---
    print("plan for November 2026")
    plan = dtrgen.build_plan(cfg, geo)
    check("114 marks", len(plan["placements"]) == 114, str(len(plan["placements"])))
    check("3 rules", len(plan["rects"]) == 3, str(len(plan["rects"])))
    check("10 ordered steps", [s["name"] for s in plan["steps"]] ==
          ["period", "saturdays", "weekends", "holidays", "breaks", "manual",
           "notes", "blocks", "names", "rules"])
    check("every mark has a step",
          all(p.get("step") for p in plan["placements"] + plan["rects"]))
    counts = {s["name"]: s["count"] for s in plan["steps"]}
    check("step counts add up to the total",
          sum(counts.values()) == len(plan["placements"]) + len(plan["rects"]))
    check("holiday step covers 2 days x 2 copies", counts["holidays"] == 4,
          str(counts["holidays"]))
    check("breaks step covers 17 days x 2 cols x 2 copies", counts["breaks"] == 68,
          str(counts["breaks"]))

    print("holiday input shapes")
    as_list = dict(cfg, holidays=[2, 30])
    check("a list of day numbers is accepted",
          len(dtrgen.build_plan(as_list, geo)["placements"]) == len(plan["placements"]))
    custom = dict(cfg, holidays={16: "Sick Leave"})
    words = [p["text"] for p in dtrgen.build_plan(custom, geo)["placements"]
             if p["role"] == "dayLabel" and p["day"] == 16]
    check("a custom word is used verbatim", words == ["Sick Leave", "Sick Leave"],
          str(words))
    try:
        dtrgen.build_plan(dict(cfg, holidays="2 Holiday"), geo)
        check("a bare string is rejected", False)
    except TypeError:
        check("a bare string is rejected", True)

    print("entries vs words")
    clash = dict(cfg)
    clash["break"] = {"days": [7], "amDeparture": "12:00", "pmArrival": "01:00"}
    p_clash = dtrgen.build_plan(clash, geo)
    check("a weekend row with times loses its word",
          not any(p.get("day") == 7 and p["role"] == "dayLabel"
                  for p in p_clash["placements"]))
    check("and says so once",
          sum(1 for w in p_clash["warnings"] if "was not printed" in w) == 1,
          str(p_clash["warnings"]))
    check("and flags the oddity",
          any("should have entries" in w for w in p_clash["warnings"]))

    print("reading entries back out of the pdf")
    if os.path.exists(REFERENCE):
        ref_bytes = open(REFERENCE, "rb").read()
        found = dtrgen.read_entries(ref_bytes, geo)
        check("finds the 18 working days", len(found) == 18, str(len(found)))
        check("day 3 read correctly",
              found.get("3") == {"amDeparture": "12:00", "pmArrival": "01:00",
                                 "amArrival": "08:11", "pmDeparture": "05:29"},
              str(found.get("3")))
        check("weekend rows have no times",
              not any(d in found for d in ("1", "7", "8", "14", "15", "21", "22",
                                           "28", "29", "2", "30")))
    else:
        print("  skip  reference PDF not found")

    print("two-line note in the Late band")
    two = dict(cfg, notes={"6": {"text": "Official Travel:\nNCE Retrieval",
                                 "area": "late"}})
    p_two = dtrgen.build_plan(two, geo)
    lines = [x for x in p_two["placements"] if x["role"] == "note"]
    check("two text runs per copy", len(lines) == 4, str(len(lines)))
    check("stacked, first line higher",
          abs(lines[0]["y"] - lines[1]["y"] - 6.2) < 0.01,
          f'{lines[0]["y"]} vs {lines[1]["y"]}')
    check("both inside the row",
          531.84 < lines[1]["y"] < lines[0]["y"] < 544.80,
          f'{lines[1]["y"]}..{lines[0]["y"]}')
    check("patch still clears the divider",
          lines[0]["patch"]["x"] < 246.96 <
          lines[0]["patch"]["x"] + lines[0]["patch"]["width"])

    print("period override")
    as_period = dict(cfg, period={"text": "December 1-31, 2025"})
    p_per = dtrgen.build_plan(as_period, geo)
    per_marks = [x for x in p_per["placements"] if x["role"] == "period"]
    check("period drawn on both copies", len(per_marks) == 2, str(len(per_marks)))
    check("centred on the field",
          abs(per_marks[0]["x"] + dtrgen.text_width(per_marks[0]["text"],
                                                    per_marks[0]["size"]) / 2
              - 154.14) < 0.05, str(per_marks[0]["x"]))
    check("its rule is redrawn", len([r for r in p_per["rects"]
                                      if r["step"] == "period"]) == 2)
    check("the old month run is queued for removal",
          any(t.get("space") == "page" and abs(t["y"] - 691.68) < 0.1
              for t in p_per["strip"]), str(p_per["strip"][-4:]))
    if os.path.exists(REFERENCE):
        check("a period override silences the printed-month warning",
              dtrgen.check_period(open(REFERENCE, "rb").read(), as_period) == [])
    else:
        print("  skip  no reference form to read the month from")

    print("12-hour entries are recognised")
    check("AM/PM time matches", bool(dtrgen.TIME_RE.match("7:07 AM"))
          and bool(dtrgen.TIME_RE.match("1:00 PM"))
          and bool(dtrgen.TIME_RE.match("12:00"))
          and not dtrgen.TIME_RE.match("Saturday"))

    print("merged blocks")
    blocks = [{"from": 10, "to": 11, "text": "SO #2026-09-09-A (DSPC 2026)"},
              {"from": 28, "to": 30,
               "text": "LTO 135 (Test Item Development Writeshop for BARMM SHS-Admission Test)"}]
    p_blk = dtrgen.build_plan(dict(cfg, blocks=blocks), geo)
    lines = [x for x in p_blk["placements"] if x["role"] == "blockLine"]
    check("blocks are wrapped and drawn on both copies", len(lines) == 12,
          str(len(lines)))
    check("a block carries one white patch", sum(1 for x in lines if x["patch"]) == 4)
    lto = [x for x in lines if x["day"] == 28]
    check("three-row block keeps every line inside it",
          all(220.8 <= x["y"] <= 260.6 for x in lto), str([x["y"] for x in lto]))
    check("no line is wider than the band",
          all(ctx_w <= 80.64 for ctx_w in
              [dtrgen.text_width(x["text"], x["size"]) for x in lto]))
    patch = lto[0]["patch"]
    rules_between = [geo["day1BaselineY"] - geo["rowStep"] * k + 0.7037 * geo["rowStep"]
                     for k in (28, 29)]
    check("patch covers the interior row rules",
          all(patch["y"] < r < patch["y"] + patch["height"] for r in rules_between),
          f'{patch["y"]:.2f}+{patch["height"]:.2f} vs {rules_between}')

    print("a block over the four time columns")
    wide = dict(cfg, notes={},
                blocks=[{"from": 3, "to": 5, "area": "times",
                         "text": "Official Business (S.O. # 2025-12-13)"}])
    p_wide = dtrgen.build_plan(wide, geo)
    wl = [x for x in p_wide["placements"] if x["role"] == "blockLine"]
    check("comment is drawn on both copies", len(wl) == 2, str(len(wl)))
    check("it is centred on the four columns",
          abs(wl[0]["x"] + dtrgen.text_width(wl[0]["text"], wl[0]["size"]) / 2
              - (45.54 + 162.0 / 2)) < 0.05, str(wl[0]["x"]))
    patch = wl[0]["patch"]
    check("patch covers the three interior dividers",
          patch["x"] < 85.5 and patch["x"] + patch["width"] > 166.86,
          f'{patch["x"]:.2f}+{patch["width"]:.2f}')
    check("patch keeps the outer cell borders",
          patch["x"] > 45.54 and patch["x"] + patch["width"] < 207.54)
    check("three rows tall", abs(patch["height"] - (3 * 12.96 - 1.2)) < 0.2,
          str(patch["height"]))
    if os.path.exists(REFERENCE):
        ref_src = open(REFERENCE, "rb").read()
        targets = dtrgen.runs_in_areas(ref_src, p_wide["blockAreas"],
                                       p_wide["blockTexts"])
        check("the times it covers are queued for removal", len(targets) == 24,
              str(len(targets)))
        out_wide, _ = dtrgen.generate(ref_src, wide, geo)
        text = "\n".join(r[2] for r in runs(out_wide))
        check("those days no longer show times",
              "08:11" not in text and "07:46" not in text,
              str([t for t in ("08:11", "07:46") if t in text]))
        check("the comment is there once per copy",
              text.count("Official Business (S.O. # 2025-12-13)") == 2,
              str(text.count("Official Business (S.O. # 2025-12-13)")))

    print("a block replaces what is already printed there")
    if os.path.exists(REFERENCE):
        ref_src = open(REFERENCE, "rb").read()
        # day 6 of the November file carries a one-line remark; block it instead
        # the fixture also carries that remark as a note; the block replaces it
        repl = dict(cfg, notes={}, blocks=[{"from": 6, "to": 6,
                                            "text": "Official Travel: NCE Retrieval"}])
        repl_plan = dtrgen.build_plan(repl, geo)
        targets = dtrgen.runs_in_areas(ref_src, repl_plan["blockAreas"],
                                       repl_plan["blockTexts"])
        check("the existing remark is found (one per copy)", len(targets) == 2,
              str(len(targets)))
        out_repl, _ = dtrgen.generate(ref_src, repl, geo)
        text = "\n".join(r[2] for r in runs(out_repl))
        check("it is replaced, not duplicated",
              text.count("Official Travel:") == 2 and text.count("NCE Retrieval") == 2,
              f'{text.count("Official Travel:")} / {text.count("NCE Retrieval")}')
    else:
        print("  skip  no reference pdf")

    print("existing entries are never overprinted")
    if os.path.exists(REFERENCE):
        ref_src = open(REFERENCE, "rb").read()
        clash = dict(cfg, notes={}, blocks=[], manual={
            "3": {"amArrival": "23:59", "pmDeparture": "23:59"},
            "9": {"amDeparture": "23:59"}})
        clash["break"] = None
        _, p_clash = dtrgen.generate(ref_src, clash, geo)
        times_kept = [p for p in p_clash["placements"] if p["role"] == "time"]
        check("nothing is queued for cells that already have a value",
              times_kept == [], str([(p["day"], p["column"]) for p in times_kept]))
        check("each refusal is reported",
              any("already reads" in w for w in p_clash["warnings"]),
              str(p_clash["warnings"][:4]))
        text = "\n".join(r[2] for r in runs(dtrgen.generate(ref_src, clash, geo)[0]))
        check("the original values survive", "08:11" in text and "23:59" not in text)

    print("plan vs the reviewed reference PDF")
    ref_runs = runs(REFERENCE) if os.path.exists(REFERENCE) else []
    employee = (cfg.get("people") or {}).get("employee", "")
    if ref_runs and employee not in " ".join(r[2] for r in ref_runs):
        # the fixture config is anonymised; the reference still carries the real name
        print("  skip  the reference belongs to a different name")
        ref_runs = []
    if ref_runs:
        ref = set(ref_runs)
        missing = []
        for p in plan["placements"]:
            key = (round(p["x"], 1), round(p["y"], 1), p["text"])
            if key not in ref:
                missing.append(key)
        check("all 114 planned marks exist at those coordinates", not missing,
              str(missing[:3]))
    else:
        print("  skip  reference PDF not found")

    if not blank:
        print("  skip  no blank DTR available for the end-to-end run")
    else:
        print(f"end-to-end on {os.path.basename(blank_path)}")
        printed = dtrgen.printed_month(blank)
        check("printed month detected", printed is not None, str(printed))

        if printed:
            year, month = printed
            run_cfg = dict(cfg)
            run_cfg.update({"year": year, "month": month, "holidays": {},
                            "manual": {}, "notes": {},
                            "break": {"days": [3, 4], "amDeparture": "12:00",
                                      "pmArrival": "01:00"}})
            out, plan2 = dtrgen.generate(blank, run_cfg, geo)
            check("generates for the form's own month",
                  out.startswith(b"%PDF-"))
            check("no month warning when they agree",
                  not any("the form prints" in w for w in plan2["warnings"]),
                  str(plan2["warnings"]))

            wrong = dict(run_cfg, year=year, month=(month % 12) + 1)
            _, plan3 = dtrgen.generate(blank, wrong, geo)
            check("warns when the run month differs from the printed one",
                  any("the form prints" in w for w in plan3["warnings"]),
                  str(plan3["warnings"]))

            got = runs(out)
            text = "\n".join(r[2] for r in got)
            check("printed name replaced, old one gone",
                  "Jade Bamba" not in text and got.count(("x", "y", "JADE F. BAMBA")) == 0
                  or sum(1 for r in got if r[2] == "JADE F. BAMBA") == 4)
            check("In Charge name printed twice",
                  sum(1 for r in got if r[2] == "NELVI ROSARY D. CAJES") == 2)

            # weekend words must sit on that month's real weekends
            import calendar
            from datetime import date
            labels = {d for d in range(1, dtrgen.days_in_month(year, month) + 1)
                      if date(year, month, d).weekday() in (5, 6)}
            placed = set()
            for p in plan2["placements"]:
                if p["role"] == "dayLabel" and p["day"] in labels:
                    placed.add(p["day"])
            check("weekend words land on weekend rows", placed == labels,
                  f"{sorted(placed)} vs {sorted(labels)}")

    # ------------------------------------------------------------- http -----
    print("http")
    httpd = server.serve(port=0, geo=geo)
    port = httpd.server_port
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        if blank:
            body = json.dumps({"pdf": base64.b64encode(blank).decode(),
                               "config": cfg}).encode()
            req = urllib.request.Request(f"http://127.0.0.1:{port}/generate", data=body,
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=90) as r:
                data = json.loads(r.read().decode())
            check("POST /generate returns a PDF",
                  base64.b64decode(data["pdf"]).startswith(b"%PDF-"))
            check("response lists the steps", len(data["steps"]) >= 6,
                  str(len(data["steps"])))
            req = urllib.request.Request(f"http://127.0.0.1:{port}/read",
                                         data=json.dumps(
                                             {"pdf": base64.b64encode(blank).decode()}
                                         ).encode(),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                rd = json.loads(r.read().decode())
            check("POST /read returns an entries map", isinstance(rd["entries"], dict))
            req = urllib.request.Request(f"http://127.0.0.1:{port}/read",
                                         data=json.dumps(
                                             {"pdf": base64.b64encode(
                                                 open(REFERENCE, "rb").read()).decode()}
                                         ).encode(),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                rd = json.loads(r.read().decode())
            check("POST /read sees the 18 filled days", len(rd["entries"]) == 18,
                  str(len(rd["entries"])))
            check("response reports the printed month",
                  data["months"]["printed"] is not None, str(data["months"]))

            req = urllib.request.Request(f"http://127.0.0.1:{port}/steps", data=body,
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                blob = r.read()
            check("POST /steps returns a zip", blob[:2] == b"PK")
            with zipfile.ZipFile(io.BytesIO(blob)) as zf:
                names = zf.namelist()
            check("zip has the blank plus one file per step",
                  names[0] == "00-blank.pdf" and len(names) >= 6, str(names[:3]))
            check("zip contains a manifest", "README.txt" in names)

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=10) as r:
            html = r.read().decode()
        check("GET / serves the UI", "<title>PSHS Form Studio</title>" in html)
        check("the module selector is in the left rail",
              'class="rail"' in html and 'class="docswitch"' in html)
        check("a preview sheet is present", 'id="veil"' in html)
        check("the November preset is gone", "November 2026 preset" not in html)

        req = urllib.request.Request(f"http://127.0.0.1:{port}/generate",
                                     data=b'{"pdf":"bm90IGEgcGRm"}',
                                     headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=10)
            check("rejects a non-PDF upload", False)
        except urllib.error.HTTPError as e:
            check("rejects a non-PDF upload", e.code == 400, str(e.code))
    finally:
        httpd.shutdown()
        httpd.server_close()

    # ------------------------------------------------------------- cli -----
    if blank:
        print("cli")
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "blank.pdf")
            open(src, "wb").write(blank)
            dest = os.path.join(tmp, "out.pdf")
            steps_dir = os.path.join(tmp, "steps")
            code = dtrgen.main([src, "-c", cfg_path, "-o", dest, "--steps", steps_dir])
            check("cli exits 0", code == 0)
            check("cli wrote the pdf", os.path.getsize(dest) > 1000)
            check("cli wrote one file per step", len(os.listdir(steps_dir)) >= 6,
                  str(len(os.listdir(steps_dir))))

    print()
    if failures:
        print(f"{len(failures)} check(s) failed")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
