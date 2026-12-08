"""The few things Qt does not offer on macOS, through the Objective-C runtime (no new dependency)."""

import ctypes
import ctypes.util
from collections.abc import Callable

_ACCESSORY, _REGULAR = 1, 0  # NSApplicationActivationPolicy
_RIGHT_MOUSE_EVENTS = (3, 4)  # NSEventTypeRightMouseDown / Up
_RIGHT_BUTTON, _CONTROL_KEY = 1 << 1, 1 << 18
_RESIZABLE = 1 << 3  # NSWindowStyleMaskResizable
_REOPEN = b"applicationShouldHandleReopen:hasVisibleWindows:"
_reopen_imp = None  # the runtime calls it for as long as the app lives


def _objc():
    runtime = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
    runtime.objc_getClass.restype = ctypes.c_void_p
    runtime.sel_registerName.restype = ctypes.c_void_p
    return runtime


def _send(target: str | int, selector: str, restype=ctypes.c_void_p, argtype=None, arg=None):
    """`[target selector:arg]`; a text target is a class name."""
    runtime = _objc()
    obj = runtime.objc_getClass(target.encode()) if isinstance(target, str) else target
    types = (argtype,) if argtype else ()
    call = ctypes.CFUNCTYPE(restype, ctypes.c_void_p, ctypes.c_void_p, *types)(("objc_msgSend", runtime))
    return call(obj, runtime.sel_registerName(selector.encode()), *((arg,) if argtype else ()))


def _app():
    return _send("NSApplication", "sharedApplication")


def set_dock_icon(visible: bool) -> None:
    """Without a Dock icon (an "accessory" app) it lives only in the menu bar."""
    policy = _REGULAR if visible else _ACCESSORY
    _send(_app(), "setActivationPolicy:", ctypes.c_bool, ctypes.c_long, policy)


def activate_app() -> None:
    """Take the keyboard: an accessory app is not activated just by showing a window."""
    _send(_app(), "activateIgnoringOtherApps:", None, ctypes.c_bool, True)


def hide_app() -> None:
    """Hide the app: macOS then gives the keyboard back to the one that was in front before."""
    _send(_app(), "hide:", None, ctypes.c_void_p, None)


def app_is_active() -> bool:
    """Whether macOS gives this app the keyboard: Qt may call its window active when it does not."""
    return _send(_app(), "isActive", ctypes.c_bool)


def can_post_notifications() -> bool:
    """Only a process inside an .app (with a bundle identifier) has a notification center.

    Outside one, QSystemTrayIcon.showMessage does nothing without saying so.
    """
    return bool(_send(_send("NSBundle", "mainBundle"), "bundleIdentifier"))


def _text(string: int | None) -> str:
    return ctypes.c_char_p(_send(string, "UTF8String")).value.decode() if string else ""


def notification_presented(title: str, body: str) -> bool:
    """Whether macOS put that notification on screen (not so without permission for the app).

    Asked through the same old API Qt posts with: touching the new one (UNUserNotificationCenter)
    makes macOS drop everything the old one sends.
    """
    center = _send("NSUserNotificationCenter", "defaultUserNotificationCenter")
    if not center:
        return False
    delivered = _send(center, "deliveredNotifications")
    for index in range(_send(delivered, "count", ctypes.c_ulong)):
        item = _send(delivered, "objectAtIndex:", ctypes.c_void_p, ctypes.c_ulong, index)
        if _text(_send(item, "title")) == title and _text(_send(item, "informativeText")) == body:
            return _send(item, "isPresented", ctypes.c_bool)
    return False


def secondary_click() -> bool:
    """Whether the click being handled is a right (or Control) click.

    Qt may report a status item click without saying which button (macOS 27), so ask the system.
    """
    if _send("NSEvent", "pressedMouseButtons", ctypes.c_ulong) & _RIGHT_BUTTON:
        return True
    if _send("NSEvent", "modifierFlags", ctypes.c_ulong) & _CONTROL_KEY:
        return True
    event = _send(_app(), "currentEvent")
    return bool(event) and _send(event, "type", ctypes.c_ulong) in _RIGHT_MOUSE_EVENTS


def on_reopen(callback: Callable[[], None]) -> bool:
    """Call `callback` when the running app is opened again (Shortcuts, Raycast, Spotlight, Finder).

    macOS does not start a second process then: it asks the app's delegate, which is Qt's, so
    its answer is replaced. False if there is no delegate (no Cocoa window system).
    """
    global _reopen_imp
    delegate = _send(_app(), "delegate")
    if not delegate:
        return False
    runtime = _objc()
    runtime.object_getClass.restype = ctypes.c_void_p
    runtime.object_getClass.argtypes = [ctypes.c_void_p]
    runtime.class_replaceMethod.restype = ctypes.c_void_p
    runtime.class_replaceMethod.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p]
    signature = (ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_bool)

    def reopen(_self, _cmd, _app, _has_windows):
        callback()
        return False  # nothing else for AppKit to do

    _reopen_imp = ctypes.CFUNCTYPE(*signature)(reopen)
    runtime.class_replaceMethod(
        runtime.object_getClass(delegate),
        runtime.sel_registerName(_REOPEN),
        ctypes.cast(_reopen_imp, ctypes.c_void_p),
        b"B@:@B",
    )
    return True


def own_the_edges(view: int) -> None:
    """Give the app every click on its margin, which is where it is stretched by hand.

    macOS would keep the corners and outer pixels of a resizable window for its own resizing
    (which does not work with our frameless one), and lets clicks on transparent pixels through
    to what is behind unless told explicitly not to ignore the mouse. `view` is QWidget.winId().
    """
    window = _send(view, "window")
    if window:
        mask = _send(window, "styleMask", ctypes.c_ulong)
        _send(window, "setStyleMask:", None, ctypes.c_ulong, mask & ~_RESIZABLE)
        _send(window, "setIgnoresMouseEvents:", None, ctypes.c_bool, False)
