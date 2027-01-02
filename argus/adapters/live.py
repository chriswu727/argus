from __future__ import annotations

import asyncio
import json
import re
import secrets
import socket
from contextlib import contextmanager
from importlib.resources import files

import uvicorn
from starlette.requests import ClientDisconnect, Request
from starlette.responses import JSONResponse, Response

from argus.application.manager import SessionManager
from argus.security import new_live_token

_ASSETS = {
    "/": ("live.html", "text/html"),
    "/live.css": ("live.css", "text/css"),
    "/live.js": ("live.js", "text/javascript"),
}
_MAX_BODY = 16 * 1024
_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; "
        "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
    ),
}


def _error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


def _unique_fields(pairs: list[tuple[str, object]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


async def _payload(request: Request) -> dict | Response:
    types = request.headers.getlist("content-type")
    if len(types) != 1 or types[0].partition(";")[0].strip().lower() != "application/json":
        return _error(415, "Expected application/json.")
    body = bytearray()
    try:
        async with asyncio.timeout(5):
            async for chunk in request.stream():
                if len(body) + len(chunk) > _MAX_BODY:
                    return _error(413, "Request too large.")
                body.extend(chunk)
        payload = json.loads(body.decode("utf-8"), object_pairs_hook=_unique_fields)
        if not isinstance(payload, dict):
            raise ValueError
        # A lone surrogate or non-finite number must not break later snapshot responses.
        json.dumps(payload, allow_nan=False, ensure_ascii=False).encode("utf-8")
        return payload
    except TimeoutError:
        return _error(408, "Request timed out.")
    except (ValueError, RecursionError):
        return _error(400, "Expected a valid JSON object.")


class LiveServer:
    def __init__(self, runtime: SessionManager, port: int = 0):
        self.runtime = runtime
        self.port = port
        self._token = new_live_token()
        self._server: uvicorn.Server | None = None
        self._task: asyncio.Task | None = None
        self._socket: socket.socket | None = None

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/#{self._token}"

    def _same_origin(self, request: Request) -> bool:
        hosts = request.headers.getlist("host")
        allowed = {f"127.0.0.1:{self.port}", f"localhost:{self.port}"}
        if self.port == 80:
            allowed.update({"127.0.0.1", "localhost"})
        if len(hosts) != 1 or hosts[0].lower() not in allowed:
            return False
        origins = request.headers.getlist("origin")
        if origins or request.method == "POST":
            if origins != [f"http://{hosts[0].lower()}"]:
                return False
        return request.headers.getlist("sec-fetch-site") in ([], ["same-origin"], ["none"])

    async def _dispatch(self, request: Request) -> Response:
        if not self._same_origin(request):
            return _error(403, "Local same-origin access only.")
        path = request.scope["path"]
        if request.method == "GET" and path in _ASSETS:
            name, media = _ASSETS[path]
            return Response(
                files("argus.adapters.assets").joinpath(name).read_bytes(), media_type=media
            )
        if not path.startswith("/api/"):
            return _error(404, "Not found.")
        auth = request.headers.getlist("authorization")
        if len(auth) != 1 or not secrets.compare_digest(
            auth[0].encode("latin-1"), f"Bearer {self._token}".encode()
        ):
            return _error(401, "Open the private Argus Live link.")
        live = self.runtime.live
        if live is None:
            return _error(503, "Live mode is disabled.")
        if request.method == "GET" and path == "/api/live":
            return JSONResponse(live.snapshot())
        if request.method == "GET" and (match := re.fullmatch(r"/api/frames/([0-9]{1,20})", path)):
            frame = live.frame(int(match[1]))
            if frame is None or frame[1] not in {"image/png", "image/jpeg", "image/webp"}:
                return _error(404, "Frame unavailable.")
            return Response(frame[0], media_type=frame[1])
        if request.method == "POST" and path in {"/api/control", "/api/feedback"}:
            payload = await _payload(request)
            if isinstance(payload, Response):
                return payload
            try:
                result = live.control(payload) if path == "/api/control" else live.feedback(payload)
            except ValueError as exc:
                return _error(409, str(exc))
            return JSONResponse(result)
        return _error(404, "Not found.")

    async def app(self, scope, receive, send):
        try:
            response = await self._dispatch(Request(scope, receive))
        except ClientDisconnect:
            return
        except Exception:
            response = _error(500, "Live request failed.")
        response.headers.update(_HEADERS)
        await response(scope, receive, send)

    async def start(self) -> None:
        if self.runtime.live is None:
            raise RuntimeError("Enable Live mode before starting the Live server.")
        if self._socket is not None:
            raise RuntimeError("Live server already running.")
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self._socket.bind(("127.0.0.1", self.port))
            self._socket.listen(64)
            self._socket.setblocking(False)
            self.port = self._socket.getsockname()[1]
            self._server = _Server(
                uvicorn.Config(
                    self.app,
                    interface="asgi3",
                    lifespan="off",
                    ws="none",
                    proxy_headers=False,
                    access_log=False,
                    log_level="warning",
                    timeout_graceful_shutdown=2,
                )
            )
            self._task = asyncio.create_task(self._server.serve(sockets=[self._socket]))
            async with asyncio.timeout(3):
                while not self._server.started:
                    if self._task.done():
                        self._task.result()
                        raise RuntimeError("Live server exited before startup.")
                    await asyncio.sleep(0.01)
        except BaseException:
            await self.stop()
            raise

    async def stop(self) -> None:
        if self._server is not None:
            self._server.should_exit = True
        try:
            if self._task is not None:
                await asyncio.wait_for(self._task, 3)
        finally:
            if self._socket is not None:
                self._socket.close()
                self._socket = None
            self._server = self._task = None
            self._token = new_live_token()


class _Server(uvicorn.Server):
    @contextmanager
    def capture_signals(self):
        yield
