"""Show the custom borderless main Tk window in the Windows taskbar.

Only the main window is registered. Dialogs and overlays keep their own styles.
No process-wide app ID change (existing pinned shortcuts remain associated).
"""
from __future__ import annotations

import os
import tkinter as tk
import logging

WS_EX_APPWINDOW = 0x00040000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
GWL_STYLE = -16
GWL_EXSTYLE = -20
GA_ROOT = 2
SW_HIDE = 0
SW_SHOWNA = 8
SWP_FRAME_FLAGS = 0x0020 | 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0200
LOG = logging.getLogger(__name__)


def taskbar_style(style):
    return (style | WS_EX_APPWINDOW) & ~(WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)


def frame_style(style, borderless=True):
    mask = WS_CAPTION | WS_THICKFRAME
    return style & ~mask if borderless else style | mask


class Win32Taskbar:
    def __init__(self):
        import ctypes as c
        from ctypes import wintypes as w
        self.c = c
        self.api = api = c.WinDLL('user32', use_last_error=True)
        # Tk's winfo_id is the content HWND. Use its top-level native wrapper.
        self.ancestor = api.GetAncestor
        self.ancestor.argtypes = [w.HWND, w.UINT]
        self.ancestor.restype = w.HWND
        self.get = getattr(api, 'GetWindowLongPtrW', api.GetWindowLongW)
        self.set = getattr(api, 'SetWindowLongPtrW', api.SetWindowLongW)
        self.get.argtypes = [w.HWND, c.c_int]
        self.get.restype = c.c_ssize_t if c.sizeof(c.c_void_p) == 8 else c.c_long
        self.set.argtypes = [w.HWND, c.c_int, self.get.restype]
        self.set.restype = self.get.restype
        api.IsWindowVisible.argtypes = [w.HWND]
        api.IsWindowVisible.restype = w.BOOL
        api.IsIconic.argtypes = [w.HWND]
        api.IsIconic.restype = w.BOOL
        api.ShowWindow.argtypes = [w.HWND, c.c_int]
        api.ShowWindow.restype = w.BOOL
        api.SetWindowPos.argtypes = [w.HWND, w.HWND, c.c_int, c.c_int, c.c_int, c.c_int, w.UINT]
        api.SetWindowPos.restype = w.BOOL
        api.GetWindowRect.argtypes = [w.HWND, c.POINTER(w.RECT)]
        api.GetWindowRect.restype = w.BOOL
        self.rect_type = w.RECT

    def position(self, child_hwnd):
        hwnd = self.ancestor(child_hwnd, GA_ROOT)
        rect = self.rect_type()
        if not hwnd or not self.api.GetWindowRect(hwnd, self.c.byref(rect)):
            raise OSError('Cannot read main window position')
        return rect.left, rect.top

    def move(self, child_hwnd, x, y):
        hwnd = self.ancestor(child_hwnd, GA_ROOT)
        # Do not resize, change z-order, activate or alter frame styles.
        flags = 0x0001 | 0x0004 | 0x0010 | 0x0200
        if not hwnd or not self.api.SetWindowPos(hwnd, None, int(x), int(y), 0, 0, flags):
            raise OSError('Cannot move main window')

    def _checked_long(self, fn, *args):
        self.c.set_last_error(0)
        result = fn(*args)
        err = self.c.get_last_error()
        if result == 0 and err:
            raise self.c.WinError(err)
        return result

    def ensure(self, child_hwnd, borderless=True):
        hwnd = self.ancestor(child_hwnd, GA_ROOT)
        if not hwnd:
            raise OSError('Main native HWND is not ready')
        if self.api.IsIconic(hwnd):
            return False
        before = self._checked_long(self.get, hwnd, GWL_EXSTYLE)
        after = taskbar_style(before)
        old_frame = self._checked_long(self.get, hwnd, GWL_STYLE)
        new_frame = frame_style(old_frame, borderless)
        if before == after and old_frame == new_frame:
            return False
        # Shell docs require hide -> change extended style -> show to refresh
        # a visible taskbar button. Show without stealing keyboard focus.
        visible = bool(self.api.IsWindowVisible(hwnd))
        refresh_shell = visible and before != after
        if refresh_shell:
            self.api.ShowWindow(hwnd, SW_HIDE)
        try:
            if before != after:
                self._checked_long(self.set, hwnd, GWL_EXSTYLE, after)
            if old_frame != new_frame:
                self._checked_long(self.set, hwnd, GWL_STYLE, new_frame)
            if not self.api.SetWindowPos(hwnd, None, 0, 0, 0, 0, SWP_FRAME_FLAGS):
                raise self.c.WinError(self.c.get_last_error())
        finally:
            if refresh_shell:
                self.api.ShowWindow(hwnd, SW_SHOWNA)
        return True


