#!/usr/bin/env python3
"""Chat de burbujas con Claude para la barra de Plasma (v3).

Usa el Claude Agent SDK (que lanza el `claude` instalado, con la misma cuenta).
Cada vez que Claude quiere usar una herramienta que necesita permiso, aparece
una tarjeta con botones Permitir / Denegar: nada se ejecuta sin tu clic.

v2: modelo, esfuerzo, medidores de uso (contexto / 5 h / semana), imágenes
(clip, Ctrl+V, arrastrar, captura), copiar, detener, historial y avisos.
v3: interfaz nueva: ventana sin marco con esquinas redondeadas, iconos de línea,
barras de uso, entrada que crece y bloques de código con fondo.
"""
import asyncio
import base64
import json
import os
import pwd
import shutil
import re
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import (
    QBuffer, QByteArray, QEvent, QObject, QPoint, QProcess, QRectF, QSize, Qt, QTimer, Signal,
)
from PySide6.QtGui import (
    QColor, QCursor, QFont, QGuiApplication, QIcon, QImage, QKeyEvent, QPainter, QPainterPath,
    QPen, QPixmap, QTextDocument, QTextOption,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QMenu, QPushButton, QScrollArea, QSizePolicy, QStackedWidget,
    QTextEdit, QToolButton, QVBoxLayout, QWidget,
)

from claude_agent_sdk import (
    AssistantMessage, ClaudeAgentOptions, ClaudeSDKClient, PermissionResultAllow,
    PermissionResultDeny, RateLimitEvent, ResultMessage, StreamEvent, SystemMessage,
    ToolUseBlock, get_session_messages, list_sessions,
)

BASE = Path(__file__).resolve().parent
SESION = BASE / "sesion"
PREFS = BASE / "prefs.json"
ALTERNAR = BASE / "alternar.sh"
UI_DIR = BASE / "ui"
ICONO = Path.home() / ".local/share/icons/custom/claude-chat.svg"
CLAUDE_BIN = Path(shutil.which("claude") or Path.home() / ".local/bin/claude")
# Nombre para el saludo: campo "nombre completo" del usuario, si no el login.
NOMBRE = (pwd.getpwuid(os.getuid()).pw_gecos.split(",")[0].split() or [os.getlogin()])[0].capitalize()
USO_CACHE = Path.home() / ".cache/claude-uso.json"   # lo escribe ~/.claude/statusline-command.sh

MODELOS = [("Opus 5.5", "opus"), ("Sonnet 5.5", "sonnet"), ("Haiku 5.5", "haiku"), ("Fable 5.2", "fable")]
ESFUERZOS = [("Bajo", "low"), ("Medio", "medium"), ("Alto", "high"), ("Muy alto", "xhigh"), ("Máximo", "max")]
MAX_LADO = 1568
SOMBRA = 12          # margen transparente alrededor de la tarjeta (sombra + zona para redimensionar)
RADIO = 14

FUENTE = "Inter Variable"
MONO = "JetBrains Mono"
SERIF = "Noto Serif"
C_FONDO = "#262624"
C_PANEL = "#262624"
C_CAMPO = "#30302e"
C_BORDE = "#41403c"
C_YO = "#141413"
C_CLAUDE = "#262624"
C_TEXTO = "#f5f4ee"
C_GRIS = "#a3a199"
C_ACENTO = "#d97757"
C_VERDE = "#30d158"
C_AMARILLO = "#ffd60a"
C_ROJO = "#ff453a"

# Iconos de línea (estilo Lucide, trazos 24x24). {c} = color.
SVG = {
    "historial": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "nuevo": '<path d="M12 5v14M5 12h14"/>',
    "cerrar": '<path d="M18 6 6 18M6 6l12 12"/>',
    "clip": '<path d="m21.4 11.05-9.2 9.2a6 6 0 0 1-8.5-8.5l8.6-8.6a4 4 0 1 1 5.7 5.7l-8.6 8.6a2 2 0 0 1-2.8-2.8l8.5-8.5"/>',
    "camara": '<path d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3z"/><circle cx="12" cy="13" r="3"/>',
    "copiar": '<rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
    "codigo": '<path d="m16 18 6-6-6-6M8 6l-6 6 6 6"/>',
    "ok": '<path d="M20 6 9 17l-5-5"/>',
    "enviar": '<path d="m5 12 7-7 7 7M12 19V5"/>',
    "parar": '<rect x="6" y="6" width="12" height="12" rx="2" fill="{c}"/>',
    "candado": '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
    "flecha": '<path d="m6 9 6 6 6-6"/>',
    "imagen": '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-3.1-3.1a2 2 0 0 0-2.8 0L6 21"/>',
    "atras": '<path d="m15 18-6-6 6-6"/>',
    "herramienta": '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.8-3.8a6 6 0 0 1-7.9 7.9l-6.9 6.9a2.1 2.1 0 0 1-3-3l6.9-6.9a6 6 0 0 1 7.9-7.9z"/>',
    "aviso": '<path d="M12 9v4M12 17h.01"/><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/>',
}


def svg_texto(nombre, color, grosor=2):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            f'stroke-width="{grosor}" stroke-linecap="round" stroke-linejoin="round">'
            f'{SVG[nombre].format(c=color)}</svg>')


def icono(nombre, color=C_GRIS, tam=18, grosor=2):
    r = QSvgRenderer(QByteArray(svg_texto(nombre, color, grosor).encode()))
    ratio = 2
    px = QPixmap(tam * ratio, tam * ratio)
    px.fill(Qt.transparent)
    p = QPainter(px)
    r.render(p)
    p.end()
    px.setDevicePixelRatio(ratio)
    return QIcon(px)


def icono_dos(nombre, normal=C_GRIS, hover=C_TEXTO, tam=18):
    """Icono que se ilumina al pasar el ratón (modo Active)."""
    ic = QIcon()
    for modo, col in ((QIcon.Normal, normal), (QIcon.Active, hover), (QIcon.Disabled, "#555")):
        ic.addPixmap(icono(nombre, col, tam).pixmap(QSize(tam, tam), 2.0), modo)
    return ic


def preparar_ui_dir():
    UI_DIR.mkdir(exist_ok=True)
    (UI_DIR / "flecha.svg").write_text(svg_texto("flecha", C_GRIS, 2.2))


