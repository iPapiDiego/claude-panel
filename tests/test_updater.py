"""system/updater.py: download, check, unpack and swap the app. Fake apps, no GitHub."""

import hashlib
import os
import plistlib
import shutil
import stat
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from claude_panel import config
from claude_panel.core import updates
from claude_panel.system import bundle, updater
from conftest import program, wait_for

NAME = "claude-panel-0.5.0-arm64.dmg"


def fake_app(path: Path, version: str = "0.5.0", identifier: str = bundle.BUNDLE_ID) -> Path:
    (path / "Contents" / "MacOS").mkdir(parents=True)
    info = {"CFBundleIdentifier": identifier, "CFBundleShortVersionString": version, "CFBundleExecutable": "run"}
    (path / "Contents" / "Info.plist").write_bytes(plistlib.dumps(info))
    (path / "Contents" / "MacOS" / "run").write_text("#!/bin/sh\nexit 0\n")
    (path / "Contents" / "MacOS" / "run").chmod(0o755)
    return path


def version_of(app: Path) -> str:
    return plistlib.loads((app / "Contents" / "Info.plist").read_bytes())["CFBundleShortVersionString"]


# ------------------------------------------------------------ the network
class Server:
    def __init__(self):
        self.files: dict[str, bytes] = {}
        self.redirects: dict[str, str] = {}
        self.redirect_status = 302
        self.requests: list[tuple[str, dict]] = []
        server = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                server.requests.append((self.path, dict(self.headers)))
                if self.path in server.redirects:
                    self.send_response(server.redirect_status)
                    self.send_header("Location", server.redirects[self.path])
                    self.end_headers()
                    return
                body = server.files.get(self.path)
                self.send_response(200 if body is not None else 404)
                self.send_header("Content-Length", str(len(body or b"")))
                self.end_headers()
                self.wfile.write(body or b"")

            def log_message(self, *args):
                pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        # the default poll of 0.5 s is how long every shutdown() would take
        threading.Thread(target=self.httpd.serve_forever, args=(0.01,), daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"

    def publish(self, dmg: bytes, checksum: str | None = None) -> None:
        import json

        digest = checksum or hashlib.sha256(dmg).hexdigest()
        assets = [{"name": n, "browser_download_url": f"{self.url}/{n}"} for n in (NAME, f"{NAME}.sha256")]
        data = {"tag_name": "v0.5.0", "body": "Notas", "assets": assets}
        self.files = {
            "/latest": json.dumps(data).encode(),
            f"/{NAME}": dmg,
            f"/{NAME}.sha256": f"{digest}  {NAME}\n".encode(),
        }


@pytest.fixture
def server():
    made = Server()
    yield made
    made.httpd.shutdown()
    made.httpd.server_close()


class Run:
    """An Updater against the local server, with what it emitted."""

    def __init__(self, server: Server, tmp: Path):
        self.app = fake_app(tmp / "Apps" / "Estrela.app", "0.4.0")
        source = updates.source({updates.TEST_URL_VAR: f"{server.url}/latest"})
        self.updater = updater.Updater("0.4.0", source, tmp / "cache", self.app)
        self.checked, self.staged, self.failed = [], [], []
        self.updater.checked.connect(lambda release, error: self.checked.append((release, error)))
        self.updater.staged.connect(self.staged.append)
        self.updater.failed.connect(self.failed.append)

    def check(self):
        count = len(self.checked)
        self.updater.check()
        assert wait_for(lambda: len(self.checked) > count)
        return self.checked[-1]

    def install(self, release):
        self.updater.install(release)
        assert wait_for(lambda: self.staged or self.failed)


@pytest.fixture
def run(qapp, server, tmp_path):
    return Run(server, tmp_path)


def test_check_finds_the_new_version_and_says_nothing_about_the_user(run, server):
    server.publish(b"dmg")
    release, error = run.check()
    assert error == "" and release.version == "0.5.0" and release.notes == "Notas"
    headers = {name.lower(): value for name, value in server.requests[0][1].items()}
    assert headers["user-agent"] == "claude-panel/0.4.0"
    assert headers["accept-language"] == "en"  # not the language of this computer
    assert "cookie" not in headers and "authorization" not in headers


def test_check_follows_the_redirect_of_a_renamed_repository(run, server):
    server.publish(b"dmg")
    server.files["/repositories/1/releases/latest"] = server.files.pop("/latest")
    server.redirects = {"/latest": f"{server.url}/repositories/1/releases/latest"}
    server.redirect_status = 301  # what GitHub answers for the old name
    release, error = run.check()
    assert error == "" and release.version == "0.5.0"
    assert [path for path, _ in server.requests] == ["/latest", "/repositories/1/releases/latest"]


def test_no_releases_yet_is_up_to_date(run):
    assert run.check() == (None, "")


def test_no_network_is_an_error(run, server):
    server.httpd.shutdown()
    server.httpd.server_close()
    release, error = run.check()
    assert release is None and "No pude buscar actualizaciones" in error


def test_garbage_is_not_a_release(run, server):
    server.files = {"/latest": b"<html>"}
    release, error = run.check()
    assert release is None and error


def test_a_good_download_is_unpacked(run, server, monkeypatch):
    server.publish(b"the new app")
    unpacked = []

    def stage(dmg, app, version):
        unpacked.append((dmg.read_bytes(), app, version))
        return app.parent / "new.app"

    monkeypatch.setattr(updater, "stage", stage)
    run.install(run.check()[0])
    assert unpacked == [(b"the new app", run.app, "0.5.0")] and run.failed == []
    assert run.staged == [str(run.app.parent / "new.app")]
    assert wait_for(lambda: not list(run.updater.cache.glob("*.dmg")))  # not kept


def test_a_bad_checksum_installs_nothing(run, server, monkeypatch):
    server.publish(b"tampered", checksum="0" * 64)
    monkeypatch.setattr(updater, "stage", lambda *a: pytest.fail("unpacked a bad download"))
    run.install(run.check()[0])
    assert run.staged == [] and "SHA-256" in run.failed[0]
    assert not list(run.updater.cache.glob("*.dmg*")) and version_of(run.app) == "0.4.0"


def test_a_download_that_fails(run, server, monkeypatch):
    server.publish(b"dmg")
    release, _ = run.check()
    del server.files[f"/{NAME}"]
    monkeypatch.setattr(updater, "stage", lambda *a: pytest.fail("unpacked nothing"))
    run.install(release)
    assert run.staged == [] and "No pude descargar" in run.failed[0]


def test_a_redirect_out_is_not_followed(run, server):
    server.publish(b"dmg")
    release, _ = run.check()
    server.redirects = {f"/{NAME}": "http://evil.example/x.dmg"}
    run.install(release)
    assert run.staged == [] and run.failed


# ------------------------------------------------------------ unpacking the .dmg
@pytest.fixture
def tools(tmp_path, monkeypatch):
    """hdiutil, ditto and codesign stand-ins: the «dmg» is a folder."""
    log = tmp_path / "calls.log"
    (tmp_path / "bin").mkdir()
    hdiutil = program(
        tmp_path / "bin" / "hdiutil",
        f'echo "hdiutil $*" >> "{log}"\n'
        'case "$1" in\n'
        '  attach) eval "dmg=\\${$#}"; cp -R "$dmg"/. "$5" ;;\n'
        '  detach) rm -rf "$2"/* ;;\n'
        "esac",
    )
    ditto = program(tmp_path / "bin" / "ditto", f'echo "ditto $*" >> "{log}"\ncp -R "$1" "$2"')
    codesign = program(tmp_path / "bin" / "codesign", f'echo "codesign $*" >> "{log}"')
    for name, path in (("HDIUTIL", hdiutil), ("DITTO", ditto), ("CODESIGN", codesign)):
        monkeypatch.setattr(updater, name, path)
    return log


def test_stage_copies_next_to_the_app(tmp_path, tools):
    app = fake_app(tmp_path / "Apps" / "Estrela.app", "0.4.0")
    fake_app(tmp_path / "volume" / "Estrela.app", "0.5.0")
    leftover = app.parent / f"{updater.STAGING_PREFIX}old"
    leftover.mkdir()
    new = updater.stage(tmp_path / "volume", app, "0.5.0")
    assert new.parent.parent == app.parent and new.name == app.name
    assert new.parent.name.startswith(updater.STAGING_PREFIX) and version_of(new) == "0.5.0"
    assert version_of(app) == "0.4.0" and not leftover.exists()
    calls = tools.read_text()
    assert "hdiutil attach -nobrowse -readonly -mountpoint" in calls and "hdiutil detach" in calls


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"identifier": "com.other.app"}, "no es Estrela"),
        ({"version": "0.4.9"}, "no la 0.5.0"),
    ],
)
def test_stage_refuses_another_app(tmp_path, tools, changes, message):
    app = fake_app(tmp_path / "Apps" / "Estrela.app", "0.4.0")
    fake_app(tmp_path / "volume" / "Estrela.app", **{"version": "0.5.0", **changes})
    with pytest.raises(updater.UpdateError, match=message):
        updater.stage(tmp_path / "volume", app, "0.5.0")
    assert [p.name for p in app.parent.iterdir()] == ["Estrela.app"] and "hdiutil detach" in tools.read_text()


