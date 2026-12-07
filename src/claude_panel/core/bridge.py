"""Bridge between the Qt UI and the Claude Agent SDK.

The SDK is asyncio-based; Qt has its own event loop. The bridge runs an asyncio
loop in a daemon thread and talks to the UI only through Qt signals (which are
queued across threads). Permission requests block the SDK on a Future until the
user clicks Permitir / Denegar in the UI: nothing runs without that click.

To save RAM, the window calls `suspend()` after a while without use: the
`claude` CLI process (~150 MB) exits but `session_id` is kept, so the next
`wake()` or `send()` reconnects with `resume` and the conversation goes on.
"""

import asyncio
import contextlib
import threading
import time
import uuid
from concurrent.futures import Future

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    PermissionResultAllow,
    PermissionResultDeny,
    RateLimitEvent,
    ResultMessage,
    StreamEvent,
    SystemMessage,
    ToolUseBlock,
)
from PySide6.QtCore import QObject, Signal

from claude_panel.config import CLAUDE_BIN, SESSION_DIR, SYSTEM_PROMPT_APPEND, USER_NAME
from claude_panel.core.images import image_message
from claude_panel.core.tools import describe_tool, summarize_tool
from claude_panel.core.usage import context_gauge, rate_limit_gauges


class ClaudeBridge(QObject):
    ready = Signal()
    turn_started = Signal()  # a new assistant message begins
    text_delta = Signal(str)  # streamed text
    tool_used = Signal(str)  # one-line summary
    permission_requested = Signal(str, str, str)  # request id, title, detail
    finished = Signal(str)  # error message or ""
    context_usage = Signal(object)  # Gauge
    rate_limits = Signal(object, float)  # {key: Gauge}, event time
    warning = Signal(str)
    model_failed = Signal(str)  # message; bridge.model was reverted

    def __init__(self, model: str, effort: str):
        super().__init__()
        self.model = model
        self.effort = effort
        self.session_id: str | None = None
        self._client: ClaudeSDKClient | None = None
        self._pending: dict[str, asyncio.Future] = {}
        self.suspended = False
        self._loop = asyncio.new_event_loop()
        threading.Thread(target=self._loop.run_forever, daemon=True).start()
        self._connection: Future = self._submit(self._connect())

    # ------------------------------------------------------------ public API (UI thread)
    def send(self, text: str, images: list[tuple[str, str]]) -> None:
        self._submit(self._turn(text, images))

    def answer_permission(self, request_id: str, allowed: bool) -> None:
        fut = self._pending.get(request_id)
        if fut and not fut.done():
            self._loop.call_soon_threadsafe(fut.set_result, allowed)

    def stop(self) -> None:
        if self._client:
            self._submit(self._client.interrupt())

    def set_model(self, model: str) -> None:
        previous, self.model = self.model, model
        self._submit(self._apply_model(model, previous))

    def set_effort(self, effort: str) -> None:
        # Effort cannot change live: reconnect and resume the same conversation.
        self.effort = effort
        self._restart()

    def new_session(self) -> None:
        self.session_id = None
        self._restart()

    def resume(self, session_id: str) -> None:
        self.session_id = session_id
        self._restart()

    def suspend(self) -> None:
        """Stop the CLI process to free memory; the conversation is kept."""
        if self._client is None or self.suspended:
            return
        self.suspended = True
        self._submit(self._suspend())

    def wake(self) -> None:
        """Reconnect in the background after `suspend()` (e.g. when the window shows)."""
        if self.suspended:
            self.suspended = False
            self._connection = self._submit(self._connect())

    def close(self) -> None:
        if self._client:
            try:
                self._submit(self._client.disconnect()).result(timeout=3)
            except Exception:  # noqa: BLE001 - shutting down anyway
                pass

    # ------------------------------------------------------------ connection
    def _submit(self, coro) -> Future:
        return asyncio.run_coroutine_threadsafe(coro, self._loop)

    def _options(self) -> ClaudeAgentOptions:
        SESSION_DIR.mkdir(parents=True, exist_ok=True)
        return ClaudeAgentOptions(
            cwd=str(SESSION_DIR),
            cli_path=str(CLAUDE_BIN),
            model=self.model,
            effort=self.effort,
            resume=self.session_id,
            permission_mode="default",
            setting_sources=["project"],
            system_prompt={"type": "preset", "preset": "claude_code", "append": SYSTEM_PROMPT_APPEND},
            include_partial_messages=True,
            can_use_tool=self._ask_permission,
        )

    async def _connect(self) -> None:
        self.suspended = False
        try:
            client = ClaudeSDKClient(options=self._options())
            await client.connect()
            self._client = client  # only after a successful connect
            self.ready.emit()
            if self.session_id:
                await self._emit_context()
        except Exception as e:  # noqa: BLE001 - shown to the user
            self.finished.emit(f"No pude iniciar Claude: {e}")

    async def _reconnect(self) -> None:
        if self._client:
            try:
                await self._client.disconnect()
            except Exception:  # noqa: BLE001
                pass
            self._client = None
        await self._connect()

    async def _suspend(self) -> None:
        client, self._client = self._client, None  # a turn started meanwhile reconnects
        if client:
            with contextlib.suppress(Exception):
                await client.disconnect()

    def _restart(self) -> None:
        for fut in list(self._pending.values()):  # deny anything still waiting
            if not fut.done():
                self._loop.call_soon_threadsafe(fut.set_result, False)
        self._connection = self._submit(self._reconnect())

    async def _ready_client(self) -> ClaudeSDKClient | None:
        await asyncio.wrap_future(self._connection)
        if self._client is None:  # first connect failed: retry once
            self._connection = self._submit(self._connect())
            await asyncio.wrap_future(self._connection)
        return self._client

    # ------------------------------------------------------------ permissions
    async def _ask_permission(self, tool_name, tool_input, ctx):
        request_id = ctx.tool_use_id or str(uuid.uuid4())
        title = ctx.title or f"Claude quiere usar {tool_name}"
        fut = self._loop.create_future()
        self._pending[request_id] = fut
        self.permission_requested.emit(request_id, title, describe_tool(tool_name, tool_input))
        allowed = await fut
        self._pending.pop(request_id, None)
        if allowed:
            return PermissionResultAllow()
        return PermissionResultDeny(message=f"{USER_NAME} denegó este permiso.")

    # ------------------------------------------------------------ turns
    async def _turn(self, text: str, images: list[tuple[str, str]]) -> None:
        try:
            client = await self._ready_client()
            if client is None:
                return
            if images:

                async def stream():
                    yield image_message(images, text)

                await client.query(stream())
            else:
                await client.query(text)
            self.turn_started.emit()
            async for msg in client.receive_response():
                await self._handle(msg)
        except Exception as e:  # noqa: BLE001 - shown to the user
            self.finished.emit(f"Error: {e}")

    async def _handle(self, msg) -> None:
        if isinstance(msg, StreamEvent):
            if msg.parent_tool_use_id is not None:  # sub-agent output: skip
                return
            ev = msg.event
            if ev.get("type") == "content_block_delta":
                delta = ev.get("delta", {})
                if delta.get("type") == "text_delta":
                    self.text_delta.emit(delta.get("text", ""))
            elif ev.get("type") == "message_start":
                self.turn_started.emit()
        elif isinstance(msg, AssistantMessage) and msg.parent_tool_use_id is None:
            for block in msg.content:
                if isinstance(block, ToolUseBlock):
                    self.tool_used.emit(summarize_tool(block.name, block.input))
        elif isinstance(msg, SystemMessage) and msg.subtype == "init":
            self.session_id = msg.data.get("session_id") or self.session_id
        elif isinstance(msg, RateLimitEvent):
            info = msg.rate_limit_info
            gauges = rate_limit_gauges(info.raw, info.rate_limit_type, info.utilization, info.resets_at)
            if gauges:
                self.rate_limits.emit(gauges, time.time())
        elif isinstance(msg, ResultMessage):
            self.session_id = msg.session_id or self.session_id
            error = ""
            if msg.is_error:
                error = "; ".join(msg.errors or []) or (msg.result or "Error")
            await self._emit_context()
            self.finished.emit(error)

    async def _emit_context(self) -> None:
        try:
            self.context_usage.emit(context_gauge(await self._client.get_context_usage()))
        except Exception:  # noqa: BLE001 - gauge is optional
            pass

    async def _apply_model(self, model: str, previous: str) -> None:
        try:
            client = await self._ready_client()
            if client:
                await client.set_model(model)
                await self._emit_context()
        except Exception as e:  # noqa: BLE001 - shown to the user
            self.model = previous
            self.model_failed.emit(f"No pude cambiar al modelo «{model}»: {e}")
