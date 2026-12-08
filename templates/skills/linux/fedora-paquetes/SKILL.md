---
name: fedora-paquetes
description: Instalar, quitar, buscar y actualizar programas en Fedora con dnf y Flatpak, activar RPM Fusion, codecs y drivers. Úsalo cuando el usuario pida instalar una app, actualizar el sistema o le falte un programa.
---

# Paquetes en Fedora

Root solo con `pkexec` (KDE muestra la ventana de contraseña). Nunca `sudo`, nunca pidas la contraseña en el chat.

## Buscar antes de instalar
- `dnf search <palabra>`, `dnf info <paquete>`, `dnf provides <archivo-o-comando>`.
- `flatpak search <app>` (Flathub).
- Si existe en ambos: para apps de escritorio sugiere Flatpak (no necesita root); para herramientas de sistema, dnf.

## Comandos
| Tarea | Comando |
|---|---|
| Instalar | `pkexec dnf install -y <paquete>` |
| Quitar | `pkexec dnf remove -y <paquete>` (confirma antes con el usuario) |
| Actualizar todo | `pkexec dnf upgrade --refresh -y` |
| Instalados | `dnf list --installed | grep <x>` |
| Flatpak (sin root) | `flatpak install --user -y flathub <id>`, `flatpak update --user -y` |
| Historial / deshacer | `dnf history list`, `pkexec dnf history undo <id> -y` |

## RPM Fusion, codecs y drivers
- RPM Fusion:
  `pkexec dnf install -y https://mirrors.rpmfusion.org/free/fedora/rpmfusion-free-release-$(rpm -E %fedora).noarch.rpm https://mirrors.rpmfusion.org/nonfree/fedora/rpmfusion-nonfree-release-$(rpm -E %fedora).noarch.rpm`
- Codecs completos: `pkexec dnf swap -y ffmpeg-free ffmpeg --allowerasing`.
- NVIDIA (requiere RPM Fusion nonfree): `pkexec dnf install -y akmod-nvidia xorg-x11-drv-nvidia-cuda`. Avisa: hay que esperar ~5 min a que compile el módulo y reiniciar. Con Secure Boot hay que firmar el módulo.
- AMD e Intel: los drivers ya vienen en Mesa; no instales nada extra sin motivo.

## Reglas
- Nunca uses `--nogpgcheck` ni repos de origen dudoso.
- Antes de `remove` o `--allowerasing`, muestra qué paquetes se van a quitar.
