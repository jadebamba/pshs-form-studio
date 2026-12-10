"""Checks for the Work Substitution Plan module.

    ./.venv/bin/python tests/test_wsp.py

Uses the bundled blank form, so nothing outside the project is needed.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
sys.path.insert(0, APP)

import wsp  # noqa: E402

failures: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    print(("  ok   " if ok else "  FAIL ") + label + (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        failures.append(label)


def main() -> int:
    sched = wsp.load_schedule()
    print("timetable")
    counts = {d: len(wsp.classes_on(sched, __import__("datetime").date(2025, 12, 15 + i)))
              for i, d in enumerate(["Mon", "Tue", "Wed", "Thu", "Fri"])}
    check("Mon 5 · Tue 5 · Wed 6 · Thu 5 · Fri 0",
          [counts["Mon"], counts["Tue"], counts["Wed"], counts["Thu"], counts["Fri"]]
          == [5, 5, 6, 5, 0], str(counts))
    check("rooms map every section",
          all(s in sched["rooms"] for d in range(5)
              for s in [c["section"] for c in
                        wsp.classes_on(sched, __import__("datetime").date(2025, 12, 15 + d))]))

    print("one day (Wednesday 17 Dec 2025)")
    cfg = {"dates": ["2025-12-17"], "reason": "Official Travel",
           "substitute": "NELVI ROSARY D. CAJES", "activities": "Review",
           "expectedOutput": "Seatwork", "teacher": "JADE F. BAMBA"}
    plan = wsp.build_plan(cfg)
    sections = [e["section"] for e in plan["entries"]]
    check("six rows", len(sections) == 6, str(sections))
    check("in time order, sections right",
          sections == ["12-AB", "12-CD", "12-EF", "11-AB", "11-CD", "11-EF"], str(sections))
    check("rooms follow the section",
          [e["room"] for e in plan["entries"]] ==
          ["ASTB 103", "ASTB 102", "ASTB 101", "ASTB 201", "ASTB 202", "ASTB 203"])
    check("schedule strings", plan["entries"][0]["schedule"] == "07:15-08:05",
          plan["entries"][0]["schedule"])
    check("single sheet", len(plan["sheets"]) == 1)

    print("two days (17 + 18 Dec 2025)")
    two = dict(cfg, dates=["2025-12-17", "2025-12-18"])
    plan2 = wsp.build_plan(two)
    check("eleven meetings", len(plan2["entries"]) == 11, str(len(plan2["entries"])))
    check("now they use one sheet", len(plan2["sheets"]) == 1,
          str(len(plan2["sheets"])))

    print("a plan longer than one sheet")
    big = dict(cfg, dates=["2025-12-15", "2025-12-16", "2025-12-17"],
               activities="Faculty meeting on the curriculum mapping and item analysis")
    plan3 = wsp.build_plan(big)
    check("continues on a second sheet", len(plan3["sheets"]) >= 2,
          str(len(plan3["sheets"])))
    check("and says why", any("signed once" in w for w in plan3["warnings"]),
          str(plan3["warnings"]))
    check("the campus line is on every sheet",
          all(any(p["role"] == "campus" for p in sh["placements"])
              for sh in plan3["sheets"]))
    signed = [sh for sh in plan3["sheets"]
              if any(p["role"] == "sign" for p in sh["placements"])]
    check("signed on one sheet only", len(signed) == 1, str(len(signed)))

    print("limits")
    fri = wsp.build_plan(dict(cfg, dates=["2025-12-19"]))
    check("a Friday produces no rows", fri["entries"] == [])
    check("and says so", any("no classes" in w for w in fri["warnings"]), str(fri["warnings"]))
    print("From/To range, inclusive")
    span = wsp.date_range({"from": "2025-12-15", "to": "2025-12-18"})
    check("four days, both ends counted",
          [d.isoformat() for d in span] == ["2025-12-15", "2025-12-16",
                                            "2025-12-17", "2025-12-18"],
          str([d.isoformat() for d in span]))
    rng = wsp.build_plan({"from": "2025-12-15", "to": "2025-12-18",
                          "reason": "Official Travel", "substitute": "DELA CRUZ, JUAN",
                          "teacher": "JADE F. BAMBA"})
    check("every class in the range is kept", len(rng["entries"]) == 21,
          str(len(rng["entries"])))
    # the signed sheet keeps 34 pt clear for signatures, so 21 short rows need two
    check("it fills the paper before continuing", len(rng["sheets"]) == 2,
          str(len(rng["sheets"])))
    week = wsp.build_plan({"from": "2025-12-15", "to": "2025-12-18",
                           "reason": "Official Travel", "substitute": "DELA CRUZ, JUAN",
                           "teacher": "JADE F. BAMBA",
                           "activities": "Faculty meeting on the curriculum mapping"})
    check("a longer range does continue on another sheet", len(week["sheets"]) > 1,
          str(len(week["sheets"])))
    merged_reason = [p["text"] for sh in rng["sheets"] for p in sh["placements"]
                     if p["role"] == "merged" and p.get("column") == "reason"]
    repeats = max((sum(1 for p in sh["placements"] if p["text"] == "Official Travel")
                   for sh in rng["sheets"]), default=0)
    check("the reason never repeats within a sheet",
          bool(merged_reason) and repeats <= 1, f"{merged_reason} / max {repeats}")
    swapped = wsp.date_range({"from": "2025-12-18", "to": "2025-12-15"})
    check("backwards dates are swapped", len(swapped) == 4, str(len(swapped)))
    weekend = wsp.build_plan({"from": "2025-12-20", "to": "2025-12-21"})
    check("a weekend-only range says it has no classes",
          any("no classes" in w for w in weekend["warnings"]),
          str(weekend["warnings"]))

    print("expansion and merged reason")
    # different text per row, so it cannot collapse into one merged cell
    long_cfg = dict(cfg, rows=[
        {"date": "2025-12-17", "schedule": sch, "section": sec, "room": "ASTB 1",
         "substitute": "X", "reason": "Official Travel",
         "activities": f"Review for {sec}",
         "expected": f"Seatwork on pp. 12-15 for {sec}; a five-sentence summary"}
        for sch, sec in [("07:15-08:05", "12-AB"), ("08:10-09:00", "12-CD"),
                         ("09:30-10:20", "12-EF"), ("12:10-13:00", "11-AB"),
                         ("13:35-14:25", "11-CD"), ("15:25-16:15", "11-EF")]])
    plan4 = wsp.build_plan(long_cfg)
    check("long text opens up the rows",
          plan4["layout"]["bounds"][0][1] - plan4["layout"]["bounds"][0][0] > 20,
          str(plan4["layout"]["bounds"][0]))
    check("and the plan still fits the paper it needs",
          len(plan4["sheets"]) >= 1, str(len(plan4["sheets"])))
    merged = [p for p in plan4["placements"] if p["role"] == "merged"]
    reason_lines = [p for p in merged if p.get("column") == "reason"]
    check("reason written once, as a merged cell",
          1 <= len(reason_lines) <= 2 and
          all(p["text"] in ("Official Travel", "Travel") for p in reason_lines),
          str([p["text"] for p in reason_lines]))
    check("a repeating value merges instead of repeating",
          any(p.get("column") == "reason" for p in merged))
    check("substitute also merged",
          any(p.get("column") == "substitute" for p in merged))
    check("a checkbox per row",
          sum(1 for r in plan4["rects"] if r.get("box")) ==
          len(plan4["layout"]["bounds"]))

    print("rows can be supplied per class")
    custom = dict(cfg, rows=[
        {"date": "2025-12-17", "schedule": "07:15-08:05", "section": "12-AB",
         "room": "ASTB 103", "expected": "Quiz 3", "activities": "Review",
         "remarks": "", "reason": "Official Travel", "substitute": "NELVI"},
        {"date": "2025-12-17", "schedule": "08:10-09:00", "section": "12-CD",
         "room": "ASTB 102", "expected": "Seatwork", "activities": "",
         "remarks": "", "reason": "Official Travel", "substitute": "NELVI"},
    ])
    plan5 = wsp.build_plan(custom)
    check("exactly the supplied rows", len(plan5["entries"]) == 2)
    check("their text is used",
          any(p.get("text") == "Quiz 3" for p in plan5["placements"]))

    print("name codes from the finder")
    check("'ABPanaguiton' -> 'PANAGUITON, A.B.'",
          wsp.pretty_name("ABPanaguiton") == "PANAGUITON, A.B.",
          wsp.pretty_name("ABPanaguiton"))
    check("'JGBOng-Ante' -> 'ONG-ANTE, J.G.B.'",
          wsp.pretty_name("JGBOng-Ante") == "ONG-ANTE, J.G.B.",
          wsp.pretty_name("JGBOng-Ante"))
    check("'KSDaga-as' -> 'DAGA-AS, K.S.'",
          wsp.pretty_name("KSDaga-as") == "DAGA-AS, K.S.",
          wsp.pretty_name("KSDaga-as"))
    check("a spaced name is left alone", wsp.pretty_name("DELA CRUZ, JUAN") == "DELA CRUZ, JUAN")
    pools = wsp.load_substitutes()["bySession"]
    check("no undecoded code survives",
          not any("JGBOA" in v for v in pools.values()))

    print("saving a paste merges, never wipes")
    import json as _json, tempfile, os as _os
    tmp = tempfile.mkdtemp()
    _os.environ["DTR_SUPPORT_DIR"] = tmp
    saved = wsp.save_substitutes("12-AB: DELA CRUZ, JUAN")
    check("first save lands", saved["bySection"].get("12-AB") == ["DELA CRUZ, JUAN"],
          str(saved["bySection"]))
    saved = wsp.save_substitutes("12-CD: REYES, ANA")
    check("second save keeps the first",
          saved["bySection"].get("12-AB") == ["DELA CRUZ, JUAN"]
          and saved["bySection"].get("12-CD") == ["REYES, ANA"],
          str(saved["bySection"]))
    _os.environ.pop("DTR_SUPPORT_DIR", None)

    print("names come out alphabetical")
    parsed = wsp.parse_substitutes("ENG 6 • Monday @ 08:10 - 09:00\nAEBVega\nAAAnunciado\nZZZeta")
    names = parsed["bySession"]["Mon 08:10"]
    check("sorted by surname", names == sorted(names), str(names))
    check("Anunciado before Vega",
          names.index("ANUNCIADO, A.A.") < names.index("VEGA, A.E.B."), str(names))

    print("one document: table flows, one signatory")
    flow = wsp.build_plan({"rows": [
        {"date": d, "schedule": t, "section": sec, "room": "ASTB 1", "substitute": "X",
         "expected": "Seatwork on pp. 12-15",
         "activities": "Faculty meeting on the curriculum mapping and item analysis",
         "reason": "Official Travel"}
        for d, t, sec in [("2025-12-15", "08:10-09:00", "12-AB"),
                          ("2025-12-15", "09:30-10:20", "12-EF"),
                          ("2025-12-15", "12:10-13:00", "11-AB"),
                          ("2025-12-15", "14:30-15:20", "11-EF"),
                          ("2025-12-15", "15:25-16:15", "11-GH"),
                          ("2025-12-16", "08:10-09:00", "12-CD"),
                          ("2025-12-16", "09:30-10:20", "12-AB"),
                          ("2025-12-16", "12:10-13:00", "11-AB"),
                          ("2025-12-16", "13:35-14:25", "11-CD"),
                          ("2025-12-16", "14:30-15:20", "11-GH"),
                          ("2025-12-17", "07:15-08:05", "12-AB"),
                          ("2025-12-17", "08:10-09:00", "12-CD"),
                          ("2025-12-17", "09:30-10:20", "12-EF")]],
        "reason": "Official Travel", "teacher": "JADE F. BAMBA",
        "approvedBy": "ALMIE B. PANAGUITON", "substitute": "X"})
    check("the table spills onto further pages", len(flow["sheets"]) > 1,
          str(len(flow["sheets"])))
    first = flow["sheets"][0]
    last = flow["sheets"][-1]
    mid = flow["sheets"][1:-1]
    check("the campus is filled on every sheet",
          all(any(p["role"] == "campus" for p in sh["placements"])
              for sh in flow["sheets"]))
    check("the signature is printed once, on the last sheet",
          sum(1 for sh in flow["sheets"] for p in sh["placements"]
              if p["role"] in ("prepared", "approved")) == 2)
    check("only the last sheet names the signatories",
          any(p["role"] == "prepared" for p in last["placements"])
          and not any(p["role"] == "prepared" for p in first["placements"]))
    check("continuation sheets blank the printed signature block",
          all(any(r.get("clear") and r["y"] < 340 for r in sh["rects"]) for sh in mid)
          if mid else True)
    check("the column dividers run through the header row",
          all(any(r.get("vline") and r["y"] + r["height"] > 483 for r in sh["rects"])
              for sh in flow["sheets"]))
    check("the table's head rule is redrawn on every sheet",
          all(any(r.get("stroke") and abs(r["y"] - 452.2) < 0.5 for r in sh["rects"])
              for sh in flow["sheets"]))
    check("every row is printed",
          sum(1 for sh in flow["sheets"] for p in sh["placements"]
              if p["role"] == "cell" and p["text"].startswith(("08:", "07:", "09:",
                                                              "12:", "13:", "14:", "15:"))) == 13,
          str(len(flow["entries"])))

    print("preview, keep and delete")
    import base64, json as _json, tempfile, threading, urllib.request
    import os as _os
    hold = tempfile.mkdtemp()
    _os.environ["DTR_SUPPORT_DIR"] = hold
    import server, dtrgen
    httpd = server.serve(port=0, geo=dtrgen.load_geometry())
    port = httpd.server_port
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{port}"

    def post(path, obj):
        req = urllib.request.Request(base + path, data=_json.dumps(obj).encode(),
                                     headers={"Content-Type": "application/json"})
        return _json.loads(urllib.request.urlopen(req, timeout=90).read().decode())

    def get(path):
        return urllib.request.urlopen(base + path, timeout=30).read()

    cfg_wsp = {"doc": "wsp", "from": "2025-12-16", "to": "2025-12-16",
               "reason": "Official Travel", "teacher": "JADE F. BAMBA"}
    pv = post("/preview", {"config": cfg_wsp, "name": "WSP test"})
    check("preview offers the document to review",
          bool(pv.get("pdf")) or bool(pv.get("pages")), str(pv.get("pdf")))
    check("the previewed pdf downloads", get(pv["pdf"])[:4] == b"%PDF")
    if pv.get("pages"):
        check("page images render as png", get(pv["pages"][0])[:4] == b"\x89PNG")
    else:
        check("no renderer here, the browser shows the pdf itself", True)
    check("nothing saved yet", _json.loads(get("/archive?doc=wsp"))["items"] == [])
    keep = post("/commit", {"token": pv["token"], "name": "WSP test", "doc": "wsp"})
    check("keeping it files the pdf", keep["entry"]["name"] == "WSP test",
          str(keep["entry"]))
    check("archive lists it", len(_json.loads(get("/archive?doc=wsp"))["items"]) == 1)
    check("it is filed under the substitution plan",
          _json.loads(get("/archive?doc=wsp"))["folder"].endswith("substitution-plan"),
          _json.loads(get("/archive?doc=wsp"))["folder"])
    check("the time-record list is untouched",
          _json.loads(get("/archive?doc=dtr"))["items"] == [])
    check("it downloads as a pdf",
          get(keep["entry"]["url"])[:4] == b"%PDF")
    throw = post("/preview", {"config": cfg_wsp, "name": "throwaway"})
    post("/discard", {"token": throw["token"]})
    check("discarding keeps the archive unchanged",
          len(_json.loads(get("/archive?doc=wsp"))["items"]) == 1)
    gid = keep["entry"]["id"]
    after = post("/archive/delete", {"id": gid, "doc": "wsp"})
    check("delete removes it", after["items"] == [], str(after["items"]))
    check("deleted file is gone", not _os.path.exists(
        _os.path.join(hold, "generated", gid)))
    httpd.shutdown(); httpd.server_close()
    _os.environ.pop("DTR_SUPPORT_DIR", None)

    print("draft: save and pick up later")
    hold2 = tempfile.mkdtemp()
    _os.environ["DTR_SUPPORT_DIR"] = hold2
    import server as srv, dtrgen as dg
    h2 = srv.serve(port=0, geo=dg.load_geometry()); p2 = h2.server_port
    threading.Thread(target=h2.serve_forever, daemon=True).start()
    b2 = f"http://127.0.0.1:{p2}"

    def post2(path, obj):
        rq = urllib.request.Request(b2 + path, data=_json.dumps(obj).encode(),
                                    headers={"Content-Type": "application/json"})
        return _json.loads(urllib.request.urlopen(rq, timeout=30).read().decode())

    def get2(path):
        return _json.loads(urllib.request.urlopen(b2 + path, timeout=30).read().decode())

    check("nothing saved to begin with", get2("/draft?doc=wsp")["draft"] == {})
    post2("/draft", {"doc": "wsp", "config": {"from": "2025-12-17", "to": "2025-12-17",
                                               "reason": "Official Travel",
                                               "substitute": "PANAGUITON, A.B."}})
    kept = get2("/draft?doc=wsp")["draft"]
    check("the draft comes back intact",
          kept["config"]["reason"] == "Official Travel"
          and kept["config"]["substitute"] == "PANAGUITON, A.B.", str(kept))
    check("it records when it was saved", bool(kept.get("savedAt")))
    check("the two modules keep separate drafts",
          get2("/draft?doc=dtr")["draft"] == {})
    post2("/draft", {"doc": "dtr", "config": {"year": 2026, "month": 11}})
    check("each keeps its own", get2("/draft?doc=dtr")["draft"]["config"]["year"] == 2026
          and get2("/draft?doc=wsp")["draft"]["config"]["from"] == "2025-12-17")
    h2.shutdown(); h2.server_close()
    _os.environ.pop("DTR_SUPPORT_DIR", None)

    print("a generated plan can be read back")
    made = dict(cfg, substitute="PANAGUITON, A.B.", activities="Review",
                expectedOutput="Seatwork", approvedBy="ALMIE B. PANAGUITON")
    pdf, plan6 = wsp.generate(wsp.template_bytes(), made)
    import dtrgen as _dg
    back = _dg.read_stamped(pdf)
    check("the fill-up is stored in the pdf", bool(back), "no metadata")
    check("it keeps the dates", (back or {}).get("from") == "2025-12-17"
          and (back or {}).get("to") == "2025-12-17",
          str(((back or {}).get("from"), (back or {}).get("to"))))
    check("it keeps every row", len((back or {}).get("rows") or []) == 6,
          str(len((back or {}).get("rows") or [])))
    check("rows carry the printed text",
          (back or {}).get("rows", [{}])[0].get("section") == "12-AB",
          str((back or {}).get("rows", [{}])[0]))
    check("a plain pdf has no fill-up", _dg.read_stamped(wsp.template_bytes()) is None)

    print("everything prints on A4")
    import io as _io
    out_a4, _plan = wsp.generate(wsp.template_bytes(),
                                 {"from": "2025-12-16", "to": "2025-12-16",
                                  "reason": "Official Travel", "teacher": "JADE F. BAMBA"})
    page = wsp.PdfReader(_io.BytesIO(out_a4)).pages[0] if hasattr(wsp, "PdfReader") \
        else __import__("pypdf").PdfReader(_io.BytesIO(out_a4)).pages[0]
    w, h = float(page.mediabox.width), float(page.mediabox.height)
    check("substitution plan is A4 landscape",
          abs(w - 841.89) < 1.5 and abs(h - 595.28) < 1.5, f"{w:.1f}x{h:.1f}")
    check("one day still one page",
          len(__import__("pypdf").PdfReader(_io.BytesIO(out_a4)).pages) == 1)

    print("output")
    out, plan3 = wsp.generate(wsp.template_bytes(), cfg)
    check("produces a PDF", out.startswith(b"%PDF-"))
    check("clean case needs one sheet", len(plan3["sheets"]) == 1,
          str(plan3["warnings"]))
    from pypdf import PdfReader
    import io
    page = PdfReader(io.BytesIO(out)).pages[0]
    text = page.extract_text()
    for probe in ("JADE F. BAMBA", "ALMIE B. PANAGUITON", "Dec 17, 2025",
                  "ASTB 103", "07:15-08:05",
                  "SOCCSKSARGEN REGION CAMPUS IN KORONADAL CITY"):
        check(f"contains {probe!r}", probe in text)
    check("accomplished boxes left alone", "☒" not in text and "✓" not in text)

    print("type size")
    sizes = {p["size"] for sh in plan2["sheets"] for p in sh["placements"]
             if p["role"] == "cell"}
    check("the table prints at 8 pt or larger, signed sheet included",
          sizes and min(sizes) >= 8.0, str(sorted(sizes)))

    print("room to sign")
    for sh in plan2["sheets"]:
        table = [r["y"] for r in sh["rects"]
                 if r.get("stroke") and r.get("width", 0) > 600]
        sign = [r["y"] for r in sh["rects"]
                if r.get("stroke") and 150 < r.get("width", 0) < 200 and r["y"] < 420]
        if sign:
            check("a clear gap separates the table from the signatories",
                  min(table) - max(sign) >= 30,
                  f"{round(min(table) - max(sign), 1)} pt")

    print("no substitute")
    na = dict(cfg, substitute="N/A")
    na_plan = wsp.build_plan(na, sched)
    na_cells = [p["text"] for p in na_plan["placements"] if p.get("text") == "N/A"]
    check("N/A is printed in the substitute cell", bool(na_cells), str(na_cells[:3]))
    check("N/A is not treated as an unknown name",
          not any("N/A" in w for w in na_plan["warnings"]), str(na_plan["warnings"]))

    print()
    if failures:
        print(f"{len(failures)} check(s) failed")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
