import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from windows_taskbar import MainWindowTaskbar, taskbar_style, frame_style, WS_EX_APPWINDOW, WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE, WS_CAPTION, WS_THICKFRAME

class FakeRoot:
    def __init__(self):
        self.override = False
        self.status = 'normal'
        self.mapped = True
        self.jobs = {}
        self.n = 0
        self.handlers = []
    def bind(self, event, handler, add=None):
        self.handlers.append((event, handler, add))
    def overrideredirect(self, value=None):
        if value is not None:
            self.override = value
        return self.override
    def after_idle(self, fn):
        self.n += 1
        self.jobs[self.n] = fn
        return self.n
    def after_cancel(self, job):
        self.jobs.pop(job)
    def state(self): return self.status
    def winfo_ismapped(self): return self.mapped
    def winfo_id(self): return 42
    def iconify(self):
        assert not self.override
        self.status = 'iconic'
        self.mapped = False
    def drain(self):
        while self.jobs:
            _, fn = self.jobs.popitem()
            fn()

class TaskbarTests(unittest.TestCase):
    def setUp(self):
        self.root = FakeRoot()
        self.backend = Mock()
        self.controller = MainWindowTaskbar(self.root, self.backend)
    def test_style_preserves_unrelated_flags(self):
        flags = WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | 0x8 | 0x80000
        result = taskbar_style(flags)
        self.assertEqual(result, WS_EX_APPWINDOW | 0x8 | 0x80000)
        self.assertEqual(taskbar_style(result), result)
    def test_startup(self):
        self.controller.configure()
        self.assertFalse(self.root.override)
        self.root.drain()
        self.backend.ensure.assert_called_once_with(42, True)
        self.assertEqual(self.root.handlers[0][2], '+')
    def test_minimize_restore(self):
        self.controller.configure()
        self.root.drain()
        self.controller.minimize()
        self.assertEqual(self.root.status, 'iconic')
        self.assertFalse(self.root.override)
        self.controller.configure()  # page render must not undo minimized state
        self.assertFalse(self.root.override)
        self.root.status = 'normal'
        self.root.mapped = True
        self.controller.on_map(SimpleNamespace(widget=self.root))
        self.root.drain()
        self.assertFalse(self.root.override)
        self.assertEqual(self.backend.ensure.call_count, 2)
    def test_frame_style_preserves_system_menu_and_minimize(self):
        flags = WS_CAPTION | WS_THICKFRAME | 0x00080000 | 0x00020000
        plain = frame_style(flags)
        self.assertEqual(plain, 0x00080000 | 0x00020000)
        self.assertEqual(frame_style(plain, False), flags)
    def test_classic_switch_restores_native_frame(self):
        self.controller.configure(False)
        self.root.drain()
        self.backend.ensure.assert_called_once_with(42, False)
    def test_shutdown_cancels_pending_repair(self):
        self.controller.configure()
        self.controller.shutdown()
        self.controller.on_map(SimpleNamespace(widget=self.root))
        self.root.drain()
        self.backend.ensure.assert_not_called()
    def test_child_map_ignored(self):
        self.controller.on_map(SimpleNamespace(widget=object()))
        self.assertFalse(self.root.jobs)
    def test_multiple_configures_coalesce(self):
        self.controller.configure(); self.controller.configure()
        self.assertEqual(len(self.root.jobs), 1)
    def test_no_repair_while_iconic(self):
        self.root.status = 'iconic'
        self.controller.schedule(); self.root.drain()
        self.backend.ensure.assert_not_called()
    def test_failure_does_not_close_window(self):
        self.backend.ensure.side_effect = OSError('not ready')
        self.controller.configure()
        with self.assertLogs('windows_taskbar', level='WARNING'):
            self.root.drain()
        self.assertFalse(self.controller.repairing)
        self.assertEqual(self.root.state(), 'normal')

if __name__ == '__main__': unittest.main()
