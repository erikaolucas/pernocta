"""The UI server (ADR 0023): one process that holds a session, watches the project's files,
computes scenes and serves the web app and the API over HTTP, on 127.0.0.1 only.

A session isn't thread-safe, and layout is CPU-bound Python, so all session work runs on one
worker thread, a piece at a time, while the event loop handles connections (§1).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import signal
import webbrowser
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any

import watchfiles
from aiohttp import web

from pernocta.api.errors import (
    AlreadyExists,
    InvalidChange,
    PernoctaError,
    ProjectLoadError,
    StaleWrite,
    UnknownReference,
    UsageError,
)
from pernocta.api.results import Json
from pernocta.api.session import Actor, Session
from pernocta.api.version import API_VERSION
from pernocta.server.operations import OPERATIONS
from pernocta.views.diff import difference, full

HOST = "127.0.0.1"
PORT = 8080
KEEPALIVE = 15.0  # seconds between comment lines on an event stream
STATUS: dict[type[PernoctaError], int] = {
    UsageError: 400,
    UnknownReference: 404,
    AlreadyExists: 409,
    StaleWrite: 409,
    InvalidChange: 409,
    ProjectLoadError: 503,
}
STATIC = Path(str(resources.files("pernocta.server") / "static"))
# The web app's bundle (ADR 0024 §8): built into the package, or built in a checkout.
BUNDLES = (STATIC / "app", Path(__file__).resolve().parents[3] / "web" / "dist")


def bundle() -> Path | None:
    """Where the built web app is, if it has been built."""
    return next((path for path in BUNDLES if (path / "index.html").is_file()), None)


log = logging.getLogger(__name__)


@dataclass(eq=False)  # one per connection, kept in a set
class _Stream:
    """One client's event stream: the views it follows, and what it has been sent."""

    views: list[str]
    mode: str | None
    last: int | None  # the last revision it was told about
    sent: dict[str, Json] = field(default_factory=dict[str, Json])  # the scene, by view
    wake: asyncio.Event = field(default_factory=asyncio.Event)


type Event = tuple[str, Json, int]  # its name, data and id


class Server:
    def __init__(self, session: Session, actor: Actor, keepalive: float = KEEPALIVE) -> None:
        self.session = session
        self.actor = actor
        self.keepalive = keepalive
        self.worker = ThreadPoolExecutor(1, thread_name_prefix="pernocta-session")
        self.streams: set[_Stream] = set()
        self.closing = False
        self._published: int | None = None
        self._scenes: dict[tuple[str, str | None], tuple[int, Json | None]] = {}

    async def run[R](self, work: Callable[..., R], *args: Any) -> R:
        """`work` on the worker thread, after whatever is queued before it."""
        return await asyncio.get_running_loop().run_in_executor(self.worker, work, *args)

    async def publish(self) -> None:
        """Wake every stream if the session has a revision they haven't been told about."""
        number = (await self.run(self.session.revision)).number
        if number != self._published:
            self._published = number
            for stream in self.streams:
                stream.wake.set()

    async def watch(self, stop: asyncio.Event) -> None:
        """Refresh as files change on disk, and once a second for changes nothing signals
        (as `Session.watch` does)."""
        while not stop.is_set():
            watched = await self.run(self.session.watched)
            async for _ in watchfiles.awatch(  # pyright: ignore[reportUnknownMemberType]
                *watched,
                step=100,
                stop_event=stop,
                recursive=False,
                rust_timeout=1000,
                yield_on_timeout=True,
            ):
                await self.publish()
                if await self.run(self.session.watched) != watched:
                    break  # the inputs moved: watch the new set

    # ---- on the worker thread

    def step(self, stream: _Stream) -> list[Event]:
        """What `stream` hasn't been sent: revisions, then its views' scene differences."""
        session = self.session
        events: list[Event] = []
        if stream.last is None:
            current = session.revision()
            events.append(("revision", current.to_json(), current.number))
            stream.last = current.number
        else:
            changes = session.changes(stream.last)
            if changes.reset:
                body = {"api": API_VERSION, "reset": True, "current": changes.current}
                events.append(("revision", body, changes.current))
            events += [("revision", r.to_json(), r.number) for r in changes.revisions]
            stream.last = changes.current
        for view in list(stream.views):
            scene = self._scene(view, stream.mode, stream.last)
            if scene is None:
                continue  # the project doesn't load: the revision says so
            if scene.get("removed"):
                stream.views.remove(view)
                stream.sent.pop(view, None)
                events.append(("scene", scene, stream.last))
                continue
            before = stream.sent.get(view)
            change = full(scene) if before is None else difference(before, scene)
            stream.sent[view] = scene
            if change is not None:
                events.append(("scene", {"api": API_VERSION, **change}, stream.last))
        return events

    def _scene(self, view: str, mode: str | None, revision: int) -> Json | None:
        """A view's scene, computed once a revision for every stream that follows it; None
        while the project doesn't load, `removed` once the view is gone."""
        key = (view, mode)
        kept = self._scenes.get(key)
        if kept is not None and kept[0] == revision:
            return kept[1]
        scene: Json | None
        try:
            scene = self.session.scene(view, mode).scene  # type: ignore[arg-type]
        except ProjectLoadError:
            scene = None
        except UnknownReference:
            scene = {"view": view, "removed": True}
        self._scenes[key] = (revision, scene)
        return scene

    def views(self, refs: Iterable[str]) -> list[str]:
        found: list[str] = []
        for ref in refs:
            resolved = self.session.resolve(ref)
            if resolved.record_type != "view":
                raise UsageError(f"{ref} is a {resolved.record_type}, not a view")
            found.append(resolved.id)
        return found


# ---- the application

SERVER = web.AppKey("server", Server)


