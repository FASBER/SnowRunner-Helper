"""Regression tests for the follow-up stability candidate."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
import tkinter as tk

from app import Application
from craft_overlay import CraftOverlay
from expedition_upgrade_v316 import _smooth_scroll
from game_bridge import discover_save_slots
from game_ui import GameScreen
from profile_selector_v314 import label_for_slot
from windows_taskbar import move_main_window, main_window_position


class StabilityTests(unittest.TestCase):
    def test_move_uses_native_position_without_geometry(self):
        root=Mock()
        root._sr_taskbar.backend.position.return_value=(-200,40)
        self.assertEqual(main_window_position(root),(-200,40))
        move_main_window(root,-180,80)
        root._sr_taskbar.backend.move.assert_called_once_with(root.winfo_id(),-180,80)
        root.geometry.assert_not_called()

    def test_canvas_size_guard_and_coalescing(self):
        screen=SimpleNamespace(_canvas_size=None,_canvas_resize_job=None,canvas=Mock(),redraw=Mock())
        screen._redraw_resized_canvas=lambda:GameScreen._redraw_resized_canvas(screen)
        screen.canvas.after_idle.return_value='job'
        GameScreen._canvas_configure(screen,SimpleNamespace(width=1200,height=700))
        GameScreen._canvas_configure(screen,SimpleNamespace(width=1200,height=700))
        GameScreen._canvas_configure(screen,SimpleNamespace(width=1300,height=700))
        self.assertEqual(screen.canvas.after_idle.call_count,1)
        screen._redraw_resized_canvas()
        screen.redraw.assert_called_once()
        GameScreen._canvas_configure(screen,SimpleNamespace(width=1300,height=700))
        self.assertEqual(screen.canvas.after_idle.call_count,1)

    def test_no_secondary_scroll_queue(self):
        screen=SimpleNamespace(_v316_direct_scroll=Mock())
        _smooth_scroll(screen,25)
        screen._v316_direct_scroll.assert_called_once_with(25)

    def test_storage_and_roles(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage=Path(tmp)/'storage';user=storage/'user1';user.mkdir(parents=True)
            backup=storage/'backupSlots';backup.mkdir()
            for path in [user/'CompleteSave.cfg',user/'CompleteSave2.cfg',backup/'CompleteSave.cfg']:
                path.write_text('{}')
            slots=discover_save_slots([storage],steam_roots=[],only_extra=True)
            self.assertEqual([x['slot'] for x in slots],[1,3])
            self.assertEqual([x['slot_role'] for x in slots],['primary','additional'])
            self.assertIn('основной',label_for_slot(slots[0]))
            self.assertIn('дополнительный',label_for_slot(slots[1]))

    def test_conflicting_hotkey_preserves_old_listener(self):
        old=Mock();overlay=SimpleNamespace(shortcut='Ctrl+F9',listener=old,
            app=SimpleNamespace(config={'overlay_hotkey':'Ctrl+F9'}))
        with patch('craft_overlay.WindowsHotkey') as factory:
            factory.return_value.start.side_effect=RuntimeError('busy')
            with self.assertRaises(RuntimeError):CraftOverlay.set_hotkey(overlay,'Alt+F9')
        old.close.assert_not_called()
        self.assertIs(overlay.listener,old)
        self.assertEqual(overlay.app.config['overlay_hotkey'],'Ctrl+F9')

    def test_successful_hotkey_switch(self):
        old=Mock();overlay=SimpleNamespace(shortcut='Ctrl+F9',listener=old,
            app=SimpleNamespace(config={'overlay_hotkey':'Ctrl+F9'}))
        with patch('craft_overlay.WindowsHotkey') as factory, patch('craft_overlay.save_json'):
            CraftOverlay.set_hotkey(overlay,'Alt+F9')
            self.assertIs(overlay.listener,factory.return_value)
        old.close.assert_called_once()
        self.assertEqual(overlay.app.config['overlay_hotkey'],'Alt+F9')

    def test_open_save_folder_does_not_fall_back_to_another_slot(self):
        app=SimpleNamespace(config={'lang':'ru','game_save_dir':'/tmp'},
            active_profile_key='missing',_active_slot_path=lambda:None,game_connection_dialog=Mock())
        with patch('subprocess.Popen') as popen:
            Application.open_save_folder(app)
        app.game_connection_dialog.assert_called_once()
        popen.assert_not_called()