def test_stage_without_an_app_in_the_dmg(tmp_path, tools):
    app = fake_app(tmp_path / "Apps" / "Estrela.app", "0.4.0")
    (tmp_path / "volume").mkdir()
    with pytest.raises(updater.UpdateError):
        updater.stage(tmp_path / "volume", app, "0.5.0")
    assert [p.name for p in app.parent.iterdir()] == ["Estrela.app"]


def test_stage_a_dmg_built_before_the_rename(tmp_path, tools):
    app = fake_app(tmp_path / "Apps" / "Claude Panel.app", "0.4.0")  # an install of the old name, updated in place
    fake_app(tmp_path / "volume" / "Claude Panel.app", "0.5.0")  # a .dmg that only has the old name
    new = updater.stage(tmp_path / "volume", app, "0.5.0")
    assert new.name == "Claude Panel.app" and version_of(new) == "0.5.0"


def test_stage_prefers_estrela_when_the_dmg_has_both(tmp_path, tools):
    app = fake_app(tmp_path / "Apps" / "Claude Panel.app", "0.4.0")
    fake_app(tmp_path / "volume" / "Estrela.app", "0.5.0")
    fake_app(tmp_path / "volume" / "Claude Panel.app", "0.4.9")  # not the one to take
    new = updater.stage(tmp_path / "volume", app, "0.5.0")
    assert version_of(new) == "0.5.0"


