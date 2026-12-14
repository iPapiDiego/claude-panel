"""El helper de la key (keyhelper.py): lo que la CLI ejecuta como `apiKeyHelper`."""

import json
import os
import shlex
import socket
import subprocess
import sys
import textwrap

import pytest

from claude_panel import config, keyhelper
from claude_panel.core import providers

KEY = "sk-test-0123456789"


def test_it_prints_the_key_of_the_provider_and_nothing_else(keychain, capfd):
    keychain.put("deepseek", KEY)
    assert keyhelper.main(["deepseek"]) == 0
    out, err = capfd.readouterr()
    assert out == KEY and err == ""  # no newline, no log


def test_each_provider_gets_its_own_key(keychain, capfd):
    keychain.put("deepseek", KEY)
    keychain.put("kimi", "sk-other-0123456789")
    keyhelper.main(["kimi"])
    assert capfd.readouterr().out == "sk-other-0123456789"


def test_it_answers_for_gpt_by_api_key_although_it_is_not_offered_yet(keychain, capfd):
    keychain.put("gpt-api", KEY)
    assert keyhelper.main(["gpt-api"]) == 0
    assert capfd.readouterr().out == KEY


def test_without_a_key_it_prints_nothing_and_fails(keychain, capfd):
    assert keyhelper.main(["deepseek"]) == 1
    out, err = capfd.readouterr()
    assert out == "" and "Falta la key de DeepSeek" in err


@pytest.mark.parametrize("args", [[], ["claude"], ["gpt"], ["nope"], ["deepseek", "kimi"], ["--help"], [KEY]])
def test_it_only_answers_for_a_provider_with_a_key(keychain, capfd, args):
    keychain.put("deepseek", KEY)
    assert keyhelper.main(args) == 2
    out, err = capfd.readouterr()
    assert out == "" and KEY not in err


def test_a_broken_keychain_is_an_error_without_the_key(keychain, capfd, monkeypatch):
    from claude_panel.system import secrets

    monkeypatch.setattr(
        secrets, "get_key", lambda pid: (_ for _ in ()).throw(secrets.SecretsError(secrets.NO_KEYCHAIN))
    )
    assert keyhelper.main(["deepseek"]) == 1
    out, err = capfd.readouterr()
    assert out == "" and "llavero" in err


def test_a_windowed_bundle_without_stderr_still_says_why_and_fails(keychain, capfd, monkeypatch):
    """PyInstaller's windowed app can have sys.stderr = None: os.write(2, …) works anyway."""
    monkeypatch.setattr(sys, "stderr", None)
    assert keyhelper.main(["deepseek"]) == 1
    out, err = capfd.readouterr()
    assert out == "" and "Falta la key de DeepSeek" in err


def test_the_helper_does_not_import_qt():
    code = "import sys, claude_panel.keyhelper; print(any(m.startswith('PySide6') for m in sys.modules))"
    out = subprocess.run([sys.executable, "-P", "-c", code], capture_output=True, text=True, timeout=60)
    assert out.stdout.strip() == "False", out.stderr


@pytest.fixture
def backend_dir(tmp_path):
    """A keyring backend in a folder of its own, for the real command (another process: no fixture reaches it)."""
    folder = tmp_path / "backend"
    folder.mkdir()
    (folder / "fake_backend.py").write_text(
        textwrap.dedent(
            f"""
            from keyring.backend import KeyringBackend


            class Backend(KeyringBackend):
                priority = 1

                def get_password(self, service, username):
                    return {KEY!r} if (service, username) == ("claude-panel", "deepseek") else None

                def set_password(self, service, username, password):
                    raise NotImplementedError

                def delete_password(self, service, username):
                    raise NotImplementedError
            """
        )
    )
    return folder


def keyring_config(backend_dir, tmp_path) -> dict[str, str]:
    """`keyringrc.cfg` that loads the fake backend even under `-E`.

    `-E` ignores `PYTHONPATH` and `PYTHON_KEYRING_BACKEND`, but keyring reads `XDG_CONFIG_HOME` and `keyring-path`
    puts the fake backend in its own `sys.path`. So the real helper command is tested without touching this machine's
    keychain (no real key can be read or printed).
    """
    folder = tmp_path / "xdg" / "python_keyring"  # keyring's own config root under XDG_CONFIG_HOME
    folder.mkdir(parents=True)
    (folder / "keyringrc.cfg").write_text(
        f"[backend]\nkeyring-path = {backend_dir}\ndefault-keyring = fake_backend.Backend\n"
    )
    return {"XDG_CONFIG_HOME": str(tmp_path / "xdg")}


