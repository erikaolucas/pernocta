"""The UI server (ADR 0023): operations over HTTP, event streams with scene differences, and
the checks that keep it to its own machine and pages."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
from aiohttp import ClientResponse, StreamReader
from aiohttp.test_utils import TestClient, TestServer
from conftest import REPO, copy_example

from pernocta import api, server
from pernocta.views.diff import apply, difference, full

PACKS = REPO / "tests" / "packs" / "quakelog"
PERSON = api.Actor("person", "tester")
JSON = {"Content-Type": "application/json"}
type Json = dict[str, Any]


@pytest.fixture
def session(tmp_path: Path) -> api.Session:
    copy_example(tmp_path / "repo")
    session = api.open_project(tmp_path / "repo", PACKS)
    session.lock(PERSON)
    return session


def _serve(
    session: api.Session,
    test: Callable[[TestClient[Any, Any]], Awaitable[None]],
    watch: bool = False,
) -> None:
    async def run() -> None:
        application = server.app(session, PERSON, watch=watch, keepalive=0.2)
        async with TestClient(TestServer(application, host="127.0.0.1")) as client:
            await asyncio.wait_for(test(client), 30)

    asyncio.run(run())


async def _call(client: TestClient[Any, Any], operation: str, **params: object) -> tuple[int, Json]:
    response = await client.post(f"/api/v0/{operation}", data=json.dumps(params), headers=JSON)
    return response.status, await response.json()


async def _event(content: StreamReader) -> tuple[str, Json, int]:
    """The next event on a stream, past keepalive comments."""
    fields: dict[str, str] = {}
    while True:
        line = (await content.readline()).decode().rstrip("\n")
        if line.startswith(":"):
            continue
        if not line:
            if fields:
                return fields["event"], json.loads(fields["data"]), int(fields["id"])
            continue
        name, _, value = line.partition(": ")
        fields[name] = value


async def _events_until(
    content: StreamReader, wanted: Callable[[str, Json], bool]
) -> list[tuple[str, Json, int]]:
    seen: list[tuple[str, Json, int]] = []
    while not seen or not wanted(seen[-1][0], seen[-1][1]):
        seen.append(await _event(content))
    return seen


def test_operations(session: api.Session) -> None:
    async def test(client: TestClient[Any, Any]) -> None:
        status, body = await _call(client, "resolve", ref="quakelog")
        assert status == 200 and body["api"] == 0 and body["record_type"] == "element"
        status, body = await _call(client, "enter", ref="quakelog")
        assert status == 200
        view = body["view"]["id"]
        status, body = await _call(client, "scene", view=view, mode="centered")
        assert status == 200 and body["scene"] == session.scene(view, "centered").scene
        status, body = await _call(
            client,
            "create",
            record_type="element",
            fields={"name": "parser", "parents": ["quakelog"]},
            view=view,
            at=[1, 3],
        )
        assert status == 200 and body["created"][0]["path"] == "quakelog.parser"
        status, body = await _call(client, "revision")
        assert status == 200 and body["revision"] >= 2

    _serve(session, test)
    assert session.resolve("quakelog.parser").record_type == "element"


def test_errors(session: api.Session) -> None:
    async def test(client: TestClient[Any, Any]) -> None:
        assert (await _call(client, "get", ref="nowhere"))[0] == 404
        status, body = await _call(client, "get", ref=3)
        assert status == 400 and body["error"]["type"] == "UsageError"
        assert (await _call(client, "get", ref="quakelog", colour="red"))[0] == 400
        assert (await _call(client, "get"))[0] == 400
        assert (await _call(client, "format"))[0] == 404  # not an operation the server offers
        assert (await _call(client, "create", record_type="element", fields={"name": "Bad"}))[
            0
        ] in (400, 409)
        assert (await client.get("/api/v0/get")).status == 405

    _serve(session, test)


def test_refusals(session: api.Session) -> None:
    async def test(client: TestClient[Any, Any]) -> None:
        body = json.dumps({"ref": "quakelog"})
        here = f"http://{client.host}:{client.port}"

        async def post(**headers: str) -> ClientResponse:
            return await client.post("/api/v0/resolve", data=body, headers=headers)

        assert (await post(**JSON)).status == 200
        assert (await post(**JSON, Origin=here)).status == 200
        assert (await post(**JSON, Origin="http://example.com")).status == 403
        assert (await post(**JSON, Host=f"example.com:{client.port}")).status == 403
        assert (await post(**{"Content-Type": "text/plain"})).status == 415
        assert (await client.get("/", headers={"Host": "rebound.example"})).status == 403
        page = await client.get("/", headers={"Host": f"localhost:{client.port}"})
        assert page.status == 200 and "pernocta" in await page.text()
        assert "Access-Control-Allow-Origin" not in page.headers

    _serve(session, test)


def test_streams_send_scene_differences(session: api.Session) -> None:
    view = session.enter("quakelog", PERSON).view.id

    async def test(client: TestClient[Any, Any]) -> None:
        stream = await client.get("/api/v0/events", params={"views": view, "mode": "centered"})
        assert stream.headers["Content-Type"] == "text/event-stream"
        name, first, number = await _event(stream.content)
        assert name == "revision" and first["revision"] == number
        name, scene_change, _ = await _event(stream.content)
        assert name == "scene" and scene_change["full"]
        shown = apply({}, scene_change)
        status, body = await _call(
            client,
            "create",
            record_type="element",
            fields={"name": "parser", "parents": ["quakelog"]},
            view=view,
            at=[1, 3],
        )
        assert status == 200
        new = body["created"][0]["id"]
        seen = await _events_until(stream.content, lambda name, _: name == "scene")
        assert [n for n, _, _ in seen] == ["revision", "scene"]
        revision, change = seen[0][1], seen[1][1]
        assert revision["added"][0]["id"] == new and not change["full"]
        assert new in {b["element"] for b in change["boxes"]["set"]}
        shown = apply(shown, change)
        status, body = await _call(client, "scene", view=view, mode="centered")
        assert _without_revision(shown) == _without_revision(body["scene"])
        # Removing the view ends its differences.
        assert (await _call(client, "remove", ref=view))[0] == 200
        seen = await _events_until(stream.content, lambda name, _: name == "scene")
        assert seen[-1][1]["removed"]
        stream.close()

    _serve(session, test)


def test_streams_resume_and_reset(session: api.Session) -> None:
    async def test(client: TestClient[Any, Any]) -> None:
        current = (await _call(client, "revision"))[1]["revision"]
        await _call(client, "create", record_type="element", fields={"name": "a"})
        stream = await client.get("/api/v0/events", headers={"Last-Event-ID": str(current)})
        name, body, number = await _event(stream.content)
        assert name == "revision" and body["revision"] == number == current + 1
        stream.close()
        stream = await client.get("/api/v0/events", params={"since": "-5"})
        name, body, _ = await _event(stream.content)
        assert name == "revision" and body["reset"]
        stream.close()
        assert (await client.get("/api/v0/events", params={"views": "quakelog"})).status == 400
        assert (await client.get("/api/v0/events", params={"since": "x"})).status == 400

    _serve(session, test)


def test_streams_see_changes_on_disk(session: api.Session) -> None:
    async def test(client: TestClient[Any, Any]) -> None:
        stream = await client.get("/api/v0/events")
        name, _, number = await _event(stream.content)
        assert name == "revision"
        config = session.dir / "pernocta.toml"
        config.write_text(config.read_text(encoding="utf-8") + "\n# edited\n", encoding="utf-8")
        name, body, later = await _event(stream.content)
        assert name == "revision" and later > number and "pernocta.toml" in body["files"]
        stream.close()

    _serve(session, test, watch=True)


def _without_revision(scene: Json) -> Json:
    return {k: v for k, v in scene.items() if k != "revision"}


def test_differences_round_trip(session: api.Session) -> None:
    view = session.enter("quakelog", PERSON).view.id
    old = session.scene(view).scene
    assert difference(old, old) is None
    session.create("element", {"name": "parser", "parents": ["quakelog"]}, actor=PERSON, view=view)
    new = session.scene(view).scene
    change = difference(old, new)
    assert change is not None and not change["full"]
    assert apply(old, change) == {**new, "revision": change["revision"]}
    assert apply({}, full(new)) == new
