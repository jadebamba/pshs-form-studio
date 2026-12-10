"""rfq.py — PSHS-00-F-PRU-06, Request for Quotation Form & Notice (Goods).

This blank is an interactive PDF: every blank on it is a form field, so a value is
set on the field itself and the page keeps its own type and spacing. Twenty item
rows are provided; the ones left empty simply print empty.
"""
from __future__ import annotations

import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from pypdf import PdfReader, PdfWriter  # noqa: E402

TEMPLATE = os.path.join(HERE, "assets", "templates", "rfq-blank.pdf")
ITEMS = 20

# the fields that are one blank each, on page 1 and page 2
TEXT_FIELDS = {
    "office_campus": "Office / campus",
    "address_contact": "Address / contact details",
    "quotation_no": "Quotation No.",
    "date": "Date",
    "delivery_days": "Delivery within (working days)",
    "delivery_term": "Delivery term",
    "delivery_time": "Delivery time",
    "payment_term": "Payment term",
    "purchaser_name": "Purchaser",
    "purchaser_telefax": "Telefax",
    "company_name": "Company name",
    "company_address": "Company address",
    "company_address2": "Company address (second line)",
    "telephone_nos": "Telephone no.",
    "tin": "T.I.N.",
    "rep_signature_name": "Authorised representative",
    "grand_total": "Total",
    "p2_office_campus": "Page 2 · office / campus",
    "p2_address_contact": "Page 2 · address / contact",
    "p2_quotation_no": "Page 2 · quotation No.",
    "p2_date": "Page 2 · date",
    "project": "Project",
    "notice_campus": "Notice · campus",
    "abc_words": "ABC (in words)",
    "abc_figures": "ABC (in figures)",
    "terms_of_reference": "Terms of reference",
    "bac_chairperson": "BAC chairperson",
}

ITEM_FIELDS = ("item", "qty", "unit", "desc", "unit_cost", "total_cost")


def money(value: float) -> str:
    return f"{value:,.2f}"


def _number(text) -> float:
    try:
        return float(str(text).replace(",", "").replace("₱", "").strip() or 0)
    except ValueError:
        return 0.0


def compute_totals(cfg: dict) -> tuple[list[dict], float]:
    """Fill each row's total from qty × unit cost, and add the grand total."""
    items = []
    total = 0.0
    for row in (cfg.get("items") or [])[:ITEMS]:
        row = dict(row)
        qty, cost = _number(row.get("qty")), _number(row.get("unit_cost"))
        line = qty * cost
        if line:
            row["total_cost"] = money(line)
        total += line
        items.append(row)
    return items, total


def build_plan(cfg: dict) -> dict:
    warnings: list[str] = []
    values: dict[str, str] = {}

    for key in TEXT_FIELDS:
        text = str(cfg.get(key) or "").strip()
        if text:
            values[key] = text

    items, total = compute_totals(cfg)
    for index, row in enumerate(items, start=1):
        for name in ITEM_FIELDS:
            text = str(row.get(name) or "").strip()
            if text:
                values[f"{name}_{index}"] = text
    if total:
        values["grand_total"] = str(cfg.get("grand_total") or "").strip() or money(total)

    if not items:
        warnings.append("no items yet — the quotation table will print empty")
    elif all(not str(r.get("desc") or "").strip() for r in items):
        warnings.append("no descriptions yet — the quotation table will print empty")
    for index, row in enumerate(items, start=1):
        if row.get("desc") and not row.get("qty"):
            warnings.append(f"item {index} has a description but no quantity")

    steps = [
        {"index": 0, "name": "head", "label": "Office, quotation number, date",
         "count": sum(1 for k in ("office_campus", "quotation_no", "date")
                      if k in values)},
        {"index": 1, "name": "items", "label": "Items and prices", "count": len(items)},
        {"index": 2, "name": "supplier", "label": "Supplier details",
         "count": sum(1 for k in ("company_name", "company_address", "telephone_nos",
                                  "tin") if k in values)},
    ]
    return {"values": values, "items": items, "total": total, "warnings": warnings,
            "steps": steps}


def fill(src: bytes, cfg: dict) -> tuple[bytes, dict]:
    plan = build_plan(cfg)
    reader = PdfReader(io.BytesIO(src))
    writer = PdfWriter(clone_from=reader)
    for page in writer.pages:
        writer.update_page_form_field_values(page, plan["values"],
                                             auto_regenerate=False)
    # the values must draw themselves: the file ships without stored appearances
    writer.set_need_appearances_writer(True)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue(), plan


def generate(src: bytes, cfg: dict) -> tuple[bytes, dict]:
    out, plan = fill(src, cfg)
    try:
        import dtrgen
        out = dtrgen.stamp_config(out, dict(cfg, doc="rfq"))
    except Exception:
        pass
    return out, plan


def template_bytes() -> bytes:
    with open(TEMPLATE, "rb") as fh:
        return fh.read()


def main(argv: list[str] | None = None) -> int:
    import argparse
    import json

    ap = argparse.ArgumentParser(description="Fill the RFQ form")
    ap.add_argument("pdf", nargs="?", default=TEMPLATE)
    ap.add_argument("-c", "--config", required=True)
    ap.add_argument("-o", "--out", default="rfq-filled.pdf")
    args = ap.parse_args(argv)

    with open(args.config) as fh:
        cfg = json.load(fh)
    out, plan = generate(open(args.pdf, "rb").read(), cfg)
    with open(args.out, "wb") as fh:
        fh.write(out)
    print(f"wrote {args.out} · {len(plan['items'])} item(s) · total "
          f"{money(plan['total'])}")
    for w in plan["warnings"]:
        print("  warning:", w)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
