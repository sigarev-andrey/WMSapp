"""Disposable local UI preview. Never connects to the working database."""
import argparse
import os
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ['DJANGO_SETTINGS_MODULE'] = 'wms.test_settings'


class PreviewMiddleware:
    delay = 0

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        from django.http import HttpResponse

        if request.path == '/__checks/lockscreen/':
            return HttpResponse((ROOT / 'tools' / 'lockscreen_checks.html').read_text(encoding='utf-8'))
        if request.path == '/__checks/ping/':
            try:
                delay = min(50, max(0, float(request.GET.get('delay', 0))))
                status = int(request.GET.get('status', 200))
                if status not in (200, 400, 500):
                    raise ValueError('Unsupported preview status')
            except ValueError:
                return HttpResponse('Invalid preview parameters', status=400)
            time.sleep(delay)
            return HttpResponse('preview response', status=status)
        time.sleep(self.delay)
        return self.get_response(request)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--delay', type=float, default=0, help='Delay page requests for loading-screen review (seconds)')
    args = parser.parse_args()
    PreviewMiddleware.delay = min(30, max(0, args.delay))

    from django.conf import settings
    from django.core.management import call_command
    import django

    with tempfile.TemporaryDirectory(prefix='wms-preview-') as directory:
        settings.DATABASES['default']['NAME'] = str(Path(directory) / 'preview.sqlite3')
        settings.MIDDLEWARE = [__name__ + '.PreviewMiddleware', *settings.MIDDLEWARE]
        django.setup()
        call_command('migrate', run_syncdb=True, verbosity=0)

        from django.contrib.auth import get_user_model
        from django.db import connections
        from storage.models import Category, Company, Contract, Item, Manufacturer, Storage, Supply, Unit

        get_user_model().objects.create_superuser('demo', password='mobile-preview')
        category = Category.objects.create(name='Крепёж')
        unit = Unit.objects.create(name='шт.')
        manufacturer = Manufacturer.objects.create(name='Завод')
        item = Item.objects.create(article='M8', description='Болт оцинкованный', category=category, unit=unit, manufacturer=manufacturer)
        contract = Contract.objects.create(short_number='А-01', date='2026-01-01')
        Storage.objects.create(item=item, contract=contract, count=120)
        Company.objects.create(name='Монтаж')
        Supply.objects.create(date='2026-12-07', contract=contract, description='Демонстрационная поставка')
        print('Preview: http://127.0.0.1:8001/mobile/ - demo / mobile-preview', flush=True)
        print('Browser checks: http://127.0.0.1:8001/__checks/lockscreen/', flush=True)
        try:
            call_command('runserver', '127.0.0.1:8001', use_reloader=False)
        finally:
            connections.close_all()


if __name__ == '__main__':
    main()
