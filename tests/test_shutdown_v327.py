import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from app import Application
from update_ui import UpdaterUI

class ShutdownTests(unittest.TestCase):
    def setUp(self):
        self.app = Application.__new__(Application)
        self.app.root = Mock()
        self.app._closing = False
        self.app._auto_update_job = 'auto'
        self.app._profile_cycle_job = 'profile'
        self.app.updater = Mock()
        self.app.overlay = Mock()
        self.app._save_profile_draft = Mock()
        self.app.config = {'lang':'ru'}

    def test_exit_saves_and_releases_once(self):
        self.app.close_app()
        self.app.close_app()
        self.app._save_profile_draft.assert_called_once_with(force=True)
        self.app.updater.shutdown.assert_called_once()
        self.app.overlay.shutdown.assert_called_once()
        self.app.root._sr_taskbar.shutdown.assert_called_once()
        self.app.root.quit.assert_called_once()
        self.app.root.destroy.assert_called_once()
        self.assertEqual(self.app.root.after_cancel.call_count, 2)

    def test_cancel_exit_preserves_running_app(self):
        self.app._save_profile_draft.side_effect = ValueError('bad draft')
        with patch('app.messagebox.askyesno', return_value=False):
            self.app.close_app()
        self.assertFalse(self.app._closing)
        self.app.root.destroy.assert_not_called()
        self.app.overlay.shutdown.assert_not_called()

    def test_component_failure_does_not_prevent_exit(self):
        self.app.overlay.shutdown.side_effect = RuntimeError('test')
        with self.assertLogs('app', level='ERROR'):
            self.app.shutdown()
        self.app.root.destroy.assert_called_once()

    def test_ota_shutdown_cancels_download_and_poll(self):
        ui = UpdaterUI(SimpleNamespace(root=Mock()))
        ui._cancel_download = Mock()
        ui._poll_job = 'poll'
        ui.shutdown()
        ui._cancel_download.set.assert_called_once()
        ui.app.root.after_cancel.assert_called_once_with('poll')
        self.assertFalse(ui._start_worker(Mock(), Mock()))

    def test_ota_installer_handoff_uses_shared_shutdown(self):
        app = Mock()
        ui = UpdaterUI(app)
        with patch('update_ui.launch_installer'):
            ui._install()
        app._save_profile_draft.assert_called_once_with(force=True)
        app.shutdown.assert_called_once()
        app.root.destroy.assert_not_called()
