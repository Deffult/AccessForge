"""Local web app: ``accessforge serve``.

A small standard-library HTTP server that exposes the same deterministic
pipeline as the command line through a JSON API and a single-page interface.

Privacy and safety properties (all covered by tests):

* binds to ``127.0.0.1`` by default; the page makes no outside requests
  (Content-Security-Policy ``default-src 'self'``);
* only ``POST`` with ``application/json`` is accepted for the API, and a
  request whose ``Origin`` or ``Host`` does not match the server is refused
  (protects against cross-site and DNS-rebinding requests);
* request bodies are limited in size; nothing is written to disk or logged.
"""

from __future__ import annotations

import base64
import binascii
import io
import json
import logging
import secrets
import threading
from collections import OrderedDict
import webbrowser
import zipfile
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from . import __version__
from .accessibility import FONTS, THEMES, ReadingSettings, SettingsError, load_asset
from .analyzer import analyze_document
from .chunker import DEFAULT_SECTION_WORDS
from .exporter import (
    PACK_FILES,
    build_pack_glossary,
    lesson_metadata,
    render_html,
    render_text,
)
from .glossary import Glossary, GlossaryError
from .lesson import build_lesson
from .parser import ParseError, decode_input, parse_text

logger = logging.getLogger(__name__)

MAX_BODY_BYTES = 3 * 1024 * 1024
MAX_TEXT_CHARS = 1_000_000
LOCAL_HOSTS = ("127.0.0.1", "localhost", "[::1]")

APP_CSP = (
    "default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'; "
    "img-src 'self' data:; frame-src 'self' about:; base-uri 'none'; form-action 'none'; "
    "frame-ancestors 'none'"
)

PREVIEW_CSP = (
    "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'self'"
)
MAX_PREVIEWS = 12

