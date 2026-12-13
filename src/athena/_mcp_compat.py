"""Standards-compliant JSON-RPC 2.0 MCP server and stdio client fallback for Python 3.9+.

On Python 3.10+, Athena uses the official ``mcp`` Python SDK when installed.
On Python 3.9 (or minimal environments without the ``mcp`` package), this module
provides a zero-external-SDK Model Context Protocol (2025-03-26 / 2024-11-05)
server and subprocess stdio client supporting ``stdio`` and ``streamable-http``
transports, tools, static resources, URI templates, and workflow prompts.
"""

from __future__ import annotations

import asyncio
import contextlib
import inspect
import json
import os
import re
import sys
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


class BuiltinToolAnnotations:
    """Protocol-compatible stand-in for ``mcp.types.ToolAnnotations``."""

    def __init__(self, **values: Any) -> None:
        self._values = dict(values)
        for k, v in values.items():
            setattr(self, k, v)

    def model_dump(self, *, by_alias: bool = False, **_: Any) -> dict[str, Any]:
        return dict(self._values)


@dataclass
class _TextContent:
    type: str = "text"
    text: str = ""


@dataclass
class _ToolDef:
    name: str
    title: str | None
    description: str
    inputSchema: dict[str, Any]
    annotations: Any = None


@dataclass
class _CallToolResult:
    content: list[_TextContent]
    structuredContent: dict[str, Any] | None = None
    isError: bool = False


@dataclass
class _ResourceDef:
    uri: str
    name: str
    title: str | None = None
    description: str = ""
    mimeType: str = "text/plain"


@dataclass
class _ResourceTemplateDef:
    uriTemplate: str
    name: str
    title: str | None = None
    description: str = ""
    mimeType: str = "text/plain"

    @property
    def uri_template(self) -> str:
        return self.uriTemplate


@dataclass
class _ResourceReadItem:
    uri: str
    text: str
    mimeType: str = "text/plain"

    @property
    def content(self) -> str:
        return self.text


@dataclass
class _ReadResourceResult:
    contents: list[_ResourceReadItem]


@dataclass
class _PromptArg:
    name: str
    description: str = ""
    required: bool = False


@dataclass
class _PromptDef:
    name: str
    title: str | None = None
    description: str = ""
    arguments: list[_PromptArg] = field(default_factory=list)


@dataclass
class _PromptMessage:
    role: str
    content: _TextContent


@dataclass
class _GetPromptResult:
    description: str
    messages: list[_PromptMessage]


@dataclass
class _ToolsListResp:
    tools: list[_ToolDef]


@dataclass
class _ResourcesListResp:
    resources: list[_ResourceDef]


@dataclass
class _TemplatesListResp:
    resourceTemplates: list[_ResourceTemplateDef]


@dataclass
class _PromptsListResp:
    prompts: list[_PromptDef]


def _annotation_to_json_schema(ann: Any) -> dict[str, Any]:
    """Convert a Python or string annotation into a clean JSON Schema fragment."""
    if ann is inspect.Parameter.empty or ann is Any:
        return {}
    raw = ann if isinstance(ann, str) else getattr(ann, "__name__", str(ann))
    s = str(raw).strip()
    if "|" in s:
        parts = [p.strip() for p in s.split("|") if p.strip()]
        non_none = [p for p in parts if p not in ("None", "NoneType")]
        has_none = len(non_none) != len(parts)
        if len(non_none) == 1 and has_none:
            base = _annotation_to_json_schema(non_none[0])
            return {"anyOf": [base or {"type": "string"}, {"type": "null"}]}
        return {"anyOf": [_annotation_to_json_schema(p) or {"type": "string"} for p in parts]}
    low = s.lower()
    if low in ("str", "string", "path"):
        return {"type": "string"}
    if low in ("int", "integer"):
        return {"type": "integer"}
    if low in ("float", "number"):
        return {"type": "number"}
    if low in ("bool", "boolean"):
        return {"type": "boolean"}
    if low.startswith(("list", "sequence", "tuple")):
        return {"type": "array"}
    if low.startswith(("dict", "mapping")):
        return {"type": "object"}
    return {"type": "string"}


