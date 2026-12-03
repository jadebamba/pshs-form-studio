#!/usr/bin/env python3
"""Merge pasted finder pages into schedules/substitutes.json.

    python3 tools/merge-subs.py paste1.txt paste2.txt …

Each file (or the whole text) may contain one or more sessions, each starting
with a line like 'ENG 6 • Monday @ 09:30 - 10:20'. Sessions already present are
replaced, others are kept.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
sys.path.insert(0, APP)

import wsp  # noqa: E402

TARGET = os.path.join(APP, "schedules", "substitutes.json")


def main(paths: list[str]) -> int:
    try:
        with open(TARGET, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        data = {"bySection": {}, "bySession": {}, "general": []}
    data.setdefault("bySection", {})
    data.setdefault("bySession", {})
    data.setdefault("general", [])

    changed = False
    for path in paths:
        with open(path, "r", encoding="utf-8") as fh:
            parsed = wsp.parse_substitutes(fh.read())
        for key, names in parsed.get("bySession", {}).items():
            if names:
                key = wsp.normalize_key(key)      # 02:30 -> 14:30
                same = set(data["bySession"].get(key) or []) == set(names)
                data["bySession"][key] = names
                changed = changed or not same
                print(f"  {key}: {len(names)} names"
                      + ("  (unchanged)" if same else "  (updated)"))
        for key, names in parsed.get("bySection", {}).items():
            data["bySection"][key] = names
        for name in parsed.get("general", []):
            if name not in data["general"]:
                data["general"].append(name)

    with open(TARGET, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)

    print(f"\n{TARGET}" + ("" if changed else "  — nothing changed"))
    for key in sorted(data["bySession"]):
        print(f"  {key:10s} {len(data['bySession'][key]):3d} names")
    if data["general"]:
        print(f"  {'general':10s} {len(data['general']):3d} names")
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(1)
    raise SystemExit(main(sys.argv[1:]))
