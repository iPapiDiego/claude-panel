"""Which GitHub release to update to. Pure: the network is in system/updater.py."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from urllib.parse import unquote, urlsplit

REPOSITORY = "iPapiDiego/claude-panel"
API_URL = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPOSITORY}/releases"
# The project is being renamed to «estrela» on GitHub. From then on GitHub redirects the old API address, but the URLs
# inside a release carry the new name. Both repositories are ours, and no other.
_RELEASE_PAGES = (RELEASES_PAGE, "https://github.com/iPapiDiego/estrela/releases")
CHECK_EVERY_S = 24 * 60 * 60
# Only for tests: another place to ask, accepted only if it is this computer.
TEST_URL_VAR = "CLAUDE_PANEL_UPDATE_URL"
_VERSION = re.compile(r"v?(\d+)\.(\d+)\.(\d+)")
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


@dataclass(frozen=True)
class Source:
    api_url: str
    download_bases: tuple[str, ...]  # every file of a release must be under the same one of these
    local: bool = False


@dataclass(frozen=True)
class Release:
    version: str
    notes: str
    page_url: str
    dmg_url: str
    sha_url: str

    @property
    def name(self) -> str:
        return asset_name(self.version)


def asset_name(version: str) -> str:
    return f"claude-panel-{version}-arm64.dmg"


def parse_version(text: str) -> tuple[int, ...] | None:
    """(0, 4, 1) for «0.4.1» or «v0.4.1»; None for anything else, also prereleases."""
    match = _VERSION.fullmatch(text)
    return tuple(int(part) for part in match.groups()) if match else None


def is_newer(version: str, current: str) -> bool:
    new, old = parse_version(version), parse_version(current)
    return new is not None and old is not None and new > old


def is_due(last_check: object, now: float) -> bool:
    """Once a day (also if the clock went back)."""
    if not isinstance(last_check, int | float):
        return True
    return not 0 <= now - last_check < CHECK_EVERY_S


def _is_local(url: str) -> bool:
    try:
        parts = urlsplit(url)
        return parts.scheme == "http" and parts.hostname in _LOCAL_HOSTS and "@" not in parts.netloc
    except ValueError:
        return False


def source(env: Mapping[str, str]) -> Source:
    url = env.get(TEST_URL_VAR, "")
    if url and _is_local(url):
        parts = urlsplit(url)
        return Source(url, (f"{parts.scheme}://{parts.netloc}/",), local=True)
    return Source(API_URL, tuple(f"{page}/download/" for page in _RELEASE_PAGES))


def _is_under(url: object, base: str) -> bool:
    """Same scheme and host as `base`, below its path, with no tricks to climb out of it."""
    if not isinstance(url, str) or any(c in url for c in "%\\ \t\r\n"):
        return False
    try:
        got, wanted = urlsplit(url), urlsplit(base)
    except ValueError:
        return False
    return (
        got.scheme == wanted.scheme
        and got.netloc.lower() == wanted.netloc.lower()
        and got.path.lower().startswith(wanted.path.lower())
        and ".." not in unquote(got.path).split("/")
    )


def allowed_redirect(url: str, source: Source) -> bool:
    """GitHub sends downloads on to its file hosts: https and only there."""
    if source.local:
        return _is_local(url)
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
    except ValueError:
        return False
    github = host in ("github.com", "api.github.com") or host.endswith(".githubusercontent.com")
    return parts.scheme == "https" and github


def newer_release(data: object, current: str, source: Source) -> Release | None:
    """From the JSON of releases/latest: the release to update to, or None.

    Drafts, prereleases, older versions and releases without the .dmg and its .sha256 are ignored.
    """
    if not isinstance(data, dict) or data.get("draft") or data.get("prerelease"):
        return None
    tag = str(data.get("tag_name", ""))
    if not is_newer(tag, current):
        return None
    version = tag.removeprefix("v")
    assets = data.get("assets")
    urls = {
        asset.get("name"): asset.get("browser_download_url")
        for asset in (assets if isinstance(assets, list) else [])
        if isinstance(asset, dict)
    }
    dmg, sha = urls.get(asset_name(version)), urls.get(f"{asset_name(version)}.sha256")
    if not any(_is_under(dmg, base) and _is_under(sha, base) for base in source.download_bases):
        return None
    page = data.get("html_url")
    if not any(_is_under(page, f"{releases}/") for releases in _RELEASE_PAGES):
        page = RELEASES_PAGE
    return Release(version, str(data.get("body") or "").strip(), page, dmg, sha)


def parse_sha256(text: str, name: str) -> str | None:
    """The digest of `name` in the output of `shasum -a 256`."""
    for line in text.splitlines():
        parts = line.split(maxsplit=1)
        if len(parts) == 2 and parts[1].strip().lstrip("*") == name and re.fullmatch(r"[0-9a-fA-F]{64}", parts[0]):
            return parts[0].lower()
    return None
