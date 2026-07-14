import mimetypes
import os
from pathlib import Path
from urllib.parse import unquote

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "office_work_tracker.settings")

from office_work_tracker.asgi import application as django_application  # noqa: E402

APP_ROOT = Path(os.environ.get("APP", "/srv/employee360")).resolve()
DIST_ROOT = Path(os.environ.get("SPA_ROOT", str(APP_ROOT / "frontend" / "dist"))).resolve()
MEDIA_ROOT = Path(os.environ.get("MEDIA_ROOT", str(APP_ROOT / "backend" / "media"))).resolve()
INDEX_FILE = DIST_ROOT / "index.html"


def _headers(path: Path):
    content_type = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
    headers = [(b"content-type", content_type.encode("ascii"))]
    if path.name in {"index.html", "sw.js", "manifest.webmanifest"}:
        headers.append((b"cache-control", b"no-store, must-revalidate"))
    elif "/assets/" in path.as_posix():
        headers.append((b"cache-control", b"public, max-age=31536000, immutable"))
    else:
        headers.append((b"cache-control", b"public, max-age=3600"))
    return headers


async def _serve_file(path: Path, send):
    body = path.read_bytes()
    await send(
        {
            "type": "http.response.start",
            "status": 200,
            "headers": _headers(path) + [(b"content-length", str(len(body)).encode("ascii"))],
        }
    )
    await send({"type": "http.response.body", "body": body})


def _static_path(raw_path: str) -> Path:
    clean_path = unquote(raw_path.split("?", 1)[0]).lstrip("/") or "index.html"
    candidate = (DIST_ROOT / clean_path).resolve()
    if not str(candidate).startswith(str(DIST_ROOT)) or not candidate.is_file():
        return INDEX_FILE
    return candidate


def _media_path(raw_path: str) -> Path | None:
    clean_path = unquote(raw_path.split("?", 1)[0]).removeprefix("/media/").lstrip("/")
    candidate = (MEDIA_ROOT / clean_path).resolve()
    if not str(candidate).startswith(str(MEDIA_ROOT)) or not candidate.is_file():
        return None
    return candidate


async def application(scope, receive, send):
    path = scope.get("path", "")

    if scope["type"] == "websocket":
        if path.startswith(("/ws/", "/api/ws/")):
            await django_application(scope, receive, send)
            return
        await send({"type": "websocket.close", "code": 1008})
        return

    if scope["type"] == "http" and path.startswith(("/api/", "/static/")):
        await django_application(scope, receive, send)
        return

    if scope["type"] == "http":
        if path.startswith("/media/"):
            media_file = _media_path(path)
            if media_file:
                await _serve_file(media_file, send)
                return
        await _serve_file(_static_path(path), send)
        return

    await django_application(scope, receive, send)
