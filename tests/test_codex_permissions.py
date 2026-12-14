"""What CodexBridge answers to each request of Codex, in every permission mode.

Codex always asks (approval policy «untrusted»); the bridge is what decides. Each test is one turn of the fake
app-server (tests/fake_codex.py) with the requests in it; the answers are read from what the fake received. The answer
is always «accept» or «decline» of that one call: never for the session and never a rule.
"""

import os

import pytest

from claude_panel import config
from claude_panel.core import permissions
from codex_harness import Fake, stop_bridge, wait_until

MODES = [value for _label, value, _help in config.PERMISSION_MODES]
SWITCHES = (False, True)
BYPASS = config.BYPASS_MODE


@pytest.fixture
def fake(tmp_path, monkeypatch):
    fake = Fake(tmp_path, monkeypatch)
    yield fake
    for chat in fake.bridges:
        stop_bridge(chat.bridge)


def command(text, item_id="c1", **fields):
    params = {"itemId": item_id, "kind": "command", "command": text, **fields}
    return ["ask", "item/commandExecution/requestApproval", params]


def change(path, kind="update", move_path=None):
    detail = {"type": kind} if kind != "update" else {"type": kind, "move_path": move_path}
    return {"path": str(path), "kind": detail, "diff": "x"}


def edit_steps(*changes, item_id="f1", **fields):
    """The two halves of a patch: the item says which files, then the approval is asked for."""
    started = {"item": {"type": "fileChange", "id": item_id, "changes": list(changes)}}
    return [
        ["notify", "item/started", started],
        ["ask", "item/fileChange/requestApproval", {"itemId": item_id, **fields}],
    ]


def elicitation(server="gmail", tool="search", args=None, mode="form", meta=True):
    info = {"codex_approval_kind": "mcp_tool_call", "tool_name": tool, "tool_params": args or {"q": "x"}}
    params = {"serverName": server, "mode": mode, "message": "?", "_meta": info if meta else None}
    return ["ask", "mcpServer/elicitation/request", params]


def run(fake, chat, *steps, answer=False):
    """One turn with these requests; (what the bridge answered to each, the cards it showed)."""
    fake.log_file.write_text("")
    cards = len(chat.of("permission_requested"))
    chat.answer = answer
    fake.play(*steps)
    assert chat.turn() == ""
    asked = sum(step[0] == "ask" for step in steps)
    wait_until(lambda: len(fake.answers()) == asked)
    answers = fake.answers()
    for reply in answers:
        result = reply.get("result") or {}
        assert result.get("decision") in (None, "accept", "decline")
        assert result.get("action") in (None, "accept", "decline")
        assert "content" not in result and "scope" not in result or result["scope"] == "turn"
    return answers, chat.of("permission_requested")[cards:]


def chat_in(fake, mode, auto_read_only=True, companion=False):
    chat = fake.bridge()
    chat.bridge.set_permission_mode(mode)
    chat.bridge.auto_read_only = auto_read_only
    chat.bridge.companion = companion
    return chat


# ------------------------------------------------------------ the matrix

ALONE, CARD, NO = "accepted without a card", "a card", "declined without a card"


def expected(case, mode, auto_read_only):
    mode = "default" if mode == "auto" else mode  # there is no Auto with GPT
    if case == "protected edit":
        return NO
    if mode == BYPASS:
        return ALONE
    if case == "read-only bash command" and auto_read_only:
        return ALONE
    if mode == "plan":
        return NO
    if mode == "acceptEdits" and case == "edit":
        return ALONE
    return CARD


def cases():
    session = config.SESSION_DIR
    return {
        "read-only bash command": [command("/bin/bash -lc 'ls -la'")],
        "read-only zsh command": [command("/bin/zsh -lc ls")],  # zsh does not read as bash: never alone
        "writing command": [command("/bin/bash -lc 'touch nuevo'")],
        "git": [command("/bin/bash -lc 'git status'")],
        "edit": edit_steps(change(session / "notas.txt")),
        "protected edit": edit_steps(change(session / ".claude/settings.json")),
        "mcp tool": [elicitation()],
    }


