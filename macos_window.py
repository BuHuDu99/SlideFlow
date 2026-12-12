"""Small, optional AppKit refinements for the native Tk title bar."""

from __future__ import annotations

import ctypes
import sys


def blend_titlebar(title: str, background: str) -> bool:
    """Blend one window's title bar without replacing its native controls.

    Call on Tk's UI thread after the window has been mapped. Other platforms
    and unavailable AppKit APIs leave Tk's standard title bar intact.
    """
    if sys.platform != "darwin":
        return False
    try:
        ctypes.CDLL("/System/Library/Frameworks/AppKit.framework/AppKit")
        objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
        pointer = ctypes.c_void_p
        objc.objc_getClass.argtypes = [ctypes.c_char_p]
        objc.objc_getClass.restype = pointer
        objc.sel_registerName.argtypes = [ctypes.c_char_p]
        objc.sel_registerName.restype = pointer

        def send(receiver, selector, result=pointer, args=(), values=()):
            # Each signature gets its own callable: objc_msgSend also carries
            # doubles, pointers and integer-sized Cocoa enums.
            method = ctypes.CFUNCTYPE(result, pointer, pointer, *args)(
                ("objc_msgSend", objc)
            )
            return method(receiver, objc.sel_registerName(selector.encode()), *values)

        application = send(objc.objc_getClass(b"NSApplication"), "sharedApplication")
        windows = send(application, "windows")
        for index in range(send(windows, "count", ctypes.c_ulong)):
            window = send(windows, "objectAtIndex:", args=(ctypes.c_ulong,), values=(index,))
            name = send(send(window, "title"), "UTF8String", ctypes.c_char_p)
            if not name or name.decode("utf-8") != title:
                continue
            channels = tuple(int(background[i:i + 2], 16) / 255 for i in (1, 3, 5))
            color = send(
                objc.objc_getClass(b"NSColor"), "colorWithSRGBRed:green:blue:alpha:",
                args=(ctypes.c_double,) * 4, values=(*channels, 1.0),
            )
            send(window, "setBackgroundColor:", None, (pointer,), (color,))
            send(window, "setTitlebarAppearsTransparent:", None, (ctypes.c_bool,), (True,))
            # NSWindowTitleHidden. The actual title remains available to the
            # Window menu and accessibility; only its duplicate text is hidden.
            send(window, "setTitleVisibility:", None, (ctypes.c_long,), (1,))
            return True
    except (OSError, AttributeError, ValueError):
        pass
    return False
