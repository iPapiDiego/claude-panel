"""The few things Qt does not offer on macOS, through the Objective-C runtime (no new dependency)."""

import ctypes
import ctypes.util
from collections.abc import Callable, Sequence
from typing import NamedTuple

_ACCESSORY, _REGULAR = 1, 0  # NSApplicationActivationPolicy
_RIGHT_MOUSE_EVENTS = (3, 4)  # NSEventTypeRightMouseDown / Up
_MOUSE_UP = {1: 2, 3: 4, 25: 26}  # NSEventType: left, right and other mouse down -> up
_RIGHT_BUTTON, _CONTROL_KEY = 1 << 1, 1 << 18
_RESIZABLE = 1 << 3  # NSWindowStyleMaskResizable
_REOPEN = b"applicationShouldHandleReopen:hasVisibleWindows:"
_reopen_imp = None  # the runtime calls it for as long as the app lives
_menu_target = None  # object that receives the chosen menu item, and its method
_picked_imp = None
_picked: list[int] = []


class MenuEntry(NamedTuple):
    """One line of a native menu; with no title, a separator."""

    title: str = ""
    key: int = -1  # what `popup_menu` returns when it is chosen
    checked: bool = False
    enabled: bool = True
    children: tuple["MenuEntry", ...] = ()  # a submenu


class _Point(ctypes.Structure):  # NSPoint
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


def _objc():
    runtime = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
    runtime.objc_getClass.restype = ctypes.c_void_p
    runtime.sel_registerName.restype = ctypes.c_void_p
    return runtime


def _send(target: str | int, selector: str, restype=ctypes.c_void_p, argtype=None, arg=None):
    """`[target selector:arg]`; a text target is a class name."""
    return _message(target, selector, restype, ((argtype, arg),) if argtype else ())


def _message(target: str | int, selector: str, restype, args: Sequence[tuple]):
    """A message with any number of (type, value) arguments."""
    runtime = _objc()
    obj = runtime.objc_getClass(target.encode()) if isinstance(target, str) else target
    types = [kind for kind, _ in args]
    call = ctypes.CFUNCTYPE(restype, ctypes.c_void_p, ctypes.c_void_p, *types)(("objc_msgSend", runtime))
    return call(obj, runtime.sel_registerName(selector.encode()), *(value for _, value in args))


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


def reduce_motion() -> bool:
    """«Reducir movimiento» of Accesibilidad > Pantalla (NSWorkspace.accessibilityDisplayShouldReduceMotion).

    A failed read is «no»: the setting of the app still lets the user stop the orbs."""
    try:
        workspace = _send("NSWorkspace", "sharedWorkspace")
        return bool(workspace) and bool(_send(workspace, "accessibilityDisplayShouldReduceMotion", ctypes.c_bool))
    except (OSError, AttributeError, ValueError, ctypes.ArgumentError):
        return False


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


def _string(text: str) -> int:
    return _send("NSString", "stringWithUTF8String:", ctypes.c_void_p, ctypes.c_char_p, text.encode())


def _target() -> int:
    """An object of our own class: AppKit sends it `picked:` with the chosen item."""
    global _menu_target, _picked_imp
    if _menu_target is None:
        runtime = _objc()
        runtime.objc_allocateClassPair.restype = ctypes.c_void_p
        runtime.objc_allocateClassPair.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t]
        runtime.class_addMethod.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p]
        runtime.objc_registerClassPair.argtypes = [ctypes.c_void_p]
        cls = runtime.objc_allocateClassPair(runtime.objc_getClass(b"NSObject"), b"ClaudePanelMenuTarget", 0)

        def picked(_self, _cmd, item):
            _picked.append(_send(item, "tag", ctypes.c_long))

        _picked_imp = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(picked)
        action = runtime.sel_registerName(b"picked:")
        runtime.class_addMethod(cls, action, ctypes.cast(_picked_imp, ctypes.c_void_p), b"v@:@")
        runtime.objc_registerClassPair(cls)
        _menu_target = _send(_send(cls, "alloc"), "init")
    return _menu_target


