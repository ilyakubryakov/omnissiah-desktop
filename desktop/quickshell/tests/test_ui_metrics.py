import importlib.util
import json
import os
import tempfile
from unittest.mock import patch
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('ui_metrics', ROOT / 'themes/ui_metrics.py')
metrics = importlib.util.module_from_spec(spec)
spec.loader.exec_module(metrics)

class UiMetricsTests(unittest.TestCase):
    def test_missing_preferences_preserve_native_geometry_and_fonts(self):
        raw, value = metrics.resolve({})
        self.assertFalse(value['unified'])
        self.assertEqual((value['radius_small'], value['radius_card'], value['radius_panel']), (10, 16, 22))
        self.assertEqual((value['control_height'], value['control_height_comfortable'], value['space']), (36, 40, 12))
        self.assertEqual((value['combo_radius'], value['row_radius'], value['popup_radius']), (8, 6, 9))
        files = metrics.outputs({})
        self.assertNotIn('border-radius:', files['gtk-metrics.css'])
        self.assertNotIn('border-radius:', files['gtk4-metrics.css'])
        self.assertIn('font=Inter,11,-1,5,50,0,0,0,0,0', files['kde-fonts.ini'])
        self.assertIn('general=Inter,11,-1,5,50,0,0,0,0,0', files['qt-fonts.ini'])
        self.assertEqual(value['window_rounding'], 0)

    def test_native_soft_and_comfortable_retain_existing_contract(self):
        _, value = metrics.resolve({'windows': 'soft', 'density': 'comfortable'})
        self.assertEqual((value['window_rounding'], value['radius_small'], value['height']), (10, 10, 40))
        self.assertEqual(value['card_spacing'], 12)

    def test_unified_square_zeros_radii_but_preserves_soft_values(self):
        prefs = {'ui_geometry': 'unified', 'windows': 'flat', 'ui_radius_control': '14', 'ui_radius_window': '18'}
        raw, value = metrics.resolve(prefs)
        self.assertEqual(raw['radius_control'], 14)
        self.assertTrue(all(value[k] == 0 for k in ('radius_small','radius_control','radius_card','radius_panel','window_rounding')))
        self.assertEqual((value['soft_radius_small'], value['soft_radius_control'], value['soft_radius_card'], value['soft_radius_panel']),
                         (10, 14, 16, 22))
        self.assertTrue(all(value['panel_radius_' + k] == 0 for k in ('small', 'control', 'card', 'panel')))

        self.assertIn('border-radius: 0px', metrics.outputs(prefs)['gtk-metrics.css'])
        self.assertEqual(metrics.outputs(prefs)['ui-metrics.conf'], 'radius_window=18\n')
        prefs['windows'] = 'soft'
        value = json.loads(metrics.outputs(prefs)['ui-metrics.json'])
        self.assertEqual((value['radius_control'], value['window_rounding']), (14, 18))
        self.assertIn('border-radius: 14px', metrics.outputs(prefs)['gtk4-metrics.css'])

    def test_panel_radii_follow_square_soft_in_native_geometry_without_touching_gtk(self):
        _, square = metrics.resolve({'windows': 'flat', 'ui_radius_small': '8'})
        _, soft = metrics.resolve({'windows': 'soft', 'ui_radius_small': '8'})
        self.assertFalse(square['unified'])
        self.assertEqual((square['radius_small'], soft['radius_small'], square['combo_radius'], soft['combo_radius']), (8, 8, 8, 8))
        self.assertEqual((square['panel_radius_small'], square['panel_radius_control'], square['panel_radius_panel']), (0, 0, 0))
        self.assertEqual((soft['panel_radius_small'], soft['panel_radius_control'], soft['panel_radius_panel']), (8, 10, 22))
        self.assertEqual((square['soft_radius_small'], soft['soft_radius_small']), (8, 8))
        for prefs in ({'windows': 'flat'}, {'windows': 'soft'}):
            self.assertNotIn('border-radius:', metrics.outputs(prefs)['gtk-metrics.css'])

    def test_panel_and_window_corners_are_separate_settings(self):
        _, value = metrics.resolve({'panel_corners': 'soft', 'window_corners': 'flat', 'ui_geometry': 'unified'})
        self.assertEqual((value['panel_radius_small'], value['panel_radius_panel']), (10, 22))
        self.assertEqual((value['window_rounding'], value['radius_control']), (0, 0), 'GTK follows app windows')
        _, value = metrics.resolve({'panel_corners': 'flat', 'window_corners': 'soft', 'ui_geometry': 'unified'})
        self.assertEqual((value['panel_radius_small'], value['panel_radius_panel']), (0, 0))
        self.assertEqual((value['window_rounding'], value['radius_control']), (10, 10))

    def test_legacy_windows_key_migrates_to_both_corner_settings(self):
        for legacy in ('flat', 'soft'):
            old = metrics.resolve({'windows': legacy, 'ui_geometry': 'unified'})
            new = metrics.resolve({'panel_corners': legacy, 'window_corners': legacy, 'ui_geometry': 'unified'})
            self.assertEqual(old, new, legacy)
        prefs = {'windows': 'soft', 'panel_corners': 'flat', 'window_corners': 'round'}
        self.assertEqual((metrics.corners(prefs, 'panel_corners'), metrics.corners(prefs, 'window_corners')), ('flat', 'soft'))
        self.assertEqual(metrics.corners({}, 'panel_corners'), 'flat')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'desktop.conf'
            path.write_text('windows=soft\nwindow_corners=flat\n')
            self.assertEqual(metrics.preferences(path), {'windows': 'soft', 'window_corners': 'flat'})

    def test_padding_height_and_focus_are_shared(self):
        prefs = {'ui_geometry':'unified', 'windows':'soft', 'ui_space_unit':'6', 'ui_focus_width':'2', 'ui_control_height':'44'}
        files = metrics.outputs(prefs)
        value = json.loads(files['ui-metrics.json'])
        for name in ('gtk-metrics.css','gtk4-metrics.css'):
            self.assertIn('padding: 6px 18px', files[name])
            self.assertIn('outline-width: 2px', files[name])
            self.assertIn(f"min-height: {value['control_min_height']}px", files[name])
        self.assertEqual(value['padding_x'], 18)
        self.assertEqual(value['focus_width'], 2)
        self.assertEqual(value['control_min_height'] + 2 * value['padding_y'] + 2 * value['border_width'], value['height'])
        self.assertEqual(value['row_min_height'] + 2 * value['padding_y'], value['height'])
        _, wider_focus = metrics.resolve(dict(prefs, ui_focus_width='3'))
        self.assertEqual(wider_focus['height'], value['height'])

    def test_large_font_increases_height_instead_of_clipping(self):
        _, value = metrics.resolve({'ui_font_size':'20', 'ui_control_height':'28', 'ui_space_unit':'8'})
        self.assertGreater(value['control_height'], 28)
        self.assertGreaterEqual(value['control_min_height'], value['text_px'])
        self.assertGreaterEqual(value['small_font_size'], 8)

    def test_invalid_state_cannot_inject_css_xml_or_command_text(self):
        for key,value in [('ui_font','Inter; color:red'),('ui_font','X\nfont=bad'),('ui_font','$(id)'),
                          ('ui_font','</family>'),('ui_font','A,B'),('ui_font_size','0'),('ui_font_size','90'),
                          ('ui_radius_small','999'),('ui_focus_width','0'),('ui_space_unit','-1')]:
            self.assertFalse(metrics.valid_preference(key,value),(key,value))
        _, result = metrics.resolve({'ui_font':'$(id)', 'ui_radius_card':'999'})
        self.assertEqual((result['font_family'],result['radius_card']),('Inter',16))
        self.assertTrue(metrics.valid_preference('ui_font','Noto Sans'))
        self.assertTrue(metrics.valid_preference('ui_radius_small','0'))

    def test_font_family_reaches_all_generated_consumers(self):
        files = metrics.outputs({'ui_font':'Noto Sans','ui_font_size':'12'})
        self.assertIn('Noto Sans,12,', files['kde-fonts.ini'])
        self.assertIn('Noto Sans,12,', files['qt-fonts.ini'])
        self.assertEqual(json.loads(files['ui-metrics.json'])['font_family'],'Noto Sans')
        xml = ET.fromstring(files['ui-fontconfig.conf'])
        self.assertIn('Noto Sans',[node.text for node in xml.iter('family')])

    def test_palette_selection_cannot_change_metrics(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ,{'XDG_STATE_HOME':folder}):
            state = Path(folder)/'theme';state.mkdir()
            (state/'desktop.conf').write_text('ui_geometry=unified\nwindows=soft\nui_radius_control=12\n')
            (state/'name').write_text('tesla-day')
            first = metrics.outputs(metrics.preferences())
            (state/'name').write_text('omnissiah')
            self.assertEqual(first, metrics.outputs(metrics.preferences()))

    def test_generated_outputs_are_deterministic_and_contain_no_placeholders(self):
        for prefs in ({}, {'ui_geometry':'unified','windows':'soft'}, {'ui_geometry':'unified'}):
            outputs = metrics.outputs(prefs)
            self.assertEqual(outputs, metrics.outputs(prefs))
            self.assertTrue(all('{{' not in text for text in outputs.values()))

    def test_fontconfig_changes_generic_font_without_replacing_explicit_fonts(self):
        import shutil, subprocess
        if not shutil.which('fc-match') or not Path('/etc/fonts/fonts.conf').exists():
            self.skipTest('fontconfig unavailable')
        if subprocess.check_output(['fc-match','-f','%{family}','Noto Sans'],text=True) != 'Noto Sans':
            self.skipTest('Noto Sans unavailable')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'fontconfig/conf.d/50-oninix-ui.conf'
            path.parent.mkdir(parents=True)
            path.write_text(metrics.outputs({'ui_font':'Noto Sans'})['ui-fontconfig.conf'])
            env = dict(os.environ, XDG_CONFIG_HOME=folder, FONTCONFIG_FILE='/etc/fonts/fonts.conf')
            for requested, expected in [('sans-serif','Noto Sans'),('DejaVu Sans','DejaVu Sans')]:
                actual = subprocess.check_output(['fc-match','-f','%{family}',requested],text=True,env=env)
                self.assertEqual(actual, expected)