ESTILO = f"""
* {{ font-family: '{FUENTE}'; }}
QFrame#tarjeta {{ background: {C_FONDO}; border: 1px solid #3b3a36; border-radius: {RADIO}px; }}
QFrame#cabecera {{ background: transparent; border: none; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 4px 2px; }}
QScrollBar::handle:vertical {{ background: #4a4944; border-radius: 3px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0; background: none; }}
QLabel {{ color: {C_TEXTO}; background: transparent; }}
QLabel#titulo {{ font-family: '{SERIF}'; font-size: 12pt; font-weight: 500; }}
QLabel#estado {{ color: {C_GRIS}; font-size: 9pt; }}
QToolButton#icono {{ background: transparent; border: none; border-radius: 8px; padding: 5px; }}
QToolButton#icono:hover, QToolButton#icono:checked {{ background: #393935; }}
QToolButton#cerrar {{ background: transparent; border: none; border-radius: 8px; padding: 5px; }}
QToolButton#cerrar:hover {{ background: #b3402e; }}
QComboBox {{ background: transparent; color: {C_GRIS}; border: none; border-radius: 8px;
    padding: 4px 22px 4px 8px; font-size: 9pt; min-height: 18px; }}
QComboBox:hover {{ background: #3a3a37; color: {C_TEXTO}; }}
QComboBox:disabled {{ color: #66655f; }}
QComboBox::drop-down {{ border: none; width: 18px; subcontrol-position: center right; }}
QComboBox::down-arrow {{ image: url({(UI_DIR / 'flecha.svg').as_posix()}); width: 11px; height: 11px; }}
QComboBox QAbstractItemView {{ background: #30302e; color: {C_TEXTO}; border: 1px solid {C_BORDE};
    selection-background-color: #45443f; outline: none; padding: 4px; }}
QFrame#entrada {{ background: {C_CAMPO}; border: 1px solid {C_BORDE}; border-radius: 18px; }}
QTextEdit#texto {{ background: transparent; border: none; color: {C_TEXTO}; font-size: 10.5pt;
    selection-background-color: #5a4636; }}
QToolButton#enviar {{ background: {C_ACENTO}; border: none; border-radius: 9px; }}
QToolButton#enviar:hover {{ background: #e08a6c; }}
QToolButton#enviar[parar="true"] {{ background: #5b5a55; }}
QToolButton#enviar:disabled {{ background: #4a3a33; }}
QToolButton#mas {{ background: transparent; border: 1px solid {C_BORDE}; border-radius: 9px; padding: 4px; }}
QToolButton#mas:hover {{ background: #3a3a37; }}
QToolButton#mas::menu-indicator {{ image: none; width: 0; }}
QToolButton#mini {{ background: transparent; border: none; border-radius: 6px; padding: 3px; }}
QToolButton#mini:hover {{ background: #393935; }}
QFrame#permiso {{ background: #2e2a26; border: 1px solid #5c4436; border-radius: 14px; }}
QPushButton#permitir {{ background: {C_ACENTO}; color: #1d0f09; border: none; border-radius: 9px;
    padding: 6px 16px; font-weight: 700; }}
QPushButton#permitir:hover {{ background: #e08a6c; }}
QPushButton#denegar {{ background: #3a3a37; color: {C_TEXTO}; border: none; border-radius: 9px;
    padding: 6px 16px; font-weight: 600; }}
QPushButton#denegar:hover {{ background: #47463f; }}
QPushButton#permitir:disabled, QPushButton#denegar:disabled {{ background: #30302e; color: #66655f; }}
QListWidget {{ background: transparent; border: none; color: {C_TEXTO}; outline: none; padding: 6px 10px; }}
QListWidget::item {{ padding: 10px 12px; border-radius: 10px; margin: 1px 0; }}
QListWidget::item:hover {{ background: #30302e; }}
QListWidget::item:selected {{ background: #3a3a37; color: {C_TEXTO}; }}
QMenu {{ background: #30302e; color: {C_TEXTO}; border: 1px solid {C_BORDE}; border-radius: 10px; padding: 5px; }}
QMenu::item {{ padding: 6px 14px 6px 8px; border-radius: 6px; }}
QMenu::item:selected {{ background: #3f3e3a; }}
QMenu::icon {{ padding-left: 6px; }}
QToolTip {{ background: #30302e; color: {C_TEXTO}; border: 1px solid {C_BORDE}; padding: 4px 6px; }}
"""

INSTRUCCIONES = (
    f"Estás dentro de una ventanita de chat en el escritorio KDE de {NOMBRE}. "
    "La interfaz muestra Markdown sencillo en burbujas estrechas: respuestas cortas, "
    "sin tablas anchas. Responde en español."
)


def cargar_prefs():
    try:
        return json.loads(PREFS.read_text())
    except Exception:  # noqa: BLE001
        return {}


def guardar_prefs(p):
    try:
        PREFS.write_text(json.dumps(p))
    except Exception:  # noqa: BLE001
        pass


