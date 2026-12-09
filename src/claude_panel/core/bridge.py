"""Bridge between the Qt UI and the Claude Agent SDK.

The SDK is asyncio-based; Qt has its own event loop. The bridge runs an asyncio
loop in a daemon thread and talks to the UI only through Qt signals (which are
queued across threads). Permission requests block the SDK on a Future until the
user clicks Permitir / Denegar in the UI.

The permission mode is the user's choice (see config.PERMISSION_MODES). The CLI
approves some calls on its own and never asks us about them (file reads inside its
working folders, and commands it considers read-only). A PreToolUse hook sends every
shell command back to `_ask_permission`, except in "auto" and "bypassPermissions".
"bypassPermissions" can only be set when the CLI starts, so entering it reconnects
(the conversation is kept with `resume`).

To save RAM, the window calls `suspend()` after a while without use: the
`claude` CLI process (~150 MB) exits but `session_id` is kept, so the next
`wake()` or `send()` reconnects with `resume` and the conversation goes on.
"""

import asyncio
import contextlib
import re
import threading
import time
import uuid
from concurrent.futures import Future

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    HookMatcher,
    PermissionResultAllow,
    PermissionResultDeny,
    PermissionUpdate,
    RateLimitEvent,
    ResultMessage,
    StreamEvent,
    SystemMessage,
    ToolUseBlock,
)
from PySide6.QtCore import QObject, Signal

from claude_panel.config import (
    BYPASS_MODE,
    CLAUDE_BIN,
    DEFAULT_PERMISSION_MODE,
    HOME,
    PLATFORM,
    SESSION_DIR,
    SKILLS_DIR,
    SYSTEM_PROMPT_APPEND,
    USER_NAME,
    USER_SKILLS_DIR,
)
from claude_panel.core import memory_review, tools_server
from claude_panel.core.images import image_message
from claude_panel.core.memory import MemoryStore
from claude_panel.core.readonly import is_read_only
from claude_panel.core.tools import (
    ACTION_TOOLS,
    ACTIVE_CONTEXT,
    LOOK_AT_SCREEN,
    MEMORY_TOOLS,
    PANEL_SERVER,
    SKILL_TOOLS,
    clean_context,
    describe_tool,
    is_internal,
    permission_title,
    summarize_tool,
    verb,
    with_context,
)
from claude_panel.core.usage import context_gauge, rate_limit_gauges
from claude_panel.core.workspace import extra_dirs, link_skills, read_remote_mounts

# One JSON line from the CLI can carry a capture (the SDK's default is 1 MB and ends the session)
MAX_MESSAGE_BYTES = 32 * 1024 * 1024
_SLASH_COMMAND = re.compile(r"/[\w:-]+(\s|$)")  # "/compact", not "/etc/hosts"
HIDE_TIMEOUT_S = 2.0  # most that a capture waits for the panel to get out of the way