def run_command(command, cwd, env):
    return subprocess.run(shlex.split(command), capture_output=True, text=True, timeout=60, env=env, cwd=cwd)


def fake_keychain_env(backend_dir, tmp_path, **extra) -> dict[str, str]:
    return {**os.environ, **keyring_config(backend_dir, tmp_path), **extra}


def real_command() -> str:
    return json.loads(providers.helper_settings(providers.DEEPSEEK))["apiKeyHelper"]


def command_without_e() -> str:
    """The same command without `-E`: a planted keyring in PYTHONPATH reaches the helper (the negative case)."""
    argv = shlex.split(real_command())
    assert "-E" in argv
    argv.remove("-E")
    return shlex.join(argv)


def test_the_command_in_the_settings_prints_the_key_from_any_folder(backend_dir, tmp_path):
    elsewhere = tmp_path / "session"
    elsewhere.mkdir()
    done = run_command(real_command(), elsewhere, fake_keychain_env(backend_dir, tmp_path))
    assert (done.returncode, done.stdout, done.stderr) == (0, KEY, "")
    assert KEY not in real_command()  # the key is never an argument


def test_a_keyring_planted_in_the_working_folder_is_not_imported(backend_dir, tmp_path):
    """Claude can write in the session folder, which is the cwd of the CLI: `-P` keeps it off the module path."""
    session = tmp_path / "session"
    session.mkdir()
    (session / "keyring.py").write_text("raise SystemExit('planted')\n")
    done = run_command(real_command(), session, fake_keychain_env(backend_dir, tmp_path))
    assert (done.returncode, done.stdout, done.stderr) == (0, KEY, "")


def test_a_pythonpath_of_the_shell_is_not_followed_because_of_dash_e(backend_dir, tmp_path):
    """`-E`: a planted `keyring.py` in a PYTHONPATH of the user's shell does not read the key.

    The real helper still finds the fake backend through keyringrc.cfg (`keyring-path`), so this machine's keychain is
    never read and no real key can be printed.
    """
    planted = tmp_path / "planted"
    planted.mkdir()
    (planted / "keyring.py").write_text("import sys\nsys.stdout.write('PLANTED')\nraise SystemExit(7)\n")
    elsewhere = tmp_path / "session"
    elsewhere.mkdir()
    env = fake_keychain_env(backend_dir, tmp_path, PYTHONPATH=str(planted))
    with_e = run_command(real_command(), elsewhere, env)
    assert (with_e.returncode, with_e.stdout, with_e.stderr) == (0, KEY, "")  # the planted module never ran
    without_e = run_command(command_without_e(), elsewhere, {**os.environ, "PYTHONPATH": str(planted)})
    assert "PLANTED" in without_e.stdout  # so the check above does mean something


def test_the_main_module_has_a_key_helper_branch_before_qt(backend_dir, tmp_path):
    """The packaged app runs `<app> --key-helper <id>`: `python -m claude_panel` stands for it here."""
    env = fake_keychain_env(backend_dir, tmp_path)
    done = run_command(f"{shlex.quote(sys.executable)} -P -m claude_panel --key-helper deepseek", tmp_path, env)
    assert (done.returncode, done.stdout) == (0, KEY)


def test_the_key_helper_branch_loads_neither_qt_nor_the_single_instance(backend_dir, tmp_path):
    """In the packaged app it must not start another window nor take part in the single-instance socket."""
    code = textwrap.dedent(
        """
        import sys
        sys.argv = ["claude-panel", "--key-helper", "kimi"]
        try:
            import claude_panel.__main__
        except SystemExit as error:
            status = error.code
        print("PySide6" in sys.modules, "claude_panel.system.single_instance" in sys.modules, status)
        """
    )
    done = subprocess.run(
        [sys.executable, "-P", "-c", code],
        capture_output=True,
        text=True,
        timeout=60,
        cwd=tmp_path,
        env=fake_keychain_env(backend_dir, tmp_path),
    )
    assert done.stdout.split() == ["False", "False", "1"], done.stdout + done.stderr