# ---------------------------------------------------------------- puente SDK
class Puente(QObject):
    """Corre el cliente del SDK en un hilo con su propio bucle asyncio."""
    texto_delta = Signal(str)
    turno_inicio = Signal()
    herramienta = Signal(str)
    pedir_permiso = Signal(str, str, str)      # id, título, detalle
    terminado = Signal(str)                    # mensaje de error o ""
    listo = Signal()
    uso = Signal(dict)
    aviso = Signal(str)

    def __init__(self, modelo, esfuerzo):
        super().__init__()
        self.modelo = modelo
        self.esfuerzo = esfuerzo
        self.session_id = None
        self.loop = asyncio.new_event_loop()
        self.cliente = None
        self.pendientes: dict[str, asyncio.Future] = {}
        threading.Thread(target=self.loop.run_forever, daemon=True).start()
        self.conexion = self._en_loop(self._conectar())

    def _en_loop(self, coro):
        return asyncio.run_coroutine_threadsafe(coro, self.loop)

    def _opciones(self):
        return ClaudeAgentOptions(
            cwd=str(SESION),
            cli_path=str(CLAUDE_BIN),
            model=self.modelo,
            effort=self.esfuerzo,
            resume=self.session_id,
            permission_mode="default",
            setting_sources=["project"],
            system_prompt={"type": "preset", "preset": "claude_code", "append": INSTRUCCIONES},
            include_partial_messages=True,
            can_use_tool=self._permiso,
        )

    async def _conectar(self):
        try:
            cliente = ClaudeSDKClient(options=self._opciones())
            await cliente.connect()
            self.cliente = cliente
            self.listo.emit()
            if self.session_id:
                await self._emitir_contexto()
        except Exception as e:  # noqa: BLE001
            self.terminado.emit(f"No pude iniciar Claude: {e}")

    async def _desconectar(self):
        if self.cliente:
            try:
                await self.cliente.disconnect()
            except Exception:  # noqa: BLE001
                pass
            self.cliente = None

    async def _reconectar(self):
        await self._desconectar()
        await self._conectar()

    def _relanzar(self):
        for fut in list(self.pendientes.values()):
            if not fut.done():
                self.loop.call_soon_threadsafe(fut.set_result, False)
        self.conexion = self._en_loop(self._reconectar())

    # -- permisos
    async def _permiso(self, nombre, entrada, ctx):
        pid = ctx.tool_use_id or str(uuid.uuid4())
        titulo = ctx.title or f"Claude quiere usar {nombre}"
        detalle = describir(nombre, entrada)
        fut = self.loop.create_future()
        self.pendientes[pid] = fut
        self.pedir_permiso.emit(pid, titulo, detalle)
        ok = await fut
        self.pendientes.pop(pid, None)
        if ok:
            return PermissionResultAllow()
        return PermissionResultDeny(message=f"{NOMBRE} denegó este permiso.")

    def responder_permiso(self, pid, ok):
        fut = self.pendientes.get(pid)
        if fut and not fut.done():
            self.loop.call_soon_threadsafe(fut.set_result, ok)

    # -- turnos
    def enviar(self, texto, imagenes):
        self._en_loop(self._turno(texto, imagenes))

    async def _turno(self, texto, imagenes):
        try:
            await asyncio.wrap_future(self.conexion)
            if self.cliente is None:
                self.conexion = self._en_loop(self._conectar())
                await asyncio.wrap_future(self.conexion)
            if self.cliente is None:
                return
            if imagenes:
                contenido = [{"type": "image", "source": {"type": "base64", "media_type": mt, "data": d}}
                             for mt, d in imagenes]
                contenido.append({"type": "text", "text": texto or "Mira esta imagen."})

                async def gen():
                    yield {"type": "user", "message": {"role": "user", "content": contenido},
                           "parent_tool_use_id": None, "session_id": "default"}
                await self.cliente.query(gen())
            else:
                await self.cliente.query(texto)
            self.turno_inicio.emit()
            async for msg in self.cliente.receive_response():
                if isinstance(msg, StreamEvent):
                    ev = msg.event
                    if msg.parent_tool_use_id is not None:
                        continue
                    if ev.get("type") == "content_block_delta":
                        d = ev.get("delta", {})
                        if d.get("type") == "text_delta":
                            self.texto_delta.emit(d.get("text", ""))
                    elif ev.get("type") == "message_start":
                        self.turno_inicio.emit()
                elif isinstance(msg, AssistantMessage) and msg.parent_tool_use_id is None:
                    for b in msg.content:
                        if isinstance(b, ToolUseBlock):
                            self.herramienta.emit(resumen_herramienta(b.name, b.input))
                elif isinstance(msg, SystemMessage) and msg.subtype == "init":
                    self.session_id = msg.data.get("session_id") or self.session_id
                elif isinstance(msg, RateLimitEvent):
                    self._emitir_limites(msg.rate_limit_info)
                elif isinstance(msg, ResultMessage):
                    self.session_id = msg.session_id or self.session_id
                    err = ""
                    if msg.is_error:
                        err = "; ".join(msg.errors or []) or (msg.result or "Error")
                    await self._emitir_contexto()
                    self.terminado.emit(err)
        except Exception as e:  # noqa: BLE001
            self.terminado.emit(f"Error: {e}")

    async def _emitir_contexto(self):
        try:
            u = await self.cliente.get_context_usage()
            self.uso.emit({"ctx": (float(u.get("percentage", 0)),
                                   f"{u.get('totalTokens', 0):,} de {u.get('maxTokens', 0):,} tokens"
                                   .replace(",", "."))})
        except Exception:  # noqa: BLE001
            pass

    def _emitir_limites(self, info):
        out = {}
        ventanas = (info.raw or {}).get("unifiedWindows") or {}
        for clave, nombre in (("five_hour", "h5"), ("seven_day", "wk")):
            v = ventanas.get(clave)
            if v and v.get("utilization") is not None:
                out[nombre] = (float(v["utilization"]) * 100, texto_reinicio(v.get("resetsAt")))
        if not out and info.utilization is not None:
            nombre = {"five_hour": "h5", "seven_day": "wk"}.get(info.rate_limit_type or "")
            if nombre:
                out[nombre] = (float(info.utilization) * 100, texto_reinicio(info.resets_at))
        if out:
            out["evento"] = time.time()
            self.uso.emit(out)

    # -- controles
    def detener(self):
        if self.cliente:
            self._en_loop(self.cliente.interrupt())

    def cambiar_modelo(self, modelo):
        anterior, self.modelo = self.modelo, modelo
        self._en_loop(self._set_modelo(modelo, anterior))

    async def _set_modelo(self, modelo, anterior):
        try:
            await asyncio.wrap_future(self.conexion)
            if self.cliente:
                await self.cliente.set_model(modelo)
                await self._emitir_contexto()
        except Exception as e:  # noqa: BLE001
            self.modelo = anterior
            self.aviso.emit(f"No pude cambiar al modelo «{modelo}»: {e}")

    def cambiar_esfuerzo(self, esfuerzo):
        self.esfuerzo = esfuerzo
        self._relanzar()          # se reanuda la misma conversación (resume)

    def nuevo(self):
        self.session_id = None
        self._relanzar()

    def reanudar(self, session_id):
        self.session_id = session_id
        self._relanzar()

    def cerrar(self):
        if self.cliente:
            fut = self._en_loop(self.cliente.disconnect())
            try:
                fut.result(timeout=3)
            except Exception:  # noqa: BLE001
                pass


def texto_reinicio(ts):
    if not ts:
        return ""
    try:
        d = datetime.fromtimestamp(float(ts))
    except Exception:  # noqa: BLE001
        return ""
    dias = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
    if d.date() == datetime.now().date():
        return f"se reinicia hoy a las {d:%H:%M}"
    return f"se reinicia el {dias[d.weekday()]} {d:%d} a las {d:%H:%M}"


def describir(nombre, e):
    if nombre == "Bash":
        return e.get("command", "")
    if nombre in ("Edit", "Write", "Read", "NotebookEdit"):
        return e.get("file_path", "") or e.get("notebook_path", "")
    if nombre == "WebFetch":
        return e.get("url", "")
    if nombre == "WebSearch":
        return e.get("query", "")
    return json.dumps(e, ensure_ascii=False)[:400]


def resumen_herramienta(nombre, e):
    nombres = {"Bash": "Ejecutando", "Read": "Leyendo", "Edit": "Editando", "Write": "Escribiendo",
               "Grep": "Buscando", "Glob": "Buscando archivos", "WebSearch": "Buscando en la web",
               "WebFetch": "Abriendo página"}
    det = describir(nombre, e)
    det = det.splitlines()[0] if det else ""
    if len(det) > 60:
        det = det[:57] + "…"
    return f"{nombres.get(nombre, nombre)}  {det}".strip()


