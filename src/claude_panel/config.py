"""Paths, constants and per-user values. No Qt imports here."""

import os
import pwd
import shutil
from pathlib import Path

HOME = Path.home()
ROOT = Path(__file__).resolve().parents[2]  # repository root


def _xdg(var: str, default: str) -> Path:
    return Path(os.environ.get(var) or HOME / default) / "claude-panel"


STATE_DIR = _xdg("XDG_STATE_HOME", ".local/state")
CONFIG_DIR = _xdg("XDG_CONFIG_HOME", ".config")
CACHE_DIR = _xdg("XDG_CACHE_HOME", ".cache")

# Working directory of the Claude session. Lives outside the repo so the
# assistant does not load the developer CLAUDE.md of this project.
SESSION_DIR = STATE_DIR / "session"
LAST_SESSION_FILE = STATE_DIR / "last_session"  # last chat of this app, reopened on start
PREFS_FILE = CONFIG_DIR / "prefs.json"
LEGACY_PREFS_FILE = ROOT / "prefs.json"  # v0.3 location

APP_ICON = ROOT / "assets" / "claude-chat.svg"
TOGGLE_SCRIPT = ROOT / "scripts" / "toggle.sh"
CLAUDE_BIN = Path(shutil.which("claude") or HOME / ".local/bin/claude")
# Written by ~/.claude/statusline-command.sh (optional, see README).
USAGE_CACHE = HOME / ".cache" / "claude-uso.json"

APP_ID = "claude-panel"  # Wayland app_id = KWin wmclass


def user_first_name() -> str:
    """First word of the user's full name (GECOS), else the login name."""
    try:
        gecos = pwd.getpwuid(os.getuid()).pw_gecos.split(",")[0].split()
    except KeyError:
        gecos = []
    name = gecos[0] if gecos else (os.environ.get("USER") or "tú")
    return name.capitalize()


USER_NAME = user_first_name()

# (label shown in the UI, value passed to the SDK)
MODELS = [("Opus 5.5", "opus"), ("Sonnet 5.5", "sonnet"), ("Haiku 5.5", "haiku"), ("Fable 5.2", "fable")]
EFFORTS = [("Bajo", "low"), ("Medio", "medium"), ("Alto", "high"), ("Muy alto", "xhigh"), ("Máximo", "max")]
DEFAULT_MODEL = "opus"
DEFAULT_EFFORT = "medium"

# Permission modes of the Claude Code CLI: (label, value, explanation).
# "default" asks before every action; it is what the app starts with.
PERMISSION_MODES = [
    ("Preguntar", "default", "Pide tu permiso antes de cada acción."),
    ("Plan", "plan", "Solo lee e investiga; te muestra un plan y no cambia nada hasta que lo apruebes."),
    ("Aceptar ediciones", "acceptEdits", "Edita archivos sin preguntar; los comandos sí preguntan."),
    ("Auto", "auto", "Un clasificador aprueba lo seguro y te pregunta lo riesgoso."),
    ("Bypass", "bypassPermissions", "Ejecuta todo sin preguntar. Solo root (pkexec) sigue pidiendo contraseña."),
]
DEFAULT_PERMISSION_MODE = "default"
BYPASS_MODE = "bypassPermissions"
SKILLS_DIR = ROOT / "templates" / "skills"  # linked into SESSION_DIR/.claude/skills

MAX_IMAGE_SIDE = 1568  # px; larger images are scaled down before sending
THUMBNAIL_SIDE = 160

SYSTEM_PROMPT_APPEND = (
    f"Estás dentro de una ventanita de chat en el escritorio KDE de {USER_NAME}. "
    "La interfaz muestra Markdown sencillo en burbujas estrechas: respuestas cortas, "
    "sin tablas anchas. Responde en español. "
    "Para comandos que necesitan root usa `pkexec <comando>` (KDE pide la contraseña en una ventana); "
    "nunca uses sudo ni pidas la contraseña en el chat."
)
