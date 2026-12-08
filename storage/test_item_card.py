from datetime import date
from html import escape
from io import BytesIO
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlencode, urlsplit

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .models import Category, Company, Contract, Item, ItemInRelease, ItemInSupply, Manufacturer, Release, Storage, Supply, Unit


def png_upload(name):
    content = BytesIO()
    Image.new('RGBA', (32, 24), (28, 124, 102, 255)).save(content, 'PNG')
    return SimpleUploadedFile(name, content.getvalue(), content_type='image/png')


class ItemCardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user('warehouse', is_superuser=True)
        cls.manufacturer = Manufacturer.objects.create(name='Электронорд')
        cls.category = Category.objects.create(name='Автоматика')
        cls.unit = Unit.objects.create(name='шт.')
        cls.item = Item.objects.create(
            manufacturer=cls.manufacturer, category=cls.category, unit=cls.unit,
            article='EN-2P-C16', description='Выключатель C16',
        )
        cls.empty_item = Item.objects.create(category=cls.category, unit=cls.unit, article='EMPTY')
        cls.receiving = Contract.objects.create(short_number='Договор А')
        cls.dispatch = Contract.objects.create(short_number='Договор Б')
        cls.stock = Storage.objects.create(item=cls.item, contract=cls.receiving, count=13)
        Storage.objects.create(item=cls.item, contract=cls.dispatch, count=4)
        cls.supply = Supply.objects.create(date=date(2026, 10, 2), contract=cls.receiving)
        ItemInSupply.objects.create(item=cls.item, supply=cls.supply, count=20)
        ItemInSupply.objects.create(item=cls.empty_item, supply=cls.supply, count=30)
        cls.release = Release.objects.create(
            date=date(2026, 10, 12), contract=cls.dispatch, company=Company.objects.create(name='Монтаж'),
        )
        ItemInRelease.objects.create(item=cls.stock, release=cls.release, count=7)

    def setUp(self):
        self.client.force_login(self.user)
        self.desktop = reverse('storage:details-item', args=[self.item.pk])
        self.mobile = reverse('mobile:item-detail', args=[self.item.pk])

    def test_desktop_and_mobile_show_the_same_history_and_source_contract(self):
        desktop = self.client.get(self.desktop)
        self.assertContains(desktop, self.manufacturer.name)
        self.assertContains(desktop, '17 шт.')
        self.assertContains(desktop, 'Списано с договора Договор А')
        self.assertContains(desktop, reverse('storage:details-release', args=[self.release.pk]))
        self.assertEqual([row['quantity'] for row in desktop.context['movement_page']], [7, 20])

        overview = self.client.get(self.mobile)
        self.assertContains(overview, 'О позиции')
        self.assertContains(overview, self.item.article)
        self.assertNotContains(overview, 'Списано с договора')
        history = self.client.get(self.mobile, {'section': 'movements'})
        self.assertContains(history, reverse('mobile:document-detail', args=['supplies', self.supply.pk]))
        self.assertContains(history, 'Списано с договора Договор А')
        self.assertEqual([row['quantity'] for row in history.context['movement_page']], [7, 20])

    def test_chart_uses_the_same_date_and_operation_filters_as_the_table(self):
        params = {'view': 'chart', 'start_date': '2026-10-02', 'end_date': '2026-10-12'}
        chart = self.client.get(self.desktop, params)
        series = chart.context['movement_chart'][0]['series']
        self.assertEqual([(entry['kind'], entry['count']) for entry in series], [('supply', 20), ('release', 7)])
        self.assertContains(chart, '<span class="item-card-bar-value">20</span>', html=True)
        self.assertContains(chart, '<span class="item-card-bar-value">7</span>', html=True)
        params.update({'section': 'movements', 'start_date': '2026-10-10', 'movement': 'release'})
        chart = self.client.get(self.mobile, params)
        self.assertEqual([entry['count'] for entry in chart.context['movement_chart'][0]['series']], [None, 7])
        params.pop('view')
        history = self.client.get(self.mobile, params)
        self.assertEqual([row['quantity'] for row in history.context['movement_page']], [7])
        invalid = self.client.get(self.desktop, {'start_date': '2026-10-12', 'end_date': '2026-10-02'})
        self.assertContains(invalid, 'Конечная дата должна быть не раньше начальной.')

    def test_chart_keeps_empty_months_and_the_same_scale_across_pages(self):
        earlier = Supply.objects.create(date=date(2025, 9, 3), contract=self.receiving)
        ItemInSupply.objects.create(item=self.item, supply=earlier, count=100)

        latest = self.client.get(self.desktop, {'view': 'chart', 'start_date': '2025-09-01'})
        ticks = list(latest.context['movement_chart'])
        self.assertEqual(len(ticks), 12)
        self.assertEqual(ticks[0]['month'], date(2025, 11, 1))
        self.assertEqual([entry['count'] for entry in ticks[0]['series']], [0, 0])
        self.assertEqual(ticks[-1]['month'], date(2026, 10, 1))
        self.assertEqual([entry['height'] for entry in ticks[-1]['series']], [20, 7])
        self.assertContains(latest, 'view=chart&amp;page=2')

        older = self.client.get(self.desktop, {'view': 'chart', 'start_date': '2025-09-01', 'page': 2})
        ticks = list(older.context['movement_chart'])
        self.assertEqual([tick['month'] for tick in ticks], [date(2025, 9, 1), date(2025, 10, 1)])
        self.assertEqual([entry['height'] for entry in ticks[0]['series']], [100, 0])
        self.assertContains(older, 'view=chart&amp;page=1')

    def test_combined_history_paginates_movements_with_the_same_date(self):
        ItemInSupply.objects.bulk_create([
            ItemInSupply(item=self.item, supply=self.supply, count=quantity) for quantity in range(1, 16)
        ])
        first = self.client.get(self.desktop, {'start_date': '2026-10-02'})
        self.assertEqual([row['quantity'] for row in first.context['movement_page']], [7, *range(15, 1, -1)])
        second = self.client.get(self.desktop, {'start_date': '2026-10-02', 'page': 2})
        self.assertEqual([row['quantity'] for row in second.context['movement_page']], [1, 20])
        self.assertContains(second, 'start_date=2026-10-02')

    def test_desktop_table_accepts_fitted_page_size_and_preserves_filters(self):
        self.assertContains(self.client.get(self.desktop),
                            '<div class="desktop-table-pagination item-card-table-pagination"></div>', html=True)
        params = {'start_date': '2026-10-02', 'page_size': 1}
        desktop = self.client.get(self.desktop, params)
        self.assertContains(desktop, 'data-page-size="1"')
        self.assertContains(desktop, 'data-total-rows="2"')
        self.assertContains(desktop, 'page=2&amp;start_date=2026-10-02&amp;page_size=1')
        self.assertEqual([row['quantity'] for row in desktop.context['movement_page']], [7])
        later_page = self.client.get(self.desktop, {**params, 'page': 2})
        self.assertEqual([row['quantity'] for row in later_page.context['movement_page']], [20])
        resized = self.client.get(self.desktop, params, headers={'X-WMS-Table-Resize': '1'})
        self.assertContains(resized, 'aria-label="История движений"')
        self.assertContains(resized, 'page=2&amp;start_date=2026-10-02&amp;page_size=1')
        self.assertNotContains(resized, 'О позиции')
        self.assertNotContains(resized, '<!doctype html>')
        mobile = self.client.get(self.mobile, {**params, 'section': 'movements'})
        self.assertEqual([row['quantity'] for row in mobile.context['movement_page']], [7, 20])

    def test_stock_links_keep_origin_filters_and_auto_switch_to_mobile(self):
        stock_url = reverse('storage:storage_with_contract')
        params = {'text_filter': self.item.article, 'contract': self.receiving.pk, 'page_size': 5}
        stock = self.client.get(stock_url, params)
        link = f'{self.desktop}?source=contract_stock&amp;return_query='
        self.assertContains(stock, link)
        origin = {'source': 'contract_stock', 'return_query': f'text_filter={self.item.article}&contract={self.receiving.pk}&page_size=5'}
        desktop = self.client.get(self.desktop, origin)
        self.assertEqual(parse_qs(urlsplit(desktop.context['back_url']).query), {key: [str(value)] for key, value in params.items()})
        redirected = self.client.get(self.desktop, origin, HTTP_USER_AGENT='Android', follow=True)
        self.assertTemplateUsed(redirected, 'mobile/item_card.html')
        back = urlsplit(redirected.context['back_url'])
        self.assertEqual(back.path, reverse('mobile:stock'))
        self.assertEqual(parse_qs(back.query), {'q': [self.item.article], 'contract': [str(self.receiving.pk)], 'mode': ['contracts']})

    def test_document_rows_open_movements_and_keep_the_return_page(self):
        other_stock = Storage.objects.get(item=self.item, contract=self.dispatch)
        self.assertNotEqual(other_stock.pk, self.item.pk)
        ItemInRelease.objects.create(item=other_stock, release=self.release, count=5)

        documents = [('supply', 'supplies', self.supply.pk), ('release', 'releases', self.release.pk)]
        for source, directory, document_id in documents:
            for mobile in (False, True):
                with self.subTest(source=source, mobile=mobile):
                    if mobile:
                        document_url = reverse('mobile:document-detail', args=[directory, document_id])
                        detail_url = self.mobile
                        query = 'page=1'
                    else:
                        document_url = reverse(f'storage:details-{source}', args=[document_id])
                        detail_url = self.desktop
                        query = 'page=1&page_size=2'

                    movement_query = urlencode({
                        'source': source, 'document': document_id, 'section': 'movements', 'return_query': query,
                    })
                    movements_url = f'{detail_url}?{movement_query}'
                    document = self.client.get(f'{document_url}?{query}')
                    link = f'<a class="item-card-link" href="{escape(movements_url)}">{escape(str(self.item))}</a>'
                    self.assertContains(document, link, html=True, count=2 if source == 'release' else 1)

                    card = self.client.get(movements_url)
                    self.assertTrue(card.context['movements_open'])
                    self.assertEqual(card.context['back_url'], f'{document_url}?{query}')
                    self.assertContains(card, f'name="document" value="{document_id}"')
                    self.assertEqual({row['movement_kind'] for row in card.context['movement_page']}, {'supply', 'release'})

                    chart = self.client.get(f'{detail_url}?{card.context["chart_query"]}')
                    self.assertTrue(chart.context['chart_view'])
                    self.assertEqual(chart.context['back_url'], f'{document_url}?{query}')

    def test_document_rows_hide_movements_without_item_permission(self):
        reader = get_user_model().objects.create_user('document-reader')
        reader.user_permissions.set(Permission.objects.filter(codename__in=[
            'view_supply', 'view_iteminsupply', 'view_release', 'view_iteminrelease',
        ]))
        self.client.force_login(reader)

        desktop = self.client.get(reverse('storage:details-supply', args=[self.supply.pk]))
        mobile = self.client.get(reverse('mobile:document-detail', args=['releases', self.release.pk]))
        self.assertNotContains(desktop, self.desktop)
        self.assertNotContains(mobile, self.mobile)

    def test_permissions_apply_before_pagination_and_chart_aggregation(self):
        limited = get_user_model().objects.create_user('limited')
        limited.user_permissions.set(Permission.objects.filter(codename__in=['view_item', 'view_supply', 'view_iteminsupply']))
        self.client.force_login(limited)
        card = self.client.get(self.desktop)
        self.assertNotContains(card, 'На складе')
        self.assertEqual([row['movement_kind'] for row in card.context['movement_page']], ['supply'])
        chart = self.client.get(self.mobile, {'section': 'movements', 'view': 'chart'})
        series = chart.context['movement_chart'][0]['series']
        self.assertEqual([(entry['kind'], entry['count']) for entry in series], [('supply', 20), ('release', None)])
        limited.user_permissions.clear()
        self.assertEqual(self.client.get(self.desktop).status_code, 403)

    def test_position_with_zero_stock_and_no_manufacturer(self):
        url = reverse('storage:details-item', args=[self.empty_item.pk])
        card = self.client.get(url, {'start_date': '2026-11-01'})
        self.assertContains(card, '0 шт.')
        self.assertContains(card, 'Не указан')
        self.assertContains(card, 'Движений за выбранный период нет.')
        self.assertNotContains(card, 'class="item-card-product"')

    def test_uploads_overlay_and_private_image_routes(self):
        with TemporaryDirectory() as directory, override_settings(ITEM_CARD_MEDIA_ROOT=directory):
            manufacturer_url = reverse('mobile:directory-edit', args=['manufacturers', self.manufacturer.pk])
            self.assertContains(self.client.get(manufacturer_url), 'multipart/form-data')
            logo_response = self.client.post(manufacturer_url, {'name': self.manufacturer.name, 'logo': png_upload('logo.png')})
            self.assertEqual(logo_response.status_code, 302)
            self.manufacturer.refresh_from_db()
            self.assertTrue(self.manufacturer.logo)
            self.assertNotContains(self.client.get(self.desktop), 'class="item-card-logo"')

            edit = reverse('storage:edit-item', args=[self.item.pk])
            self.assertContains(self.client.get(edit), 'multipart/form-data')
            fields = {
                'manufacturer': self.manufacturer.pk, 'article': self.item.article, 'category': self.category.pk,
                'description': self.item.description, 'unit': self.unit.pk,
            }
            upload = self.client.post(edit, {**fields, 'photo': png_upload('photo.png')})
            self.assertEqual(upload.status_code, 302)
            self.item.refresh_from_db()
            self.assertTrue(self.item.photo)
            card = self.client.get(self.desktop)
            self.assertContains(card, self.item.photo.url)
            self.assertContains(card, self.manufacturer.logo.url)
            photo_url = self.item.photo.url
            served = self.client.get(photo_url)
            self.assertEqual(served.headers['Content-Type'], 'image/png')
            self.assertTrue(b''.join(served.streaming_content).startswith(b'\x89PNG'))
            served.close()

            invalid = SimpleUploadedFile('broken.png', b'not an image', content_type='image/png')
            edit_mobile = reverse('mobile:directory-edit', args=['items', self.item.pk])
            error = self.client.post(edit_mobile, {**fields, 'photo': invalid})
            self.assertTrue(error.context['form'].errors.get('photo'))
            self.assertEqual(Item.objects.get(pk=self.item.pk).photo.url, photo_url)

            outsider = get_user_model().objects.create_user('outside')
            self.client.force_login(outsider)
            self.assertEqual(self.client.get(photo_url).status_code, 403)
            self.client.force_login(self.user)
            self.client.post(edit, {**fields, 'photo-clear': 'on'})
            self.assertEqual(self.client.get(photo_url).status_code, 404)

    def test_existing_photo_can_be_shared_from_desktop_and_mobile(self):
        with TemporaryDirectory() as directory, override_settings(ITEM_CARD_MEDIA_ROOT=directory):
            self.item.photo.save('shared.png', png_upload('shared.png'))
            photo = self.item.photo
            edit = reverse('storage:edit-item', args=[self.empty_item.pk])
            fields = {'article': self.empty_item.article, 'category': self.category.pk, 'unit': self.unit.pk}
            self.assertContains(self.client.get(edit), f'data-photo-url="{photo.url}"')
            self.assertEqual(self.client.post(edit, {**fields, 'existing_photo': photo.name}).status_code, 302)
            self.empty_item.refresh_from_db()
            self.assertEqual(self.empty_item.photo.name, photo.name)

            mobile_add = reverse('mobile:directory-add', args=['items'])
            self.assertContains(self.client.get(mobile_add), f'value="{photo.name}"', count=1)
            wrong = self.client.post(mobile_add, {**fields, 'article': 'OTHER', 'existing_photo': 'item/unknown.png'})
            self.assertTrue(wrong.context['form'].errors.get('existing_photo'))
            result = self.client.post(mobile_add, {**fields, 'article': 'OTHER', 'existing_photo': photo.name})
            self.assertEqual(result.status_code, 302)
            self.assertEqual(Item.objects.get(article='OTHER').photo.name, photo.name)
            self.assertEqual(photo.storage.listdir('item')[1], [photo.name.split('/')[-1]])

            self.item.photo = ''
            self.item.save(update_fields=['photo'])
            shared = self.client.get(photo.url)
            self.assertEqual(shared.status_code, 200)
            shared.close()
