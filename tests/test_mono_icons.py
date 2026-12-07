import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1] / 'desktop'
spec = importlib.util.spec_from_file_location('mono_icons', ROOT / 'themes/mono_icons.py')
mono = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mono)

try:
    from PIL import Image, ImageDraw
    IMAGING = importlib.util.find_spec("numpy") is not None
except ImportError:
    IMAGING = False

INDEX = {'names': {'googlemeet': 'googlemeet', 'freecad': 'freecad', 'unity': 'unity', 'x': 'x', 'gmail': 'gmail',
                   'files': 'files', 'google': 'google', 'whatsapp': 'whatsapp', 'vlcmediaplayer': 'vlcmediaplayer'},
         'paths': {'googlemeet': 'M1', 'freecad': 'M2', 'unity': 'M3', 'x': 'M4', 'gmail': 'M5', 'files': 'M6',
                   'google': 'M7', 'whatsapp': 'M8', 'vlcmediaplayer': 'M9'}}

class BrandTest(unittest.TestCase):
    def brand(self, **app):
        return mono.brand(app, INDEX)

    def test_desktop_application_by_name_id_or_class(self):
        self.assertEqual(self.brand(name='FreeCAD', id='org.freecad.FreeCAD', cls='FreeCAD'), 'M2')
        self.assertEqual(self.brand(name='Some CAD', id='org.freecad.FreeCAD'), 'M2')
        self.assertEqual(self.brand(cls='freecad'), 'M2')
        self.assertEqual(self.brand(name='VLC media player'), 'M9')

    def test_filler_words_are_dropped_from_the_end(self):
        self.assertEqual(self.brand(name='Unity Hub'), 'M3')
        self.assertEqual(self.brand(name='Unity Editor (PWA)'), 'M3')
        self.assertEqual(self.brand(name='Hub Unity'), '')

    def test_chrome_app_by_name(self):
        self.assertEqual(self.brand(name='Google Meet', id='chrome-abc-Default', cls='crx_abc',
                                    exec='google-chrome-stable --app-id=abc'), 'M1')

    def test_web_app_by_host(self):
        self.assertEqual(self.brand(exec='"oninix-webapp" "open" "https://meet.google.com/landing"'), 'M1')
        self.assertEqual(self.brand(cls='chrome-meet.google.com__landing-Default'), 'M1')
        self.assertEqual(self.brand(cls='chrome-x.com__home-Default'), 'M4')
        self.assertEqual(self.brand(exec='chrome --app=https://mail.google.com/'), 'M5')
        self.assertEqual(self.brand(exec='chrome --app=https://web.whatsapp.com/'), 'M8')

    def test_private_hosts_and_broken_urls_match_nothing(self):
        index = {'names': {'paypal': 'paypal'}, 'paths': {'paypal': 'MP'}}
        self.assertEqual(mono.brand({'exec': 'chrome --app=http://paypal.local/'}, index), '')
        self.assertEqual(mono.brand({'exec': 'chrome --app=http://10.0.0.1/'}, index), '')
        self.assertEqual(mono.brand({'exec': 'chrome --app=https://paypal.com/'}, index), 'MP')
        out = mono.resolve([{'key': 'bad', 'exec': 'chrome --app=http://[broken'},
                            {'key': 'good', 'name': 'FreeCAD'}], INDEX)
        self.assertEqual(out, {'bad': {}, 'good': {'path': 'M2'}})

    def test_sub_product_is_not_its_vendor(self):
        self.assertEqual(self.brand(exec='chrome --app=https://unknown.google.com/', name='Unknown'), '')

    def test_generic_and_short_names_do_not_match(self):
        self.assertEqual(self.brand(name='Files', id='org.gnome.Files'), '')
        self.assertEqual(self.brand(name='X'), '')

    def test_web_app_ignores_its_browser_ids(self):
        index = {'names': {'googlechrome': 'googlechrome'}, 'paths': {'googlechrome': 'MC'}}
        app = {'name': 'Workloom', 'cls': 'crx_abc', 'icon': '/x/google-chrome.png', 'id': 'chrome-abc-Default'}
        self.assertEqual(mono.brand(app, index), '')

    def test_index_from_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / 'package'
            (package / 'data').mkdir(parents=True)
            (package / 'icons').mkdir()
            (package / 'data/simple-icons.json').write_text(json.dumps([
                {'title': 'Google Meet', 'slug': 'googlemeet', 'aliases': {'aka': ['Meet by Google']}},
                {'title': 'No File', 'slug': 'nofile'}]))
            (package / 'icons/googlemeet.svg').write_text('<svg viewBox="0 0 24 24"><title>Google Meet</title><path d="M0 0h24z"/></svg>')
            out = Path(tmp) / 'index.json'
            mono.build_index(package, out)
            index = mono.load_index(out)
        self.assertEqual(index['paths'], {'googlemeet': 'M0 0h24z'})
        self.assertEqual(index['names']['meetbygoogle'], 'googlemeet')
        self.assertEqual(mono.load_index('/nonexistent/index.json'), {'names': {}, 'paths': {}})

