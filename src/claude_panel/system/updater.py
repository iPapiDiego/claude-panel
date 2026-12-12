"""Update the packaged macOS app from its GitHub releases.

Check, download the .dmg and its SHA-256, copy the new app next to the running one, and let a
small script swap them once this process has quit. core/updates.py decides what to download.
"""

import contextlib
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from claude_panel.core import updates
from claude_panel.system import bundle

HDIUTIL = "/usr/bin/hdiutil"
DITTO = "/usr/bin/ditto"
CODESIGN = "/usr/bin/codesign"
OPEN = "/usr/bin/open"
STAGING_PREFIX = ".claude-panel-update-"  # folder next to the app, so the swap is a rename
TIMEOUT_MS = 30_000  # without receiving anything

# Run by /bin/sh when the app is about to quit. $1: pid to wait for, $2: the app, $3: the new app
# (alone in its staging folder), $4: the program that opens apps, $5: how many times to wait 0.2 s,
# $6: how to open the app afterwards, "show" (with its window), "hidden" or "none".
SWAP_SCRIPT = """#!/bin/sh
# Written by Estrela to finish an update; it deletes itself.
pid=$1 app=$2 new=$3 open=$4 tries=${5:-300} mode=${6:-show}
old="$app.old"
cd / || exit 1
reopen() {
  case $mode in
    none) return 0 ;;
    hidden) "$open" -g "$app" --args --hidden ;;  # -g: do not take the keyboard
    *) "$open" "$app" ;;
  esac
}
finish() {
  rm -rf "${new%/*}"
  rm -f "$0"
  exit "$1"
}
while kill -0 "$pid" 2>/dev/null; do
  tries=$((tries - 1))
  if [ "$tries" -le 0 ]; then
    echo "Estrela no se cerró: no se actualiza."
    finish 1
  fi
  sleep 0.2
done
if [ -e "$app" ]; then rm -rf "$old"; fi
if ! mv "$app" "$old"; then
  echo "No se pudo apartar la versión actual."
  reopen
  finish 1
fi
if mv "$new" "$app" && reopen; then
  rm -rf "$old"
  finish 0
fi
echo "No se pudo poner la versión nueva: vuelve la anterior."
rm -rf "$app"
mv "$old" "$app"
reopen
finish 1
"""


class UpdateError(Exception):
    """Why an update was not installed, in words for the user."""


def sha256_of(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _run(command: list[str]) -> None:
    done = subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=600)
    if done.returncode:
        raise UpdateError(f"Falló {Path(command[0]).name}: {done.stderr.strip()[-200:]}")


def _detach(mount: str) -> None:
    for force in ([], ["-force"]):
        try:
            _run([HDIUTIL, "detach", mount, *force])
            return
        except (UpdateError, OSError, subprocess.SubprocessError):
            continue


def _verify(new: Path, version: str) -> None:
    info = bundle.info(new)
    if info.get("CFBundleIdentifier") != bundle.BUNDLE_ID:
        raise UpdateError(f"La descarga no es {bundle.APP_NAME}: no se instaló nada.")
    found = info.get("CFBundleShortVersionString")
    if found != version:
        raise UpdateError(f"La descarga trae la versión {found}, no la {version}: no se instaló nada.")
    _run([CODESIGN, "--verify", "--deep", "--strict", str(new)])  # complete and as it was built


def _app_in(volume: Path) -> Path:
    """The app inside the mounted .dmg: Estrela.app, or Claude Panel.app in one built before the rename."""
    for name in (bundle.APP_NAME, bundle.LEGACY_APP_NAME):
        if (app := volume / f"{name}.app").exists():
            return app
    return volume / f"{bundle.APP_NAME}.app"  # not there: ditto fails and says so


def stage(dmg: Path, app: Path, version: str) -> Path:
    """Copy the app in `dmg` into a folder next to `app`, and check it is what was announced."""
    for leftover in app.parent.glob(f"{STAGING_PREFIX}*"):
        shutil.rmtree(leftover, ignore_errors=True)
    mount = tempfile.mkdtemp(prefix="claude-panel-dmg-")
    staging = None
    try:
        _run([HDIUTIL, "attach", "-nobrowse", "-readonly", "-mountpoint", mount, str(dmg)])
        try:
            staging = Path(tempfile.mkdtemp(prefix=STAGING_PREFIX, dir=app.parent))
            new = staging / app.name
            _run([DITTO, str(_app_in(Path(mount))), str(new)])
        finally:
            _detach(mount)
        _verify(new, version)
    except BaseException:
        if staging:
            shutil.rmtree(staging, ignore_errors=True)
        raise
    finally:
        with contextlib.suppress(OSError):
            os.rmdir(mount)  # only if empty: never delete into a volume that is still mounted
    return new


def write_swap_script(folder: Path) -> Path:
    handle, name = tempfile.mkstemp(prefix="claude-panel-swap-", suffix=".sh", dir=folder)
    with os.fdopen(handle, "w") as file:
        file.write(SWAP_SCRIPT)
    os.chmod(name, 0o700)
    return Path(name)


