"""Local web app for dtrgen — stdlib only (no framework, no CDN).

    python3 server.py            # http://127.0.0.1:8765
    python3 server.py --port 9000

The browser posts the chosen PDF (base64) plus the form's settings; the server
returns the filled PDF (base64) and any warnings. Nothing leaves the machine
except through the loopback socket.
"""
from __future__ import annotations

import argparse
import base64
import shutil
import uuid
from urllib.parse import quote, unquote
import datetime
import re
import io
import json
import os
import threading
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import dtrgen
from pypdf import PdfReader, PdfWriter

def _resource_dir() -> str:
    """Where ui.html, assets/, profiles/ and schedules/ live.

    Inside a PyInstaller build they are unpacked to sys._MEIPASS, so the usual
    __file__ lookup would point at the bundle instead of the data.
    """
    import sys
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))

HERE = _resource_dir()
MAX_BODY = 40 * 1024 * 1024      # 40 MB of JSON is plenty for a DTR


def _handler_class(geo: dict):
    class Handler(BaseHTTPRequestHandler):
        server_version = "dtrgen/1.0"

        # silence the default per-request logging
        def log_message(self, fmt, *args):
            pass

        def _send(self, code: int, body: bytes, ctype: str):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, obj: dict):
            self._send(code, json.dumps(obj).encode("utf-8"), "application/json")

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                with open(os.path.join(HERE, "ui.html"), "rb") as fh:
                    self._send(200, fh.read(), "text/html; charset=utf-8")
            elif self.path.startswith("/assets/"):
                name = os.path.basename(self.path.split("?")[0])
                path = os.path.join(HERE, "assets", name)
                if not os.path.isfile(path):
                    self._json(404, {"error": "no such asset"})
                    return
                types = {".png": "image/png", ".jpg": "image/jpeg",
                         ".jpeg": "image/jpeg", ".svg": "image/svg+xml"}
                ctype = types.get(os.path.splitext(name)[1].lower(),
                                  "application/octet-stream")
                with open(path, "rb") as fh:
                    self._send(200, fh.read(), ctype)
            elif self.path.split("?")[0] == "/wsp/substitutes":
                import wsp
                query = self.path.split("?", 1)[1] if "?" in self.path else ""
                sy = ""
                for part in query.split("&"):
                    if part.startswith("sy="):
                        sy = unquote(part[3:])
                text = ""
                if sy:
                    text = load_setup(sy).get("substitutes") or ""
                if text:
                    current = wsp.parse_substitutes(text)
                else:
                    current = wsp.load_substitutes()
                    text = wsp.substitutes_text()
                self._json(200, {"text": text, "saved": current})
            elif self.path == "/template/wsp":
                import wsp
                self._send(200, wsp.template_bytes(), "application/pdf")
            elif self.path.startswith("/preview/"):
                parts = [unquote(x) for x in self.path.split("/") if x]
                if len(parts) == 3:
                    token = os.path.basename(parts[1])
                    name = os.path.basename(parts[2])
                    path = os.path.join(preview_dir(), token, name)
                    if os.path.exists(path):
                        ctype = ("application/pdf" if name.endswith(".pdf")
                                 else "image/png")
                        with open(path, "rb") as fh:
                            return self._send(200, fh.read(), ctype)
                self._json(404, {"error": "no such preview"})
            elif self.path.split("?")[0] == "/setup":
                query = self.path.split("?", 1)[1] if "?" in self.path else ""
                sy = ""
                for part in query.split("&"):
                    if part.startswith("sy="):
                        sy = unquote(part[3:])
                data = load_setup(sy or None)
                self._json(200, {"sy": sy or current_sy(),
                                 "schedule": data.get("schedule") or [],
                                 "substitutes": data.get("substitutes") or "",
                                 "savedAt": data.get("savedAt")})
            elif self.path.split("?")[0] == "/draft":
                query = self.path.split("?", 1)[1] if "?" in self.path else ""
                doc = "wsp" if "doc=wsp" in query else "dtr"
                self._json(200, {"draft": load_draft(doc), "doc": doc})
            elif self.path.split("?")[0] == "/archive":
                query = self.path.split("?", 1)[1] if "?" in self.path else ""
                doc = ""
                for part in query.split("&"):
                    if part.startswith("doc="):
                        doc = part[4:]
                doc = doc if doc in KINDS else None
                migrate_archive()
                self._json(200, {"items": list_archive(doc),
                                 "folder": archive_dir(doc),
                                 "kind": doc})
            elif self.path.startswith("/archive/"):
                rest = [x for x in unquote(self.path[len("/archive/"):]).split("/") if x]
                kind = rest[0] if len(rest) > 1 and rest[0] in KINDS else None
                name = os.path.basename(rest[-1])
                path = os.path.join(archive_dir(), name)
                if kind:
                    path = os.path.join(archive_dir(kind), name)
                else:
                    path = os.path.join(archive_dir(), name)
                if name.lower().endswith(".pdf") and os.path.exists(path):
                    with open(path, "rb") as fh:
                        return self._send(200, fh.read(), "application/pdf")
                self._json(404, {"error": "no such file"})
            elif self.path == "/health":
                self._json(200, {"ok": True})
            elif self.path.startswith("/details"):
                from urllib.parse import parse_qs as _qs, urlparse as _up
                query = _qs(_up(self.path).query)
                kind = (query.get("kind") or ["feedback"])[0]
                name = (query.get("name") or [""])[0]
                if name:
                    try:
                        self._json(200, {"data": read_detail(kind, name)})
                    except (OSError, ValueError) as exc:
                        self._json(404, {"error": str(exc)})
                else:
                    self._json(200, {"items": list_details(kind)})

            elif self.path == "/feedback/rows":
                import feedback
                self._json(200, {"rows": feedback.grid(),
                                 "quarters": list(feedback.QUARTERS)})
            else:
                self._json(404, {"error": "not found"})

        def _build(self, cfg: dict, src: bytes | None, geo: dict):
            """Return (pdf_bytes, plan) for either document."""
            doc = (cfg.get("doc") or "dtr").lower()
            if doc == "feedback":
                import feedback
                base = src if src is not None else feedback.template_bytes()
                return feedback.generate(base, cfg)
            if doc == "rfq":
                import rfq
                base = src if src is not None else rfq.template_bytes()
                return rfq.generate(base, cfg)
            if doc == "leave":
                import leave
                base = src if src is not None else leave.template_bytes()
                return leave.generate(base, cfg)
            if doc == "wsp":
                import wsp
                base = src if src is not None else wsp.template_bytes()
                sched = schedule_from_setup(load_setup(cfg.get("sy"))) or \
                    wsp.load_schedule()
                return wsp.generate(base, cfg, sched)
            return dtrgen.generate(src, cfg, geo)

        def _preview(self, payload: dict, geo: dict):
            cfg = payload.get("config") or {}
            if not isinstance(cfg, dict):
                return self._json(400, {"error": "config must be an object"})
            pdf_b64 = payload.get("pdf") or ""
            try:
                if pdf_b64:
                    src = base64.b64decode(pdf_b64, validate=True)
                else:
                    src = None
                out, plan = self._build(cfg, src, geo)
            except Exception as exc:                      # noqa: BLE001
                return self._json(400, {"error": str(exc)})

            token = uuid.uuid4().hex[:16]
            pages = render_preview(out, token)
            stem = payload.get("name") or "PSHS document"
            return self._json(200, {
                "token": token,
                "pages": [f"/preview/{token}/{p}" for p in pages],
                "pdf": f"/preview/{token}/document.pdf",
                "warnings": plan.get("warnings") or [],
                "name": stem,
                "summary": {"texts": len(plan.get("placements") or []),
                            "rules": len(plan.get("rects") or []),
                            "labels": len(plan.get("entries") or []),
                            "times": 0},
            })

        def do_POST(self):
            if self.path not in ("/generate", "/steps", "/read", "/wsp/rows",
                                 "/wsp/substitutes", "/preview", "/commit",
                                 "/discard", "/archive/delete", "/draft",
                                 "/read-plan", "/setup", "/import-punches",
                                 "/details"):
                return self._json(404, {"error": "not found"})
            try:
                length = int(self.headers.get("Content-Length", 0))
                if length <= 0 or length > MAX_BODY:
                    return self._json(400, {"error": "bad content length"})
                payload = json.loads(self.rfile.read(length).decode("utf-8"))

                cfg = payload.get("config") or {}
                doc = (cfg.get("doc") or "dtr").lower()

                if self.path == "/details":
                    kind = payload.get("kind") or "feedback"
                    saved = write_detail(kind, payload.get("name") or "details",
                                         payload.get("data") or {})
                    return self._json(200, {"saved": saved,
                                            "items": list_details(kind)})

                if self.path == "/setup":
                    return self._json(200, save_setup(payload))

                if self.path == "/import-punches":
                    return self._json(200, import_punches(payload.get("data") or ""))

                if self.path == "/read-plan":
                    import dtrgen as _dg
                    pdf_b64 = payload.get("pdf") or ""
                    if not pdf_b64:
                        return self._json(400, {"error": "no pdf supplied"})
                    raw = base64.b64decode(pdf_b64, validate=True)
                    if not raw.startswith(b"%PDF-"):
                        return self._json(400, {"error": "that file is not a PDF"})
                    stamped = _dg.read_stamped(raw)
                    if stamped:
                        return self._json(200, {"config": stamped,
                                                "source": "stamp",
                                                "rows": len(stamped.get("rows") or [])})
                    guess = read_plan_text(raw)
                    if guess:
                        return self._json(200, {"config": guess,
                                                "source": "text",
                                                "rows": len(guess.get("rows") or [])})
                    return self._json(422, {
                        "error": "this PDF has no fill-up the app can read — it was "
                                 "probably not made here"})

                if self.path == "/draft":
                    cfg = payload.get("config") or {}
                    if not isinstance(cfg, dict):
                        return self._json(400, {"error": "config must be an object"})
                    doc = (payload.get("doc") or "dtr").lower()
                    doc = doc if doc in KINDS else "dtr"
                    return self._json(200, save_draft(doc, cfg))

                if self.path == "/preview":
                    return self._preview(payload, geo)

                if self.path == "/commit":
                    token = os.path.basename(str(payload.get("token") or ""))
                    folder = os.path.join(preview_dir(), token)
                    source = os.path.join(folder, "document.pdf")
                    if not os.path.exists(source):
                        return self._json(404, {"error": "that preview expired"})
                    stem = safe_name(payload.get("name"), "PSHS document")
                    kind = (payload.get("doc") or kind_of(stem)).lower()
                    kind = kind if kind in KINDS else kind_of(stem)
                    target = unique_path(archive_dir(kind), stem)
                    shutil.move(source, target)
                    shutil.rmtree(folder, ignore_errors=True)
                    return self._json(200, {"entry": _entry(target, kind),
                                            "path": target})

                if self.path == "/discard":
                    token = os.path.basename(str(payload.get("token") or ""))
                    shutil.rmtree(os.path.join(preview_dir(), token),
                                  ignore_errors=True)
                    return self._json(200, {"ok": True})

                if self.path == "/archive/delete":
                    name = os.path.basename(str(payload.get("id") or ""))
                    kind = (payload.get("doc") or kind_of(name)).lower()
                    kind = kind if kind in KINDS else None
                    path = os.path.join(archive_dir(kind), name)
                    if name.lower().endswith(".pdf") and os.path.exists(path):
                        os.remove(path)
                        return self._json(200, {"ok": True,
                                                "items": list_archive(kind)})
                    return self._json(404, {"error": "no such file"})

                if self.path == "/wsp/substitutes":
                    import wsp
                    saved = wsp.save_substitutes(payload.get("text") or "")
                    return self._json(200, {"saved": saved})

                if self.path == "/wsp/rows":
                    import wsp
                    sched = schedule_from_setup(load_setup(cfg.get("sy"))) or \
                        wsp.load_schedule()
                    rows = wsp.plan_rows(cfg, sched)
                    return self._json(200, {
                        "rows": rows,
                        "rooms": sched.get("rooms", {}),
                        "campus": sched.get("campus", ""),
                        "teacher": sched.get("teacher", ""),
                        "approvedBy": sched.get("approvedBy", ""),
                        "lookupUrl": sched.get("substituteLookupUrl", ""),
                    })
                pdf_b64 = payload.get("pdf") or ""

                if doc == "feedback" and not pdf_b64:
                    import feedback
                    src = feedback.template_bytes()
                elif doc == "rfq" and not pdf_b64:
                    import rfq
                    src = rfq.template_bytes()
                elif doc == "leave" and not pdf_b64:
                    import leave
                    src = leave.template_bytes()
                elif doc == "wsp" and not pdf_b64:
                    import wsp
                    src = wsp.template_bytes()          # the bundled blank form
                else:
                    if not pdf_b64:
                        return self._json(400, {"error": "no pdf supplied"})
                    src = base64.b64decode(pdf_b64, validate=True)
                    if not src.startswith(b"%PDF-"):
                        return self._json(400, {"error": "that file is not a PDF"})

                if self.path == "/read":
                    return self._json(200, {
                        "entries": dtrgen.read_entries(src, geo),
                        "months": {"printed": dtrgen.printed_month(src)},
                    })

                if not isinstance(cfg, dict):
                    return self._json(400, {"error": "config must be an object"})
                if doc == "wsp":
                    import wsp
                    out, plan = wsp.generate(src, cfg)
                    return self._json(200, {
                        "pdf": base64.b64encode(out).decode("ascii"),
                        "warnings": plan["warnings"],
                        "steps": plan["steps"],
                        "summary": {"texts": len(plan["placements"]),
                                    "rules": len(plan["rects"]),
                                    "labels": len(plan["entries"]),
                                    "times": 0},
                    })
                for key in ("year", "month"):
                    if not isinstance(cfg.get(key), int):
                        return self._json(400, {"error": f"config.{key} must be a number"})

                if self.path == "/steps":
                    plan, files = dtrgen.generate_steps(src, cfg, geo)
                    buf = io.BytesIO()
                    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
                        lines = ["Step-by-step build of the DTR", ""]
                        for item in files:
                            zf.writestr(item["filename"], item["pdf"])
                            lines.append(f"{item['filename']}  <- {item['label']}")
                        for w in plan["warnings"]:
                            lines.append("warning: " + w)
                        zf.writestr("README.txt", "\n".join(lines) + "\n")
                    body = buf.getvalue()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/zip")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Content-Disposition",
                                     'attachment; filename="dtr-steps.zip"')
                    self.end_headers()
                    self.wfile.write(body)
                    return None

                out, plan = dtrgen.generate(src, cfg, geo)
                return self._json(200, {
                    "pdf": base64.b64encode(out).decode("ascii"),
                    "warnings": plan["warnings"],
                    "months": {"printed": dtrgen.printed_month(src),
                               "requested": [cfg["year"], cfg["month"]]},
                    "steps": [{"index": st["index"], "name": st["name"],
                               "label": st["label"], "count": st["count"]}
                              for st in plan["steps"] if st["count"]],
                    "summary": {
                        "texts": len(plan["placements"]),
                        "rules": len(plan["rects"]),
                        "labels": sum(1 for p in plan["placements"]
                                      if p["role"] == "dayLabel"),
                        "times": sum(1 for p in plan["placements"]
                                     if p["role"] == "time"),
                    },
                })
            except Exception as exc:                      # noqa: BLE001
                return self._json(500, {"error": f"{type(exc).__name__}: {exc}"})

    return Handler