def test_the_app_in_a_dmg_with_the_hidden_link(tmp_path, tools):
    """What the updater of an old version sees: only «Claude Panel.app», a link to Estrela.app."""
    fake_app(tmp_path / "volume" / "Estrela.app", "0.5.0")
    (tmp_path / "volume" / "Claude Panel.app").symlink_to("Estrela.app")
    assert updater._app_in(tmp_path / "volume") == tmp_path / "volume" / "Estrela.app"
    (tmp_path / "volume" / "Estrela.app").rename(tmp_path / "volume" / "Otra.app")  # the link breaks
    (tmp_path / "volume" / "Claude Panel.app").unlink()
    assert not updater._app_in(tmp_path / "volume").exists()


def test_the_names_of_the_app_in_the_dmg():
    assert (bundle.APP_NAME, bundle.LEGACY_APP_NAME) == ("Estrela", "Claude Panel")


@pytest.mark.skipif(sys.platform != "darwin", reason="needs hdiutil and codesign (macOS)")
@pytest.mark.slow
def test_stage_a_real_dmg_with_the_hidden_link(tmp_path):
    """The .dmg as scripts/build-dmg.sh makes it: it serves a version that looks for Estrela.app and an old one."""
    source = fake_app(tmp_path / "volume" / "Estrela.app", "0.5.0")
    subprocess.run(["codesign", "--force", "--deep", "-s", "-", source], check=True, capture_output=True)
    (tmp_path / "volume" / "Claude Panel.app").symlink_to("Estrela.app")
    dmg = tmp_path / "x.dmg"
    script = config.ROOT / "scripts" / "build-dmg.sh"
    make = f'source "{script}"; make_dmg "{tmp_path / "volume"}" "{dmg}" Estrela "Claude Panel.app"'
    done = subprocess.run(["/bin/bash", "-c", make], capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stdout + done.stderr
    app = fake_app(tmp_path / "Apps" / "Estrela.app", "0.4.0")
    assert version_of(updater.stage(dmg, app, "0.5.0")) == "0.5.0"  # this version: Estrela.app
    # an old version copies «Claude Panel.app» with ditto, which follows the link given on its command line
    mount = tmp_path / "mnt"
    mount.mkdir()
    attach = ["hdiutil", "attach", "-nobrowse", "-readonly", "-mountpoint", mount, dmg]
    subprocess.run(attach, check=True, capture_output=True)
    try:
        copy = tmp_path / "old-copy.app"
        subprocess.run(["ditto", mount / "Claude Panel.app", copy], check=True)
        assert version_of(copy) == "0.5.0" and not copy.is_symlink()
        assert os.stat(copy).st_flags & stat.UF_HIDDEN == 0  # updated in place, it must not vanish from Finder
        flags = subprocess.run(
            ["stat", "-f", "%Sf", mount / "Claude Panel.app"], capture_output=True, text=True, check=True
        ).stdout
        assert "hidden" in flags  # Finder does not show the link
        assert (mount / "Estrela.app").is_dir() and "hidden" not in subprocess.run(
            ["stat", "-f", "%Sf", mount / "Estrela.app"], capture_output=True, text=True, check=True
        ).stdout
    finally:
        subprocess.run(["hdiutil", "detach", "-force", mount], capture_output=True)


@pytest.mark.skipif(sys.platform != "darwin", reason="needs hdiutil and codesign (macOS)")
@pytest.mark.slow
def test_stage_a_real_dmg(tmp_path):
    source = fake_app(tmp_path / "volume" / "Estrela.app", "0.5.0")
    subprocess.run(["codesign", "--force", "--deep", "-s", "-", source], check=True, capture_output=True)
    dmg = tmp_path / "x.dmg"
    command = ["hdiutil", "create", "-quiet", "-srcfolder", tmp_path / "volume", "-format", "UDZO", dmg]
    subprocess.run(command, check=True)
    app = fake_app(tmp_path / "Apps" / "Estrela.app", "0.4.0")
    new = updater.stage(dmg, app, "0.5.0")
    assert version_of(new) == "0.5.0"
    assert str(tmp_path) not in subprocess.run(["hdiutil", "info"], capture_output=True, text=True).stdout.replace(
        str(dmg), ""
    )  # detached


# ------------------------------------------------------------ the swap
class Swap:
    def __init__(self, tmp: Path, open_fails: str = ""):
        self.app = fake_app(tmp / "Apps" / "Estrela.app", "0.4.0")
        self.new = fake_app(self.app.parent / f"{updater.STAGING_PREFIX}1" / "Estrela.app", "0.5.0")
        self.opened = tmp / "opened.log"
        fail = f'grep -q {open_fails} "$1/Contents/Info.plist" && exit 1\n' if open_fails else ""
        app = 'for a in "$@"; do case $a in *.app) set -- "$a" "$@"; break ;; esac; done\n'
        self.open = program(tmp / "open", f'echo "$@" >> "{self.opened}"\n{app}{fail}exit 0')
        self.script = updater.write_swap_script(tmp)

    def command(self, pid: int, tries: str = "300", *mode: str) -> list:
        return ["/bin/sh", self.script, str(pid), self.app, self.new, self.open, tries, *mode]

    def run(self, pid: int | None = None, tries: str = "300", *mode: str) -> int:
        if pid is None:
            done = subprocess.Popen(["/bin/sh", "-c", "exit 0"])
            done.wait()
            pid = done.pid
        return subprocess.run(self.command(pid, tries, *mode), capture_output=True, timeout=30).returncode


def test_the_script_is_private(tmp_path):
    script = updater.write_swap_script(tmp_path)
    assert script.stat().st_mode & 0o777 == 0o700


def test_swap(tmp_path):
    swap = Swap(tmp_path)
    assert swap.run() == 0
    assert version_of(swap.app) == "0.5.0" and swap.opened.read_text() == f"{swap.app}\n"
    assert [p.name for p in swap.app.parent.iterdir()] == ["Estrela.app"]  # no .old, no staging
    assert not swap.script.exists()


@pytest.mark.slow
def test_swap_waits_for_the_app_to_quit(tmp_path):
    swap = Swap(tmp_path)
    app = subprocess.Popen(["/bin/sleep", "30"])
    script = subprocess.Popen(swap.command(app.pid), stdout=subprocess.DEVNULL)
    try:
        with pytest.raises(subprocess.TimeoutExpired):
            script.wait(0.05)  # a swap that did not wait renames at once
        assert version_of(swap.app) == "0.4.0"
        app.kill()
        app.wait()  # reap it, or kill -0 still finds it
        assert script.wait(10) == 0 and version_of(swap.app) == "0.5.0"
    finally:
        app.kill()
        script.kill()


def test_swap_gives_up_if_the_app_does_not_quit(tmp_path):
    swap = Swap(tmp_path)
    assert swap.run(pid=os.getpid(), tries="1") == 1
    assert version_of(swap.app) == "0.4.0" and not swap.opened.exists() and not swap.new.exists()


@pytest.mark.parametrize("failure", ["no new app", "the new one does not open"])
def test_swap_restores_the_old_app(tmp_path, failure):
    swap = Swap(tmp_path, open_fails="0.5.0" if failure.endswith("open") else "")
    if failure == "no new app":
        shutil.rmtree(swap.new)
    assert swap.run() == 1
    assert version_of(swap.app) == "0.4.0" and swap.opened.read_text().splitlines()[-1] == str(swap.app)
    assert [p.name for p in swap.app.parent.iterdir()] == ["Estrela.app"]


@pytest.mark.skipif(os.getuid() == 0, reason="root writes anywhere")
def test_swap_in_a_folder_that_cannot_be_written(tmp_path):
    swap = Swap(tmp_path)
    swap.app.parent.chmod(0o555)
    try:
        assert swap.run() == 1
        assert version_of(swap.app) == "0.4.0" and swap.opened.read_text() == f"{swap.app}\n"
    finally:
        swap.app.parent.chmod(0o755)


@pytest.mark.slow
@pytest.mark.parametrize(("mode", "opens"), [("none", []), ("hidden", ["-g {app} --args --hidden"])])
def test_swap_reopening_another_way(tmp_path, mode, opens):
    swap = Swap(tmp_path)
    assert swap.run(None, "300", mode) == 0
    assert version_of(swap.app) == "0.5.0"
    opened = swap.opened.read_text().splitlines() if swap.opened.exists() else []
    assert opened == [line.format(app=swap.app) for line in opens]
    assert [p.name for p in swap.app.parent.iterdir()] == ["Estrela.app"]


@pytest.mark.slow
@pytest.mark.parametrize(
    ("mode", "failure", "last"),
    [
        ("none", "no new app", None),
        ("hidden", "no new app", "-g {app} --args --hidden"),
        ("hidden", "does not open", "-g {app} --args --hidden"),
    ],
)
def test_swap_restores_the_old_app_in_every_mode(tmp_path, mode, failure, last):
    swap = Swap(tmp_path, open_fails="0.5.0" if failure == "does not open" else "")
    if failure == "no new app":
        shutil.rmtree(swap.new)
    assert swap.run(None, "300", mode) == 1
    assert version_of(swap.app) == "0.4.0"
    opened = swap.opened.read_text().splitlines() if swap.opened.exists() else []
    assert (opened[-1] if opened else None) == (last.format(app=swap.app) if last else None)
    assert [p.name for p in swap.app.parent.iterdir()] == ["Estrela.app"]


def test_apply_says_how_to_reopen(tmp_path, monkeypatch):
    started = []
    monkeypatch.setattr(updater.subprocess, "Popen", lambda *a, **k: started.append(a[0]))
    updater.apply(tmp_path / "Estrela.app", tmp_path / "new.app", tmp_path / "log", "hidden")
    assert started[0][-2:] == ["300", "hidden"]
    Path(started[0][1]).unlink()


def test_apply_runs_the_script_on_its_own(tmp_path, monkeypatch):
    started = []
    monkeypatch.setattr(updater.subprocess, "Popen", lambda *a, **k: started.append((a[0], k)))
    monkeypatch.setenv("_PYI_APPLICATION_HOME_DIR", "/x")
    monkeypatch.setenv("QT_PLUGIN_PATH", "/x")
    app = fake_app(tmp_path / "Estrela.app", "0.4.0")
    updater.apply(app, tmp_path / "new.app", tmp_path / "log")
    command, options = started[0]
    assert command[0] == "/bin/sh" and command[2:] == [
        str(os.getpid()),
        str(app),
        str(tmp_path / "new.app"),
        updater.OPEN,
    ]
    assert options["start_new_session"] is True  # it outlives the app, also one started by launchd
    env = options["env"]
    assert env["PYINSTALLER_RESET_ENVIRONMENT"] == "1" and "_PYI_APPLICATION_HOME_DIR" not in env
    assert "QT_PLUGIN_PATH" not in env
    Path(command[1]).unlink()
