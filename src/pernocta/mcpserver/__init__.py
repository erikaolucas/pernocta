"""The MCP server (ADR 0028, api.md §8): `pernocta mcp`, a thin layer over one long-lived
session, served over stdio with the official SDK's low-level server.

- **One worker thread.** A session isn't thread-safe (api.md §2), so all session work runs
  on one thread, a piece at a time, while the event loop serves the connection.
- **Tools** are `pernocta.mcpserver.tools`: each returns the API's JSON as structured
  content, and the CLI's text as its text content. Writes are the agent's: the client's
  name, and the model if the agent gives it.
- **Prompts** are `pernocta.mcpserver.prompts`: workflows a person starts, each one
  message carrying what pernocta knows for it.
- **Resources** are api.md §5's URIs: listed for findings, requirements and views, and
  offered as URI templates for every record.
- **Change notifications.** The server watches the files the session read, as
  `Session.watch` does. After each new revision it re-reads every resource a client follows,
  and tells it about those whose content changed: through `subscriptions/listen` streams
  (2026-07-28) and `resources/subscribe` (earlier protocol versions).
"""

from __future__ import annotations

import asyncio
import importlib.metadata
import logging
from collections import Counter
from collections.abc import AsyncGenerator, Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Any

import anyio
import mcp_types as types
import watchfiles
from mcp.server.context import ServerRequestContext
from mcp.server.lowlevel import NotificationOptions, Server
from mcp.server.session import ServerSession
from mcp.server.stdio import stdio_server
from mcp.server.subscriptions import (
    InMemorySubscriptionBus,
    ListenHandler,
    ResourcesListChanged,
    ResourceUpdated,
)
from mcp.shared.exceptions import MCPError
from mcp_types.version import MODERN_PROTOCOL_VERSIONS

from pernocta import text
from pernocta.api import operations as registration
from pernocta.api.errors import PernoctaError
from pernocta.api.results import ChangesResult, Result
from pernocta.api.session import Session
from pernocta.mcpserver import resources
from pernocta.mcpserver.prompts import PROMPTS
from pernocta.mcpserver.resources import RESOURCES
from pernocta.mcpserver.tools import TOOLS, tools

logger = logging.getLogger(__name__)

INSTRUCTIONS = """\
pernocta holds this repository's intended structure: elements (components, stores, \
external systems) nested in a tree, their one-way ports, the typed connections between \
them, invariants such as "nothing reaches the vault except through unlock", and the \
requirements each element satisfies. Elements are bound to the code that implements them.

Before changing code, call `context_for_change` on the element it belongs to (or on a \
requirement): its requirements are the acceptance criteria, linked to their files; its \
ports, connections and neighbours are what the change must keep working; and its \
invariants are what it must not break. Use `get` for one record, and `list` with a \
`query` to find an element or requirement by name. After changing code or structure, \
run `check` and look at the findings it added.

Change the structure with `create`, `update`, `remove` and `use_template`, and add \
requirements with `new_requirement`: each change is checked before it is written, and \
reports the findings it added. Give elements you create a `lifecycle_status`: \
`implementation` for code that exists, `proposed` for an element you suggest. The \
model files under `pernocta/model/` and `pernocta/templates/` are written by pernocta: \
read them, but change them only through these tools. Requirement files are \
Markdown, yours to edit.
"""


def _version() -> str:
    try:
        return importlib.metadata.version("pernocta")
    except importlib.metadata.PackageNotFoundError:
        return "0"


