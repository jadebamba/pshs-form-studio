"""Checks for the Request for Quotation module."""
from __future__ import annotations

import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import rfq  # noqa: E402
from pypdf import PdfReader  # noqa: E402

failures: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    print(("  ok   " if ok else "  FAIL ") + label +
          (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        failures.append(label)


def values(pdf: bytes) -> dict:
    r = PdfReader(io.BytesIO(pdf))
    return {f.get_object().get("/T"): f.get_object().get("/V")
            for f in (r.trailer["/Root"]["/AcroForm"].get("/Fields") or [])}


def main() -> int:
    cfg = {"office_campus": "SOCCSKSARGEN REGION CAMPUS",
           "quotation_no": "2026-12-001", "date": "December 10, 2026",
           "delivery_days": "15",
           "items": [{"item": "1", "qty": "10", "unit": "pcs",
                      "desc": "Bond paper", "unit_cost": "250.00"},
                     {"item": "2", "qty": "2", "unit": "box",
                      "desc": "Ballpen", "unit_cost": "180.50"}]}
    plan = rfq.build_plan(cfg)
    print("totals")
    check("each row is qty × unit cost",
          plan["items"][0]["total_cost"] == "2,500.00"
          and plan["items"][1]["total_cost"] == "361.00",
          str([i.get("total_cost") for i in plan["items"]]))
    check("the grand total adds every row", rfq.money(plan["total"]) == "2,861.00",
          rfq.money(plan["total"]))

    print("the blank is really filled")
    out, _ = rfq.generate(rfq.template_bytes(), cfg)
    got = values(out)
    check("office written", got.get("office_campus") == cfg["office_campus"])
    check("quotation number written", got.get("quotation_no") == "2026-12-001")
    check("first item description written", got.get("desc_1") == "Bond paper")
    check("second row landed on row 2", got.get("desc_2") == "Ballpen")
    check("row totals are written", got.get("total_cost_1") == "2,500.00")
    check("grand total is written", got.get("grand_total") == "2,861.00")
    check("the form is still an interactive form", len(got) >= 100, str(len(got)))

    print("layout")
    r = PdfReader(io.BytesIO(rfq.template_bytes()))
    check("A4, two pages", len(r.pages) == 2
          and abs(float(r.pages[0].mediabox.width) - 595.3) < 1.5)
    check("twenty item rows are available", rfq.ITEMS == 20)

    print("edge cases")
    only = rfq.build_plan({"items": [{"desc": "Pen"}]})
    check("a row with no price is left blank, not zero",
          "total_cost" not in only["items"][0], str(only["items"][0]))
    check("an empty quotation says so",
          rfq.build_plan({})["warnings"] != [])
    check("a description without a quantity is flagged",
          any("no quantity" in w for w in only["warnings"]), str(only["warnings"]))

    print()
    if failures:
        print(f"{len(failures)} check(s) failed")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