@pytest.mark.parametrize("companion", SWITCHES)
@pytest.mark.parametrize("auto_read_only", SWITCHES)
@pytest.mark.parametrize("mode", MODES)
def test_what_each_mode_answers(fake, mode, auto_read_only, companion):
    chat = chat_in(fake, mode, auto_read_only, companion)
    for name, steps in cases().items():
        for answer in (False, True):
            (reply,), cards = run(fake, chat, *steps, answer=answer)
            result = reply["result"]
            accepted = "accept" in (result.get("decision"), result.get("action"))
            want = expected(name, mode, auto_read_only)
            got = CARD if cards else ALONE if accepted else NO
            assert got == want, (name, answer)
            if want == CARD:
                assert accepted is answer, name


def test_it_covers_every_permission_mode():
    assert MODES == ["default", "plan", "acceptEdits", "auto", BYPASS]


# The calls of tests/test_permissions.py that Codex can make, through the same rules.
@pytest.mark.parametrize("text", ["ls -la", "rm -rf x", "git status"])
@pytest.mark.parametrize("auto_read_only", SWITCHES)
def test_a_bash_command_follows_the_shared_rules(fake, text, auto_read_only):
    chat = chat_in(fake, "default", auto_read_only)
    _, cards = run(fake, chat, command(f"/bin/bash -lc '{text}'"))
    shared = permissions.decide(
        "Bash", {"command": text}, mode="default", auto_read_only=auto_read_only, companion=False
    )
    assert bool(cards) is shared.ask
    if cards:
        assert cards[0][1:] == (shared.title, shared.detail)


@pytest.mark.parametrize(
    "text", ["/tmp/x/bash -lc ls", "/usr/local/bin/fish -c ls", "/bin/bash -i -c ls", "/bin/bash -lc ls extra"]
)
def test_an_unknown_shell_line_is_shown_whole_and_asked(fake, text):
    _, cards = run(fake, chat_in(fake, "default"), command(text))
    assert cards[0][2] == text


def test_the_card_of_a_zsh_command_shows_the_script(fake):
    _, cards = run(fake, chat_in(fake, "default"), command("/bin/zsh -lc 'touch a && rm b'"))
    assert cards[0][1:] == ("Estrela quiere usar Bash", "touch a && rm b")


def test_the_card_says_the_folder_of_a_command_that_runs_elsewhere(fake):
    chat = chat_in(fake, "default")
    _, cards = run(fake, chat, command("/bin/bash -lc 'rm -rf build'", cwd="/otra/carpeta"))
    assert cards[0][2] == "rm -rf build\n\nEn la carpeta: /otra/carpeta"
    for here in (str(config.SESSION_DIR), os.path.realpath(config.SESSION_DIR), None):
        _, cards = run(fake, chat, command("/bin/bash -lc 'rm -rf build'", cwd=here))
        assert cards[0][2] == "rm -rf build"


def test_a_command_as_a_list_is_joined(fake):
    chat = chat_in(fake, "default")
    (reply,), cards = run(fake, chat, command(["/bin/bash", "-lc", "ls"]))
    assert reply["result"] == {"decision": "accept"} and not cards
    _, cards = run(fake, chat, command(["touch", "a b"]))
    assert cards[0][2] == "touch 'a b'"


@pytest.mark.parametrize(
    "step",
    [
        command(None, networkApprovalContext={"host": "x.com", "protocol": "https"}),
        command(None),
        command("ls", kind="writeStdin"),
        command("ls", kind="humanCommand"),
    ],
)
@pytest.mark.parametrize("mode", ["default", BYPASS])
def test_what_is_not_a_command_to_run_is_declined(fake, step, mode):
    chat = chat_in(fake, mode)
    (reply,), cards = run(fake, chat, step, answer=True)
    assert reply["result"] == {"decision": "decline"} and not cards
    assert chat.of("warning")


