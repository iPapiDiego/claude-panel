#!/bin/bash
# Uninstall the Claude chat window, on macOS or on Fedora + KDE Plasma 6.
# Usage: scripts/uninstall.sh -h
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd -P)"
# shellcheck source=scripts/dispatch.sh
. "$ROOT/scripts/dispatch.sh"
dispatch "$ROOT" uninstall "$@"