def app(
    session: Session, actor: Actor, *, watch: bool = True, keepalive: float = KEEPALIVE
) -> web.Application:
    """The aiohttp application; `watch=False` leaves file watching out (tests)."""
    server = Server(session, actor, keepalive)
    application = web.Application(middlewares=[_guard])
    application[SERVER] = server
    application.add_routes(
        [
            web.get("/", _index),
            web.post("/api/v0/{operation}", _operation),
            web.get("/api/v0/events", _events),
            web.static("/app/", bundle() or STATIC),
        ]
    )

    async def watching(_: web.Application) -> AsyncIterator[None]:
        stop = asyncio.Event()
        task = asyncio.create_task(server.watch(stop)) if watch else None
        yield
        stop.set()
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    async def closing(_: web.Application) -> None:
        server.closing = True
        for stream in server.streams:
            stream.wake.set()

    async def cleanup(_: web.Application) -> None:
        server.worker.shutdown(wait=False, cancel_futures=True)

    application.cleanup_ctx.append(watching)
    application.on_shutdown.append(closing)
    application.on_cleanup.append(cleanup)
    return application


def serve(
    session: Session,
    actor: Actor,
    port: int = PORT,
    open_browser: bool = False,
    started: Callable[[str], None] = print,
) -> None:
    """Serve until interrupted (Ctrl-C) or terminated. Raises OSError if the port can't be
    listened on."""

    async def main() -> None:
        runner = web.AppRunner(app(session, actor), handle_signals=False)
        await runner.setup()
        stop = asyncio.Event()
        with contextlib.suppress(NotImplementedError):  # Windows has no signal handlers
            asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, stop.set)
        try:
            await web.TCPSite(runner, HOST, port).start()
            url = f"http://localhost:{port}/"
            started(url)
            if open_browser:
                webbrowser.open(url)
            await stop.wait()
        finally:
            await runner.cleanup()

    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(main())


# ---- handlers


def _json(body: Json, status: int = 200) -> web.Response:
    return web.Response(
        text=json.dumps(body, ensure_ascii=False),
        status=status,
        content_type="application/json",
        headers={"Cache-Control": "no-store"},
    )


def _error(error: PernoctaError, status: int | None = None) -> web.Response:
    return _json(error.to_json(), status or STATUS.get(type(error), 500))


def _refused(status: int, message: str) -> web.Response:
    return _json({"api": API_VERSION, "error": {"type": "Refused", "message": message}}, status)


@web.middleware
async def _guard(
    request: web.Request, handler: Callable[[web.Request], Awaitable[web.StreamResponse]]
) -> web.StreamResponse:
    """§4: the server's own host and origin only, and JSON for operations."""
    transport = request.transport
    port = transport.get_extra_info("sockname")[1] if transport is not None else None
    if request.host not in (f"localhost:{port}", f"127.0.0.1:{port}"):
        return _refused(403, f"this server answers to localhost:{port} only")
    origin = request.headers.get("Origin")
    if origin is not None and origin != f"http://{request.host}":
        return _refused(403, "requests from other pages are refused")
    if request.method == "POST" and request.content_type != "application/json":
        return _refused(415, "operations take Content-Type: application/json")
    return await handler(request)


async def _index(_: web.Request) -> web.FileResponse:
    """The web app's page, or, until it has been built, a page that says so."""
    built = bundle()
    page = built / "index.html" if built is not None else STATIC / "index.html"
    return web.FileResponse(page, headers={"Cache-Control": "no-cache"})


async def _operation(request: web.Request) -> web.Response:
    server = request.app[SERVER]
    name = request.match_info["operation"]
    operation = OPERATIONS.get(name)
    if operation is None:
        known = ", ".join(sorted(OPERATIONS))
        return _error(UsageError(f"no operation {name!r}: one of {known}"), 404)
    try:
        params: object = await request.json()
    except ValueError:
        return _error(UsageError("the body isn't JSON"))
    if not isinstance(params, dict):
        return _error(UsageError("the body is a JSON object of parameters"))
    try:
        result = await server.run(operation.call, server.session, params, server.actor)
    except PernoctaError as error:
        await server.publish()  # a failed load is a revision too
        return _error(error)
    except Exception:
        log.exception("%s failed", name)
        body = {"type": "InternalError", "message": f"{name} failed inside the server"}
        return _json({"api": API_VERSION, "error": body}, 500)
    await server.publish()
    return _json(result.to_json())


async def _events(request: web.Request) -> web.StreamResponse:
    server = request.app[SERVER]
    query = request.query
    since = request.headers.get("Last-Event-ID") or query.get("since")
    try:
        last = None if since is None else int(since)
    except ValueError:
        return _error(UsageError(f"since is a revision number, not {since!r}"))
    mode = query.get("mode")
    if mode not in (None, "centered", "focused"):
        return _error(UsageError("mode is centered or focused"))
    refs = [r for r in query.get("views", "").split(",") if r.strip()]
    try:
        views = await server.run(server.views, refs)
    except PernoctaError as error:
        return _error(error)
    stream = _Stream(views, mode, last)
    response = web.StreamResponse(
        headers={"Content-Type": "text/event-stream", "Cache-Control": "no-store"}
    )
    await response.prepare(request)
    server.streams.add(stream)
    try:
        while not server.closing:
            stream.wake.clear()
            for name, data, number in await server.run(server.step, stream):
                text = json.dumps(data, ensure_ascii=False)
                await response.write(f"id: {number}\nevent: {name}\ndata: {text}\n\n".encode())
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stream.wake.wait(), server.keepalive)
                continue
            await response.write(b": keepalive\n\n")
    except ConnectionResetError:
        pass
    finally:
        server.streams.discard(stream)
    return response