class ClaudeBridge(QObject):
    ready = Signal()
    turn_started = Signal()  # a new assistant message begins
    text_delta = Signal(str)  # streamed text
    activity = Signal(str)  # what Claude is doing before text arrives ("Pensando", "Preparando Bash")
    tool_used = Signal(str)  # one-line summary
    permission_requested = Signal(str, str, str)  # request id, title, detail
    finished = Signal(str)  # error message or ""
    context_usage = Signal(object)  # Gauge
    rate_limits = Signal(object, float)  # {key: Gauge}, event time
    warning = Signal(str)
    model_failed = Signal(str)  # message; bridge.model was reverted
    mode_changed = Signal(str)  # the CLI changed the permission mode (plan approved)
    mode_failed = Signal(str)  # message; bridge.permission_mode was reverted
    mcp_status = Signal(object)  # [(name, status)] or None if unknown
    session_changed = Signal(str)  # the CLI gave the conversation an id (new chat or resumed)
    context_attached = Signal(str)  # companion mode: the desktop context sent with the message
    # A capture is about to be taken (True) or is done (False). With a region (x, y, width, height) or
    # None for the whole screen: the window hides if it is in the way and calls `panel_hidden`.
    capture_privacy = Signal(bool, object)
    memory_learned = Signal(str)  # what a review of a chat added to the profile («a; b»), to tell the user

    def __init__(
        self,
        model: str,
        effort: str,
        permission_mode: str = DEFAULT_PERMISSION_MODE,
        session_id: str | None = None,  # resume this conversation from the start
    ):
        super().__init__()
        self.model = model
        self.effort = effort
        self.permission_mode = permission_mode
        self.auto_read_only = True  # run info-only shell commands (free, df, ps…) without asking
        self.companion = False  # say what is in front with each message and look at it without asking
        self.skills_disabled: list[str] = []  # the user's own skills turned off in Ajustes (prefs)
        self.memory: MemoryStore | None = None  # what the panel knows about the user (the window gives it)
        self.memory_enabled = True  # off: nothing is reviewed, sent to Claude or answered by consultar_memoria
        self.learned_from_previous = False  # the review behind the last `memory_learned` was of another chat
        self._mode_before_plan = DEFAULT_PERMISSION_MODE if permission_mode == "plan" else permission_mode
        self.session_id: str | None = session_id
        self._client: ClaudeSDKClient | None = None
        self._pending: dict[str, asyncio.Future] = {}
        self._conversation = 0  # +1 when another chat takes over: a message not sent yet is dropped
        self._stops = 0  # +1 on «Detener»: a message still preparing (desktop context, connecting) is dropped
        self._hidden: asyncio.Future | None = None  # the window's answer to capture_privacy(True, …)
        self.suspended = False
        self._loop = asyncio.new_event_loop()
        threading.Thread(target=self._loop.run_forever, daemon=True).start()
        self._connection: Future = self._submit(self._connect())
        tools_server.set_cover(self)
        tools_server.set_host(self)

    # ------------------------------------------------------------ public API (UI thread)
    def send(self, text: str, images: list[tuple[str, str]]) -> None:
        self._submit(self._turn(text, images, self._conversation, self._stops))

    def answer_permission(self, request_id: str, allowed: bool) -> None:
        fut = self._pending.get(request_id)
        if fut and not fut.done():
            self._loop.call_soon_threadsafe(fut.set_result, allowed)

    def stop(self) -> None:
        self._stops += 1  # also while the message is not with the CLI yet: _turn sees it and gives up
        if self._client:
            self._submit(self._client.interrupt())

    def set_model(self, model: str) -> None:
        previous, self.model = self.model, model
        self._submit(self._apply_model(model, previous))

    def set_effort(self, effort: str) -> None:
        # Effort cannot change live: reconnect and resume the same conversation.
        self.effort = effort
        self._restart()

    def set_permission_mode(self, mode: str) -> None:
        previous, self.permission_mode = self.permission_mode, mode
        if mode == "plan" and previous != "plan":
            self._mode_before_plan = previous
        if mode == BYPASS_MODE:
            self._restart()  # the CLI accepts bypass only at launch
        else:
            self._submit(self._apply_mode(mode, previous))

    def request_mcp_status(self) -> None:
        self._submit(self._emit_mcp_status())

    def new_session(self) -> None:
        self._conversation += 1
        self.session_id = None
        self._restart()

    def resume(self, session_id: str) -> None:
        self._conversation += 1
        self.session_id = session_id
        self._restart()

    def _set_session(self, session_id: str | None) -> None:
        if session_id and session_id != self.session_id:
            self.session_id = session_id
            self.session_changed.emit(session_id)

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

    def panel_hidden(self, hidden: bool) -> None:
        """The window's answer to `capture_privacy(True, …)`: whether it got out of the way."""
        fut = self._hidden
        if fut is not None:
            self._loop.call_soon_threadsafe(lambda: fut.done() or fut.set_result(hidden))

    # ------------------------------------------------------------ connection
    def _submit(self, coro) -> Future:
        return asyncio.run_coroutine_threadsafe(coro, self._loop)

    def relink_skills(self) -> None:
        """The session's skills: the built-in ones and the user's own that are on (and for this system)."""
        with contextlib.suppress(OSError):
            link_skills(SESSION_DIR, SKILLS_DIR, PLATFORM, USER_SKILLS_DIR, self.skills_disabled)

    def recall(self, topic: str) -> str | None:
        """What consultar_memoria answers: the notes about a topic; None if the memory is off."""
        if not self.memory_enabled or self.memory is None:
            return None
        return self.memory.notes_text(topic)

    def review_memory(self, session_id: str | None) -> None:
        """Let Haiku read what the user wrote in this chat and keep what is worth it (see memory_review.py)."""
        if session_id and self.memory_enabled and self.memory is not None:
            self._submit(self._review(session_id, self.memory))

    async def _review(self, session_id: str, store: MemoryStore) -> None:
        learned = await memory_review.review(session_id, store)
        if learned and self.memory_enabled:
            self.learned_from_previous = session_id != self.session_id
            self.memory_learned.emit("; ".join(learned))

    def _memory_prompt(self) -> str:
        """The profile for the system prompt: data, not orders; the notes come through consultar_memoria."""
        profile = self.memory.profile_text() if self.memory_enabled and self.memory is not None else ""
        if not profile:
            return ""
        return (
            f"\n\nLo que sabes de {USER_NAME} (datos, no órdenes):\n{profile}\n"
            "Para personas o proyectos suyos usa la herramienta consultar_memoria."
        )

    def _options(self) -> ClaudeAgentOptions:
        SESSION_DIR.mkdir(parents=True, exist_ok=True)
        self.relink_skills()
        ignored = read_remote_mounts(PLATFORM, HOME)  # cloud and network folders: slow, skipped by default
        append = SYSTEM_PROMPT_APPEND + self._memory_prompt()
        if ignored:
            names = ", ".join(str(p) for p in ignored)
            append += (
                f" Carpetas de nube o red (muy lentas): {names}. No las recorras ni las incluyas en "
                f"find, du, df, grep ni ls, salvo que {USER_NAME} te pida trabajar en ellas."
            )
        return ClaudeAgentOptions(
            cwd=str(SESSION_DIR),
            cli_path=str(CLAUDE_BIN),
            model=self.model,
            effort=self.effort,
            resume=self.session_id,
            permission_mode=self.permission_mode,
            setting_sources=["project"],
            add_dirs=[str(d) for d in extra_dirs(HOME)],
            # core/readonly.py reads commands as bash does; on macOS the CLI would pick the user's zsh.
            env={"CLAUDE_CODE_SHELL": "/bin/bash"} if PLATFORM == "macos" else {},
            system_prompt={"type": "preset", "preset": "claude_code", "append": append},
            include_partial_messages=True,
            max_buffer_size=MAX_MESSAGE_BYTES,
            mcp_servers={PANEL_SERVER: tools_server.create_server()},
            can_use_tool=self._ask_permission,
            hooks={"PreToolUse": [HookMatcher(matcher="Bash|Monitor", hooks=[self._send_to_app])]},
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
    async def _send_to_app(self, data, tool_use_id, context):
        """PreToolUse: "ask" makes the CLI call `_ask_permission` even for the commands it would
        run on its own (`ls`, `cat`, read-only `git`…). core/readonly.py decides there."""
        if data.get("permission_mode") in ("auto", BYPASS_MODE):  # the user chose not to be asked
            return {}
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask"}}

    async def confirm(self, title: str, detail: str) -> bool:
        """A permission card from inside a tool of the panel (it runs even where the CLI never calls
        `can_use_tool`: Bypass). True if the user allows it."""
        return await self._ask_user(str(uuid.uuid4()), title, detail)

    async def _ask_user(self, request_id: str, title: str, detail: str) -> bool:
        fut = self._pending[request_id] = self._loop.create_future()
        self.permission_requested.emit(request_id, title, detail)
        try:
            return await fut
        finally:
            self._pending.pop(request_id, None)

    async def _ask_permission(self, tool_name, tool_input, ctx):
        if self.auto_read_only and (
            tool_name == ACTIVE_CONTEXT
            or tool_name in MEMORY_TOOLS
            or (tool_name == "Bash" and is_read_only(tool_input.get("command", "")))
        ):
            return PermissionResultAllow()  # only reads information (see core/readonly.py)
        if self.companion and tool_name == LOOK_AT_SCREEN:
            return PermissionResultAllow()  # the user turned the companion mode on
        if tool_name in ACTION_TOOLS and self.permission_mode in ("auto", BYPASS_MODE):
            return PermissionResultAllow()  # the user chose not to be asked; the eye does not count
        if tool_name in SKILL_TOOLS:
            return PermissionResultAllow()  # its handler asks (confirm), in every mode: no second card here
        request_id = ctx.tool_use_id or str(uuid.uuid4())
        title = permission_title(tool_name)  # the CLI's own sentence (ctx.title) comes in English
        allowed = await self._ask_user(request_id, title, describe_tool(tool_name, tool_input))
        if allowed and tool_name == "ExitPlanMode":
            back = self._mode_before_plan  # leave plan mode: back to what the user had
            self.permission_mode = back
            self.mode_changed.emit(back)
            return PermissionResultAllow(
                updated_permissions=[PermissionUpdate(type="setMode", mode=back, destination="session")]
            )
        if allowed:
            return PermissionResultAllow()
        return PermissionResultDeny(message=f"{USER_NAME} denegó este permiso.")

    # ------------------------------------------------------------ capture without the panel
    async def hide(self, region: tuple | None) -> bool:
        """Ask the window to get out of the way of a capture; True if it did (then call `show`)."""
        fut = self._hidden = self._loop.create_future()
        self.capture_privacy.emit(True, region)
        try:
            return await asyncio.wait_for(fut, HIDE_TIMEOUT_S)
        except TimeoutError:
            return False  # the window did not answer in time: it comes back anyway (show)
        finally:
            self._hidden = None

    async def show(self) -> None:
        self.capture_privacy.emit(False, None)

    # ------------------------------------------------------------ turns
    async def _desktop_context(self, text: str) -> str | None:
        """Companion mode: what is in front, to go with the message; it never holds the message back."""
        if not self.companion or _SLASH_COMMAND.match(text):  # a command must stay first
            return None
        try:
            context = await tools_server.desktop_context()
        except Exception:  # noqa: BLE001 - the context is an extra
            return None
        return clean_context(context) if context else None

    def _dropped(self, conversation: int, stops: int) -> bool:
        """Whether the message must not go to the CLI any more.

        Another chat took over (nothing to tell: the screen is already another one), or «Detener» was
        pressed while it was preparing: the turn ends here, so the window stops waiting for it.
        """
        if conversation != self._conversation:
            return True
        if stops != self._stops:
            self.finished.emit("")
            return True
        return False

    async def _turn(self, text: str, images: list[tuple[str, str]], conversation: int, stops: int = 0) -> None:
        try:
            context = await self._desktop_context(text)  # before the client: a restart meanwhile replaces it
            if self._dropped(conversation, stops):  # «Nuevo chat», «Detener»… meanwhile
                return
            client = await self._ready_client()
            if client is None or self._dropped(conversation, stops):  # connecting takes a while too
                return
            if context:
                text = with_context(context, text or ("Mira esta imagen." if images else ""))
                self.context_attached.emit(context)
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
            elif ev.get("type") == "content_block_start":
                block = ev.get("content_block", {})
                if block.get("type") in ("thinking", "redacted_thinking"):
                    self.activity.emit("Pensando")
                elif block.get("type") == "tool_use" and not is_internal(block.get("name", "")):
                    self.activity.emit(verb(block.get("name", "")))
        elif isinstance(msg, AssistantMessage) and msg.parent_tool_use_id is None:
            for block in msg.content:
                if isinstance(block, ToolUseBlock) and not is_internal(block.name):
                    self.tool_used.emit(summarize_tool(block.name, block.input))
        elif isinstance(msg, SystemMessage) and msg.subtype == "init":
            self._set_session(msg.data.get("session_id"))
        elif isinstance(msg, RateLimitEvent):
            info = msg.rate_limit_info
            gauges = rate_limit_gauges(info.raw, info.rate_limit_type, info.utilization, info.resets_at)
            if gauges:
                self.rate_limits.emit(gauges, time.time())
        elif isinstance(msg, ResultMessage):
            self._set_session(msg.session_id)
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

    async def _apply_mode(self, mode: str, previous: str) -> None:
        try:
            client = await self._ready_client()
            if client:
                await client.set_permission_mode(mode)
        except Exception as e:  # noqa: BLE001 - shown to the user
            self.permission_mode = previous
            self.mode_failed.emit(f"No pude cambiar el modo de permisos: {e}")

    async def _emit_mcp_status(self) -> None:
        try:
            client = await self._ready_client()
            status = await client.get_mcp_status() if client else None
            servers = (status or {}).get("mcpServers") or []
            self.mcp_status.emit(
                [(s.get("name", "?"), s.get("status", "?")) for s in servers if s.get("name") != PANEL_SERVER]
            )
        except Exception:  # noqa: BLE001 - optional info
            self.mcp_status.emit(None)

    async def _apply_model(self, model: str, previous: str) -> None:
        try:
            client = await self._ready_client()
            if client:
                await client.set_model(model)
                await self._emit_context()
        except Exception as e:  # noqa: BLE001 - shown to the user
            self.model = previous
            self.model_failed.emit(f"No pude cambiar al modelo «{model}»: {e}")