def preparar_imagen(img: QImage):
    """Devuelve (media_type, base64, miniatura) o None."""
    if img.isNull():
        return None
    if max(img.width(), img.height()) > MAX_LADO:
        img = img.scaled(MAX_LADO, MAX_LADO, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QBuffer.WriteOnly)
    if img.hasAlphaChannel():
        img.save(buf, "PNG")
        mt = "image/png"
    else:
        img.save(buf, "JPEG", 88)
        mt = "image/jpeg"
    mini = QPixmap.fromImage(img.scaled(160, 160, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    return mt, base64.b64encode(bytes(ba)).decode(), mini


# ---------------------------------------------------------------- utilidades UI
def md_html(md, color=C_TEXTO):
    """Markdown -> HTML de Qt con código resaltado (fondo oscuro, letra mono)."""
    doc = QTextDocument()
    doc.setMarkdown(md or "")
    h = doc.toHtml()
    h = h[h.find("<body"):]
    h = re.sub(r"<body[^>]*>", "", h).replace("</body></html>", "")
    # bloques de código: envolver en tabla con fondo
    h = re.sub(r"(<pre[^>]*>.*?</pre>)",
               r'<table width="100%" cellpadding="8" cellspacing="0" style="background-color:#1a1a18; '
               r'margin-top:4px; margin-bottom:4px;"><tr><td>\1</td></tr></table>', h, flags=re.S)
    # código en línea y dentro de bloques: fuente mono
    h = re.sub(r"font-family:'[^']*Mono[^']*';", f"font-family:'{MONO}'; font-size:9pt; color:#e8c9b0;", h)
    return f'<div style="color:{color}; line-height:140%;">{h}</div>'


def copiar(t):
    QGuiApplication.clipboard().setText(t)


def bloques_codigo(md):
    return "\n\n".join(b.strip("\n") for b in re.findall(r"```[^\n]*\n(.*?)```", md, re.S))


def boton_icono(nombre, tip, nombre_obj="icono", tam=18, normal=C_GRIS, hover=C_TEXTO):
    b = QToolButton()
    b.setObjectName(nombre_obj)
    b.setIcon(icono_dos(nombre, normal, hover, tam))
    b.setIconSize(QSize(tam, tam))
    b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    b.setAutoRaise(True)
    return b


# ---------------------------------------------------------------- widgets
class BarraUso(QWidget):
    """Etiqueta + barrita + porcentaje, compacto para la cabecera."""

    def __init__(self, etiqueta):
        super().__init__()
        self.etiqueta = etiqueta
        self.valor = None
        self.setMinimumWidth(90)
        self.setFixedHeight(26)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setToolTip(f"{etiqueta}: sin datos todavía")

    def poner(self, pct, detalle=""):
        self.valor = max(0.0, min(100.0, pct))
        self.setToolTip(f"{self.etiqueta}: {pct:.0f}% usado" + (f"\n{detalle}" if detalle else ""))
        self.update()

    def limpiar(self):
        self.valor = None
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        p.setFont(QFont(FUENTE, 7.5))
        p.setPen(QColor(C_GRIS))
        p.drawText(QRectF(0, 1, w, 12), Qt.AlignLeft | Qt.AlignVCenter, self.etiqueta)
        v = self.valor
        p.setPen(QColor(C_TEXTO))
        p.setFont(QFont(FUENTE, 7.5, QFont.DemiBold))
        p.drawText(QRectF(0, 1, w, 12), Qt.AlignRight | Qt.AlignVCenter, "–" if v is None else f"{v:.0f}%")
        fondo = QPainterPath()
        fondo.addRoundedRect(QRectF(0, 17, w, 4), 2, 2)
        p.fillPath(fondo, QColor("#3d3c38"))
        if v:
            col = C_VERDE if v < 50 else (C_AMARILLO if v < 80 else C_ROJO)
            barra = QPainterPath()
            barra.addRoundedRect(QRectF(0, 17, max(4.0, w * v / 100), 4), 2, 2)
            p.fillPath(barra, QColor(col))
        p.end()


class TextoClaude(QLabel):
    """Respuesta de Claude: texto libre (sin burbuja), serif, Markdown."""

    def __init__(self, texto=""):
        super().__init__()
        self.crudo = ""
        self.setWordWrap(True)
        self.setTextFormat(Qt.RichText)
        self.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
        self.setOpenExternalLinks(True)
        self.setFont(QFont(SERIF, 10))
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.poner(texto)

    def poner(self, texto):
        self.crudo = texto
        self.setText(md_html(texto) if texto else f'<span style="color:{C_GRIS}">…</span>')

    def _menu(self, pos):
        m = QMenu(self)
        if self.hasSelectedText():
            m.addAction(icono("copiar"), "Copiar selección", lambda: copiar(self.selectedText()))
        m.addAction(icono("copiar"), "Copiar todo", lambda: copiar(self.crudo))
        codigo = bloques_codigo(self.crudo)
        if codigo:
            m.addAction(icono("codigo"), "Copiar código", lambda: copiar(codigo))
        m.exec(self.mapToGlobal(pos))


class RespuestaClaude(QWidget):
    """Texto de Claude + fila de acciones (copiar / copiar código) que aparece al pasar el ratón."""

    def __init__(self, texto=""):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 0, 4, 0)
        lay.setSpacing(2)
        self.texto = TextoClaude(texto)
        lay.addWidget(self.texto)
        self.acciones = QWidget()
        fa = QHBoxLayout(self.acciones)
        fa.setContentsMargins(0, 0, 0, 0)
        fa.setSpacing(2)
        self.b_copiar = boton_icono("copiar", "Copiar respuesta", "mini", 15)
        self.b_codigo = boton_icono("codigo", "Copiar solo el código", "mini", 15)
        self.b_copiar.clicked.connect(lambda: self._copiar(self.texto.crudo, self.b_copiar, "copiar"))
        self.b_codigo.clicked.connect(lambda: self._copiar(bloques_codigo(self.texto.crudo), self.b_codigo, "codigo"))
        fa.addWidget(self.b_copiar)
        fa.addWidget(self.b_codigo)
        fa.addStretch()
        sp = self.acciones.sizePolicy()
        sp.setRetainSizeWhenHidden(True)
        self.acciones.setSizePolicy(sp)
        lay.addWidget(self.acciones)
        self.acciones.hide()
        self.listo = False
        self.b_codigo.hide()
        if texto:
            self.terminar()

    @property
    def crudo(self):
        return self.texto.crudo

    def poner(self, t):
        self.texto.poner(t)

    def terminar(self):
        self.listo = True
        self.b_codigo.setVisible(bool(bloques_codigo(self.texto.crudo)))

    def enterEvent(self, e):
        if self.listo:
            self.acciones.show()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.acciones.hide()
        super().leaveEvent(e)

    @staticmethod
    def _copiar(t, boton, nombre):
        copiar(t)
        boton.setIcon(icono_dos("ok", C_VERDE, C_VERDE, 15))
        QTimer.singleShot(1500, lambda: boton.setIcon(icono_dos(nombre, C_GRIS, C_TEXTO, 15)))


class MensajeMio(QWidget):
    """Tu mensaje: caja redondeada oscura alineada a la derecha, con miniaturas encima."""

    def __init__(self, texto, miniaturas, ancho):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        if miniaturas:
            fila = QHBoxLayout()
            fila.addStretch()
            for px in miniaturas:
                l = QLabel()
                l.setPixmap(redondear(px.scaled(110, 110, Qt.KeepAspectRatio, Qt.SmoothTransformation), 10))
                fila.addWidget(l)
            lay.addLayout(fila)
        self.caja = None
        if texto:
            fila2 = QHBoxLayout()
            fila2.addStretch()
            self.caja = QLabel(texto)
            self.caja.setWordWrap(True)
            self.caja.setTextFormat(Qt.PlainText)
            self.caja.setTextInteractionFlags(Qt.TextSelectableByMouse)
            self.caja.setFont(QFont(FUENTE, 10))
            self.caja.setStyleSheet(f"background:{C_YO}; color:{C_TEXTO}; border-radius:14px; padding:9px 13px;")
            self.caja.setMaximumWidth(ancho)
            fila2.addWidget(self.caja)
            lay.addLayout(fila2)

    def ajustar(self, ancho):
        if self.caja:
            self.caja.setMaximumWidth(ancho)


def redondear(px, r):
    out = QPixmap(px.size())
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing)
    camino = QPainterPath()
    camino.addRoundedRect(QRectF(0, 0, px.width(), px.height()), r, r)
    p.setClipPath(camino)
    p.drawPixmap(0, 0, px)
    p.end()
    return out