@unittest.skipUnless(IMAGING, 'Pillow and NumPy are needed')
class MaskTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def canvas(self):
        image = Image.new('RGBA', (256, 256), (0, 0, 0, 0))
        return image, ImageDraw.Draw(image)

    def test_plate_is_dropped_and_figure_kept(self):
        image, draw = self.canvas()
        draw.rounded_rectangle((16, 16, 240, 240), 40, fill=(40, 90, 200, 255))
        draw.ellipse((96, 96, 160, 160), fill=(255, 255, 255, 255))
        mask = mono.flat_mask(image)
        self.assertGreater(mask[128, 128], 0.9)
        self.assertLess(mask[40, 128], 0.1)

    def test_plain_shape_keeps_its_silhouette(self):
        image, draw = self.canvas()
        draw.polygon([(128, 20), (236, 236), (20, 236)], fill=(200, 60, 60, 255))
        mask = mono.flat_mask(image)
        self.assertGreater(mask[200, 128], 0.9)
        self.assertEqual(mask[30, 30], 0)

    def test_dark_multitone_letter_stands_out_without_the_plate(self):
        image, draw = self.canvas()
        draw.rounded_rectangle((24, 34, 232, 222), 12, fill="#3f3f3f")
        for i, color in enumerate(("#e62525", "#cd2121", "#b31d1d", "#9a1919", "#801414")):
            y = 62 + i * 26
            draw.rectangle((94, y, 113, y + 25), fill=color)
            draw.rectangle((114, y, 153, y + 25), fill=color if i % 2 == 0 else "#3f3f3f")
            if i % 2:
                draw.rectangle((144, y, 163, y + 25), fill=color)
        mask = mono.flat_mask(image)
        self.assertGreater(mask[177, 105], 0.9)
        self.assertGreater(mask[102, 153], 0.9)
        self.assertLess(mask[102, 128], 0.1)
        self.assertLess(mask[126, 48], 0.1)

    def test_folder_strip_is_not_mistaken_for_the_whole_icon(self):
        image, draw = self.canvas()
        draw.rectangle((16, 55, 240, 216), fill="#1f6394")
        draw.rectangle((16, 36, 104, 55), fill="#1f6394")
        draw.rectangle((26, 68, 230, 93), fill="#ffffff")
        draw.rectangle((16, 94, 240, 216), fill="#127bdc")
        mask = mono.flat_mask(image)
        self.assertGreater(mask[55, 55], 0.9)
        self.assertGreater(mask[161, 130], 0.9)
        self.assertLess(mask[93, 130], 0.2)

    def test_shape_of_two_colors_gets_a_line_between_them(self):
        image, draw = self.canvas()
        draw.polygon([(128, 20), (128, 236), (20, 236)], fill=(200, 60, 60, 255))
        draw.polygon([(128, 20), (236, 236), (128, 236)], fill=(60, 60, 200, 255))
        mask = mono.flat_mask(image)
        self.assertLess(mask[200, 128], 0.2)
        self.assertGreater(mask[200, 80], 0.9)
        self.assertGreater(mask[200, 176], 0.9)

    def test_empty_icon_has_no_mask(self):
        self.assertIsNone(mono.flat_mask(self.canvas()[0]))

    def test_mask_is_cached_and_follows_the_source(self):
        image, draw = self.canvas()
        draw.ellipse((40, 40, 216, 216), fill=(200, 60, 60, 255))
        source = self.root / 'icon.png'
        image.save(source)
        cache = self.root / 'cache'
        first = mono.mask_uri(source, cache)
        self.assertTrue(first.startswith('file://'))
        with Image.open(first[7:]) as out:
            self.assertEqual(out.size, (mono.MASK_SIZE, mono.MASK_SIZE))
            self.assertEqual(out.getpixel((64, 64)), (255, 255, 255, 255))
        with patch.object(mono, 'flat_mask', side_effect=AssertionError('cache missed')):
            self.assertEqual(mono.mask_uri(source, cache), first)
        draw.rectangle((0, 0, 255, 255), fill=(60, 60, 200, 255))
        image.save(source)
        self.assertNotEqual(mono.mask_uri(source, cache), first)

    def test_unreadable_icon_is_remembered_and_missing_tool_is_not(self):
        source = self.root / 'broken.png'
        source.write_bytes(b'not a picture')
        cache = self.root / 'cache'
        for missing in (FileNotFoundError('magick'), ImportError('PIL'), mono.subprocess.TimeoutExpired('magick', 10)):
            with patch.object(mono, 'load_image', side_effect=missing):
                self.assertEqual(mono.mask_uri(source, cache), '')
        self.assertEqual(list(cache.glob('*.png')), [])
        with patch.object(mono, 'load_image', side_effect=ValueError('unreadable')) as loader:
            self.assertEqual(mono.mask_uri(source, cache), '')
            self.assertEqual(loader.call_count, 0)
            with patch.object(mono, 'RETRY_AFTER', 0):
                self.assertEqual(mono.mask_uri(source, cache), '')
            self.assertEqual(loader.call_count, 1)
        self.assertEqual(len(list(cache.glob('*.png'))), 1)
        with patch.object(mono, 'load_image', side_effect=ValueError('unreadable')) as loader:
            self.assertEqual(mono.mask_uri(source, cache), '')
            self.assertEqual(loader.call_count, 0)

    def test_resolve_prefers_brand_then_mask(self):
        image, draw = self.canvas()
        draw.ellipse((40, 40, 216, 216), fill=(200, 60, 60, 255))
        source = self.root / 'icon.png'
        image.save(source)
        out = mono.resolve([
            {'key': 'freecad', 'name': 'FreeCAD', 'file': source.as_uri()},
            {'key': 'other', 'name': 'Nameless Tool', 'file': source.as_uri()},
            {'key': 'bare', 'cls': 'bare'}, 'junk', {'name': 'no key'}], INDEX, self.root / 'cache')
        self.assertEqual(out['freecad'], {'path': 'M2'})
        self.assertTrue(out['other']['mask'].startswith('file://'))
        self.assertEqual(out['bare'], {})
        self.assertEqual(set(out), {'freecad', 'other', 'bare'})

if __name__ == '__main__':
    unittest.main()