def apply(app: Path, new: Path, log: Path, reopen: str = "show") -> None:
    """Start the swap script: it waits for this process to quit, so quit right after.

    `reopen`: "show", "hidden" (only the menu bar icon) or "none" (the user quit).
    """
    script = write_swap_script(Path(tempfile.gettempdir()))
    # what PyInstaller and Qt put in this process must not reach the app that gets opened
    env = {k: v for k, v in os.environ.items() if not k.startswith("_PYI")}
    for name in ("QT_PLUGIN_PATH", "QML2_IMPORT_PATH"):
        env.pop(name, None)
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    log.parent.mkdir(parents=True, exist_ok=True)
    command = ["/bin/sh", str(script), str(os.getpid()), str(app), str(new), OPEN]
    if reopen != "show":
        command += ["300", reopen]
    with log.open("a") as out:
        # a session of its own: launchd kills the process group of an app it started
        subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=out, stderr=out, env=env, start_new_session=True)


class Updater(QObject):
    checked = Signal(object, str)  # (updates.Release or None, error)
    staged = Signal(str)  # the new app, ready to be swapped in
    failed = Signal(str)

    def __init__(self, version: str, source: updates.Source, cache: Path, app: Path, parent: QObject | None = None):
        super().__init__(parent)
        self.version, self.source, self.app = version, source, app
        self.cache = cache / "updates"
        self._net = QNetworkAccessManager(self)

    def _get(self, url: str) -> QNetworkReply:
        request = QNetworkRequest(QUrl(url))
        request.setRawHeader(b"User-Agent", f"claude-panel/{self.version}".encode())
        request.setRawHeader(b"Accept-Language", b"en")  # Qt would send the language of this computer
        for attribute in (QNetworkRequest.CookieLoadControlAttribute, QNetworkRequest.CookieSaveControlAttribute):
            request.setAttribute(attribute, QNetworkRequest.Manual)
        request.setAttribute(QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.UserVerifiedRedirectPolicy)
        request.setTransferTimeout(TIMEOUT_MS)
        reply = self._net.get(request)
        reply.redirected.connect(lambda target: self._redirect(reply, target.toString()))
        return reply

    def _redirect(self, reply: QNetworkReply, target: str) -> None:
        if updates.allowed_redirect(target, self.source):
            reply.redirectAllowed.emit()
        else:
            reply.abort()

    # ------------------------------------------------------------ check
    def check(self) -> None:
        reply = self._get(self.source.api_url)
        reply.finished.connect(lambda: self._on_latest(reply))

    def _on_latest(self, reply: QNetworkReply) -> None:
        reply.deleteLater()
        if reply.attribute(QNetworkRequest.HttpStatusCodeAttribute) == 404:  # no release published yet
            self.checked.emit(None, "")
            return
        if reply.error() != QNetworkReply.NoError:
            self.checked.emit(None, f"No pude buscar actualizaciones: {reply.errorString()}")
            return
        try:
            data = json.loads(bytes(reply.readAll()))
        except ValueError:
            self.checked.emit(None, "No pude buscar actualizaciones: GitHub respondió algo que no entiendo.")
            return
        self.checked.emit(updates.newer_release(data, self.version, self.source), "")

    # ------------------------------------------------------------ download and unpack
    def install(self, release: updates.Release) -> None:
        """Ends with `staged` or `failed`."""
        reply = self._get(release.sha_url)
        reply.finished.connect(lambda: self._on_checksum(reply, release))

    def _on_checksum(self, reply: QNetworkReply, release: updates.Release) -> None:
        reply.deleteLater()
        digest = None
        if reply.error() == QNetworkReply.NoError:
            digest = updates.parse_sha256(bytes(reply.readAll()).decode(errors="replace"), release.name)
        if digest is None:
            self.failed.emit("No pude descargar la suma de comprobación (SHA-256): no se instaló nada.")
            return
        path = self.cache / release.name
        try:
            self.cache.mkdir(parents=True, exist_ok=True)
            out = path.open("wb")
        except OSError as error:
            self.failed.emit(f"No pude guardar la descarga: {error}")
            return
        download = self._get(release.dmg_url)
        download.readyRead.connect(lambda: out.write(bytes(download.readAll())))
        download.finished.connect(lambda: self._on_dmg(download, out, path, digest, release))

    def _on_dmg(self, reply: QNetworkReply, out, path: Path, digest: str, release: updates.Release) -> None:
        reply.deleteLater()
        out.write(bytes(reply.readAll()))
        out.close()
        if reply.error() != QNetworkReply.NoError:
            path.unlink(missing_ok=True)
            self.failed.emit(f"No pude descargar la actualización: {reply.errorString()}")
            return
        # checking and copying take seconds: not on the interface's thread
        threading.Thread(target=self._unpack, args=(path, digest, release.version), daemon=True).start()

    def _unpack(self, path: Path, digest: str, version: str) -> None:
        try:
            if sha256_of(path) != digest:
                raise UpdateError("La descarga no coincide con su suma SHA-256: no se instaló nada.")
            signal, result = self.staged, str(stage(path, self.app, version))
        except (UpdateError, OSError, subprocess.SubprocessError) as error:
            signal, result = self.failed, str(error)
        finally:
            path.unlink(missing_ok=True)
        with contextlib.suppress(RuntimeError):  # the app is quitting and this object is gone
            signal.emit(result)

    def apply(self, new: str, reopen: str = "show") -> None:
        apply(self.app, Path(new), self.cache / "update.log", reopen)
