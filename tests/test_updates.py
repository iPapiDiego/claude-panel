"""core/updates.py: which release to update to. No network."""

import pytest

from claude_panel.core import updates

BASE = "https://github.com/iPapiDiego/claude-panel/releases"
NEW_BASE = "https://github.com/iPapiDiego/estrela/releases"  # the name the repository is going to have
GITHUB = updates.source({})


def release(version="0.5.0", base=BASE, **changes):
    name = f"claude-panel-{version}-arm64.dmg"
    data = {
        "tag_name": f"v{version}",
        "draft": False,
        "prerelease": False,
        "body": "Cambios",
        "html_url": f"{base}/tag/v{version}",
        "assets": [
            {"name": "otra-cosa.zip", "browser_download_url": f"{base}/download/v{version}/otra-cosa.zip"},
            {"name": name, "browser_download_url": f"{base}/download/v{version}/{name}"},
            {"name": f"{name}.sha256", "browser_download_url": f"{base}/download/v{version}/{name}.sha256"},
        ],
    }
    return {**data, **changes}


@pytest.mark.parametrize(
    ("version", "current", "newer"),
    [
        ("0.4.1", "0.4.0", True),
        ("v0.4.1", "0.4.0", True),
        ("0.10.0", "0.9.9", True),  # numbers, not text
        ("1.0.0", "0.99.99", True),
        ("0.4.0", "0.4.0", False),
        ("0.3.9", "0.4.0", False),
        ("0.5.0-rc1", "0.4.0", False),  # a prerelease is never offered
        ("0.5", "0.4.0", False),
        ("", "0.4.0", False),
        ("0.5.0", "sin versión", False),
    ],
)
def test_is_newer(version, current, newer):
    assert updates.is_newer(version, current) is newer


@pytest.mark.parametrize("base", [BASE, NEW_BASE])
def test_picks_the_dmg_and_its_checksum(base):
    found = updates.newer_release(release(base=base), "0.4.0", GITHUB)
    assert found.version == "0.5.0" and found.notes == "Cambios" and found.page_url == f"{base}/tag/v0.5.0"
    assert found.name == "claude-panel-0.5.0-arm64.dmg"
    assert found.dmg_url == f"{base}/download/v0.5.0/{found.name}" and found.sha_url == f"{found.dmg_url}.sha256"


@pytest.mark.parametrize(("base", "other"), [(BASE, NEW_BASE), (NEW_BASE, BASE)])
def test_the_dmg_and_its_checksum_come_from_the_same_repository(base, other):
    data = release(base=base)
    data["assets"][2] = release(base=other)["assets"][2]
    assert updates.newer_release(data, "0.4.0", GITHUB) is None


@pytest.mark.parametrize(
    "data",
    [
        release(draft=True),
        release(prerelease=True),
        release(version="0.4.0"),
        release(tag_name="nightly"),
        release(assets=[]),
        release(assets=release()["assets"][:2]),  # no .sha256: nothing to check the download against
        release(assets="roto"),
        release(assets=[None, 3]),
        [],
        None,
    ],
)
def test_ignored_releases(data):
    assert updates.newer_release(data, "0.4.0", GITHUB) is None


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/iPapiDiego/claude-panel/releases/download/v0.5.0/x.dmg",
        "https://github.com/otro/claude-panel/releases/download/v0.5.0/x.dmg",
        "https://github.com.evil.example/iPapiDiego/claude-panel/releases/download/v0.5.0/x.dmg",
        "https://github.com@evil.example/iPapiDiego/claude-panel/releases/download/v0.5.0/x.dmg",
        "https://evil.example/iPapiDiego/claude-panel/releases/download/v0.5.0/x.dmg",
        "https://github.com/iPapiDiego/claude-panel/releases/download/../../../otro/x.dmg",
        "https://github.com/iPapiDiego/claude-panel/releases/download/%2e%2e/%2e%2e/x.dmg",
        "file:///tmp/x.dmg",
    ],
)
@pytest.mark.parametrize(("base", "repository"), [(BASE, "claude-panel"), (NEW_BASE, "estrela")])
def test_assets_only_from_this_repository(url, base, repository):
    data = release(base=base)
    data["assets"][1]["browser_download_url"] = url.replace("/claude-panel/", f"/{repository}/")
    assert updates.newer_release(data, "0.4.0", GITHUB) is None


