# shellcheck shell=bash
# What install.sh and uninstall.sh share: detect the system and run its script.
# Sourced by them. It must work with the bash 3.2 of macOS (no ${var,,}, no readlink -f): what
# needs a newer bash lives in install/linux.sh, which only the bash of Linux ever reads.

usage() {  # $1 = install | uninstall
  echo "Uso: scripts/$1.sh [opciones]"
  if [ "$1" = install ]; then
    echo "Detecta el sistema e instala claude-panel; repítelo para actualizar."
    echo
    echo "En macOS:"
    echo "  --no-autostart  no abrir la app al iniciar sesión (se recuerda al actualizar)"
    echo "  --autostart     volver a abrirla al iniciar sesión"
    echo "En Fedora con KDE Plasma:"
  else
    echo "Detecta el sistema y desinstala claude-panel. Tus notas y preferencias se conservan."
    echo
    echo "En macOS y en Fedora:"
    echo "  --purge-data    borrar también las notas, preferencias, skills, memoria y caché de claude-panel"
    echo "En Fedora con KDE Plasma:"
  fi
  echo "  --force         intentarlo aunque no se detecte Fedora o KDE Plasma"
}

check_options() {  # $1 = install | uninstall, $2 = the options of this system, rest = the user's
  local action=$1 allowed=$2 arg
  shift 2
  for arg in "$@"; do
    case " $allowed " in
      *" $arg "*) ;;
      *)
        echo "  ✗ Opción no válida en este sistema: $arg"
        usage "$action"
        exit 2 ;;
    esac
  done
}

dispatch_linux() {  # $1 = repository, $2 = install | uninstall, rest = the user's options
  local root=$1 action=$2
  shift 2
  # CLAUDE_PANEL_OS_RELEASE is only for the tests.
  local release=${CLAUDE_PANEL_OS_RELEASE:-/etc/os-release}
  local name="Linux" ids="" fedora=no plasma=no allowed="--force" arg
  # shellcheck source=/dev/null
  if [ -r "$release" ]; then
    ids=" $(ID="" ID_LIKE=""; . "$release"; echo "${ID:-} ${ID_LIKE:-}") "
    name=$(NAME=Linux VERSION_ID=""; . "$release"; echo "${NAME% Linux}${VERSION_ID:+ $VERSION_ID}")
  fi
  case "$ids" in *" fedora "*) fedora=yes ;; esac
  if command -v plasmashell >/dev/null 2>&1; then
    plasma=yes
    echo "Sistema detectado: $name · KDE Plasma"
  else
    echo "Sistema detectado: $name"
  fi

  if [ "$action" = uninstall ]; then allowed="--purge-data --force"; fi
  check_options "$action" "$allowed" "$@"
  local force=no args=()
  for arg in "$@"; do
    if [ "$arg" = --force ]; then force=yes; else args+=("$arg"); fi
  done

  if [ "$fedora" = no ] || [ "$plasma" = no ]; then
    echo "  ✗ claude-panel necesita Fedora y KDE Plasma 6."
    if [ "$fedora" = no ]; then echo "      · $name no es Fedora ni se basa en Fedora."; fi
    if [ "$plasma" = no ]; then echo "      · No está KDE Plasma (no se encuentra plasmashell)."; fi
    if [ "$force" = no ]; then
      echo "  No se tocó nada. Para intentarlo igualmente: scripts/$action.sh --force"
      exit 1
    fi
    echo "  ! --force: se intenta de todos modos; puede fallar."
  fi
  # ${args[@]+…}: bash 3.2 takes an empty array for an unset variable
  exec bash "$root/scripts/$action/linux.sh" ${args[@]+"${args[@]}"}
}

dispatch() {  # $1 = repository, $2 = install | uninstall, rest = the user's options
  local root=$1 action=$2 system arg allowed="--no-autostart --autostart"
  shift 2
  for arg in "$@"; do
    case "$arg" in -h|--help) usage "$action"; exit 0 ;; esac
  done
  system=$(uname -s)
  case "$system" in
    Darwin)
      echo "Sistema detectado: macOS $(sw_vers -productVersion 2>/dev/null)"
      if [ "$action" = uninstall ]; then allowed="--purge-data"; fi
      check_options "$action" "$allowed" "$@"
      exec /bin/bash "$root/scripts/$action/macos.sh" "$@" ;;
    Linux) dispatch_linux "$root" "$action" "$@" ;;
    *)
      echo "  ✗ claude-panel funciona en macOS y en Fedora con KDE Plasma 6, no en $system. No se tocó nada."
      exit 1 ;;
  esac
}
