from datetime import date
from urllib.parse import parse_qs, urlencode, urlsplit

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse

from .models import (
    Category, Company, Contract, Item, ItemInRelease, ItemInSupply,
    Manufacturer, Release, Storage, Supply, Unit,
)


class DesktopNewRowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_superuser('desktop-creator')
        cls.category = Category.objects.create(name='Крепёж')
        cls.unit = Unit.objects.create(name='шт.')
        cls.contract = Contract.objects.create(short_number='А-01', date=date(2026, 1, 1))
        cls.company = Company.objects.create(name='Монтаж')

    def setUp(self):
        self.client.force_login(self.user)

    def assert_destination(self, response, route, obj, page, args=()):
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.redirect_chain), 1)
        destination, status = response.redirect_chain[0]
        self.assertEqual(status, 302)
        location = urlsplit(destination)
        self.assertEqual(location.path, reverse(f'storage:{route}', args=args))
        self.assertEqual(location.fragment, 'current-row')
        self.assertEqual(response.context['page_obj'].number, page)
        self.assertEqual(response.context['current_id'], obj.pk)
        self.assertIn(obj, response.context['page_obj'].object_list)
        self.assertContains(response, f'data-row-id="{obj.pk}" id="current-row"', count=1)
        self.assertNotIn('new_row=', response.context.get('pagination_query', ''))
        return parse_qs(location.query)

    def test_directory_create_reveals_row_on_filtered_page(self):
        Manufacturer.objects.bulk_create(
            Manufacturer(name=name) for name in ('A & Co', 'B & Co', 'Elsewhere')
        )
        response = self.client.post(reverse('storage:add-manufacturer'), {
            'name': 'Z & Co',
            'return_query': '?' + urlencode({'text_filter': '& Co', 'page_size': 2, 'page': 1}),
        }, follow=True)
        manufacturer = Manufacturer.objects.get(name='Z & Co')
        query = self.assert_destination(response, 'manufacturers', manufacturer, 2)
        self.assertEqual(query['text_filter'], ['& Co'])
        self.assertEqual(query['page_size'], ['2'])

    def test_directory_edit_reveals_row_on_its_new_filtered_page(self):
        manufacturer = Manufacturer.objects.create(name='A & Co')
        Manufacturer.objects.bulk_create([
            Manufacturer(name='B & Co'), Manufacturer(name='Elsewhere'),
        ])
        response = self.client.post(reverse('storage:edit-manufacturer', args=[manufacturer.pk]), {
            'name': 'Z & Co',
            'return_query': urlencode({'text_filter': '& Co', 'page_size': 1, 'page': 1}),
        }, follow=True)

        manufacturer.refresh_from_db()
        self.assertEqual(manufacturer.name, 'Z & Co')
        query = self.assert_destination(response, 'manufacturers', manufacturer, 2)
        self.assertEqual(query['text_filter'], ['& Co'])
        self.assertEqual(query['page_size'], ['1'])

    def test_supply_create_clears_only_filters_that_exclude_the_new_row(self):
        Supply.objects.create(date=date(2026, 4, 2), contract=self.contract)
        response = self.client.post(reverse('storage:add-supply'), {
            'date': '2026-04-01',
            'contract': self.contract.pk,
            'description': 'Новая поставка',
            'return_query': urlencode({
                'page_size': 1,
                'start_date': '2026-04-02',
                'end_date': '2026-04-03',
                'contract': self.contract.pk,
            }),
        }, follow=True)
        supply = Supply.objects.get(description='Новая поставка')
        query = self.assert_destination(response, 'supplies', supply, 2)
        self.assertEqual(query['contract'], [str(self.contract.pk)])
        self.assertEqual(query['end_date'], ['2026-04-03'])
        self.assertNotIn('start_date', query)

    def test_supply_edit_clears_only_filters_that_exclude_the_edited_row(self):
        supply = Supply.objects.create(date=date(2026, 4, 3), contract=self.contract)
        Supply.objects.create(date=date(2026, 4, 2), contract=self.contract)
        response = self.client.post(reverse('storage:edit-supply', args=[supply.pk]), {
            'date': '2026-04-01',
            'contract': self.contract.pk,
            'return_query': urlencode({
                'page_size': 1,
                'start_date': '2026-04-02',
                'end_date': '2026-04-03',
                'contract': self.contract.pk,
            }),
        }, follow=True)

        supply.refresh_from_db()
        self.assertEqual(supply.date, date(2026, 4, 1))
        query = self.assert_destination(response, 'supplies', supply, 2)
        self.assertEqual(query['contract'], [str(self.contract.pk)])
        self.assertEqual(query['end_date'], ['2026-04-03'])
        self.assertNotIn('start_date', query)

    def test_document_line_create_and_increment_reveal_the_same_row(self):
        worker = get_user_model().objects.create_user('desktop-warehouse')
        worker.user_permissions.add(*Permission.objects.filter(codename__in=[
            'add_iteminsupply', 'view_iteminsupply', 'add_iteminrelease', 'view_iteminrelease',
        ]))
        self.client.force_login(worker)
        supply = Supply.objects.create(date=date(2026, 4, 1), contract=self.contract)
        release = Release.objects.create(
            date=date(2026, 4, 1), contract=self.contract, company=self.company,
        )
        for article in ('A', 'B', 'Z'):
            item = Item.objects.create(article=article, category=self.category, unit=self.unit)
            stock = Storage.objects.create(item=item, contract=self.contract, count=10)
            if article != 'Z':
                ItemInSupply.objects.create(supply=supply, item=item, count=2)
                ItemInRelease.objects.create(release=release, item=stock, count=2)

        scenarios = (
            ('supply', supply, ItemInSupply, item, 14),
            ('release', release, ItemInRelease, stock, 10),
        )
        for name, document, model, choice, expected_stock in scenarios:
            with self.subTest(document=name):
                url = reverse(f'storage:add-item-in-{name}', args=[document.pk])
                first_row_id = None
                for expected_count in (2, 4):
                    response = self.client.post(url, {
                        'item': choice.pk, 'count': 2, 'return_query': 'page_size=1',
                    }, follow=True)
                    line = model.objects.get(**{name: document, 'item': choice})
                    self.assertEqual(line.count, expected_count)
                    self.assert_destination(response, f'details-{name}', line, 3, [document.pk])
                    if first_row_id is None:
                        first_row_id = line.pk
                    else:
                        self.assertEqual(line.pk, first_row_id)
                stock.refresh_from_db()
                self.assertEqual(stock.count, expected_stock)
