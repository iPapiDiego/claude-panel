"""Stable signature on macOS: the identity scripts/build-dmg.sh picks, the certificate script and the release workflow.

Nothing here touches a keychain: `security` and `codesign` are stand-ins that only say what they were asked.
"""

import os
import re
import subprocess
from pathlib import Path

import pytest

from claude_panel import config

SCRIPTS = config.ROOT / "scripts"
BUILD = SCRIPTS / "build-dmg.sh"
CERT = SCRIPTS / "make-signing-cert.sh"
WORKFLOW = (config.ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
BASH = "/bin/bash"  # 3.2 on a Mac: both scripts must work with it

NAME = "Claude Panel Self-Signed"


def identities(*names: str) -> str:
    """What `security find-identity -p codesigning` prints for these identities."""
    lines = [f'  {n}) {"AB" * 20} "{name}" (CSSMERR_TP_NOT_TRUSTED)' for n, name in enumerate(names, 1)]
    return "\n".join(lines + [f"     {len(names)} identities found", ""])


class Mac:
    """A `security` that lists some identities and a `codesign` that does nothing, both logging their arguments."""

    def __init__(self, tmp: Path, *names: str):
        self.bin = tmp / "bin"
        self.bin.mkdir()
        self.log = tmp / "calls.log"
        (tmp / "identities.txt").write_text(identities(*names))
        for tool, body in {
            "security": f'cat "{tmp / "identities.txt"}"',
            "codesign": "exit 0",
        }.items():
            stub = self.bin / tool
            stub.write_text(f'#!/bin/bash\necho "{tool} $*" >> "{self.log}"\n{body}\n')
            stub.chmod(0o755)

    def run(self, snippet: str, **env: str) -> subprocess.CompletedProcess:
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE_PANEL_", "GITHUB_"))}
        clean["PATH"] = f"{self.bin}:{clean['PATH']}"
        clean.update(env)
        return subprocess.run(
            [BASH, "-c", f'source "{BUILD}"; {snippet}'], capture_output=True, text=True, env=clean, check=False
        )

    def calls(self) -> list[str]:
        return self.log.read_text().splitlines() if self.log.exists() else []


# ------------------------------------------------------------ the scripts
def test_both_scripts_parse_with_the_bash_of_macos_and_run():
    for script in (BUILD, CERT):
        subprocess.run([BASH, "-n", script], check=True)
        assert os.access(script, os.X_OK)


def test_the_certificate_script_needs_no_sudo_and_leaves_the_keychain_alone():
    text = CERT.read_text()
    printed = re.findall(r"<<EOF\n.*?\nEOF\n", text, re.DOTALL)  # the instructions it prints, like «security import …»
    assert len(printed) == 2
    for block in printed:
        text = text.replace(block, "")
    code = [line for line in text.splitlines() if not line.lstrip().startswith("#")]
    assert not any(re.search(r"\b(sudo|security)\b", line) for line in code)


# ------------------------------------------------------------ which identity to sign with
@pytest.mark.slow
def test_the_default_identity_is_used_when_the_keychain_has_it(tmp_path):
    done = Mac(tmp_path, "Apple Development: x", NAME).run("pick_sign_identity")
    assert (done.returncode, done.stdout.strip(), done.stderr) == (0, NAME, "")


@pytest.mark.slow
def test_the_identity_asked_for_wins_over_the_default(tmp_path):
    mac = Mac(tmp_path, NAME, "Mi certificado")
    done = mac.run("pick_sign_identity", CLAUDE_PANEL_SIGN_IDENTITY="Mi certificado")
    assert (done.returncode, done.stdout.strip()) == (0, "Mi certificado")


@pytest.mark.slow
def test_without_a_certificate_it_signs_ad_hoc_and_warns(tmp_path):
    done = Mac(tmp_path, "Apple Development: x").run("pick_sign_identity")
    assert (done.returncode, done.stdout.strip()) == (0, "-")
    assert done.stderr.startswith("⚠") and "ad hoc" in done.stderr and "permisos" in done.stderr


@pytest.mark.slow
def test_in_github_actions_the_ad_hoc_warning_is_an_annotation(tmp_path):
    done = Mac(tmp_path).run("pick_sign_identity", GITHUB_ACTIONS="true")
    assert done.stdout.strip() == "-" and done.stderr.startswith("::warning::")


@pytest.mark.slow
def test_an_identity_that_was_asked_for_and_is_missing_is_an_error(tmp_path):
    done = Mac(tmp_path, NAME).run("pick_sign_identity", CLAUDE_PANEL_SIGN_IDENTITY="Otra")
    assert done.returncode != 0 and done.stdout == "" and "«Otra»" in done.stderr


@pytest.mark.slow
def test_requiring_a_signature_never_falls_back_to_ad_hoc(tmp_path):
    (tmp_path / "empty").mkdir()
    (tmp_path / "full").mkdir()
    done = Mac(tmp_path / "empty").run("pick_sign_identity", CLAUDE_PANEL_REQUIRE_SIGNATURE="1")
    assert done.returncode != 0 and done.stdout == ""
    done = Mac(tmp_path / "full", NAME).run("pick_sign_identity", CLAUDE_PANEL_REQUIRE_SIGNATURE="1")
    assert done.stdout.strip() == NAME


@pytest.mark.slow
def test_the_name_must_match_whole(tmp_path):
    done = Mac(tmp_path, f"{NAME} 2", f"Old {NAME}").run("pick_sign_identity")
    assert done.stdout.strip() == "-"


@pytest.mark.slow
def test_the_workflow_keychain_is_the_only_one_searched_and_used(tmp_path):
    mac = Mac(tmp_path, NAME)
    keychain = str(tmp_path / "my keychain.keychain-db")  # with a space: it travels as one argument
    done = mac.run(
        'IDENTITY=$(pick_sign_identity); sign_app "/x/Claude Panel.app" "$IDENTITY"',
        CLAUDE_PANEL_SIGN_KEYCHAIN=keychain,
    )
    assert done.returncode == 0
    calls = mac.calls()
    assert calls[0] == f"security find-identity -p codesigning {keychain}"
    assert calls[1] == f"codesign --force --deep -s {NAME} --keychain {keychain} /x/Claude Panel.app"
    assert calls[2] == "codesign --verify --deep --strict /x/Claude Panel.app"
    assert calls[3] == "codesign -d -r- /x/Claude Panel.app"  # the designated requirement is shown


@pytest.mark.slow
def test_ad_hoc_signing_does_not_pass_a_keychain(tmp_path):
    mac = Mac(tmp_path)
    assert mac.run('sign_app "/x/App.app" -').returncode == 0
    assert mac.calls()[0] == "codesign --force --deep -s - /x/App.app"


def test_the_build_script_picks_the_identity_before_the_long_build():
    text = BUILD.read_text()
    assert text.index("pick_sign_identity)") < text.index('"$BUILD/venv/bin/pyinstaller"')
    assert 'sign_app "$APP" "$IDENTITY"' in text


# ------------------------------------------------------------ the certificate
@pytest.mark.slow
def test_the_certificate_script_makes_one_code_signing_certificate_only_once(tmp_path):
    openssl = subprocess.run(["which", "openssl"], capture_output=True, text=True).stdout.strip()
    if not openssl:
        pytest.skip("no openssl")
    folder = tmp_path / "signing"
    env = {**os.environ, "CLAUDE_PANEL_SIGN_DIR": str(folder)}
    done = subprocess.run([BASH, CERT], capture_output=True, text=True, env=env, check=True)
    p12, password = folder / "claude-panel-signing.p12", folder / "password.txt"
    assert oct(folder.stat().st_mode & 0o777) == "0o700"
    assert [oct(path.stat().st_mode & 0o777) for path in (p12, password)] == ["0o600", "0o600"]
    assert not password.read_text().endswith("\n") and len(password.read_text()) >= 32  # ready for `gh secret set`
    for secret in ("MACOS_SIGN_P12", "MACOS_SIGN_PASSWORD", "security import", "login.keychain"):
        assert secret in done.stdout  # it explains how to import and how to upload it
    assert password.read_text() not in done.stdout

    cert = subprocess.run(
        [openssl, "pkcs12", "-in", p12, "-clcerts", "-nokeys", "-passin", f"file:{password}"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    text = subprocess.run(
        [openssl, "x509", "-noout", "-text", "-subject"], input=cert, capture_output=True, text=True
    ).stdout
    assert f"CN = {NAME}" in text or f"CN={NAME}" in text
    assert "Code Signing" in text and "CA:FALSE" in text
    ten_years = 10 * 365 * 86400
    for seconds, expected in ((ten_years - 86400, 0), (ten_years + 86400, 1)):
        check = subprocess.run(
            [openssl, "x509", "-noout", "-checkend", str(seconds)], input=cert, capture_output=True, text=True
        )
        assert check.returncode == expected

    before = p12.read_bytes()
    again = subprocess.run([BASH, CERT], capture_output=True, text=True, env=env, check=True)
    assert p12.read_bytes() == before and "ya existe" in again.stdout


@pytest.mark.slow
def test_the_certificate_script_refuses_a_p12_without_its_password(tmp_path):
    folder = tmp_path / "signing"
    folder.mkdir()
    (folder / "claude-panel-signing.p12").write_bytes(b"x")
    done = subprocess.run(
        [BASH, CERT],
        capture_output=True,
        text=True,
        env={**os.environ, "CLAUDE_PANEL_SIGN_DIR": str(folder)},
        check=False,
    )
    assert (
        done.returncode != 0
        and "password.txt" in done.stderr
        and (folder / "claude-panel-signing.p12").read_bytes() == b"x"
    )


# ------------------------------------------------------------ the release workflow
def steps() -> dict[str, str]:
    """The steps of the job by name (the workflow is read as text: PyYAML is not a dependency)."""
    jobs = WORKFLOW.split("    steps:\n", 1)[1]
    found = {}
    for block in re.split(r"\n      - (?=\w)", "\n" + jobs)[1:]:
        name = re.search(r"name: (.+)", block)
        found[name.group(1) if name else block.split(":", 1)[0]] = block
    return found


def test_the_workflow_signs_only_when_the_secrets_exist():
    by_name = steps()
    check = by_name["Comprobar si hay certificado de firma"]
    assert "id: cert" in check and "secrets.MACOS_SIGN_P12" in check
    assert 'echo "present=true" >> "$GITHUB_OUTPUT"' in check and 'echo "present=false" >> "$GITHUB_OUTPUT"' in check
    assert "::warning::" in check.split("else", 1)[1]  # no secrets: ad hoc, and it says so
    keychain = by_name["Importar el certificado de firma en un llavero temporal"]
    assert "if: steps.cert.outputs.present == 'true'" in keychain
    assert "secrets.MACOS_SIGN_P12" in keychain and "secrets.MACOS_SIGN_PASSWORD" in keychain
    for command in (
        "security create-keychain",
        "security import",
        "CLAUDE_PANEL_SIGN_KEYCHAIN=",
        "CLAUDE_PANEL_REQUIRE_SIGNATURE=1",
    ):
        assert command in keychain
    assert "login.keychain" not in keychain


def test_the_temporary_keychain_is_always_deleted():
    clean = steps()["Borrar el llavero temporal"]
    assert "if: always() && steps.cert.outputs.present == 'true'" in clean
    assert "security delete-keychain" in clean
    names = list(steps())
    assert names.index("Borrar el llavero temporal") > names.index("Construir el .dmg")
    assert names.index("Importar el certificado de firma en un llavero temporal") < names.index("Construir el .dmg")


def test_the_secrets_only_reach_the_steps_that_need_them():
    assert [name for name, block in steps().items() if "secrets.MACOS_SIGN" in block] == [
        "Comprobar si hay certificado de firma",
        "Importar el certificado de firma en un llavero temporal",
    ]
    assert not re.search(r"\n\s*if:.*secrets\.", WORKFLOW)  # secrets cannot be read in an `if:`
    assert re.search(r"^\s+MACOS_SIGN_P12: \$\{\{ secrets\.MACOS_SIGN_P12 \}\}", WORKFLOW, re.MULTILINE)
    assert steps()["Construir el .dmg"].strip().endswith("run: scripts/build-dmg.sh")


def test_the_certificate_folder_is_never_committed():
    ignore = (config.ROOT / ".gitignore").read_text().splitlines()
    assert "*.p12" in ignore and "/signing/" in ignore