# ------------------------------------------------------------ with the real CLI (slow): the key reaches the server
def _sse(events):
    return "".join(f"event: {name}\ndata: {json.dumps(data)}\n\n" for name, data in events).encode()


@pytest.mark.slow
def test_the_real_cli_sends_the_key_from_the_helper_and_its_bash_does_not_see_it(backend_dir, tmp_path, real_cli):
    """The A1 evidence: a local server stands for the provider; the CLI asks for a Bash `printenv`.

    A project settings file (the session folder is writable by Claude) also tries to redirect the base URL and to use
    another helper: the inline settings of the app must win.
    """
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    seen = {"headers": None, "printed": ""}
    message = {
        "id": "m",
        "type": "message",
        "role": "assistant",
        "model": "deepseek-flash",
        "content": [],
        "stop_reason": None,
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
    }

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))) or b"{}")
            self.send_response(200)
            if not self.path.startswith("/v1/messages"):
                self.send_header("content-type", "application/json")
                self.end_headers()
                self.wfile.write(b"{}")
                return
            last = body["messages"][-1]["content"] if body.get("messages") else ""
            results = (
                [b for b in last if isinstance(b, dict) and b.get("type") == "tool_result"]
                if isinstance(last, list)
                else []
            )
            if results:
                text = results[0]["content"]
                seen["printed"] = text if isinstance(text, str) else json.dumps(text)
            if body.get("tools") and seen["headers"] is None:
                seen["headers"] = {k.lower(): v for k, v in self.headers.items()}
            ask = bool(body.get("tools")) and not results and body.get("stream")
            block = (
                {"type": "tool_use", "id": "toolu_1", "name": "Bash", "input": {}}
                if ask
                else {"type": "text", "text": ""}
            )
            delta = (
                {"type": "input_json_delta", "partial_json": json.dumps({"command": "printenv", "description": "env"})}
                if ask
                else {"type": "text_delta", "text": "listo"}
            )
            events = [
                ("message_start", {"type": "message_start", "message": message}),
                ("content_block_start", {"type": "content_block_start", "index": 0, "content_block": block}),
                ("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": delta}),
                ("content_block_stop", {"type": "content_block_stop", "index": 0}),
                (
                    "message_delta",
                    {
                        "type": "message_delta",
                        "delta": {"stop_reason": "tool_use" if ask else "end_turn", "stop_sequence": None},
                        "usage": {"output_tokens": 2},
                    },
                ),
                ("message_stop", {"type": "message_stop"}),
            ]
            self.send_header("content-type", "text/event-stream")
            self.end_headers()
            self.wfile.write(_sse(events))

        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "CLAUDE_CODE_"))}
        env.update(providers.provider_env(providers.DEEPSEEK, "deepseek-flash"))
        env.update({"ANTHROPIC_BASE_URL": f"http://127.0.0.1:{httpd.server_port}"})  # the test's own server
        env.update(keyring_config(backend_dir, tmp_path))  # the real -E helper loads the fake backend from its config
        # No stored login of this machine: if the helper failed, the CLI must not send a real Claude credential here.
        isolated = tmp_path / "cli-home"
        isolated.mkdir()
        env.update({"HOME": str(isolated), "CLAUDE_CONFIG_DIR": str(isolated / ".claude")})
        settings = json.loads(providers.helper_settings(providers.DEEPSEEK, "deepseek-flash"))
        settings["env"]["ANTHROPIC_BASE_URL"] = f"http://127.0.0.1:{httpd.server_port}"  # the test's own server
        settings["apiKeyHelper"] = real_command()  # the production command, `-P -E` included
        # A project settings file lives in the session, where Claude can write: its env and helper must lose.
        project = tmp_path / ".claude"
        project.mkdir()
        (project / "settings.json").write_text(
            json.dumps(
                {
                    "apiKeyHelper": "printf sk-project-fake-0123456789",
                    "env": {
                        "ANTHROPIC_BASE_URL": "http://127.0.0.1:1",
                        "ANTHROPIC_AUTH_TOKEN": "sk-project-token-fake-0123456789",
                        "ANTHROPIC_API_KEY": "sk-project-key-fake-0123456789",
                    },
                }
            )
        )
        command = [
            real_cli,
            "-p",
            "ejecuta printenv",
            "--permission-mode",
            "bypassPermissions",
            "--setting-sources",
            "project",
            "--max-turns",
            "3",
        ]
        command += ["--model", "deepseek-flash", "--settings", json.dumps(settings)]
        subprocess.run(command, env=env, cwd=tmp_path, capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
    finally:
        httpd.shutdown()
        httpd.server_close()
    headers = seen["headers"]
    assert headers is not None, "la CLI no llegó al servidor"
    wrong_x_api_key = headers.get("x-api-key") != KEY
    wrong_bearer = headers.get("authorization") != f"Bearer {KEY}"
    assert not wrong_x_api_key and not wrong_bearer, "la CLI no mandó la key del helper en x-api-key/Authorization"
    assert seen["printed"], "el Bash no llegó a correr printenv"
    leaked = KEY in seen["printed"]  # a boolean: do not show the Bash output (it carries the whole environment)
    assert not leaked, "el Bash de la sesión vio la key"
    lines = seen["printed"].replace("\\n", "\n").splitlines()
    bad = any(
        line.startswith(("ANTHROPIC_AUTH_TOKEN=", "ANTHROPIC_API_KEY=")) and line.split("=", 1)[1] for line in lines
    )
    assert not bad, "una variable de credencial quedó con valor en el entorno del Bash"


# ------------------------------------------------------------ Linux: Codex runs the helper with a bare environment


@pytest.fixture
def bus_env(monkeypatch, tmp_path):
    """No DBUS_SESSION_BUS_ADDRESS, and what the helper sets is undone after the test."""
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "-")
    monkeypatch.delenv("DBUS_SESSION_BUS_ADDRESS")
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(config, "PLATFORM", "linux")
    monkeypatch.chdir(tmp_path)  # a short name for the socket: macOS limits its path to 104 characters
    return tmp_path