def native_menu(entries: Sequence[MenuEntry]) -> int:
    """An NSMenu with those entries; the caller releases it."""
    menu = _send(_send("NSMenu", "alloc"), "init")
    _send(menu, "setAutoenablesItems:", None, ctypes.c_bool, False)  # we say which ones are grayed out
    for entry in entries:
        if not entry.title:
            _send(menu, "addItem:", None, ctypes.c_void_p, _send("NSMenuItem", "separatorItem"))
            continue
        action = None if entry.children else _objc().sel_registerName(b"picked:")
        item = _message(
            _send("NSMenuItem", "alloc"),
            "initWithTitle:action:keyEquivalent:",
            ctypes.c_void_p,
            ((ctypes.c_void_p, _string(entry.title)), (ctypes.c_void_p, action), (ctypes.c_void_p, _string(""))),
        )
        _send(item, "setEnabled:", None, ctypes.c_bool, entry.enabled)
        if entry.children:
            submenu = native_menu(entry.children)
            _send(item, "setSubmenu:", None, ctypes.c_void_p, submenu)
            _send(submenu, "release", None)
        else:
            _send(item, "setTarget:", None, ctypes.c_void_p, _target())
            _send(item, "setTag:", None, ctypes.c_long, entry.key)
            _send(item, "setState:", None, ctypes.c_long, int(entry.checked))
        _send(menu, "addItem:", None, ctypes.c_void_p, item)
        _send(item, "release", None)
    return menu


def _mouse_event(kind: int, location: _Point, like: int) -> int | None:
    """A mouse event of that kind at that spot of the window of the event `like`."""
    args = (
        (ctypes.c_ulong, kind),
        (_Point, location),
        (ctypes.c_ulong, 0),  # modifier flags
        (ctypes.c_double, _send(like, "timestamp", ctypes.c_double)),
        (ctypes.c_long, _send(like, "windowNumber", ctypes.c_long)),
        (ctypes.c_void_p, None),  # context
        (ctypes.c_long, _send(like, "eventNumber", ctypes.c_long)),
        (ctypes.c_long, 1),  # click count
        (ctypes.c_float, 1.0),  # pressure
    )
    selector = "mouseEventWithType:location:modifierFlags:timestamp:windowNumber:context:eventNumber:"
    return _message("NSEvent", selector + "clickCount:pressure:", ctypes.c_void_p, args)


def popup_menu(entries: Sequence[MenuEntry]) -> int | None:
    """Show a native menu under the status item being clicked; returns the key of the chosen entry.

    Call it while that click (a mouse down) is handled. Only a native menu gets the rest of the
    gesture: press on the icon, drag to an option, release. A Qt popup never sees that release.
    """
    down = _send(_app(), "currentEvent")
    window = _send(down, "window") if down else None
    kind = _send(down, "type", ctypes.c_ulong) if window else None
    menu = native_menu(entries)
    _picked.clear()
    if kind in _MOUSE_UP:
        # Under the item that was clicked: where the pointer is, less where in the item it clicked.
        # (With two screens, AppKit reports a click on the other screen's copy of the item as one
        # on the item itself, so the item's own window may be on the wrong screen.)
        mouse = _send("NSEvent", "mouseLocation", _Point)
        here = _send(window, "convertPointFromScreen:", _Point, _Point, mouse)
        clicked = _send(down, "locationInWindow", _Point)
        corner = _mouse_event(kind, _Point(here.x - clicked.x, here.y - clicked.y), down)
        # The button is still tracking this click, and the menu takes its mouse up: it is given
        # back afterwards, or the button would wait for it and the app could not even quit.
        up = _send(_mouse_event(_MOUSE_UP[kind], clicked, down), "retain")
        view = _send(window, "contentView")
        args = ((ctypes.c_void_p, menu), (ctypes.c_void_p, corner), (ctypes.c_void_p, view))
        _message("NSMenu", "popUpContextMenu:withEvent:forView:", None, args)
        _message(_app(), "postEvent:atStart:", None, ((ctypes.c_void_p, up), (ctypes.c_bool, True)))
        _send(up, "release", None)
    else:  # not from a click (VoiceOver, say): at the pointer
        mouse = _send("NSEvent", "mouseLocation", _Point)
        args = ((ctypes.c_void_p, None), (_Point, mouse), (ctypes.c_void_p, None))
        _message(menu, "popUpMenuPositioningItem:atLocation:inView:", ctypes.c_bool, args)
    _send(menu, "release", None)  # both calls return when the menu closes, after sending the action
    return _picked.pop() if _picked else None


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


def set_window_shadow(view: int, on: bool) -> None:
    """The shadow macOS draws around the window of `view` (QWidget.winId()). It computes it from what is opaque in the
    window and keeps it: with the picture of the window shrinking inside, its outline would stay behind."""
    window = _send(view, "window")
    if window:
        _send(window, "setHasShadow:", None, ctypes.c_bool, on)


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