@pytest.mark.parametrize("repository", ["iPapiDiego/estrela-falso", "iPapiDiego/otro", "otro/estrela"])
def test_no_other_repository(repository):
    data = release(base=f"https://github.com/{repository}/releases")  # dmg and checksum together
    assert updates.newer_release(data, "0.4.0", GITHUB) is None


@pytest.mark.parametrize(
    "page", ["https://evil.example/", "https://github.com/iPapiDiego/estrela-falso/releases/tag/v0.5.0"]
)
def test_a_page_somewhere_else_is_replaced_by_the_releases_page(page):
    found = updates.newer_release(release(base=NEW_BASE, html_url=page), "0.4.0", GITHUB)
    assert found.page_url == BASE


def test_the_source_is_github():
    assert GITHUB.api_url == "https://api.github.com/repos/iPapiDiego/claude-panel/releases/latest"
    assert not GITHUB.local


@pytest.mark.parametrize("url", ["http://127.0.0.1:8765/latest.json", "http://localhost:8765/latest.json"])
def test_the_test_variable_works_only_on_this_computer(url):
    found = updates.source({updates.TEST_URL_VAR: url})
    assert found.api_url == url and found.local
    data = release()
    local = url.rsplit("/", 1)[0]
    for asset in data["assets"]:
        asset["browser_download_url"] = f"{local}/{asset['name']}"
    assert updates.newer_release(data, "0.4.0", found).dmg_url == f"{local}/claude-panel-0.5.0-arm64.dmg"
    for base in (BASE, NEW_BASE):
        assert updates.newer_release(release(base=base), "0.4.0", found) is None  # then only from there


@pytest.mark.parametrize(
    "url",
    [
        "https://evil.example/latest.json",
        "http://127.0.0.1.evil.example/latest.json",
        "http://localhost@evil.example/latest.json",
        "http://evil.example/?u=http://localhost",
        "file:///tmp/latest.json",
        "http://[roto",
        "",
    ],
)
def test_the_test_variable_ignores_other_hosts(url):
    assert updates.source({updates.TEST_URL_VAR: url}) == GITHUB


@pytest.mark.parametrize(
    ("url", "allowed"),
    [
        ("https://objects.githubusercontent.com/github-production-release-asset/1?sig=x", True),
        ("https://release-assets.githubusercontent.com/x", True),
        ("https://github.com/iPapiDiego/claude-panel/releases/download/v1/x", True),
        ("https://api.github.com/repositories/1/releases/latest", True),
        ("http://objects.githubusercontent.com/x", False),
        ("https://githubusercontent.com.evil.example/x", False),
        ("https://evil.example/x", False),
        ("http://127.0.0.1/x", False),
    ],
)
def test_redirects_stay_in_github(url, allowed):
    assert updates.allowed_redirect(url, GITHUB) is allowed


def test_checksum_file():
    digest = "a" * 64
    name = "claude-panel-0.5.0-arm64.dmg"
    assert updates.parse_sha256(f"{digest}  {name}\n", name) == digest
    assert updates.parse_sha256(f"{digest.upper()} *{name}\n", name) == digest
    for text in (f"{digest}  otro.dmg", f"{'a' * 63}  {name}", f"{'z' * 64}  {name}", "", "<html>"):
        assert updates.parse_sha256(text, name) is None


@pytest.mark.parametrize(
    ("last", "due"),
    [(None, True), ("ayer", True), (1000.0, False), (1000.0 - 25 * 3600, True), (1000.0 + 3600, True)],
)
def test_once_a_day(last, due):
    assert updates.is_due(last, 1000.0 + 60) is due
