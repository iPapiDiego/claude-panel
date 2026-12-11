"""Which provider each chat of this app was held with (the history shows it; a chat is resumed with its own).

Only the id of the provider is kept here, never a key. The file notes `since`: when the app first ran with providers.
So a chat is known in one of two ways:
  - it has a record (written once, when the chat got its id: later switches never change it), or
  - it was last used BEFORE `since`: the app only had Claude then, so it is Claude's.
Anything else is UNKNOWN (`provider_of` returns None): the record is missing and the chat is recent, so nobody
can tell. It is never assumed to be Claude's: the history says «proveedor desconocido».
"""

import json
import re
import time
from datetime import datetime
from pathlib import Path

from claude_panel import config
from claude_panel.core import providers
from claude_panel.core.fileio import write_text_atomic

_SESSION_ID = re.compile(r"[0-9a-fA-F-]{8,64}")
MAX_CHATS = 500  # the newest ones; the file does not grow forever
UNKNOWN = "proveedor desconocido"


def _path(path: Path | None) -> Path:
    return path or config.CHAT_PROVIDERS_FILE


def _load(path: Path | None) -> tuple[float | None, dict[str, str]] | None:
    """(`since`, chat id -> provider id); (None, {}) if there is no file yet; None if there is one that cannot be read.

    The first version of the file was just the dictionary of chats.
    """
    try:
        data = json.loads(_path(path).read_text())
    except FileNotFoundError:
        return None, {}
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    chats = data["chats"] if isinstance(data.get("chats"), dict) else {k: v for k, v in data.items() if k != "since"}
    since = data.get("since")
    return (float(since) if isinstance(since, int | float) else None), {
        k: v for k, v in chats.items() if _SESSION_ID.fullmatch(str(k)) and isinstance(v, str)
    }


def _read(path: Path | None) -> tuple[float | None, dict[str, str]]:
    """`_load`, with an unreadable file as «no records»: those chats stay unknown, never assumed Claude's."""
    return _load(path) or (None, {})


def _write(since: float, chats: dict[str, str], path: Path | None) -> None:
    try:
        write_text_atomic(_path(path), json.dumps({"since": since, "chats": dict(list(chats.items())[-MAX_CHATS:])}))
    except OSError:
        pass


def load(path: Path | None = None) -> dict[str, str]:
    """The records: chat id -> provider id."""
    return _read(path)[1]


def since(path: Path | None = None) -> float | None:
    """When the app first ran with providers (seconds since the epoch); None if it has not written it yet."""
    return _read(path)[0]


def start(path: Path | None = None) -> None:
    """Note the day the providers began, once. Call it at the start of the app."""
    loaded = _load(path)
    if loaded is None:
        return  # there is a file and it cannot be read: a new `since` would turn every chat before now into Claude's
    started, chats = loaded
    if started is None:
        _write(time.time(), chats, path)


def remember(session_id: str | None, provider_id: str, path: Path | None = None) -> None:
    """Note that this chat is with this provider. Only the first time: a chat never changes provider."""
    if not session_id or not _SESSION_ID.fullmatch(session_id):
        return
    loaded = _load(path)
    if loaded is None:
        return  # unreadable: writing over it would lose the records and `since` it still has
    started, chats = loaded
    if session_id in chats:
        return
    chats[session_id] = provider_id
    _write(time.time() if started is None else started, chats, path)


def provider_of(
    session_id: str | None,
    modified: datetime | float | None = None,
    records: tuple[float | None, dict[str, str]] | None = None,
) -> providers.Provider | None:
    """The provider of a chat, or None if nobody can tell (see the top of this file).

    `modified`: when the chat was last used (a datetime or seconds); without it a chat with no record is unknown.
    `records`: what `_read` gave, to ask about many chats with one read of the file.
    """
    started, chats = records if records is not None else _read(None)
    known = chats.get(session_id or "")
    if known is not None:
        return providers.get(known)
    when = modified.timestamp() if isinstance(modified, datetime) else modified
    if started is not None and when is not None and when < started:
        return providers.CLAUDE  # before the providers existed the app only talked to Claude
    return None


def records() -> tuple[float | None, dict[str, str]]:
    return _read(None)


def label(provider: providers.Provider | None) -> str:
    return provider.name if provider is not None else UNKNOWN


def same_family(chat: providers.Provider, active: providers.Provider) -> bool:
    """Whether a chat of `chat` can be resumed with `active`.

    Claude by subscription and by API key share their chats (the same models and history); any other pair is a
    different provider.
    """
    return chat.id == active.id or (chat.native_models and active.native_models)
