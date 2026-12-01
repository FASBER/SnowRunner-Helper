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
GWL_EXSTYLE = -20
GA_ROOT = 2
SW_HIDE = 0
SW_SHOWNA = 8
SWP_FRAME_FLAGS = 0x0020 | 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0200
LOG = logging.getLogger(__name__)


def taskbar_style(style):
    return (style | WS_EX_APPWINDOW) & ~WS_EX_TOOLWINDOW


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

    def _checked_long(self, fn, *args):
        self.c.set_last_error(0)
        result = fn(*args)
        err = self.c.get_last_error()
        if result == 0 and err:
            raise self.c.WinError(err)
        return result

    def ensure(self, child_hwnd):
        hwnd = self.ancestor(child_hwnd, GA_ROOT)
        if not hwnd:
            raise OSError('Main native HWND is not ready')
        if self.api.IsIconic(hwnd):
            return False
        before = self._checked_long(self.get, hwnd, GWL_EXSTYLE)
        after = taskbar_style(before)
        if before == after:
            return False
        # Shell docs require hide -> change extended style -> show to refresh
        # a visible taskbar button. Show without stealing keyboard focus.
        visible = bool(self.api.IsWindowVisible(hwnd))
        if visible:
            self.api.ShowWindow(hwnd, SW_HIDE)
        try:
            self._checked_long(self.set, hwnd, GWL_EXSTYLE, after)
            if not self.api.SetWindowPos(hwnd, None, 0, 0, 0, 0, SWP_FRAME_FLAGS):
                raise self.c.WinError(self.c.get_last_error())
        finally:
            if visible:
                self.api.ShowWindow(hwnd, SW_SHOWNA)
        return True


class MainWindowTaskbar:
    def __init__(self, root, backend):
        self.root = root
        self.backend = backend
        self.job = None
        self.minimizing = False
        self.waiting_restore = False
        self.repairing = False
        # Additive binding, never remove the application's other Map handlers.
        root.bind('<Map>', self.on_map, add='+')

    def configure(self):
        if self.waiting_restore or self.minimizing:
            return
        if not self.root.overrideredirect():
            self.root.overrideredirect(True)
        self.schedule()

    def on_map(self, event):
        if event.widget is self.root and not self.minimizing and not self.repairing:
            self.schedule()

    def schedule(self):
        if self.job is None:
            self.job = self.root.after_idle(self.repair)

    def repair(self):
        self.job = None
        if self.minimizing or self.repairing:
            return
        try:
            if self.root.state() != 'normal' or not self.root.winfo_ismapped():
                return
            self.repairing = True
            if self.waiting_restore:
                self.root.overrideredirect(True)
                self.waiting_restore = False
            if self.root.overrideredirect():
                self.backend.ensure(self.root.winfo_id())
        except (OSError, tk.TclError, AttributeError) as exc:
            LOG.warning('Taskbar repair deferred: %s', exc)
        finally:
            self.repairing = False

    def minimize(self):
        if self.minimizing or self.root.state() == 'iconic':
            return
        self.minimizing = True
        try:
            if self.job is not None:
                self.root.after_cancel(self.job)
                self.job = None
            # Tk cannot iconify an override-redirect window on Windows.
            self.root.overrideredirect(False)
            self.root.iconify()
            self.waiting_restore = True
        except tk.TclError:
            self.waiting_restore = False
            self.root.overrideredirect(True)
            self.schedule()
            raise
        finally:
            self.minimizing = False


def configure_main_window(root):
    if os.name != 'nt':
        return
    controller = getattr(root, '_sr_taskbar', None)
    if controller is None:
        controller = MainWindowTaskbar(root, Win32Taskbar())
        root._sr_taskbar = controller
    controller.configure()


def minimize_main_window(root):
    if os.name != 'nt':
        root.iconify()
        return
    configure_main_window(root)
    root._sr_taskbar.minimize()