def _build_function_input_schema(fn: Callable[..., Any]) -> dict[str, Any]:
    sig = inspect.signature(fn)
    props: dict[str, Any] = {}
    required: list[str] = []
    for pname, param in sig.parameters.items():
        if param.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
            continue
        pschema = _annotation_to_json_schema(param.annotation)
        if param.default is inspect.Parameter.empty:
            required.append(pname)
        else:
            pschema["default"] = param.default
        props[pname] = pschema
    schema: dict[str, Any] = {"type": "object", "properties": props}
    if required:
        schema["required"] = required
    return schema


class _LifespanRouter:
    @contextlib.asynccontextmanager
    async def lifespan_context(self, _app: Any) -> AsyncIterator[None]:
        yield


class BuiltinMCPServer:
    """Zero-SDK JSON-RPC 2.0 MCP Server compatible with MCP 1.x/2.x and Python 3.9+."""

    def __init__(
        self,
        name: str = "athena-mcp",
        version: str = "1.4.1",
        instructions: str = "",
    ) -> None:
        self.name = name
        self.version = version
        self.instructions = instructions
        self._tools: dict[str, tuple[_ToolDef, Callable[..., Any]]] = {}
        self._resources: dict[str, tuple[_ResourceDef, Callable[..., Any]]] = {}
        self._templates: list[tuple[_ResourceTemplateDef, re.Pattern[str], Callable[..., Any]]] = []
        self._prompts: dict[str, tuple[_PromptDef, Callable[..., Any]]] = {}

    def tool(
        self,
        name: str | None = None,
        *,
        title: str | None = None,
        description: str | None = None,
        annotations: Any = None,
    ) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        def _decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
            tname = name or fn.__name__
            tdesc = description if description is not None else (inspect.getdoc(fn) or "")
            tdef = _ToolDef(
                name=tname,
                title=title,
                description=tdesc,
                inputSchema=_build_function_input_schema(fn),
                annotations=annotations,
            )
            self._tools[tname] = (tdef, fn)
            return fn

        return _decorator

    def resource(
        self,
        uri: str,
        *,
        name: str | None = None,
        title: str | None = None,
        description: str = "",
        mime_type: str = "text/plain",
    ) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        def _decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
            rname = name or fn.__name__
            rdesc = description or (inspect.getdoc(fn) or "")
            if "{" in uri and "}" in uri:
                pat_str = "^" + re.sub(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", r"(?P<\1>[^/]+)", re.escape(uri).replace(r"\{", "{").replace(r"\}", "}")) + "$"
                tdef = _ResourceTemplateDef(
                    uriTemplate=uri,
                    name=rname,
                    title=title,
                    description=rdesc,
                    mimeType=mime_type,
                )
                self._templates.append((tdef, re.compile(pat_str), fn))
            else:
                rdef = _ResourceDef(
                    uri=uri,
                    name=rname,
                    title=title,
                    description=rdesc,
                    mimeType=mime_type,
                )
                self._resources[uri] = (rdef, fn)
            return fn

        return _decorator

    def prompt(
        self,
        name: str | None = None,
        *,
        title: str | None = None,
        description: str = "",
    ) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        def _decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
            pname = name or fn.__name__
            pdesc = description or (inspect.getdoc(fn) or "")
            sig = inspect.signature(fn)
            pargs = [
                _PromptArg(
                    name=k,
                    required=(p.default is inspect.Parameter.empty),
                )
                for k, p in sig.parameters.items()
                if p.kind not in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)
            ]
            pdef = _PromptDef(name=pname, title=title, description=pdesc, arguments=pargs)
            self._prompts[pname] = (pdef, fn)
            return fn

        return _decorator

    async def list_tools(self) -> list[_ToolDef]:
        return [tdef for tdef, _ in self._tools.values()]

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> _CallToolResult:
        if name not in self._tools:
            raise ValueError(f"Unknown MCP tool: {name}")
        _, fn = self._tools[name]
        kwargs = dict(arguments or {})
        out = fn(**kwargs)
        if inspect.isawaitable(out):
            out = await out
        structured = out if isinstance(out, dict) else None
        txt = json.dumps(out) if not isinstance(out, str) else out
        return _CallToolResult(
            content=[_TextContent(type="text", text=txt)],
            structuredContent=structured,
            isError=False,
        )

    async def list_resources(self) -> list[_ResourceDef]:
        return [rdef for rdef, _ in self._resources.values()]

    async def list_resource_templates(self) -> list[_ResourceTemplateDef]:
        return [tdef for tdef, _, _ in self._templates]

    async def read_resource(self, uri: str) -> list[_ResourceReadItem]:
        uri_str = str(uri)
        if uri_str in self._resources:
            rdef, fn = self._resources[uri_str]
            out = fn()
            if inspect.isawaitable(out):
                out = await out
            return [_ResourceReadItem(uri=uri_str, text=str(out), mimeType=rdef.mimeType)]
        for tdef, pat, fn in self._templates:
            m = pat.match(uri_str)
            if m:
                out = fn(**m.groupdict())
                if inspect.isawaitable(out):
                    out = await out
                return [_ResourceReadItem(uri=uri_str, text=str(out), mimeType=tdef.mimeType)]
        raise ValueError(f"Unknown MCP resource URI: {uri_str}")

    async def list_prompts(self) -> list[_PromptDef]:
        return [pdef for pdef, _ in self._prompts.values()]

    async def get_prompt(self, name: str, arguments: dict[str, Any] | None = None) -> _GetPromptResult:
        if name not in self._prompts:
            raise ValueError(f"Unknown MCP prompt: {name}")
        pdef, fn = self._prompts[name]
        out = fn(**dict(arguments or {}))
        if inspect.isawaitable(out):
            out = await out
        return _GetPromptResult(
            description=pdef.description,
            messages=[_PromptMessage(role="user", content=_TextContent(type="text", text=str(out)))],
        )

    async def handle_jsonrpc(self, req: dict[str, Any]) -> dict[str, Any] | None:
        method = str(req.get("method") or "")
        req_id = req.get("id")
        is_notification = "id" not in req
        params = req.get("params") or {}
        if not isinstance(params, dict):
            params = {}

        if is_notification or method.startswith("notifications/"):
            return None

        try:
            if method == "initialize":
                proto = str(params.get("protocolVersion") or "2025-03-26")
                result: dict[str, Any] = {
                    "protocolVersion": proto,
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "resources": {"subscribe": False, "listChanged": False},
                        "prompts": {"listChanged": False},
                    },
                    "serverInfo": {"name": self.name, "version": self.version},
                    "instructions": self.instructions,
                }
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                tools_out = []
                for t in await self.list_tools():
                    item: dict[str, Any] = {
                        "name": t.name,
                        "description": t.description,
                        "inputSchema": t.inputSchema,
                    }
                    if t.title:
                        item["title"] = t.title
                    if t.annotations is not None:
                        item["annotations"] = t.annotations.model_dump(by_alias=True)
                    tools_out.append(item)
                result = {"tools": tools_out}
            elif method == "tools/call":
                tname = str(params.get("name") or "")
                targs = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
                cres = await self.call_tool(tname, targs)
                result = {
                    "content": [{"type": c.type, "text": c.text} for c in cres.content],
                    "isError": cres.isError,
                }
                if cres.structuredContent is not None:
                    result["structuredContent"] = cres.structuredContent
            elif method == "resources/list":
                result = {
                    "resources": [
                        {
                            "uri": r.uri,
                            "name": r.name,
                            **({"title": r.title} if r.title else {}),
                            "description": r.description,
                            "mimeType": r.mimeType,
                        }
                        for r in await self.list_resources()
                    ]
                }
            elif method == "resources/templates/list":
                result = {
                    "resourceTemplates": [
                        {
                            "uriTemplate": t.uriTemplate,
                            "name": t.name,
                            **({"title": t.title} if t.title else {}),
                            "description": t.description,
                            "mimeType": t.mimeType,
                        }
                        for t in await self.list_resource_templates()
                    ]
                }
            elif method == "resources/read":
                items = await self.read_resource(str(params.get("uri") or ""))
                result = {
                    "contents": [
                        {"uri": i.uri, "mimeType": i.mimeType, "text": i.text}
                        for i in items
                    ]
                }
            elif method == "prompts/list":
                result = {
                    "prompts": [
                        {
                            "name": p.name,
                            **({"title": p.title} if p.title else {}),
                            "description": p.description,
                            "arguments": [
                                {"name": a.name, "description": a.description, "required": a.required}
                                for a in p.arguments
                            ],
                        }
                        for p in await self.list_prompts()
                    ]
                }
            elif method == "prompts/get":
                pname = str(params.get("name") or "")
                pargs = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
                pres = await self.get_prompt(pname, pargs)
                result = {
                    "description": pres.description,
                    "messages": [
                        {"role": m.role, "content": {"type": m.content.type, "text": m.content.text}}
                        for m in pres.messages
                    ],
                }
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Method not found: {method}"},
                }
            return {"jsonrpc": "2.0", "id": req_id, "result": result}
        except ValueError as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32602, "message": str(exc)},
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32603, "message": f"{type(exc).__name__}: {exc}"},
            }

    def streamable_http_app(
        self,
        *,
        stateless_http: bool = True,
        json_response: bool = True,
    ) -> Any:
        """Return an ASGI 3.0 callable handling POST /mcp JSON-RPC 2.0 requests."""
        _ = (stateless_http, json_response)
        server_ref = self

        class _ASGIApp:
            def __init__(self) -> None:
                self.router = _LifespanRouter()

            async def __call__(self, scope: dict[str, Any], receive: Callable[..., Any], send: Callable[..., Any]) -> None:
                if scope.get("type") == "lifespan":
                    while True:
                        msg = await receive()
                        if msg["type"] == "lifespan.startup":
                            await send({"type": "lifespan.startup.complete"})
                        elif msg["type"] == "lifespan.shutdown":
                            await send({"type": "lifespan.shutdown.complete"})
                            return
                if scope.get("type") != "http":
                    return
                if scope.get("method", "GET").upper() != "POST":
                    body = b'{"error":"Method Not Allowed"}'
                    await send(
                        {
                            "type": "http.response.start",
                            "status": 405,
                            "headers": [(b"content-type", b"application/json")],
                        }
                    )
                    await send({"type": "http.response.body", "body": body})
                    return

                chunks: list[bytes] = []
                while True:
                    event = await receive()
                    chunks.append(event.get("body", b""))
                    if not event.get("more_body", False):
                        break
                raw = b"".join(chunks).decode("utf-8", errors="replace")
                try:
                    payload = json.loads(raw)
                except json.JSONDecodeError:
                    err = json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}).encode("utf-8")
                    await send({"type": "http.response.start", "status": 400, "headers": [(b"content-type", b"application/json")]})
                    await send({"type": "http.response.body", "body": err})
                    return

                if isinstance(payload, list):
                    resps = [r for item in payload if isinstance(item, dict) and (r := await server_ref.handle_jsonrpc(item)) is not None]
                    out_bytes = json.dumps(resps).encode("utf-8")
                    status = 200 if resps else 202
                elif isinstance(payload, dict):
                    resp = await server_ref.handle_jsonrpc(payload)
                    if resp is None:
                        out_bytes = b""
                        status = 202
                    else:
                        out_bytes = json.dumps(resp).encode("utf-8")
                        status = 200
                else:
                    out_bytes = b'{"jsonrpc":"2.0","id":null,"error":{"code":-32600,"message":"Invalid Request"}}'
                    status = 400

                await send(
                    {
                        "type": "http.response.start",
                        "status": status,
                        "headers": [(b"content-type", b"application/json")],
                    }
                )
                await send({"type": "http.response.body", "body": out_bytes})

        return _ASGIApp()

    def _run_stdio_sync(self) -> None:
        in_buf = sys.stdin.buffer
        out_buf = sys.stdout.buffer
        loop = asyncio.new_event_loop()
        try:
            while True:
                raw_line = in_buf.readline()
                if not raw_line:
                    break
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line:
                    continue
                try:
                    payload = json.loads(line)
                except json.JSONDecodeError:
                    resp: Any = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
                    out_buf.write((json.dumps(resp) + "\n").encode("utf-8"))
                    out_buf.flush()
                    continue

                if isinstance(payload, list):
                    resps = []
                    for item in payload:
                        if isinstance(item, dict):
                            r = loop.run_until_complete(self.handle_jsonrpc(item))
                            if r is not None:
                                resps.append(r)
                    if resps:
                        out_buf.write((json.dumps(resps) + "\n").encode("utf-8"))
                        out_buf.flush()
                elif isinstance(payload, dict):
                    r = loop.run_until_complete(self.handle_jsonrpc(payload))
                    if r is not None:
                        out_buf.write((json.dumps(r) + "\n").encode("utf-8"))
                        out_buf.flush()
        finally:
            loop.close()

    def _run_http_sync(self, host: str, port: int) -> None:
        server_ref = self

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length") or "0")
                raw = self.rfile.read(length).decode("utf-8", errors="replace")
                try:
                    payload = json.loads(raw)
                except json.JSONDecodeError:
                    body = b'{"jsonrpc":"2.0","id":null,"error":{"code":-32700,"message":"Parse error"}}'
                    self.send_response(400)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return

                resp = asyncio.run(server_ref.handle_jsonrpc(payload)) if isinstance(payload, dict) else None
                if resp is None:
                    self.send_response(202)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                body = json.dumps(resp).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        httpd = ThreadingHTTPServer((host, port), _Handler)
        try:
            httpd.serve_forever()
        finally:
            httpd.server_close()

    async def run_streamable_http_async(self, host: str = "127.0.0.1", port: int = 8765) -> None:
        await asyncio.to_thread(self._run_http_sync, host, port)

    def run(self, *, transport: str = "stdio", host: str = "127.0.0.1", port: int = 8765) -> None:
        if transport == "stdio":
            self._run_stdio_sync()
        elif transport == "streamable-http":
            self._run_http_sync(host, port)
        else:
            raise ValueError(f"Unsupported transport: {transport}")