# ---------------------------------------------------------------- archive ---
DETAIL_KINDS = ("feedback", "leave")


def details_dir(kind: str) -> str:
    """Where saved fill-ups live, one folder per form."""
    kind = kind if kind in DETAIL_KINDS else "feedback"
    path = os.path.join(support_dir(), "details", kind)
    os.makedirs(path, exist_ok=True)
    return path


def list_details(kind: str) -> list[dict]:
    folder = details_dir(kind)
    out = []
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".json"):
            continue
        full = os.path.join(folder, name)
        out.append({"name": name[:-5], "file": name,
                    "saved": datetime.datetime.fromtimestamp(
                        os.path.getmtime(full)).strftime("%d %b %Y, %H:%M"),
                    "size": os.path.getsize(full)})
    return out


def read_detail(kind: str, name: str) -> dict:
    folder = details_dir(kind)
    safe = os.path.basename(str(name))
    if not safe.endswith(".json"):
        safe += ".json"
    with open(os.path.join(folder, safe), "r", encoding="utf-8") as fh:
        return json.load(fh)


def write_detail(kind: str, name: str, data) -> dict:
    folder = details_dir(kind)
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", str(name or "details")).strip("_") or "details"
    if not safe.endswith(".json"):
        safe += ".json"
    full = os.path.join(folder, safe)
    text = json.dumps(data, indent=2, ensure_ascii=False)
    with open(full, "w", encoding="utf-8") as fh:
        fh.write(text)
    return {"name": safe[:-5], "path": full}


