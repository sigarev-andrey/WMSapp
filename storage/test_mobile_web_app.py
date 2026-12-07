import json
import struct
from pathlib import Path

from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.templatetags.static import static
from django.test import SimpleTestCase, TestCase
from django.urls import reverse


class MobileWebAppAssetTests(SimpleTestCase):
    def test_manifest_and_launcher_icons_agree_on_paths_and_sizes(self):
        manifest_path = finders.find('manifest.webmanifest')
        self.assertIsNotNone(manifest_path)
        manifest = json.loads(Path(manifest_path).read_text(encoding='utf-8'))
        start_url = reverse('mobile:stock')
        self.assertEqual(manifest['start_url'], start_url)
        self.assertEqual(manifest['scope'], start_url)
        self.assertEqual(manifest['id'], start_url)
        self.assertEqual(manifest['short_name'], 'WMS')
        self.assertEqual(manifest['display'], 'standalone')

        expected_icons = {
            'icons/wms-192.png': ('192x192', 'any'),
            'icons/wms-512.png': ('512x512', 'any'),
            'icons/wms-maskable-512.png': ('512x512', 'maskable'),
        }
        self.assertEqual(
            {icon['src']: (icon['sizes'], icon['purpose']) for icon in manifest['icons']},
            expected_icons,
        )
        for icon in manifest['icons']:
            self.assertEqual(icon['type'], 'image/png')

        dimensions = {src: sizes for src, (sizes, _) in expected_icons.items()}
        dimensions['icons/apple-touch-icon.png'] = '180x180'
        for src, sizes in dimensions.items():
            with self.subTest(src=src):
                icon_path = finders.find(src)
                self.assertIsNotNone(icon_path)
                header = Path(icon_path).read_bytes()[:24]
                self.assertEqual(header[:8], b'\x89PNG\r\n\x1a\n')
                self.assertEqual(header[12:16], b'IHDR')
                self.assertEqual(struct.unpack('>II', header[16:]), tuple(map(int, sizes.split('x'))))


class MobileWebAppPageTests(TestCase):
    def test_installation_assets_are_linked_before_and_after_sign_in(self):
        public_page = self.client.get(reverse('mobile:login'))
        self.client.force_login(get_user_model().objects.create_superuser('mobile-web-app'))
        stock_page = self.client.get(reverse('mobile:stock'))
        manifest_url = static('manifest.webmanifest')
        apple_icon_url = static('icons/apple-touch-icon.png')

        for response in (public_page, stock_page):
            self.assertContains(response, f'<link rel="manifest" href="{manifest_url}">', html=True)
            self.assertContains(
                response,
                f'<link rel="apple-touch-icon" sizes="180x180" href="{apple_icon_url}">',
                html=True,
            )
            self.assertContains(response, '<meta name="apple-mobile-web-app-title" content="WMS">', html=True)