# --- Real Subprocess Stdio Client (uses official `mcp` when installed, built-in JSON-RPC 2.0 on Python 3.9) ---

try:
    from mcp import ClientSession as ClientSession  # type: ignore[assignment]
    from mcp import StdioServerParameters as StdioServerParameters  # type: ignore[assignment]
    from mcp.client.stdio import stdio_client as stdio_client  # type: ignore[assignment]
except ImportError:

    @dataclass
    class StdioServerParameters:  # type: ignore[no-redef]
        command: str
        args: list[str] = field(default_factory=list)
        env: dict[str, str] | None = None
        cwd: str | None = None

    @contextlib.asynccontextmanager
    async def stdio_client(
        server: StdioServerParameters,
    ) -> AsyncIterator[tuple[asyncio.StreamReader, asyncio.StreamWriter]]:
        env = dict(os.environ)
        if server.env:
            env.update(server.env)
        proc = await asyncio.create_subprocess_exec(
            server.command,
            *server.args,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
            cwd=server.cwd,
        )
        assert proc.stdout is not None and proc.stdin is not None
        try:
            yield proc.stdout, proc.stdin
        finally:
            if proc.stdin is not None and not proc.stdin.is_closing():
                with contextlib.suppress(Exception):
                    proc.stdin.close()
            if proc.returncode is None:
                with contextlib.suppress(ProcessLookupError, OSError):
                    proc.terminate()
                try:
                    await asyncio.wait_for(proc.wait(), timeout=3.0)
                except asyncio.TimeoutError:
                    with contextlib.suppress(ProcessLookupError, OSError):
                        proc.kill()
                    await proc.wait()

    class ClientSession:  # type: ignore[no-redef]
        """Async JSON-RPC 2.0 MCP client over subprocess stdio streams."""

        def __init__(self, read_stream: asyncio.StreamReader, write_stream: asyncio.StreamWriter) -> None:
            self._reader = read_stream
            self._writer = write_stream
            self._next_id = 1

        async def __aenter__(self) -> ClientSession:
            return self

        async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
            return None

        async def _request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
            req_id = self._next_id
            self._next_id += 1
            msg = {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}}
            self._writer.write((json.dumps(msg) + "\n").encode("utf-8"))
            await self._writer.drain()
            while True:
                raw = await self._reader.readline()
                if not raw:
                    raise RuntimeError(f"MCP server closed stdio unexpectedly during {method}")
                line = raw.decode("utf-8", errors="replace").strip()
                if not line:
                    continue
                resp = json.loads(line)
                if isinstance(resp, dict) and resp.get("id") == req_id:
                    if "error" in resp:
                        raise RuntimeError(f"MCP JSON-RPC error: {resp['error']}")
                    res = resp.get("result")
                    return res if isinstance(res, dict) else {}

        async def initialize(self) -> dict[str, Any]:
            res = await self._request(
                "initialize",
                {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "athena-builtin-client", "version": "1.0"},
                },
            )
            notif = {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}
            self._writer.write((json.dumps(notif) + "\n").encode("utf-8"))
            await self._writer.drain()
            return res

        async def list_tools(self) -> _ToolsListResp:
            res = await self._request("tools/list")
            items = [
                _ToolDef(
                    name=str(t.get("name", "")),
                    title=t.get("title"),
                    description=str(t.get("description", "")),
                    inputSchema=dict(t.get("inputSchema") or {}),
                    annotations=BuiltinToolAnnotations(**(t.get("annotations") or {}))
                    if t.get("annotations") is not None
                    else None,
                )
                for t in res.get("tools", [])
            ]
            return _ToolsListResp(tools=items)

        async def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> _CallToolResult:
            res = await self._request("tools/call", {"name": name, "arguments": arguments or {}})
            contents = [
                _TextContent(type=str(c.get("type", "text")), text=str(c.get("text", "")))
                for c in res.get("content", [])
            ]
            sc = res.get("structuredContent")
            return _CallToolResult(
                content=contents,
                structuredContent=sc if isinstance(sc, dict) else None,
                isError=bool(res.get("isError", False)),
            )

        async def list_resources(self) -> _ResourcesListResp:
            res = await self._request("resources/list")
            items = [
                _ResourceDef(
                    uri=str(r.get("uri", "")),
                    name=str(r.get("name", "")),
                    title=r.get("title"),
                    description=str(r.get("description", "")),
                    mimeType=str(r.get("mimeType", "text/plain")),
                )
                for r in res.get("resources", [])
            ]
            return _ResourcesListResp(resources=items)

        async def list_resource_templates(self) -> _TemplatesListResp:
            res = await self._request("resources/templates/list")
            items = [
                _ResourceTemplateDef(
                    uriTemplate=str(t.get("uriTemplate", "")),
                    name=str(t.get("name", "")),
                    title=t.get("title"),
                    description=str(t.get("description", "")),
                    mimeType=str(t.get("mimeType", "text/plain")),
                )
                for t in res.get("resourceTemplates", [])
            ]
            return _TemplatesListResp(resourceTemplates=items)

        async def read_resource(self, uri: str) -> _ReadResourceResult:
            res = await self._request("resources/read", {"uri": str(uri)})
            items = [
                _ResourceReadItem(
                    uri=str(c.get("uri", uri)),
                    text=str(c.get("text", "")),
                    mimeType=str(c.get("mimeType", "text/plain")),
                )
                for c in res.get("contents", [])
            ]
            return _ReadResourceResult(contents=items)

        async def list_prompts(self) -> _PromptsListResp:
            res = await self._request("prompts/list")
            items = [
                _PromptDef(
                    name=str(p.get("name", "")),
                    title=p.get("title"),
                    description=str(p.get("description", "")),
                    arguments=[
                        _PromptArg(
                            name=str(a.get("name", "")),
                            description=str(a.get("description", "")),
                            required=bool(a.get("required", False)),
                        )
                        for a in p.get("arguments", [])
                    ],
                )
                for p in res.get("prompts", [])
            ]
            return _PromptsListResp(prompts=items)

        async def get_prompt(self, name: str, arguments: dict[str, Any] | None = None) -> _GetPromptResult:
            res = await self._request("prompts/get", {"name": name, "arguments": arguments or {}})
            msgs = [
                _PromptMessage(
                    role=str(m.get("role", "user")),
                    content=_TextContent(
                        type=str((m.get("content") or {}).get("type", "text")),
                        text=str((m.get("content") or {}).get("text", "")),
                    ),
                )
                for m in res.get("messages", [])
            ]
            return _GetPromptResult(description=str(res.get("description", "")), messages=msgs)