class Nota(QWidget):
    """Línea gris: herramienta usada, cambio de ajuste, etc."""

    def __init__(self, texto, nombre_icono="herramienta", color=C_GRIS):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 0, 6, 0)
        lay.setSpacing(7)
        ic = QLabel()
        ic.setPixmap(icono(nombre_icono, color, 13).pixmap(13, 13))
        ic.setFixedWidth(14)
        t = QLabel(texto)
        t.setWordWrap(True)
        t.setStyleSheet(f"color:{color}; font-size:9pt;")
        lay.addWidget(ic, 0, Qt.AlignTop)
        lay.addWidget(t, 1)


class TarjetaPermiso(QFrame):
    def __init__(self, titulo, detalle, al_responder):
        super().__init__()
        self.setObjectName("permiso")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(8)
        fila_t = QHBoxLayout()
        fila_t.setSpacing(8)
        ic = QLabel()
        ic.setPixmap(icono("candado", C_ACENTO, 16).pixmap(16, 16))
        t = QLabel(titulo)
        t.setWordWrap(True)
        t.setFont(QFont(FUENTE, 10, QFont.DemiBold))
        fila_t.addWidget(ic, 0, Qt.AlignTop)
        fila_t.addWidget(t, 1)
        lay.addLayout(fila_t)
        if detalle:
            d = QLabel(detalle)
            d.setWordWrap(True)
            d.setTextInteractionFlags(Qt.TextSelectableByMouse)
            d.setFont(QFont(MONO, 9))
            d.setStyleSheet("background:#1a1a18; color:#e8c9b0; border-radius:8px; padding:7px 9px;")
            lay.addWidget(d)
        fila = QHBoxLayout()
        self.estado = QLabel("")
        self.estado.setStyleSheet(f"color:{C_GRIS}; font-size:9pt;")
        fila.addWidget(self.estado)
        fila.addStretch()
        self.no = QPushButton("Denegar")
        self.no.setObjectName("denegar")
        self.no.setCursor(Qt.PointingHandCursor)
        self.si = QPushButton("Permitir")
        self.si.setObjectName("permitir")
        self.si.setCursor(Qt.PointingHandCursor)
        fila.addWidget(self.no)
        fila.addWidget(self.si)
        lay.addLayout(fila)
        self.respondida = False

        def resp(ok):
            if self.respondida:
                return
            self.respondida = True
            self.si.hide()
            self.no.hide()
            self.estado.setText("✓ Permitido" if ok else "✕ Denegado")
            al_responder(ok)
        self.si.clicked.connect(lambda: resp(True))
        self.no.clicked.connect(lambda: resp(False))


class Bienvenida(QWidget):
    """Pantalla vacía estilo app: logo y saludo grande en serif."""

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 36, 10, 10)
        lay.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(QIcon(str(ICONO)).pixmap(34, 34))
        logo.setAlignment(Qt.AlignCenter)
        hora = datetime.now().hour
        saludo = "Buenos días" if hora < 12 else ("Buenas tardes" if hora < 20 else "Buenas noches")
        t = QLabel(f"{saludo}, {NOMBRE}")
        t.setAlignment(Qt.AlignCenter)
        t.setStyleSheet(f"font-family:'{SERIF}'; font-size:19pt; color:{C_TEXTO};")
        s = QLabel("Pregúntame lo que quieras, pídeme cambios en tu sistema\no mándame una captura de pantalla.")
        s.setAlignment(Qt.AlignCenter)
        s.setStyleSheet(f"color:{C_GRIS}; font-size:9.5pt;")
        lay.addWidget(logo)
        lay.addWidget(t)
        lay.addWidget(s)


class Entrada(QTextEdit):
    enviar = Signal()
    imagen = Signal(QImage)
    alto = Signal()

    def __init__(self):
        super().__init__()
        self.document().contentsChanged.connect(self.alto.emit)

    def keyPressEvent(self, e: QKeyEvent):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and not (e.modifiers() & Qt.ShiftModifier):
            self.enviar.emit()
            return
        super().keyPressEvent(e)

    def canInsertFromMimeData(self, src):
        return src.hasImage() or src.hasUrls() or super().canInsertFromMimeData(src)

    def insertFromMimeData(self, src):
        if src.hasImage():
            self.imagen.emit(QImage(src.imageData()))
            return
        if src.hasUrls():
            hubo = False
            for u in src.urls():
                if u.isLocalFile():
                    img = QImage(u.toLocalFile())
                    if not img.isNull():
                        self.imagen.emit(img)
                        hubo = True
            if hubo:
                return
        if src.hasText():
            self.insertPlainText(src.text())


class TiraAdjuntos(QWidget):
    """Miniaturas de las imágenes pendientes de enviar, con ✕ para quitar."""
    cambio = Signal()

    def __init__(self):
        super().__init__()
        self.items = []   # [mt, b64, mini, widget]
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(0, 2, 0, 2)
        self.lay.setSpacing(8)
        self.lay.addStretch()
        self.hide()

    def agregar(self, mt, b64, mini):
        w = QWidget()
        w.setFixedSize(62, 62)
        img = QLabel(w)
        img.setPixmap(redondear(mini.scaled(56, 56, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
                                .copy(0, 0, 56, 56), 9))
        img.setGeometry(0, 6, 56, 56)
        x = QToolButton(w)
        x.setIcon(icono("cerrar", "#ffffff", 10, 2.6))
        x.setIconSize(QSize(10, 10))
        x.setGeometry(44, 0, 18, 18)
        x.setCursor(Qt.PointingHandCursor)
        x.setStyleSheet("QToolButton{background:#55544e;border:none;border-radius:9px;}"
                        "QToolButton:hover{background:#b3402e;}")
        item = [mt, b64, mini, w]
        x.clicked.connect(lambda: self.quitar(item))
        self.items.append(item)
        self.lay.insertWidget(self.lay.count() - 1, w)
        self.show()
        self.cambio.emit()

    def quitar(self, item):
        self.items.remove(item)
        item[3].deleteLater()
        self.setVisible(bool(self.items))
        self.cambio.emit()

    def tomar(self):
        datos = [(mt, b64) for mt, b64, _m, _w in self.items]
        minis = [m for _mt, _b, m, _w in self.items]
        for it in list(self.items):
            it[3].deleteLater()
        self.items.clear()
        self.hide()
        return datos, minis


class ComboCompacto(QComboBox):
    """Combo cuyo ancho se ajusta al texto elegido (no al más largo)."""

    def __init__(self):
        super().__init__()
        self.currentIndexChanged.connect(lambda _i: self.updateGeometry())

    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self.currentText()) + 62, super().sizeHint().height())

    def minimumSizeHint(self):
        return self.sizeHint()


class Cabecera(QFrame):
    """Cabecera que sirve para arrastrar la ventana (no tiene marco)."""

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.window().windowHandle():
            self.window().windowHandle().startSystemMove()
        super().mousePressEvent(e)