_STATIC = {
    "/": ("app.html", "text/html; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "application/javascript; charset=utf-8"),
}


class ApiError(Exception):
    """An error that is reported to the client as JSON."""

    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


# --------------------------------------------------------------------------
# API logic (pure functions, easy to test without sockets)
# --------------------------------------------------------------------------


def _as_int(value: object, name: str, default: int) -> int:
    if value is None or value == "":
        return default
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ApiError(f"{name} must be a number")
    try:
        return int(float(value))
    except ValueError:
        raise ApiError(f"{name} must be a number") from None


def _as_float(value: object, name: str, default: float) -> float:
    if value is None or value == "":
        return default
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ApiError(f"{name} must be a number")
    try:
        return float(value)
    except ValueError:
        raise ApiError(f"{name} must be a number") from None


def _decode_upload(raw: bytes, name: str, encoding: str | None) -> tuple[str, str | None, str, list[str]]:
    """Decode an uploaded file; Windows-1256 (common for older Arabic files) is tried as a fallback."""
    try:
        return decode_input(raw, name, encoding)
    except ParseError as first:
        if encoding or b"\x00" in raw:
            raise ApiError(str(first)) from None
        try:
            text, _fmt, used, notes = decode_input(raw, name, "cp1256")
        except ParseError:
            raise ApiError(str(first)) from None
        arabic = sum("\u0600" <= c <= "\u06ff" for c in text)
        letters = sum(c.isalpha() for c in text) or 1
        if arabic / letters < 0.6:
            raise ApiError(str(first)) from None
        return text, None, used, notes + ["the file is not UTF-8; it was read as Windows-1256 (Arabic)"]


def _read_request_document(payload: dict):
    """Build a Document from ``text`` or from base64 ``content_b64`` + ``filename``."""
    title = payload.get("title")
    if title is not None and not isinstance(title, str):
        raise ApiError("title must be text")
    filename = payload.get("filename") or ""
    if not isinstance(filename, str):
        raise ApiError("filename must be text")
    fmt = payload.get("format", "auto")
    if fmt not in ("auto", "text", "markdown"):
        raise ApiError("format must be auto, text or markdown")
    warnings: list[str] = []
    encoding = "utf-8"
    if payload.get("content_b64"):
        try:
            raw = base64.b64decode(str(payload["content_b64"]), validate=True)
        except (binascii.Error, ValueError):
            raise ApiError("content_b64 is not valid base64") from None
        if len(raw) > MAX_BODY_BYTES:
            raise ApiError("file is too large", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        text, forced_fmt, encoding, warnings = _decode_upload(raw, filename or "<upload>", payload.get("encoding") or None)
        if forced_fmt and fmt == "auto":
            fmt = forced_fmt
    else:
        text = payload.get("text", "")
        if not isinstance(text, str):
            raise ApiError("text must be text")
    if len(text) > MAX_TEXT_CHARS:
        raise ApiError("the text is too long for the web app (limit 1,000,000 characters)",
                       HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
    if fmt == "auto":
        lowered = filename.lower()
        if lowered.endswith((".md", ".markdown")):
            fmt = "markdown"
        elif lowered.endswith(".txt"):
            fmt = "text"
        else:
            from .parser import detect_format

            fmt = detect_format(text)
    stem = filename.rsplit(".", 1)[0] if filename else "Untitled lesson"
    try:
        doc = parse_text(text, source=filename or "<web>", fmt=fmt, encoding=encoding,
                         warnings=warnings, fallback_title=stem or "Untitled lesson")
    except ParseError as exc:
        raise ApiError(str(exc)) from None
    if title and title.strip():
        doc.title, doc.title_is_fallback = title.strip(), False
    return doc


def _settings_from(payload: dict) -> ReadingSettings:
    raw = payload.get("settings") or {}
    if not isinstance(raw, dict):
        raise ApiError("settings must be an object")
    try:
        return ReadingSettings(
            theme=raw.get("theme", "auto"),
            font_size=_as_int(raw.get("font_size"), "font_size", 18),
            line_spacing=_as_float(raw.get("line_spacing"), "line_spacing", 1.7),
            letter_spacing=_as_float(raw.get("letter_spacing"), "letter_spacing", 0.0),
            font=raw.get("font", "default"),
        )
    except SettingsError as exc:
        raise ApiError(str(exc)) from None


def _glossary_from(payload: dict) -> Glossary:
    raw = payload.get("glossary") or []
    if not isinstance(raw, list):
        raise ApiError("glossary must be a list")
    try:
        return Glossary.from_dict(raw, source="glossary")
    except GlossaryError as exc:
        raise ApiError(str(exc)) from None


def _lesson_from(payload: dict):
    doc = _read_request_document(payload)
    language = payload.get("language", "auto")
    if language not in ("auto", "en", "ar"):
        raise ApiError("language must be auto, en or ar")
    section_size = _as_int(payload.get("section_size"), "section_size", DEFAULT_SECTION_WORDS)
    try:
        return build_lesson(doc, section_size=section_size, language=language,
                            max_candidates=_as_int(payload.get("max_terms"), "max_terms", 30))
    except ValueError as exc:
        raise ApiError(str(exc)) from None


def api_analyze(payload: dict) -> dict:
    """Statistics and structure only (cheap; used for live feedback)."""
    doc = _read_request_document(payload)
    language = payload.get("language", "auto")
    if language not in ("auto", "en", "ar"):
        raise ApiError("language must be auto, en or ar")
    try:
        report = analyze_document(doc, language=language,
                                  max_candidates=_as_int(payload.get("max_terms"), "max_terms", 30))
    except ValueError as exc:
        raise ApiError(str(exc)) from None
    return {"analysis": report.to_dict(), "warnings": report.warnings}


def api_process(payload: dict) -> dict:
    """Full pipeline: analysis, standalone page and plain-text notes."""
    lesson = _lesson_from(payload)
    settings = _settings_from(payload)
    glossary = build_pack_glossary(lesson, _glossary_from(payload))
    return {
        "html": render_html(lesson, settings, glossary),
        "notes": render_text(lesson, glossary),
        "analysis": lesson.analysis.to_dict(),
        "warnings": lesson.analysis.warnings,
        "language": lesson.language,
        "direction": lesson.direction,
        "sections": len(lesson.sections),
        "title": lesson.title,
    }


def api_pack(payload: dict) -> bytes:
    """The four study-pack files as a ZIP archive."""
    lesson = _lesson_from(payload)
    settings = _settings_from(payload)
    glossary = build_pack_glossary(lesson, _glossary_from(payload))
    contents = {
        "html": render_html(lesson, settings, glossary),
        "text": render_text(lesson, glossary),
        "metadata": json.dumps(lesson_metadata(lesson, settings), ensure_ascii=False, indent=2) + "\n",
        "glossary": glossary.to_json(),
    }
    files = {PACK_FILES[key]: text.encode("utf-8") for key, text in contents.items()}
    if payload.get("epub"):
        from .epub import build_epub

        files[PACK_FILES["epub"]] = build_epub(lesson, glossary)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data)
    return buffer.getvalue()


def api_epub(payload: dict) -> bytes:
    """The lesson as an EPUB 3 e-book."""
    from .epub import build_epub

    lesson = _lesson_from(payload)
    return build_epub(lesson, _glossary_from(payload))


def api_extract(payload: dict) -> dict:
    """Decode an uploaded file (text, Markdown or Word) and return its text for editing."""
    if not payload.get("content_b64"):
        raise ApiError("content_b64 is required")
    try:
        raw = base64.b64decode(str(payload["content_b64"]), validate=True)
    except (binascii.Error, ValueError):
        raise ApiError("content_b64 is not valid base64") from None
    if len(raw) > MAX_BODY_BYTES:
        raise ApiError("file is too large", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
    name = payload.get("filename") or "<upload>"
    if not isinstance(name, str):
        raise ApiError("filename must be text")
    text, _fmt, encoding, warnings = _decode_upload(raw, name, payload.get("encoding") or None)
    return {"text": text, "encoding": encoding, "warnings": warnings}


def api_info(_payload: dict) -> dict:
    return {
        "version": __version__,
        "themes": list(THEMES),
        "fonts": list(FONTS),
        "default_section_size": DEFAULT_SECTION_WORDS,
        "network": "none",
    }


_BINARY_ROUTES = {
    "/api/pack": (api_pack, "application/zip", "accessforge-study-pack.zip"),
    "/api/epub": (api_epub, "application/epub+zip", "lesson.epub"),
}
_JSON_ROUTES = {"/api/analyze": api_analyze, "/api/process": api_process, "/api/info": api_info, "/api/extract": api_extract}


# --------------------------------------------------------------------------
# HTTP layer
# --------------------------------------------------------------------------


class Handler(BaseHTTPRequestHandler):
    server_version = f"AccessForge/{__version__}"
    protocol_version = "HTTP/1.1"

    # ----- helpers --------------------------------------------------------

    def log_message(self, fmt: str, *args: object) -> None:  # keep quiet; never log lesson text
        logger.debug("%s - %s", self.address_string(), fmt % args)

    def _send(self, status: int, body: bytes, content_type: str, extra: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        headers = {"Content-Security-Policy": APP_CSP, **(extra or {})}  # extra may replace the CSP
        for key, value in headers.items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status: int, data: object) -> None:
        self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _host_allowed(self) -> bool:
        host = (self.headers.get("Host") or "").strip().lower()
        name = host.rsplit(":", 1)[0] if not host.endswith("]") else host
        allowed = set(LOCAL_HOSTS)
        bound = getattr(self.server, "allowed_hosts", None)
        if bound:
            allowed |= set(bound)
        return name in allowed

    def _origin_allowed(self) -> bool:
        origin = self.headers.get("Origin")
        if not origin:
            return True
        parsed = urlsplit(origin)
        return (parsed.netloc or "").lower() == (self.headers.get("Host") or "").lower()

    # ----- verbs ----------------------------------------------------------

    def do_GET(self) -> None:  # noqa: N802
        self._handle_static()

    def do_HEAD(self) -> None:  # noqa: N802
        self._handle_static()

    def _handle_static(self) -> None:
        if not self._host_allowed():
            self._json(HTTPStatus.FORBIDDEN, {"error": "host not allowed"})
            return
        path = urlsplit(self.path).path
        if path.startswith("/preview/"):
            html = self.server.get_preview(path[len("/preview/"):])
            if html is None:
                self._json(HTTPStatus.NOT_FOUND, {"error": "preview expired"})
            else:
                self._send(HTTPStatus.OK, html.encode("utf-8"), "text/html; charset=utf-8",
                           {"Content-Security-Policy": PREVIEW_CSP})
            return
        if path == "/api/info":
            self._json(HTTPStatus.OK, api_info({}))
            return
        entry = _STATIC.get(path)
        if entry is None:
            self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        name, content_type = entry
        self._send(HTTPStatus.OK, load_asset(name).encode("utf-8"), content_type)

    def do_POST(self) -> None:  # noqa: N802
        if not self._host_allowed() or not self._origin_allowed():
            self._json(HTTPStatus.FORBIDDEN, {"error": "request origin not allowed"})
            return
        path = urlsplit(self.path).path
        if path not in _JSON_ROUTES and path not in _BINARY_ROUTES:
            self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        if (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
            self._json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "send application/json"})
            return
        try:
            length = int(self.headers.get("Content-Length") or "")
        except ValueError:
            self._json(HTTPStatus.LENGTH_REQUIRED, {"error": "Content-Length required"})
            return
        if length < 0 or length > MAX_BODY_BYTES:
            self._json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "request too large (limit 3 MB)"})
            self.close_connection = True
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(payload, dict):
                raise ApiError("the request body must be a JSON object")
            if path in _BINARY_ROUTES:
                handler, mime, filename = _BINARY_ROUTES[path]
                self._send(HTTPStatus.OK, handler(payload), mime,
                           {"Content-Disposition": f'attachment; filename="{filename}"'})
                return
            result = _JSON_ROUTES[path](payload)
            if path == "/api/process":
                result["preview_url"] = "/preview/" + self.server.add_preview(result.pop("html"))
        except ApiError as exc:
            self._json(exc.status, {"error": str(exc)})
            return
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._json(HTTPStatus.BAD_REQUEST, {"error": "the request body is not valid JSON"})
            return
        except Exception:  # never leak internals or lesson text
            logger.exception("unexpected error while handling %s", path)
            self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "internal error while processing the lesson"})
            return
        self._json(HTTPStatus.OK, result)


class AppServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def handle_error(self, request, client_address) -> None:  # a closed tab is not an error worth a traceback
        logger.debug("connection error from %s", client_address, exc_info=True)

    def __init__(self, address: tuple[str, int]) -> None:
        super().__init__(address, Handler)
        self.allowed_hosts: set[str] = set()
        self._previews: "OrderedDict[str, str]" = OrderedDict()
        self._lock = threading.Lock()

    def add_preview(self, html: str) -> str:
        """Keep the generated page in memory (never on disk) and return its token."""
        token = secrets.token_urlsafe(9)
        with self._lock:
            self._previews[token] = html
            while len(self._previews) > MAX_PREVIEWS:
                self._previews.popitem(last=False)
        return token

    def get_preview(self, token: str) -> str | None:
        with self._lock:
            return self._previews.get(token)


def make_server(host: str = "127.0.0.1", port: int = 8765) -> AppServer:
    """Create (but do not start) the server. ``port=0`` picks a free port."""
    return AppServer((host, port))


def serve(host: str = "127.0.0.1", port: int = 8765, open_browser: bool = False) -> int:
    """Run the web app until interrupted."""
    server = make_server(host, port)
    shown_host = "localhost" if host in ("127.0.0.1", "") else host
    url = f"http://{shown_host}:{server.server_address[1]}/"
    if host not in ("127.0.0.1", "localhost", "::1"):
        server.allowed_hosts.add(host.lower())
        print(f"warning: listening on {host}; anyone who can reach this address can use the app.")
    print(f"AccessForge web app running at {url}")
    print("Everything stays on this computer. Press Ctrl+C to stop.")
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        server.server_close()
    return 0
