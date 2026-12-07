"""Past conversations: list them and turn a transcript into chat items."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal


@dataclass(frozen=True)
class SessionEntry:
    session_id: str
    title: str
    modified: datetime


@dataclass(frozen=True)
class TranscriptItem:
    kind: Literal["user", "assistant", "tool"]
    text: str = ""
    tool_name: str = ""
    tool_input: dict | None = None


# The SDK is imported inside the functions: importing it costs ~0.5 s and ~75 MB,
# and this module is imported by the UI at startup.


def list_entries(directory: Path, limit: int = 40) -> list[SessionEntry]:
    from claude_agent_sdk import list_sessions

    out = []
    for s in list_sessions(directory=str(directory), limit=limit):
        title = (s.custom_title or s.summary or s.first_prompt or "(sin título)").strip()
        out.append(SessionEntry(s.session_id, title, datetime.fromtimestamp((s.last_modified or 0) / 1000)))
    return out


def load_transcript(session_id: str, directory: Path) -> list[TranscriptItem]:
    from claude_agent_sdk import get_session_messages

    return messages_to_items(get_session_messages(session_id, directory=str(directory)))


def messages_to_items(messages) -> list[TranscriptItem]:
    """Objects with `.type` and `.message` (SessionMessage) -> items to draw."""
    items: list[TranscriptItem] = []
    for m in messages:
        content = (m.message or {}).get("content")
        blocks = [{"type": "text", "text": content}] if isinstance(content, str) else (content or [])
        if m.type == "user":
            texts = [b.get("text", "") for b in blocks if b.get("type") == "text"]
            n_images = sum(1 for b in blocks if b.get("type") == "image")
            text = "\n".join(t for t in texts if t).strip()
            if text.startswith("<") and text.endswith(">"):
                continue  # internal CLI messages
            if n_images:
                text = (f"[{n_images} imagen(es)]\n" + text).strip()
            if text:
                items.append(TranscriptItem("user", text))
        elif m.type == "assistant":
            for b in blocks:
                if b.get("type") == "text" and b.get("text", "").strip():
                    items.append(TranscriptItem("assistant", b["text"]))
                elif b.get("type") == "tool_use":
                    items.append(TranscriptItem("tool", tool_name=b.get("name", ""), tool_input=b.get("input") or {}))
    return items
