from datetime import date
from urllib.parse import quote_plus

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils.cache import has_vary_header

from .models import (
    Category, Company, Contract, Item, ItemInRelease, ItemInSupply,
    Manufacturer, Release, Storage, Supply, Unit,
)


class DesktopPaginationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_superuser('desktop-pagination')

    def setUp(self):
        self.client.force_login(self.user)

    def test_desktop_lists_use_the_requested_page_size(self):
        routes = (
            'storage', 'storage_with_contract', 'manufacturers', 'units',
            'categories', 'companies', 'items', 'contracts', 'supplies', 'staff', 'releases',
        )
        for route in routes:
            with self.subTest(route=route):
                url = reverse(f'storage:{route}')
                response = self.client.get(url, {'page_size': 7})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.context['paginator'].per_page, 7)
                self.assertContains(response, '<!doctype html>')
                self.assertTrue(has_vary_header(response, 'X-WMS-Table-Resize'))
                resized = self.client.get(url, {'page_size': 7}, headers={'X-WMS-Table-Resize': '1'})
                self.assertNotContains(resized, '<!doctype html>')
                self.assertContains(resized, 'data-page-size="7"')
                self.assertContains(resized, 'class="desktop-table-pagination"')
                self.assertTrue(has_vary_header(resized, 'X-WMS-Table-Resize'))

    def test_item_list_query_count_does_not_grow_with_the_page_size(self):
        category = Category.objects.create(name='Крепёж')
        unit = Unit.objects.create(name='шт.')
        manufacturer = Manufacturer.objects.create(name='Завод')
        Item.objects.bulk_create([
            Item(article=f'A-{number}', manufacturer=manufacturer, category=category, unit=unit)
            for number in range(30)
        ])
        url = reverse('storage:items')
        with CaptureQueriesContext(connection) as small:
            self.client.get(url, {'page_size': 5})
        with CaptureQueriesContext(connection) as large:
            response = self.client.get(url, {'page_size': 25})
        self.assertContains(response, 'data-row-id=', count=25)
        self.assertEqual(len(large), len(small))

    def test_page_size_is_bounded_and_defaults_are_retained(self):
        url = reverse('storage:manufacturers')
        for params, expected in (
            ({}, 10), ({'page_size': 'unknown'}, 10),
            ({'page_size': 0}, 1), ({'page_size': 500}, 50),
        ):
            with self.subTest(params=params):
                response = self.client.get(url, params)
                self.assertEqual(response.context['paginator'].per_page, expected)
        for route in ('storage:storage', 'mobile:stock'):
            with self.subTest(route=route):
                params = {'page_size': 2} if route.startswith('mobile:') else {}
                response = self.client.get(reverse(route), params)
                self.assertEqual(response.context['page_obj'].paginator.per_page, 15)

    def test_pagination_links_keep_the_page_size_and_encoded_filter(self):
        search = 'Завод & +'
        Manufacturer.objects.bulk_create(
            [Manufacturer(name=f'{search} {number}') for number in range(4)]
            + [Manufacturer(name='Другой производитель')]
        )
        response = self.client.get(reverse('storage:manufacturers'), {
            'text_filter': search, 'page_size': 1, 'page': 2,
        })
        self.assertEqual(response.context['page_obj'].paginator.count, 4)
        self.assertEqual(len(response.context['page_obj']), 1)
        self.assertContains(response, f'href="?page=2&amp;text_filter={quote_plus(search)}&amp;page_size=1"')
        self.assertContains(response, f'href="?page=3&amp;text_filter={quote_plus(search)}&amp;page_size=1"')

    def test_resize_request_keeps_the_new_item_highlight_in_the_session(self):
        session = self.client.session
        session['current_id'] = 42
        session.save()
        url = reverse('storage:items')
        self.client.get(url, {'page_size': 7}, headers={'X-WMS-Table-Resize': '1'})
        self.assertEqual(self.client.session['current_id'], 42)

        response = self.client.get(url)
        self.assertEqual(response.context['current_id'], 42)
        self.assertNotIn('current_id', self.client.session)

    def test_document_details_use_the_requested_page_size(self):
        category = Category.objects.create(name='Крепёж')
        unit = Unit.objects.create(name='шт.')
        contract = Contract.objects.create(short_number='А-01', date=date(2026, 1, 1))
        supply = Supply.objects.create(date=date(2026, 3, 10), contract=contract)
        release = Release.objects.create(
            date=date(2026, 3, 11), contract=contract, company=Company.objects.create(name='Монтаж'),
        )
        for article in ('A', 'B'):
            item = Item.objects.create(article=article, category=category, unit=unit)
            stock = Storage.objects.create(item=item, contract=contract, count=10)
            ItemInSupply.objects.create(supply=supply, item=item, count=10)
            ItemInRelease.objects.create(release=release, item=stock, count=2)

        for route, document in (('details-supply', supply), ('details-release', release)):
            with self.subTest(route=route):
                response = self.client.get(reverse(f'storage:{route}', args=[document.pk]), {
                    'page_size': 1, 'page': 2,
                })
                page = response.context['page_obj']
                self.assertEqual(page.number, 2)
                self.assertEqual(page.paginator.per_page, 1)
                self.assertEqual(len(page), 1)
                self.assertContains(response, 'href="?page=1&amp;page_size=1"')
                resized = self.client.get(reverse(f'storage:{route}', args=[document.pk]), {
                    'page_size': 1, 'page': 2,
                }, headers={'X-WMS-Table-Resize': '1'})
                self.assertNotContains(resized, '<!doctype html>')
                self.assertContains(resized, 'data-page-size="1"')
                self.assertContains(resized, 'href="?page=1&amp;page_size=1"')
