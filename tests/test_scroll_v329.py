"""Regression tests for the shared rendering bottleneck and wheel routing."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch
import tkinter as tk
from game_ui import GameScreen
from scroll_performance_v313 import _FRAME_MS

class ScrollTests(unittest.TestCase):
    def test_font_fit_cache_reuses_measurement_and_invalidates_on_scaling(self):
        screen=SimpleNamespace(scale=1,root=Mock())
        screen.root.tk.call.return_value=1.5
        font=Mock();font.measure.side_effect=lambda text:len(text)*10
        with patch('game_ui.tkfont.Font',return_value=font):
            screen._cached_canvas_font=lambda *args:GameScreen._cached_canvas_font(screen,*args)
            a=GameScreen._fit_text(screen,'Cargo','Segoe UI',12,False,200)
            calls=font.measure.call_count
            self.assertEqual(a,('Cargo',12))
            self.assertEqual(GameScreen._fit_text(screen,'Cargo','Segoe UI',12,False,200),a)
            self.assertEqual(font.measure.call_count,calls)
            screen.root.tk.call.return_value=2
            GameScreen._fit_text(screen,'Cargo','Segoe UI',12,False,200)
            self.assertGreater(font.measure.call_count,calls)
    def test_limits_do_not_redraw(self):
        s=SimpleNamespace(page='manual',manual_items=lambda:[1],row_count=lambda:7,manual_offset=0,redraw=Mock())
        GameScreen.scroll(s,-2);s.redraw.assert_not_called()
        s.app=SimpleNamespace(load=[]);s.load_offset=0
        GameScreen.scroll_load(s,2);s.redraw.assert_not_called()
    def test_wheel_cancels_pending_motion(self):
        s=SimpleNamespace(root=Mock(),motion_job='motion',hover='row',selection_y=3,selection_target_y=9,detail_started=10)
        GameScreen._settle_scroll_motion(s)
        s.root.after_cancel.assert_called_once_with('motion')
        self.assertIsNone(s.motion_job);self.assertIsNone(s.selection_target_y);self.assertEqual(s.detail_started,0)
        self.assertEqual(_FRAME_MS,0)
    def test_gallery_scroll_is_not_sent_to_cargo(self):
        c=SimpleNamespace(winfo_rootx=lambda:100,winfo_rooty=lambda:100,winfo_width=lambda:500,winfo_height=lambda:400)
        gallery=SimpleNamespace(canvas=c,winfo_ismapped=lambda:True,_wheel=Mock(return_value='break'))
        s=SimpleNamespace(root=SimpleNamespace(winfo_pointerx=lambda:200,winfo_pointery=lambda:200),canvas=c,local=lambda *_:(300,350),page='cargo',reference_ui=True,_approved_extra='garage',_v316_garage_tab='cards',_sr326_gallery=gallery,scroll=Mock())
        e=SimpleNamespace(delta=-120,state=0)
        self.assertEqual(GameScreen.onwheel(s,e),'break');gallery._wheel.assert_called_once_with(e);s.scroll.assert_not_called()
    def test_multiple_notches_retained(self):
        s=SimpleNamespace(root=SimpleNamespace(winfo_pointerx=lambda:300,winfo_pointery=lambda:400),canvas=SimpleNamespace(winfo_rootx=lambda:0,winfo_rooty=lambda:0),local=lambda *_:(300,400),page='cargo',reference_ui=True,scroll=Mock())
        GameScreen.onwheel(s,SimpleNamespace(delta=-360,state=0));s.scroll.assert_called_once_with(6)
