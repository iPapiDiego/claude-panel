"""What the app says about itself: author, versions, links and a filled-in issue. No Qt.

Nothing here may identify the user: the issue is posted in public.
"""

import platform
import re
import tomllib
from dataclasses import dataclass
from urllib.parse import quote, urlencode

from claude_panel import config
from claude_panel.core import updates
from claude_panel.system import bundle

APP_NAME = bundle.APP_NAME
MEANING = "Estrela significa «estrella» en portugués y gallego: una luz que te guía en tu PC."
AUTHOR = "Diego AP"
AUTHOR_HANDLE = "iPapiDiego"
PROFILE_URL = f"https://github.com/{updates.REPOSITORY.split('/')[0]}"
REPOSITORY_URL = f"https://github.com/{updates.REPOSITORY}"
LICENSE_URL = f"{REPOSITORY_URL}/blob/main/LICENSE"
NOT_FOUND = "no encontrado"
_ISSUE = "## Qué pasó\n\n\n## Qué esperabas\n\n\n## Datos\n\n```\n{data}\n```\n"


@dataclass(frozen=True)
class Info:
    version: str
    system: str
    claude_code: str
    sdk: str
    python: str
    qt: str


def _sdk_version() -> str:
    import claude_agent_sdk  # here: it is heavy (see docs/arquitectura.md, «Memoria»)

    if version := getattr(claude_agent_sdk, "__version__", None):
        return str(version)
    try:
        dependencies = tomllib.loads((config.ROOT / "pyproject.toml").read_text())["project"]["dependencies"]
        return next(d.split("==")[1] for d in dependencies if d.startswith("claude-agent-sdk=="))
    except (OSError, KeyError, ValueError, StopIteration):
        return NOT_FOUND


def info(version: str, packaged: bool, system: str, claude_code: str, qt: str) -> Info:
    """`claude_code` is what `claude --version` printed: only a leading version number is kept."""
    claude = re.match(r"\s*(\d+\.\d+\.\d+[\w.-]*)", claude_code)
    return Info(
        version if packaged else f"{version} (desarrollo)",
        system,
        claude[1] if claude else NOT_FOUND,
        _sdk_version(),
        platform.python_version(),
        qt,
    )


def as_text(info: Info) -> str:
    """The block «Copiar información» copies."""
    return "\n".join(
        (
            f"{APP_NAME} {info.version}",
            f"Sistema: {info.system}",
            f"Claude Code: {info.claude_code}",
            f"Claude Agent SDK: {info.sdk}",
            f"Python: {info.python}",
            f"Qt: {info.qt}",
        )
    )


def issue_url(info: Info) -> str:
    query = urlencode({"title": "", "body": _ISSUE.format(data=as_text(info))}, quote_via=quote)
    return f"{REPOSITORY_URL}/issues/new?{query}"


def release_notes_url(version: str, packaged: bool) -> str:
    """The notes of this version; from the repository there may be no release of it yet."""
    return f"{updates.RELEASES_PAGE}/tag/v{version}" if packaged else updates.RELEASES_PAGE