# ------------------------------------------------------------ protected paths


def protected_paths():
    session, home = config.SESSION_DIR, config.CODEX_HOME
    return {
        "settings": [change(session / ".claude/settings.json", "add")],
        "agents": [change(session / ".claude/agents/x.md")],
        "mcp": [change(session / ".mcp.json")],
        "codex home": [change(home / "config.toml")],
        "codex rules": [change(home / "rules/a.rules", "add")],
        "a .codex of a project": [change("/tmp/proyecto/.codex/config.toml")],
        "the user's codex": [change("~/.codex/config.toml")],
        "relative": [change("../codex-home/config.toml")],
        "moved there": [change(session / "a.json", move_path=str(session / ".claude/settings.json"))],
        "moved from there": [change(session / ".mcp.json", move_path=str(session / "a.json"))],
        "one of several": [change(session / "ok.txt", "add"), change(session / ".mcp.json", "delete")],
        "empty path": [change("")],
    }


PROTECTED = (
    "settings",
    "agents",
    "mcp",
    "codex home",
    "codex rules",
    "a .codex of a project",
    "the user's codex",
    "relative",
    "moved there",
    "moved from there",
    "one of several",
    "empty path",
)


@pytest.mark.parametrize("name", PROTECTED)
@pytest.mark.parametrize("mode", MODES)
def test_the_app_settings_cannot_be_changed_in_any_mode(fake, mode, name):
    chat = chat_in(fake, mode)
    (reply,), cards = run(fake, chat, *edit_steps(*protected_paths()[name]), answer=True)
    assert reply["result"] == {"decision": "decline"} and not cards
    assert chat.of("warning")


def test_a_link_into_the_codex_home_is_followed(fake):
    chat = chat_in(fake, BYPASS)
    chat.wait("ready")
    (config.SESSION_DIR / "atajo").symlink_to(config.CODEX_HOME, target_is_directory=True)
    (reply,), _ = run(fake, chat, *edit_steps(change(config.SESSION_DIR / "atajo/config.toml")))
    assert reply["result"] == {"decision": "decline"}


def test_a_grant_of_a_protected_folder_is_declined(fake):
    chat = chat_in(fake, BYPASS)
    steps = edit_steps(change("/tmp/a.txt"), grantRoot=str(config.CODEX_HOME))
    (reply,), _ = run(fake, chat, *steps)
    assert reply["result"] == {"decision": "decline"}


def test_the_users_own_skills_of_the_session_can_be_written(fake):
    chat = chat_in(fake, "acceptEdits")
    skill = config.SESSION_DIR / ".claude/skills/mia/SKILL.md"
    (reply,), cards = run(fake, chat, *edit_steps(change(skill, "add")))
    assert reply["result"] == {"decision": "accept"} and not cards


@pytest.mark.parametrize("mode", ["default", "acceptEdits", BYPASS])
def test_a_patch_without_its_files_is_declined(fake, mode):
    chat = chat_in(fake, mode)
    ask_only = ["ask", "item/fileChange/requestApproval", {"itemId": "unknown"}]
    for steps in ([ask_only], edit_steps(), edit_steps("not a change")):
        (reply,), cards = run(fake, chat, *steps, answer=True)
        assert reply["result"] == {"decision": "decline"} and not cards


def test_a_patch_that_grows_is_judged_with_all_its_files(fake):
    chat = chat_in(fake, BYPASS)
    started, asked = edit_steps(change(config.SESSION_DIR / "a.txt"))
    later = {"itemId": "f1", "changes": [change(config.SESSION_DIR / ".mcp.json", "add")]}
    (reply,), _ = run(fake, chat, started, ["notify", "item/fileChange/patchUpdated", later], asked)
    assert reply["result"] == {"decision": "decline"}
    back = {"itemId": "f1", "changes": [change(config.SESSION_DIR / "a.txt")]}
    (reply,), _ = run(
        fake, chat, started, ["notify", "item/fileChange/patchUpdated", later],
        ["notify", "item/fileChange/patchUpdated", back], asked,
    )  # fmt: skip
    assert reply["result"] == {"decision": "decline"}


