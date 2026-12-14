#!/usr/bin/env bash
# What GitHub Actions runs, here: the whole suite in a throwaway venv (Python 3.13 and PySide6 from PyPI, as
# .github/workflows/ci.yml) with the offscreen platform and the DejaVu Sans of tests/fonts, one process per core.
# Then the UI tests once more as on a slow machine (tests/conftest.py, CLAUDE_PANEL_SLOW_TESTS). No root.
# The arguments go to pytest in both runs.
# Run it before asking for a commit that touches the UI: it is the run that sees the wide font of Ubuntu's CI.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd -P)"
VENV="${TMPDIR:-/tmp}/claude-panel-ci-venv-$(id -u)"
PYTHON="$VENV/bin/python"

if ! command -v uv >/dev/null 2>&1; then
  echo "Falta uv (https://docs.astral.sh/uv/): instálalo y vuelve a intentarlo." >&2
  exit 1
fi

if [ ! -x "$PYTHON" ]; then
  echo "Creando el venv temporal de CI en ${VENV}…"
  uv venv --python 3.13 --managed-python "$VENV"
fi
uv pip install --python "$PYTHON" -e "$ROOT" pytest pytest-timeout pytest-xdist pyside6

# Qt on Linux asks fontconfig for the families; the tests also register them (tests/conftest.py).
FONTCONFIG_FILE="$VENV/fonts.conf"
mkdir -p "$VENV/fontconfig-cache"
cat > "$FONTCONFIG_FILE" <<EOF
<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "fonts.dtd">
<fontconfig>
  <include ignore_missing="yes">/etc/fonts/fonts.conf</include>
  <dir>$ROOT/tests/fonts</dir>
  <cachedir>$VENV/fontconfig-cache</cachedir>
</fontconfig>
EOF

cd "$ROOT"
export QT_QPA_PLATFORM=offscreen FONTCONFIG_FILE="$FONTCONFIG_FILE"
"$PYTHON" -m pytest -q -m "" -n auto "$@"

echo "Las pruebas de interfaz otra vez, como en una máquina lenta…"
# 5 = the arguments leave no UI test.
CLAUDE_PANEL_SLOW_TESTS=1 "$PYTHON" -m pytest -q -n auto "$@" -m ui || [ $? -eq 5 ]