def support_dir() -> str:
    base = os.environ.get("DTR_SUPPORT_DIR")
    if not base:
        base = os.path.join(os.path.expanduser("~"), "Library",
                            "Application Support", "PSHS Form Studio")
    os.makedirs(base, exist_ok=True)
    return base


KINDS = {
    "dtr": ("daily-time-record", "Daily Time Record"),
    "wsp": ("substitution-plan", "Substitution Plan"),
    "leave": ("leave-applications", "Leave Application"),
    "rfq": ("request-for-quotation", "Request for Quotation"),
    "feedback": ("curriculum-feedback", "Curriculum Feedback"),
}


def kind_of(name: str) -> str:
    low = (name or "").lower()
    if any(k in low for k in ("substitution", "wsp")):
        return "wsp"
    if any(k in low for k in ("leave", "cs form 6")):
        return "leave"
    if any(k in low for k in ("rfq", "quotation")):
        return "rfq"
    if "feedback" in low:
        return "feedback"
    return "dtr"


def archive_dir(kind: str | None = None) -> str:
    if kind in KINDS:
        path = os.path.join(support_dir(), "generated", KINDS[kind][0])
    else:
        path = os.path.join(support_dir(), "generated")
    os.makedirs(path, exist_ok=True)
    return path


def migrate_archive() -> None:
    """Older files sat loose in generated/; file them under their module."""
    root = archive_dir()
    for name in os.listdir(root):
        full = os.path.join(root, name)
        if os.path.isfile(full) and name.lower().endswith(".pdf"):
            target = archive_dir(kind_of(name))
            shutil.move(full, unique_path(target, os.path.splitext(name)[0]))


