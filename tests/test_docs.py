"""What CLAUDE.md promises the agents that work on this repo, and that the documentation points at things that exist."""

import re
from collections import Counter
from pathlib import Path
from urllib.parse import unquote

from claude_panel import config
from claude_panel.core.tools import ACTION_TOOLS, MEMORY_TOOLS, PANEL_TOOLS, SKILL_TOOLS
from claude_panel.core.tools_server import TOOLS

NOTES = (config.ROOT / "CLAUDE.md").read_text(encoding="utf-8")


def section(title: str) -> str:
    return NOTES.split(f"\n## {title}", 1)[1].split("\n## ", 1)[0]


def test_the_architecture_names_every_module_that_uses_the_sdk():
    package = config.ROOT / "src" / "claude_panel"
    users = {
        path.relative_to(package).as_posix()
        for path in package.rglob("*.py")
        if re.search(r"^\s*from claude_agent_sdk import", path.read_text(encoding="utf-8"), re.MULTILINE)
    }
    assert "core/tools_server.py" in users
    summary = section("Arquitectura")
    assert [user for user in sorted(users) if user.rsplit("/", 1)[1] not in summary] == []


def test_the_permission_rules_cover_the_panel_tools():
    rules = section("Reglas")
    assert "mcp__panel__" in rules
    for tool in PANEL_TOOLS + ACTION_TOOLS + SKILL_TOOLS + MEMORY_TOOLS:
        assert tool.rsplit("__", 1)[1] in rules


def test_the_permission_rules_say_what_the_actions_need():
    rules = " ".join(section("Reglas").split())
    assert "ACTION_TOOLS" in rules and "Auto y Bypass" in rules
    assert "ni el ojo" in rules  # the eye (companion mode) does not approve them


def test_the_permission_rules_say_that_the_memory_tool_only_reads():
    rules = " ".join(section("Reglas").split())
    assert "consultar_memoria" in rules and "solo lectura" in rules and "memoria apagada" in rules
    assert not set(MEMORY_TOOLS) & set(ACTION_TOOLS)


def test_the_permission_rules_say_that_creating_a_skill_always_asks():
    rules = " ".join(section("Reglas").split())
    assert "crear_skill" in rules and "siempre pregunta" in rules and "Bypass" in rules
    assert not set(SKILL_TOOLS) & set(ACTION_TOOLS)  # in ACTION_TOOLS it would run alone in Auto and Bypass


def test_the_server_gives_exactly_the_tools_the_rules_know():
    known = PANEL_TOOLS + ACTION_TOOLS + SKILL_TOOLS + MEMORY_TOOLS
    assert {tool.name for tool in TOOLS} == {name.rsplit("__", 1)[1] for name in known}


def test_the_permission_rules_say_that_the_session_configuration_is_protected():
    rules = " ".join(section("Reglas").split())
    assert "_protect_session" in rules and ".mcp.json" in rules and "deniega" in rules
    assert "Write|Edit|MultiEdit|NotebookEdit" in rules


ROOT = config.ROOT
PACKAGE = ROOT / "src" / "claude_panel"
# Every document for its links. ROADMAP and the plans name files that do not exist yet, or no longer do, and the notes
# of a release tell what was true then: their paths are not checked.
LINKED = [ROOT / name for name in ("README.md", "CLAUDE.md", "ROADMAP.md", "assets/providers/README.md")]
LINKED += sorted((ROOT / "docs").rglob("*.md"))
CURRENT = [ROOT / name for name in ("README.md", "CLAUDE.md")]
CURRENT += [ROOT / "docs" / f"{name}.md" for name in ("arquitectura", "componentes", "agregar-funcion", "decisiones")]
CURRENT += [ROOT / "docs" / "publicar-version.md"]
REPO_FOLDERS = ("src/", "scripts/", "tests/", "docs/", "templates/", "assets/", ".github/", ".claude/hooks/")
PACKAGE_FOLDERS = ("core/", "ui/", "system/", "theme/", "components/", "views/")


def prose(text: str) -> str:
    """The text without its fenced blocks."""
    return re.sub(r"^[ \t]*```.*?^[ \t]*```[ \t]*$", "", text, flags=re.MULTILINE | re.DOTALL)