class PernoctaServer:
    """The server for one session. `watch=False` leaves file watching out (tests call
    `refresh` instead); `package` is where the operations it presents are registered (tests
    give a package of their own)."""

    def __init__(
        self,
        session: Session,
        here: Path,
        *,
        watch: bool = True,
        package: str = registration.PACKAGE,
    ) -> None:
        own = package == registration.PACKAGE
        self.tools = {t.name: t for t in (TOOLS if own else tools(package))}
        self.prompts = {p.name: p for p in (PROMPTS if own else registration.prompts(package))}
        self.resources = RESOURCES if own else registration.resources(package)
        self.session = session
        self.here = here
        self.finding_line = text.plain_findings(session.dir, here)
        self.watching = watch
        self.worker = ThreadPoolExecutor(1, thread_name_prefix="pernocta-session")
        self.bus = InMemorySubscriptionBus()
        self._listen = ListenHandler(self.bus)
        self._listened: Counter[str] = Counter()  # URIs followed by listen streams
        # Clients on protocol versions before 2026-07-28, by connection: a request's session
        # sends through its connection, so one kept from any request reaches the client.
        self._clients: dict[object, ServerSession] = {}
        self._legacy: dict[str, set[object]] = {}  # URI → connections that subscribed
        self._sent: dict[str, str | None] = {}  # each followed URI's content when last told
        self._revision: int | None = None  # the last revision clients were told about
        self._listed: set[str] | None = None  # the URIs the resource list had then
        self.server: Server[dict[str, Any]] = Server(
            "pernocta",
            version=_version(),
            title="pernocta",
            instructions=INSTRUCTIONS,
            lifespan=self._lifespan,
            on_list_tools=self._list_tools,
            on_call_tool=self._call_tool,
            on_list_prompts=self._list_prompts,
            on_get_prompt=self._get_prompt,
            on_list_resources=self._list_resources,
            on_list_resource_templates=self._list_resource_templates,
            on_read_resource=self._read_resource,
            on_subscribe_resource=self._subscribe,
            on_unsubscribe_resource=self._unsubscribe,
            on_subscriptions_listen=self._subscriptions_listen,
        )

    async def work[R](self, function: Callable[..., R], *args: Any) -> R:
        """`function` on the worker thread, after whatever is queued before it."""
        return await asyncio.get_running_loop().run_in_executor(self.worker, function, *args)

    def initialization_options(self) -> Any:
        return self.server.create_initialization_options(
            NotificationOptions(resources_changed=True)
        )

    # ---- lifespan and watching

    @asynccontextmanager
    async def _lifespan(self, _: Server[Any]) -> AsyncGenerator[dict[str, Any]]:
        self._revision = (await self.work(self.session.revision)).number
        self._listed = {r.uri for r in await self.work(self._listing)}
        async with anyio.create_task_group() as group:
            if self.watching:
                group.start_soon(self._watch)
            try:
                yield {}
            finally:
                self._listen.close()
                group.cancel_scope.cancel()

    async def _watch(self) -> None:
        """Refresh as the files the session read change, and once a second for changes
        nothing signals (as `Session.watch` does, api.md §4.13)."""
        while True:
            watched = await self.work(self.session.watched)
            async for _ in watchfiles.awatch(  # pyright: ignore[reportUnknownMemberType]
                *watched, step=100, recursive=False, rust_timeout=1000, yield_on_timeout=True
            ):
                await self.refresh()
                if await self.work(self.session.watched) != watched:
                    break  # the inputs moved: watch the new set

    async def refresh(self) -> None:
        """Look for a new revision, and tell clients about what it changed for them."""
        changes: ChangesResult = await self.work(self.session.changes, self._revision or 0)
        if not changes.revisions and not changes.reset:
            return
        self._revision = changes.current
        for uri in sorted(self._followed()):
            content = await self._content(uri)
            if self._sent.get(uri, "") == content:
                continue
            self._sent[uri] = content
            await self.bus.publish(ResourceUpdated(uri=uri))
            for client in sorted(self._legacy.get(uri, ()), key=id):
                if (session := self._clients.get(client)) is not None:
                    await self._send(client, session.send_resource_updated(uri))
        listed = {r.uri for r in await self.work(self._listing)}
        changed = self._listed is not None and listed != self._listed
        self._listed = listed
        if changed:
            await self.bus.publish(ResourcesListChanged())
            for client, session in list(self._clients.items()):
                await self._send(client, session.send_resource_list_changed())

    def _client(self, ctx: ServerRequestContext[Any]) -> object | None:
        """Remember a client on a protocol version before 2026-07-28; returns its key."""
        session = ctx.session
        if session.protocol_version in MODERN_PROTOCOL_VERSIONS:
            return None  # it hears of changes through its listen streams
        client: object = session._connection  # pyright: ignore[reportPrivateUsage]
        self._clients[client] = session
        return client

    async def _send(self, client: object, sending: Any) -> None:
        """A notification to one client; one that has gone is forgotten."""
        try:
            await sending
        except Exception:  # a closed connection: stop telling it anything
            self._clients.pop(client, None)
            for followers in self._legacy.values():
                followers.discard(client)

    def _followed(self) -> set[str]:
        legacy = {uri for uri, followers in self._legacy.items() if followers}
        return legacy | {uri for uri, count in self._listened.items() if count > 0}

    async def _content(self, uri: str) -> str | None:
        """A resource's text, or None when it can't be read (gone, or no project)."""
        try:
            return (await self.work(resources.read, self.session, uri, None, self.resources)).text
        except PernoctaError:
            return None

    async def _follow(self, uri: str) -> None:
        if uri not in self._sent:
            self._sent[uri] = await self._content(uri)

    # ---- tools

    async def _list_tools(
        self, ctx: ServerRequestContext[Any], params: types.PaginatedRequestParams | None
    ) -> types.ListToolsResult:
        self._client(ctx)
        return types.ListToolsResult(
            tools=[
                types.Tool(
                    name=tool.name,
                    title=tool.title,
                    description=tool.description,
                    input_schema=tool.input_schema(),
                    output_schema=tool.output_schema(),
                    annotations=types.ToolAnnotations(
                        title=tool.title,
                        read_only_hint=tool.read_only,
                        destructive_hint=tool.destructive,
                        idempotent_hint=tool.read_only,
                        open_world_hint=False,
                    ),
                )
                for tool in self.tools.values()
            ]
        )

    async def _call_tool(
        self, ctx: ServerRequestContext[Any], params: types.CallToolRequestParams
    ) -> types.CallToolResult:
        self._client(ctx)
        tool = self.tools.get(params.name)
        if tool is None:
            raise MCPError(types.INVALID_PARAMS, f"no tool {params.name!r}")
        client = ctx.session.client_params
        name = client.client_info.name if client is not None else None
        try:
            result: Result = await self.work(tool.call, self.session, params.arguments or {}, name)
        except PernoctaError as error:
            return types.CallToolResult(
                content=[types.TextContent(type="text", text=_error_text(error))], is_error=True
            )
        lines = await self.work(tool.lines, result, self.finding_line, self.session.dir, self.here)
        if not tool.read_only:
            await self.refresh()  # a write is a revision at once (api.md §4.13)
        return types.CallToolResult(
            content=[types.TextContent(type="text", text="\n".join(lines))],
            structured_content=result.to_json(),
        )

    # ---- prompts

    async def _list_prompts(
        self, ctx: ServerRequestContext[Any], params: types.PaginatedRequestParams | None
    ) -> types.ListPromptsResult:
        self._client(ctx)
        return types.ListPromptsResult(
            prompts=[
                types.Prompt(
                    name=prompt.name,
                    title=prompt.title,
                    description=prompt.description,
                    arguments=[
                        types.PromptArgument(
                            name=a.name, description=a.description, required=a.required
                        )
                        for a in prompt.arguments
                    ],
                )
                for prompt in self.prompts.values()
            ]
        )

    async def _get_prompt(
        self, ctx: ServerRequestContext[Any], params: types.GetPromptRequestParams
    ) -> types.GetPromptResult:
        """A prompt's message, rendered on the worker. Bad arguments, or a reference that
        names nothing, are a protocol error (invalid params) with the error's JSON."""
        self._client(ctx)
        prompt = self.prompts.get(params.name)
        if prompt is None:
            raise MCPError(types.INVALID_PARAMS, f"no prompt {params.name!r}")
        try:
            message = await self.work(
                prompt.text, self.session, params.arguments or {}, self.finding_line, self.here
            )
        except PernoctaError as error:
            raise MCPError(types.INVALID_PARAMS, _error_text(error), error.to_json()) from error
        return types.GetPromptResult(
            description=prompt.description,
            messages=[
                types.PromptMessage(
                    role="user", content=types.TextContent(type="text", text=message)
                )
            ],
        )

    # ---- resources

    def _listing(self) -> list[registration.Listed]:
        """Each resource with one URI, then those the templates name now. A template whose
        listing fails (the project doesn't load) lists nothing."""
        found = [registration.Listed(r.uri, r.name) for r in self.resources if not r.template]
        for resource in self.resources:
            if resource.listed is not None:
                with suppress(PernoctaError):
                    found += resource.listed(self.session)
        return found

    async def _list_resources(
        self, ctx: ServerRequestContext[Any], params: types.PaginatedRequestParams | None
    ) -> types.ListResourcesResult:
        """The resources registered with one URI, and those the templates list."""
        self._client(ctx)
        by_uri = {r.uri: r for r in self.resources if not r.template}
        listed = await self.work(self._listing)
        return types.ListResourcesResult(
            resources=[
                types.Resource(
                    name=item.name,
                    title=item.title,
                    uri=item.uri,
                    description=by_uri[item.uri].description if item.uri in by_uri else None,
                    mime_type=self._media_type(item.uri),
                )
                for item in listed
            ]
        )

    def _media_type(self, uri: str) -> str | None:
        return next((r.media_type for r in self.resources if r.values(uri) is not None), None)

    async def _list_resource_templates(
        self, ctx: ServerRequestContext[Any], params: types.PaginatedRequestParams | None
    ) -> types.ListResourceTemplatesResult:
        return types.ListResourceTemplatesResult(
            resource_templates=[
                types.ResourceTemplate(
                    name=r.name,
                    uri_template=r.uri,
                    description=r.description,
                    mime_type=r.media_type,
                )
                for r in self.resources
                if r.template
            ]
        )

    async def _read_resource(
        self, ctx: ServerRequestContext[Any], params: types.ReadResourceRequestParams
    ) -> types.ReadResourceResult:
        self._client(ctx)
        try:
            found = await self.work(resources.read, self.session, params.uri, None, self.resources)
        except PernoctaError as error:
            raise MCPError(types.INVALID_PARAMS, _error_text(error), error.to_json()) from error
        return types.ReadResourceResult(
            contents=[
                types.TextResourceContents(
                    uri=found.uri, mime_type=found.mime_type, text=found.text
                )
            ]
        )

    # ---- following resources

    async def _subscribe(
        self, ctx: ServerRequestContext[Any], params: types.SubscribeRequestParams
    ) -> types.EmptyResult:
        """`resources/subscribe`, for clients on protocol versions before 2026-07-28."""
        client = self._client(ctx)
        await self._follow(params.uri)
        if client is not None:
            self._legacy.setdefault(params.uri, set()).add(client)
        return types.EmptyResult()

    async def _unsubscribe(
        self, ctx: ServerRequestContext[Any], params: types.UnsubscribeRequestParams
    ) -> types.EmptyResult:
        client = self._client(ctx)
        followers = self._legacy.get(params.uri)
        if followers is not None:
            followers.discard(client)
        return types.EmptyResult()

    async def _subscriptions_listen(
        self, ctx: ServerRequestContext[Any], params: types.SubscriptionsListenRequestParams
    ) -> types.SubscriptionsListenResult:
        """`subscriptions/listen` (2026-07-28): the SDK serves the stream; the server keeps
        count of the URIs it follows, so it knows what to re-read after a revision."""
        uris = list(params.notifications.resource_subscriptions or ())
        for uri in uris:
            await self._follow(uri)
        self._listened.update(uris)
        try:
            return await self._listen(ctx, params)
        finally:
            self._listened.subtract(uris)


def _error_text(error: PernoctaError) -> str:
    """An error as an agent reads it: its type and message, then each problem."""
    body = error.to_json()["error"]
    lines = [f"{body['type']}: {body['message']}"]
    for problem in body.get("problems", []):
        where = problem.get("location", {})
        place = ":".join(str(p) for p in (where.get("file"), where.get("line")) if p) or "pernocta"
        lines.append(f"  {place}: {problem.get('message')}")
    return "\n".join(lines)


def serve(session: Session, here: Path) -> None:
    """Serve MCP over stdin and stdout until the client disconnects."""
    logging.basicConfig(level=logging.WARNING, format="pernocta mcp: %(levelname)s %(message)s")
    server = PernoctaServer(session, here)

    async def main() -> None:
        async with stdio_server() as (read, write):
            await server.server.run(read, write, server.initialization_options())

    try:
        anyio.run(main)
    finally:
        server.worker.shutdown(wait=False, cancel_futures=True)


__all__ = ["INSTRUCTIONS", "PernoctaServer", "serve"]
