from django.contrib.auth import get_user_model
from django.templatetags.static import static
from django.test import TestCase
from django.urls import reverse

from .templatetags.storage_extras import GUI_ASSET_VERSION


class GuiAssetsTests(TestCase):
    def test_desktop_and_mobile_pages_share_the_wms_favicon(self):
        pages = [self.client.get(reverse(name)) for name in ('storage:login', 'mobile:login')]
        self.client.force_login(get_user_model().objects.create_superuser('favicon-test'))
        pages.extend(self.client.get(reverse(name)) for name in ('storage:storage', 'mobile:stock'))

        for response in pages:
            with self.subTest(path=response.wsgi_request.path):
                for size in (32, 192):
                    url = static(f'icons/wms-{size}.png')
                    self.assertContains(
                        response,
                        f'<link rel="icon" type="image/png" sizes="{size}x{size}" href="{url}">',
                        html=True,
                    )

    def test_desktop_and_mobile_pages_request_versioned_assets(self):
        desktop_css = 'css/styles.css'
        mobile_css = 'mobile/mobile.css'
        pages = [
            (self.client.get(reverse('storage:login')), (desktop_css,)),
            (self.client.get(reverse('mobile:login')), (mobile_css,)),
        ]

        user = get_user_model().objects.create_superuser('gui-assets')
        self.client.force_login(user)
        pages.append((
            self.client.get(reverse('storage:manufacturers')),
            (desktop_css, 'scripts/nav_panel.js', 'scripts/crud_actions.js', 'scripts/table_layout.js'),
        ))

        for response, page_assets in pages:
            with self.subTest(path=response.wsgi_request.path):
                for asset in ('css/theme.css', 'scripts/appearance.js', *page_assets):
                    url = static(asset)
                    self.assertContains(response, f'"{url}?v={GUI_ASSET_VERSION}"')
                    self.assertNotContains(response, f'"{url}"')
