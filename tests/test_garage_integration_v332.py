"""Verify the actual garage adapter exposes the new 0.33.1/0.33.2 screens."""
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from expedition_upgrade_v316 import _draw_extra


class GarageIntegrationTests(unittest.TestCase):
    def make_ui(self, tab):
        ui = Mock()
        ui.lang = 'ru'
        ui._v316_garage_tab = tab
        ui.app.active_profile_key = 'local'
        ui.buttons = []
        ui.button.side_effect = lambda *args, **kw: ui.buttons.append(args)
        return ui

    def fake_core(self):
        module = types.ModuleType('core')
        module.ROOT = ROOT
        module.USER_DIR = ROOT / 'unused-test-path'
        return module

    def test_my_fleet_mounts_real_gallery(self):
        ui = self.make_ui('mine')
        core = self.fake_core()
        fleet = [{'id': 'azov_5319', 'count': 2}]
        with patch.dict(sys.modules, {'core': core}), \
             patch('player_identity_v316.display_profile', return_value='Test'), \
             patch('vehicle_catalog_v316.summary_owned', return_value=fleet), \
             patch('garage_gallery_v331.mount_source_gallery') as mount:
            _draw_extra(ui, 'garage')
        mount.assert_called_once()
        args = mount.call_args.args
        self.assertEqual(args[:4], (ui, core.ROOT, core.USER_DIR, 'mine'))
        self.assertEqual([x['id'] for x in args[4]], ['azov_5319', 'azov_5319'])

    def test_catalog_mounts_and_opens_trailers(self):
        ui = self.make_ui('catalog')
        core = self.fake_core()
        rows = [{'id': 'azov_5319', 'category': 'truck'}]
        with patch.dict(sys.modules, {'core': core}), \
             patch('player_identity_v316.display_profile', return_value='Test'), \
             patch('vehicle_catalog_v316.read_cached_catalog', return_value=rows), \
             patch('garage_gallery_v331.local_gallery_entries', return_value=rows), \
             patch('garage_gallery_v331.mount_source_gallery') as mount, \
             patch('trailer_catalog_v332.open_trailers') as open_trailers:
            _draw_extra(ui, 'garage')
            mount.assert_called_once_with(ui, core.ROOT, core.USER_DIR, 'catalog', rows)
            button = next(x for x in ui.buttons if x[4] == 'ПРИЦЕПЫ И ПОЛУПРИЦЕПЫ')
            button[5]()
            open_trailers.assert_called_once_with(ui.root, core.USER_DIR, 'ru')

    def test_trailer_button_available_before_import(self):
        ui = self.make_ui('catalog')
        core = self.fake_core()
        with patch.dict(sys.modules, {'core': core}), \
             patch('player_identity_v316.display_profile', return_value='Test'), \
             patch('vehicle_catalog_v316.read_cached_catalog', return_value=[]), \
             patch('garage_gallery_v331.local_gallery_entries', return_value=[]):
            _draw_extra(ui, 'garage')
        self.assertTrue(any(x[4] == 'ПРИЦЕПЫ И ПОЛУПРИЦЕПЫ' for x in ui.buttons))


if __name__ == '__main__':
    unittest.main()