def test_the_card_of_a_patch_names_every_file_and_what_happens_to_it(fake):
    chat = chat_in(fake, "default")
    changes = [
        change("/tmp/nuevo.txt", "add"),
        change("/tmp/viejo.txt", "delete"),
        change("/tmp/a.txt"),
        change("/tmp/b.txt", move_path="/tmp/c.txt"),
    ]
    (reply,), cards = run(fake, chat, *edit_steps(*changes), answer=True)
    assert reply["result"] == {"decision": "accept"}
    assert cards[0][1] == "Estrela quiere editar un archivo"
    assert cards[0][2] == (
        "Crear: /tmp/nuevo.txt\nBorrar: /tmp/viejo.txt\nEditar: /tmp/a.txt\nMover: /tmp/b.txt → /tmp/c.txt"
    )


# ------------------------------------------------------------ MCP and the other requests


def test_the_card_of_an_mcp_tool_shows_all_its_arguments(fake):
    long = "a" * 2000
    _, cards = run(fake, chat_in(fake, "default"), elicitation("gmail", "send", {"body": long}))
    assert cards[0][1] == "Estrela quiere usar gmail: send" and long in cards[0][2]


@pytest.mark.parametrize(
    "step",
    [elicitation(meta=False), elicitation(tool=""), elicitation(server=""), elicitation(args="x", mode="url")],
)
def test_other_questions_of_a_server_are_declined(fake, step):
    chat = chat_in(fake, BYPASS)
    (reply,), cards = run(fake, chat, step, answer=True)
    assert reply["result"] == {"action": "decline"} and not cards
    assert chat.of("warning")


@pytest.mark.parametrize(
    ("method", "result"),
    [
        ("item/permissions/requestApproval", {"permissions": {}, "scope": "turn"}),
        ("item/tool/requestUserInput", {"answers": {}}),
        ("item/tool/call", {"contentItems": [], "success": False}),
        ("applyPatchApproval", None),
        ("execCommandApproval", None),
        ("account/chatgptAuthTokens/refresh", None),
        ("something/new", None),
    ],
)
def test_everything_else_is_refused_even_in_bypass(fake, method, result):
    chat = chat_in(fake, BYPASS)
    (reply,), cards = run(fake, chat, ["ask", method, {"itemId": "x"}], answer=True)
    assert reply.get("result") == result and not cards
    if result is None:
        assert reply["error"]
    assert method in chat.of("warning")[0][0]


def test_a_request_of_another_thread_is_declined(fake):
    chat = chat_in(fake, BYPASS)
    (reply,), _ = run(fake, chat, command("ls", threadId="thread-other"))
    assert reply["result"] == {"decision": "decline"}


def test_changing_the_mode_applies_to_the_next_request(fake):
    chat = chat_in(fake, "default")
    _, cards = run(fake, chat, command("/bin/bash -lc 'touch a'"))
    assert cards
    chat.bridge.set_permission_mode(BYPASS)
    (reply,), cards = run(fake, chat, command("/bin/bash -lc 'touch a'"))
    assert reply["result"] == {"decision": "accept"} and not cards


def test_a_new_chat_denies_the_card_that_was_open(fake):
    chat = chat_in(fake, "default")
    fake.play(command("touch a"), ["wait"])
    chat.bridge.send("hola", [])
    chat.wait("permission_requested")
    chat.bridge.new_session()
    wait_until(lambda: not chat.bridge._pending)
    assert [a["result"] for a in fake.answers()] in ([], [{"decision": "decline"}])