def setup_dir() -> str:
    path = os.path.join(support_dir(), "setup")
    os.makedirs(path, exist_ok=True)
    return path


def current_sy() -> str:
    today = datetime.date.today()
    start = today.year if today.month >= 6 else today.year - 1
    return f"{start}-{start + 1}"


def setup_path(sy: str) -> str:
    clean = "".join(ch for ch in (sy or current_sy()) if ch.isdigit() or ch == "-")
    return os.path.join(setup_dir(), (clean or current_sy()) + ".json")


def load_setup(sy: str | None = None) -> dict:
    try:
        with open(setup_path(sy or current_sy()), "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_setup(payload: dict) -> dict:
    sy = payload.get("sy") or current_sy()
    data = {"sy": sy,
            "schedule": payload.get("schedule") or [],
            "substitutes": payload.get("substitutes") or "",
            "savedAt": datetime.datetime.now().isoformat(timespec="seconds")}
    with open(setup_path(sy), "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
    return data


def schedule_from_setup(data: dict) -> dict | None:
    """Turn the saved class list into the timetable shape the planner expects."""
    slots = data.get("schedule") or []
    if not slots:
        return None
    import wsp
    base = wsp.load_schedule()
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    out = []
    for row in slots:
        day = str(row.get("day") or "").strip().title()[:3]
        if day not in days:
            continue
        out.append({"day": days.index(day),
                    "start": str(row.get("start") or "").strip(),
                    "end": str(row.get("end") or "").strip(),
                    "kind": "class",
                    "section": str(row.get("section") or "").strip().upper()})
    if not out:
        return None
    return dict(base, slots=sorted(out, key=lambda s: (s["day"], s["start"])))


def drafts_dir() -> str:
    path = os.path.join(support_dir(), "drafts")
    os.makedirs(path, exist_ok=True)
    return path


def draft_path(kind: str) -> str:
    return os.path.join(drafts_dir(), f"{kind if kind in KINDS else 'dtr'}.json")


def load_draft(kind: str) -> dict:
    try:
        with open(draft_path(kind), "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def save_draft(kind: str, config: dict) -> dict:
    payload = {"savedAt": datetime.datetime.now().isoformat(timespec="seconds"),
               "config": config}
    with open(draft_path(kind), "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    return payload


def preview_dir() -> str:
    path = os.path.join(support_dir(), "preview")
    os.makedirs(path, exist_ok=True)
    return path


def _entry(path: str, kind: str | None = None) -> dict:
    st = os.stat(path)
    base = os.path.basename(path)
    kind = kind or kind_of(base)
    return {
        "id": base,
        "kind": kind,
        "url": f"/archive/{kind}/" + quote(base),
        "path": os.path.abspath(path),
        "name": os.path.splitext(base)[0],
        "created": datetime.datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
        "size": st.st_size,
    }


def list_archive(kind: str | None = None) -> list[dict]:
    out = []
    if kind in KINDS:
        folder = archive_dir(kind)
        for name in os.listdir(folder):
            if name.lower().endswith(".pdf"):
                out.append(_entry(os.path.join(folder, name), kind))
    else:
        for k in KINDS:
            out.extend(list_archive(k))
    return sorted(out, key=lambda e: e["created"], reverse=True)


def safe_name(text: str, fallback: str) -> str:
    text = (text or "").strip() or fallback
    text = "".join(ch if (ch.isalnum() or ch in " -_()&.,") else "" for ch in text)
    text = " ".join(text.split())[:96]
    return text or fallback


def unique_path(directory: str, stem: str) -> str:
    candidate = os.path.join(directory, stem + ".pdf")
    n = 2
    while os.path.exists(candidate):
        candidate = os.path.join(directory, f"{stem} ({n}).pdf")
        n += 1
    return candidate


def _render_with_pymupdf(pdf_bytes: bytes, folder: str) -> list[str]:
    """Cross-platform page images (Windows, Linux, macOS when installed)."""
    try:
        import pymupdf
    except Exception:                        # noqa: BLE001
        try:
            import fitz as pymupdf           # older package name
        except Exception:                    # noqa: BLE001
            return []
    shots: list[str] = []
    try:
        doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
        for index, page in enumerate(doc, 1):
            pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
            name = f"page-{index}.png"
            pix.save(os.path.join(folder, name))
            shots.append(name)
    except Exception:                        # noqa: BLE001
        return []
    return shots


def _render_with_sips(pdf_bytes: bytes, folder: str) -> list[str]:
    """macOS without PyMuPDF: split each page, then convert it with sips."""
    import shutil
    import subprocess

    sips = shutil.which("sips")
    if not sips:
        return []
    shots: list[str] = []
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        for index, page in enumerate(reader.pages, 1):
            single = os.path.join(folder, f"page-{index}.pdf")
            writer = PdfWriter()
            writer.add_page(page)
            with open(single, "wb") as fh:
                writer.write(fh)
            png = os.path.join(folder, f"page-{index}.png")
            subprocess.run([sips, "-s", "format", "png", "-Z", "1600",
                            single, "--out", png],
                           check=False, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=30)
            if os.path.exists(png):
                shots.append(f"page-{index}.png")
            if os.path.exists(single):
                os.remove(single)
    except Exception:                        # noqa: BLE001
        return shots
    return shots


def render_preview(pdf_bytes: bytes, token: str) -> list[str]:
    """One PNG per page for the preview sheet, on whatever platform we run."""
    folder = os.path.join(preview_dir(), token)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "document.pdf"), "wb") as fh:
        fh.write(pdf_bytes)

    shots = _render_with_sips(pdf_bytes, folder)      # macOS first: no dependency
    if not shots:
        shots = _render_with_pymupdf(pdf_bytes, folder)   # Windows / Linux
    return shots


PUNCH_COLUMNS = ("amArrival", "amDeparture", "pmArrival", "pmDeparture")
TIME_ONLY = __import__("re").compile(r"^([01]?\d|2[0-3]):[0-5]\d$")


def import_punches(raw: str) -> dict:
    """Turn the Timekeeper export into the DTR grid: {day: {column: "HH:MM"}}."""
    import json as _json
    import re as _re

    try:
        data = _json.loads(raw) if isinstance(raw, str) else raw
    except ValueError as exc:
        return {"error": f"that is not the JSON the phone exports ({exc})"}

    days = data.get("days") if isinstance(data, dict) else None
    if not isinstance(days, list):
        return {"error": "no days in that file — export it from the Timekeeper app"}

    out: dict[str, dict[str, str]] = {}
    skipped: list[str] = []
    for row in days:
        if not isinstance(row, dict):
            continue
        date = str(row.get("date") or "").strip()
        match = _re.match(r"^(\d{4})-(\d{2})-(\d{2})$", date)
        if not match:
            skipped.append(date or "(no date)")
            continue
        day = int(match.group(3))
        cells = {}
        for column in PUNCH_COLUMNS:
            value = str(row.get(column) or "").strip()
            if not TIME_ONLY.match(value):
                continue
            if column in ("pmArrival", "pmDeparture"):
                # the form writes the afternoon in 12-hour form: 17:29 -> 05:29
                hour, minute = value.split(":")
                twelve = int(hour) % 12 or 12
                value = f"{twelve:02d}:{minute}"
            cells[column] = value
        if cells:
            out[str(day)] = cells

    return {"days": out, "count": len(out), "skipped": skipped,
            "employee": (data.get("employee") if isinstance(data, dict) else "") or ""}


def serve(port: int = 8765, host: str = "127.0.0.1", geo: dict | None = None):
    geo = geo or dtrgen.load_geometry()
    httpd = ThreadingHTTPServer((host, port), _handler_class(geo))
    return httpd


def main() -> int:
    ap = argparse.ArgumentParser(description="Local DTR generator UI")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--parent-pid", type=int, default=0,
                    help="exit when this process is gone (used by the Mac app so "
                         "the engine never outlives its window)")
    args = ap.parse_args()

    if args.parent_pid:
        def watch_parent():
            import time
            while True:
                if os.getppid() != args.parent_pid:
                    os._exit(0)
                time.sleep(2)

        threading.Thread(target=watch_parent, daemon=True).start()

    httpd = serve(args.port, args.host)
    url = f"http://{args.host}:{httpd.server_port}/"
    print(f"dtrgen running at {url}   (Ctrl+C to stop)", flush=True)
    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