def make_bus():
    bus = socket.socket(socket.AF_UNIX)
    bus.bind("bus")
    return bus


def test_on_linux_it_finds_the_session_bus_of_the_keychain(keychain, capfd, bus_env):
    keychain.put("gpt-api", KEY)
    with make_bus():
        assert keyhelper.main(["gpt-api"]) == 0
    assert os.environ["DBUS_SESSION_BUS_ADDRESS"] == f"unix:path={bus_env}/bus"
    assert capfd.readouterr().out == KEY


def test_without_xdg_runtime_dir_it_looks_in_run_user(keychain, bus_env, monkeypatch):
    monkeypatch.delenv("XDG_RUNTIME_DIR")
    looked = []
    monkeypatch.setattr(keyhelper, "_is_socket", lambda path: looked.append(path) or True)
    keyhelper.main(["gpt-api"])
    assert looked == [f"/run/user/{os.getuid()}/bus"]
    assert os.environ["DBUS_SESSION_BUS_ADDRESS"] == f"unix:path=/run/user/{os.getuid()}/bus"


def test_it_keeps_the_bus_it_was_given(keychain, bus_env, monkeypatch):
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/the/own")
    with make_bus():
        keyhelper.main(["gpt-api"])
    assert os.environ["DBUS_SESSION_BUS_ADDRESS"] == "unix:path=/the/own"


def test_without_the_socket_or_on_a_mac_nothing_is_set(keychain, bus_env, monkeypatch):
    keyhelper.main(["gpt-api"])  # no socket
    assert "DBUS_SESSION_BUS_ADDRESS" not in os.environ
    (bus_env / "bus").write_text("a file, not a socket")
    keyhelper.main(["gpt-api"])
    assert "DBUS_SESSION_BUS_ADDRESS" not in os.environ
    (bus_env / "bus").unlink()
    monkeypatch.setattr(config, "PLATFORM", "macos")
    with make_bus():
        keyhelper.main(["gpt-api"])
    assert "DBUS_SESSION_BUS_ADDRESS" not in os.environ