class Ventana(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Claude")
        self.setWindowIcon(QIcon(str(ICONO)))
        self.setWindowFlag(Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setMinimumSize(380, 460)
        # Tamaño inicial según la pantalla; KWin (alternar.sh) la coloca arriba a la derecha.
        zona = QGuiApplication.primaryScreen().availableGeometry()
        self.resize(480, max(600, zona.height() - 50))
        self.setStyleSheet(ESTILO)
        self.ocupado = False
        self.actual = None
        self.bienvenida = None
        self.mios = []
        self.ult_evento_uso = 0.0
        self.prefs = cargar_prefs()
        modelo = self.prefs.get("modelo", "opus")
        esfuerzo = self.prefs.get("esfuerzo", "medium")

        exterior = QVBoxLayout(self)
        exterior.setContentsMargins(SOMBRA, SOMBRA, SOMBRA, SOMBRA)
        tarjeta = QFrame()
        tarjeta.setObjectName("tarjeta")
        sombra = QGraphicsDropShadowEffect(tarjeta)
        sombra.setBlurRadius(SOMBRA * 2)
        sombra.setOffset(0, 3)
        sombra.setColor(QColor(0, 0, 0, 150))
        tarjeta.setGraphicsEffect(sombra)
        exterior.addWidget(tarjeta)
        raiz = QVBoxLayout(tarjeta)
        raiz.setContentsMargins(1, 1, 1, 1)
        raiz.setSpacing(0)

        # ---- cabecera
        cab = Cabecera()
        cab.setObjectName("cabecera")
        hc = QHBoxLayout(cab)
        hc.setContentsMargins(14, 10, 8, 6)
        hc.setSpacing(4)
        logo = QLabel()
        logo.setPixmap(QIcon(str(ICONO)).pixmap(18, 18))
        titulo = QLabel("Claude")
        titulo.setObjectName("titulo")
        self.punto = QLabel("●")
        self.estado = QLabel("conectando")
        self.estado.setObjectName("estado")
        self.b_hist = boton_icono("historial", "Conversaciones anteriores")
        self.b_hist.setCheckable(True)
        self.b_hist.toggled.connect(self.mostrar_historial)
        b_nuevo = boton_icono("nuevo", "Nuevo chat")
        b_nuevo.clicked.connect(self.nuevo_chat)
        b_cerrar = boton_icono("cerrar", "Cerrar (el chat se termina)", "cerrar", 16, C_GRIS, "#ffffff")
        b_cerrar.clicked.connect(self.close)
        self.u_ctx = BarraUso("Contexto")
        self.u_h5 = BarraUso("5 h")
        self.u_wk = BarraUso("Semana")
        hc.addWidget(logo)
        hc.addSpacing(4)
        hc.addWidget(titulo)
        hc.addSpacing(8)
        hc.addWidget(self.punto)
        hc.addWidget(self.estado)
        hc.addStretch()
        hc.addWidget(self.b_hist)
        hc.addWidget(b_nuevo)
        hc.addWidget(b_cerrar)
        raiz.addWidget(cab)
        franja = QWidget()
        hf = QHBoxLayout(franja)
        hf.setContentsMargins(16, 2, 16, 8)
        hf.setSpacing(18)
        for u in (self.u_ctx, self.u_h5, self.u_wk):
            hf.addWidget(u)
        raiz.addWidget(franja)
        linea = QFrame()
        linea.setFixedHeight(1)
        linea.setStyleSheet("background:#33322f;")
        raiz.addWidget(linea)
        self._estado("conectando", C_AMARILLO)

        # ---- chat / historial
        self.pila = QStackedWidget()
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        cont = QWidget()
        self.lista = QVBoxLayout(cont)
        self.lista.setContentsMargins(16, 8, 16, 12)
        self.lista.setSpacing(14)
        self.lista.addStretch()
        self.scroll.setWidget(cont)
        self.scroll.verticalScrollBar().rangeChanged.connect(
            lambda _a, b: self.scroll.verticalScrollBar().setValue(b))
        hist_cont = QWidget()
        hv = QVBoxLayout(hist_cont)
        hv.setContentsMargins(0, 4, 0, 0)
        ht = QLabel("Conversaciones")
        ht.setStyleSheet(f"font-family:'{SERIF}'; font-size:12pt; padding: 4px 22px;")
        self.hist = QListWidget()
        self.hist.setWordWrap(True)
        self.hist.itemClicked.connect(self.abrir_sesion)
        hv.addWidget(ht)
        hv.addWidget(self.hist, 1)
        self.pila.addWidget(self.scroll)
        self.pila.addWidget(hist_cont)
        raiz.addWidget(self.pila, 1)

        # ---- composición (estilo app: caja grande con controles abajo)
        pie = QWidget()
        hp = QVBoxLayout(pie)
        hp.setContentsMargins(12, 4, 12, 12)
        caja = QFrame()
        caja.setObjectName("entrada")
        vb = QVBoxLayout(caja)
        vb.setContentsMargins(12, 10, 10, 8)
        vb.setSpacing(4)
        self.adjuntos = TiraAdjuntos()
        vb.addWidget(self.adjuntos)
        self.texto = Entrada()
        self.texto.setObjectName("texto")
        self.texto.setPlaceholderText("Escribe a Claude…")
        self.texto.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.texto.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.texto.enviar.connect(self.enviar)
        self.texto.imagen.connect(self.agregar_imagen)
        self.texto.alto.connect(self.ajustar_alto)
        vb.addWidget(self.texto)

        controles = QHBoxLayout()
        controles.setSpacing(4)
        self.b_mas = boton_icono("nuevo", "Adjuntar", "mas", 16)
        menu = QMenu(self.b_mas)
        menu.addAction(icono("imagen", C_TEXTO, 16), "Subir imagen…", self.elegir_imagen)
        menu.addAction(icono("camara", C_TEXTO, 16), "Capturar zona de la pantalla", self.capturar)
        menu.addSeparator()
        info = menu.addAction("También: Ctrl+V o arrastrar")
        info.setEnabled(False)
        self.b_mas.setMenu(menu)
        self.b_mas.setPopupMode(QToolButton.InstantPopup)
        self.c_modelo = ComboCompacto()
        for etiqueta, alias in MODELOS:
            self.c_modelo.addItem(etiqueta, alias)
        self.c_modelo.setCurrentIndex(max(0, self.c_modelo.findData(modelo)))
        self.c_modelo.setToolTip("Modelo")
        self.c_esfuerzo = ComboCompacto()
        for etiqueta, valor in ESFUERZOS:
            self.c_esfuerzo.addItem(f"Esfuerzo {etiqueta.lower()}", valor)
        self.c_esfuerzo.setCurrentIndex(max(0, self.c_esfuerzo.findData(esfuerzo)))
        self.c_esfuerzo.setToolTip("Esfuerzo: cuánto piensa Claude antes de responder.\n"
                                   "Más esfuerzo = mejores respuestas, pero más lento y gasta más cupo.")
        self.boton = QToolButton()
        self.boton.setObjectName("enviar")
        self.boton.setFixedSize(32, 32)
        self.boton.setIconSize(QSize(17, 17))
        self.boton.setCursor(Qt.PointingHandCursor)
        self.boton.clicked.connect(self.boton_principal)
        controles.addWidget(self.b_mas)
        controles.addSpacing(2)
        controles.addWidget(self.c_modelo)
        controles.addWidget(self.c_esfuerzo)
        controles.addStretch()
        controles.addWidget(self.boton)
        vb.addLayout(controles)
        hp.addWidget(caja)
        raiz.addWidget(pie)
        self._ocupado(False)
        self.ajustar_alto()

        # ---- puente
        self.puente = Puente(modelo, esfuerzo)
        self.puente.listo.connect(lambda: None if self.ocupado else self._estado("listo", C_VERDE))
        self.puente.turno_inicio.connect(self.nueva_respuesta)
        self.puente.texto_delta.connect(self.delta)
        self.puente.herramienta.connect(self.nota)
        self.puente.pedir_permiso.connect(self.permiso)
        self.puente.terminado.connect(self.fin)
        self.puente.uso.connect(self.actualizar_uso)
        self.puente.aviso.connect(self.mostrar_aviso)
        self.c_modelo.currentIndexChanged.connect(self.cambio_modelo)
        self.c_esfuerzo.currentIndexChanged.connect(self.cambio_esfuerzo)

        self.leer_uso_cache()
        t = QTimer(self)
        t.timeout.connect(self.leer_uso_cache)
        t.start(60_000)

        self.poner_bienvenida()
        self.texto.setFocus()

    # ---------------------------------------------------- marco: redimensionar por los bordes
    def _bordes(self, pos):
        m = SOMBRA
        b = Qt.Edges()
        if pos.x() < m:
            b |= Qt.LeftEdge
        elif pos.x() > self.width() - m:
            b |= Qt.RightEdge
        if pos.y() < m:
            b |= Qt.TopEdge
        elif pos.y() > self.height() - m:
            b |= Qt.BottomEdge
        return b

    def mouseMoveEvent(self, e):
        b = self._bordes(e.position().toPoint())
        cursores = {
            Qt.LeftEdge: Qt.SizeHorCursor, Qt.RightEdge: Qt.SizeHorCursor,
            Qt.TopEdge: Qt.SizeVerCursor, Qt.BottomEdge: Qt.SizeVerCursor,
            Qt.LeftEdge | Qt.TopEdge: Qt.SizeFDiagCursor, Qt.RightEdge | Qt.BottomEdge: Qt.SizeFDiagCursor,
            Qt.RightEdge | Qt.TopEdge: Qt.SizeBDiagCursor, Qt.LeftEdge | Qt.BottomEdge: Qt.SizeBDiagCursor,
        }
        if b in cursores:
            self.setCursor(cursores[b])
        else:
            self.unsetCursor()
        super().mouseMoveEvent(e)

    def mousePressEvent(self, e):
        b = self._bordes(e.position().toPoint())
        if e.button() == Qt.LeftButton and b and self.windowHandle():
            self.windowHandle().startSystemResize(b)
            return
        super().mousePressEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        ancho = self._ancho_mio()
        for m in self.mios:
            m.ajustar(ancho)

    def _ancho_mio(self):
        return max(200, int(self.scroll.viewport().width() * 0.8))

    # ---------------------------------------------------- utilidades de lista
    def _agregar(self, w):
        self.lista.insertWidget(self.lista.count() - 1, w)

    def _vaciar(self):
        while self.lista.count() > 1:
            it = self.lista.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self.actual = None
        self.bienvenida = None
        self.mios = []

    def poner_bienvenida(self):
        self.bienvenida = Bienvenida()
        self._agregar(self.bienvenida)

    def quitar_bienvenida(self):
        if self.bienvenida is not None:
            self.bienvenida.deleteLater()
            self.bienvenida = None

    def _estado(self, texto, color):
        self.estado.setText(texto)
        self.punto.setStyleSheet(f"color:{color}; font-size:8pt;")

    def nota(self, texto, nombre_icono="herramienta"):
        self._cerrar_actual()
        self._agregar(Nota(texto, nombre_icono))

    def _cerrar_actual(self):
        if self.actual is not None:
            self.actual.terminar()
        self.actual = None

    def ajustar_alto(self):
        doc_h = self.texto.document().size().height()
        linea = self.texto.fontMetrics().lineSpacing()
        h = int(min(max(doc_h + 6, linea * 1.6 + 6), linea * 7))
        self.texto.setFixedHeight(h)

    # ---------------------------------------------------- envío
    def boton_principal(self):
        if self.ocupado:
            self.puente.detener()
            self._estado("deteniendo", C_AMARILLO)
        else:
            self.enviar()

    def _ocupado(self, si):
        self.ocupado = si
        self.boton.setIcon(icono("parar", "#ffffff", 17) if si else icono("enviar", "#ffffff", 17, 2.4))
        self.boton.setProperty("parar", si)
        self.boton.style().unpolish(self.boton)
        self.boton.style().polish(self.boton)
        self.boton.setToolTip("Detener (Esc)" if si else "Enviar (Enter) · Shift+Enter = salto de línea")
        self.c_modelo.setEnabled(not si)
        self.c_esfuerzo.setEnabled(not si)
        self.b_hist.setEnabled(not si)

    def enviar(self):
        t = self.texto.toPlainText().strip()
        if self.ocupado or (not t and not self.adjuntos.items):
            return
        if self.b_hist.isChecked():
            self.b_hist.setChecked(False)
        self.quitar_bienvenida()
        imagenes, minis = self.adjuntos.tomar()
        self.texto.clear()
        m = MensajeMio(t, minis, self._ancho_mio())
        self.mios.append(m)
        self._agregar(m)
        self._ocupado(True)
        self._estado("pensando", C_ACENTO)
        self.actual = None
        self.puente.enviar(t, imagenes)

    def nueva_respuesta(self):
        self._cerrar_actual()

    def delta(self, t):
        if self.actual is None:
            self.actual = RespuestaClaude("")
            self._agregar(self.actual)
            self._estado("escribiendo", C_ACENTO)
        self.actual.poner(self.actual.crudo + t)

    def permiso(self, pid, titulo, detalle):
        self._estado("esperando tu permiso", C_AMARILLO)
        self._cerrar_actual()
        self._agregar(TarjetaPermiso(titulo, detalle,
                                     lambda ok: (self.puente.responder_permiso(pid, ok),
                                                 self._estado("trabajando", C_ACENTO))))
        self.avisar("Claude necesita tu permiso", titulo)

    def fin(self, err):
        ultimo = self.actual.crudo if self.actual is not None else ""
        self._cerrar_actual()
        if err:
            self.mostrar_aviso(err)
        self._ocupado(False)
        self._estado("listo", C_VERDE)
        self.texto.setFocus()
        self.avisar("Claude terminó", (ultimo or err or "Respuesta lista").replace("\n", " ")[:120])

    def mostrar_aviso(self, texto):
        self._agregar(Nota(texto, "aviso", "#ff9f8f"))
        if "modelo" in texto:
            self.c_modelo.blockSignals(True)
            self.c_modelo.setCurrentIndex(max(0, self.c_modelo.findData(self.puente.modelo)))
            self.c_modelo.blockSignals(False)

    # ---------------------------------------------------- modelo / esfuerzo
    def cambio_modelo(self, _i):
        m = self.c_modelo.currentData()
        self.prefs["modelo"] = m
        guardar_prefs(self.prefs)
        self.puente.cambiar_modelo(m)
        if self.bienvenida is None:
            self.nota(f"Modelo: {self.c_modelo.currentText()}", "ok")

    def cambio_esfuerzo(self, _i):
        e = self.c_esfuerzo.currentData()
        self.prefs["esfuerzo"] = e
        guardar_prefs(self.prefs)
        self._estado("aplicando", C_AMARILLO)
        self.puente.cambiar_esfuerzo(e)
        if self.bienvenida is None:
            self.nota(self.c_esfuerzo.currentText(), "ok")

    # ---------------------------------------------------- uso
    def actualizar_uso(self, d):
        if "ctx" in d:
            self.u_ctx.poner(*d["ctx"])
        if "evento" in d:
            self.ult_evento_uso = d["evento"]
        if "h5" in d:
            self.u_h5.poner(*d["h5"])
        if "wk" in d:
            self.u_wk.poner(*d["wk"])

    def leer_uso_cache(self):
        try:
            if USO_CACHE.stat().st_mtime <= self.ult_evento_uso:
                return
            rl = json.loads(USO_CACHE.read_text())
        except Exception:  # noqa: BLE001
            return
        for clave, barra in (("five_hour", self.u_h5), ("seven_day", self.u_wk)):
            v = rl.get(clave) or {}
            if v.get("used_percentage") is not None:
                barra.poner(float(v["used_percentage"]), texto_reinicio(v.get("resets_at")))

    # ---------------------------------------------------- imágenes
    def agregar_imagen(self, img):
        r = preparar_imagen(img)
        if r:
            self.adjuntos.agregar(*r)
        self.texto.setFocus()

    def elegir_imagen(self):
        rutas, _ = QFileDialog.getOpenFileNames(self, "Adjuntar imágenes", str(Path.home() / "Imágenes"),
                                                "Imágenes (*.png *.jpg *.jpeg *.webp *.gif *.bmp)")
        for r in rutas:
            self.agregar_imagen(QImage(r))

    def capturar(self):
        self._ruta_cap = str(Path(tempfile.gettempdir()) / f"claude-captura-{uuid.uuid4().hex[:8]}.png")
        self.showMinimized()
        QTimer.singleShot(350, self._lanzar_spectacle)

    def _lanzar_spectacle(self):
        self._proc = QProcess(self)
        self._proc.finished.connect(self._captura_lista)
        self._proc.start("spectacle", ["-b", "-n", "-r", "-o", self._ruta_cap])

    def _captura_lista(self, *_):
        self.showNormal()
        self.raise_()
        self.activateWindow()
        p = Path(self._ruta_cap)
        if p.exists():
            self.agregar_imagen(QImage(str(p)))
            p.unlink(missing_ok=True)

    # ---------------------------------------------------- historial
    def mostrar_historial(self, si):
        if not si:
            self.pila.setCurrentIndex(0)
            return
        self.hist.clear()
        try:
            sesiones = list_sessions(directory=str(SESION), limit=40)
        except Exception as e:  # noqa: BLE001
            sesiones = []
            self.hist.addItem(f"No pude leer el historial: {e}")
        if not sesiones:
            self.hist.addItem("Todavía no hay conversaciones guardadas.")
        for s in sesiones:
            fecha = datetime.fromtimestamp((s.last_modified or 0) / 1000)
            titulo = (s.custom_title or s.summary or s.first_prompt or "(sin título)").strip()
            actual = " · actual" if s.session_id == self.puente.session_id else ""
            it = QListWidgetItem(f"{titulo}\n{fecha:%d/%m %H:%M}{actual}")
            it.setData(Qt.UserRole, s.session_id)
            self.hist.addItem(it)
        self.pila.setCurrentIndex(1)

    def abrir_sesion(self, it):
        sid = it.data(Qt.UserRole)
        if not sid:
            return
        self.b_hist.setChecked(False)
        self._vaciar()
        try:
            mensajes = get_session_messages(sid, directory=str(SESION))
        except Exception as e:  # noqa: BLE001
            mensajes = []
            self.mostrar_aviso(f"No pude abrir esa conversación: {e}")
        ancho = self._ancho_mio()
        for m in mensajes:
            contenido = (m.message or {}).get("content")
            bloques = [{"type": "text", "text": contenido}] if isinstance(contenido, str) else (contenido or [])
            if m.type == "user":
                textos = [b.get("text", "") for b in bloques if b.get("type") == "text"]
                n_img = sum(1 for b in bloques if b.get("type") == "image")
                t = "\n".join(x for x in textos if x).strip()
                if t.startswith("<") and t.endswith(">"):
                    continue   # mensajes internos del CLI
                if n_img:
                    t = (f"[{n_img} imagen(es)]\n" + t).strip()
                if t:
                    mm = MensajeMio(t, [], ancho)
                    self.mios.append(mm)
                    self._agregar(mm)
            elif m.type == "assistant":
                for b in bloques:
                    if b.get("type") == "text" and b.get("text", "").strip():
                        self._agregar(RespuestaClaude(b["text"]))
                    elif b.get("type") == "tool_use":
                        self._agregar(Nota(resumen_herramienta(b.get("name", ""), b.get("input") or {})))
        self._estado("retomando", C_AMARILLO)
        self.puente.reanudar(sid)

    def nuevo_chat(self):
        if self.b_hist.isChecked():
            self.b_hist.setChecked(False)
        self._vaciar()
        self._ocupado(False)
        self._estado("conectando", C_AMARILLO)
        self.u_ctx.limpiar()
        self.puente.nuevo()
        self.poner_bienvenida()

    # ---------------------------------------------------- avisos
    def avisar(self, titulo, cuerpo):
        if self.isActiveWindow() and not self.isMinimized():
            return

        def hilo():
            try:
                r = subprocess.run(
                    ["notify-send", "-a", "Claude", "-i", str(ICONO), "--action=abrir=Abrir",
                     "--expire-time=15000", titulo, cuerpo],
                    capture_output=True, text=True, timeout=60)
                if r.stdout.strip() == "abrir":
                    subprocess.Popen([str(ALTERNAR)], start_new_session=True)
            except Exception:  # noqa: BLE001
                pass
        threading.Thread(target=hilo, daemon=True).start()

    # ---------------------------------------------------- teclas / cierre
    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and self.ocupado:
            self.puente.detener()
            self._estado("deteniendo", C_AMARILLO)
        else:
            super().keyPressEvent(e)

    def closeEvent(self, e):
        self.puente.cerrar()
        super().closeEvent(e)


def main():
    app = QApplication(sys.argv)
    app.setDesktopFileName("claude-panel")
    app.setApplicationName("Claude")
    app.setFont(QFont(FUENTE, 10))
    preparar_ui_dir()
    w = Ventana()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