def anchors(document: Path) -> set[str]:
    """The anchors GitHub makes of the headings."""
    seen: Counter[str] = Counter()
    found = set()
    for heading in re.findall(r"^#{1,6} +(.+?) *$", prose(document.read_text(encoding="utf-8")), re.MULTILINE):
        heading = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading)
        slug = re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")
        found.add(f"{slug}-{seen[slug]}" if seen[slug] else slug)
        seen[slug] += 1
    return found


def broken_links(document: Path, text: str) -> list[str]:
    text = re.sub(r"`[^`\n]*`", "`x`", prose(text))  # what is in backticks is not a link
    broken = []
    for target in re.findall(r"\]\(([^)\s]+)\)|(?:src|href)=\"([^\"]+)\"", text):
        link = target[0] or target[1]
        if re.match(r"[a-z]+:", link):
            continue  # http, mailto: not checked, the tests have no network
        path, _, anchor = link.partition("#")
        destination = document.parent / unquote(path) if path else document
        if not destination.exists() or (anchor and destination.suffix == ".md" and anchor not in anchors(destination)):
            broken.append(link)
    return broken


def braces(path: str) -> list[str]:
    """`install/{linux,macos}.sh` names two files."""
    found = re.search(r"\{([^{}]*,[^{}]*)\}", path)
    if not found:
        return [path]
    head, tail = path[: found.start()], path[found.end() :]
    return [name for option in found[1].split(",") for name in braces(head + option + tail)]


def missing_paths(text: str) -> list[str]:
    """Paths of the repo written in backticks that are not there (placeholders with <…> or * are skipped)."""
    missing = []
    for code in re.findall(r"`([^`\n]+)`", prose(text)):
        for path in braces(code.split()[0] if code.split() else ""):
            path = path.split(":")[0].rstrip(".,;")
            if any(mark in path for mark in ("<", ">", "*", "…", "{", "}", "$", "X.Y.Z")):
                continue
            if path.startswith(REPO_FOLDERS):
                found = (ROOT / path).exists()
            elif path.startswith(PACKAGE_FOLDERS) and path.endswith((".py", "/")):
                found = any((base / path).exists() for base in (PACKAGE, PACKAGE / "ui", ROOT / "templates" / "skills"))
            else:
                continue
            if not found:
                missing.append(path)
    return missing


def undocumented_modules(docs: str, modules: list[str]) -> list[str]:
    """Modules of the package that the docs do not name. Two with one file name need their folder too."""
    names = Counter(Path(module).name for module in modules)
    missing = []
    for module in modules:
        name = Path(module).name
        wanted = name if names[name] == 1 else "/".join(Path(module).parts[-2:])
        if not re.search(rf"(?<![\w.]){re.escape(wanted)}", docs):
            missing.append(module)
    return missing


def test_the_links_of_the_documentation_go_somewhere():
    broken = [
        f"{document.relative_to(ROOT)}: {link}"
        for document in LINKED
        for link in broken_links(document, document.read_text(encoding="utf-8"))
    ]
    assert broken == []


def test_the_paths_the_documentation_names_exist():
    missing = [
        f"{document.relative_to(ROOT)}: {path}"
        for document in CURRENT
        for path in missing_paths(document.read_text(encoding="utf-8"))
    ]
    assert missing == []


def test_every_module_is_documented():
    docs = "".join(
        (ROOT / "docs" / f"{name}.md").read_text(encoding="utf-8") for name in ("arquitectura", "componentes")
    )
    modules = sorted(p.relative_to(PACKAGE).as_posix() for p in PACKAGE.rglob("*.py") if p.name != "__init__.py")
    assert undocumented_modules(docs, modules) == []


def test_the_documentation_checks_do_catch_what_they_look_for():
    readme = ROOT / "README.md"
    text = "[a](docs/no-esta.md) [b](#no-hay-tal-titulo) [c](docs/componentes.md) `[d](nada)`"
    assert broken_links(readme, text) == ["docs/no-esta.md", "#no-hay-tal-titulo"]
    named = "`core/no_esta.py` `scripts/install/{linux,windows}.sh` `core/bridge.py:ClaudeBridge` `<a>/b`"
    assert missing_paths(named) == ["core/no_esta.py", "scripts/install/windows.sh"]
    assert undocumented_modules("theme/orb.py usage.py", ["theme/orb.py", "ui/components/orb.py", "a.py"]) == [
        "ui/components/orb.py",
        "a.py",
    ]