class MainWindowTaskbar:
    def __init__(self, root, backend):
        self.root = root
        self.backend = backend
        self.job = None
        self.minimizing = False
        self.repairing = False
        self.closed = False
        self.borderless = True
        root.bind('<Map>', self.on_map, add='+')

    def configure(self, borderless=True):
        self.borderless = borderless
        if self.closed or self.minimizing or self.root.state() == 'iconic':
            return
        # Keep a normal WM-managed top-level. Override-redirect makes Tk use
        # a tool/popup wrapper which can disappear from Alt+Tab and taskbar.
        if self.root.overrideredirect():
            self.root.overrideredirect(False)
        self.schedule()

    def on_map(self, event):
        if event.widget is self.root and not self.minimizing and not self.repairing:
            self.schedule()

    def schedule(self):
        if not self.closed and self.job is None:
            self.job = self.root.after_idle(self.repair)

    def repair(self):
        self.job = None
        if self.closed or self.minimizing or self.repairing:
            return
        try:
            if self.root.state() not in ('normal', 'zoomed') or not self.root.winfo_ismapped():
                return
            self.repairing = True
            self.backend.ensure(self.root.winfo_id(), self.borderless)
        except (OSError, tk.TclError, AttributeError) as exc:
            # Native titlebar remains a usable fallback if styling fails.
            LOG.warning('Taskbar repair deferred: %s', exc)
        finally:
            self.repairing = False

    def minimize(self):
        if self.closed or self.minimizing or self.root.state() == 'iconic':
            return
        self.minimizing = True
        try:
            self.cancel_pending()
            self.root.iconify()
        finally:
            self.minimizing = False

    def cancel_pending(self):
        if self.job is not None:
            try:
                self.root.after_cancel(self.job)
            except tk.TclError:
                pass
            self.job = None

    def shutdown(self):
        self.closed = True
        self.cancel_pending()


def configure_main_window(root, borderless=True):
    if os.name != 'nt':
        return
    controller = getattr(root, '_sr_taskbar', None)
    if controller is None:
        controller = MainWindowTaskbar(root, Win32Taskbar())
        root._sr_taskbar = controller
    controller.configure(borderless)


def minimize_main_window(root):
    if os.name != 'nt':
        root.iconify()
        return
    controller = getattr(root, '_sr_taskbar', None)
    if controller is None:
        configure_main_window(root)
        controller = root._sr_taskbar
    controller.minimize()


def main_window_position(root):
    controller = getattr(root, '_sr_taskbar', None)
    if controller is not None:
        try:
            return controller.backend.position(root.winfo_id())
        except (OSError, tk.TclError):
            pass
    return root.winfo_x(), root.winfo_y()


def move_main_window(root, x, y):
    controller = getattr(root, '_sr_taskbar', None)
    if controller is not None:
        try:
            controller.backend.move(root.winfo_id(), x, y)
            return
        except (OSError, tk.TclError):
            pass
    # Tk negative coordinates are distances from the right/bottom edges.
    gx = f'+{x}' if x >= 0 else str(x - root.winfo_screenwidth() + root.winfo_width())
    gy = f'+{y}' if y >= 0 else str(y - root.winfo_screenheight() + root.winfo_height())
    root.geometry(gx + gy)
