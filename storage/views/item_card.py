from datetime import date
from pathlib import Path

from django import forms
from django.contrib.auth.decorators import permission_required
from django.core.paginator import Paginator
from django.db.models import F, Sum, Value
from django.db.models.functions import TruncMonth
from django.http import FileResponse, Http404, QueryDict
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe
from django.views.decorators.vary import vary_on_headers

from ..item_media import IMAGE_CONTENT_TYPES
from ..models import Item, ItemInRelease, ItemInSupply, Manufacturer, Storage
from .pagination import desktop_page_size


MOVEMENT_LABELS = {'supply': 'Поступление', 'release': 'Выдача'}
MOVEMENT_DOCUMENTS = {'supply': 'supplies', 'release': 'releases'}


class MovementFilters(forms.Form):
    start_date = forms.DateField(label='С даты', required=False, widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))
    end_date = forms.DateField(label='По дату', required=False, widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))
    movement = forms.ChoiceField(label='Операция', required=False)

    def __init__(self, data, kinds):
        super().__init__(data)
        self.fields['movement'].choices = [('', 'Все операции')] + [(kind, MOVEMENT_LABELS[kind]) for kind in kinds]

    def clean(self):
        data = super().clean()
        if data.get('start_date') and data.get('end_date') and data['start_date'] > data['end_date']:
            self.add_error('end_date', 'Конечная дата должна быть не раньше начальной.')
        return data


def can_view_movement(user, kind):
    return user.has_perms((f'storage.view_{kind}', f'storage.view_itemin{kind}'))


def permitted_movements(user, item_id):
    sources = {}
    if can_view_movement(user, 'supply'):
        sources['supply'] = ItemInSupply.objects.filter(item_id=item_id)
    if can_view_movement(user, 'release'):
        sources['release'] = ItemInRelease.objects.filter(item__item_id=item_id)
    return sources


def movement_rows(kind, lines):
    contract = f'{kind}__contract'
    stock_contract = 'item__contract' if kind == 'release' else contract
    fields = {
        'movement_date': F(f'{kind}__date'),
        'line_id': F('pk'),
        'movement_kind': Value(kind),
        'document_id': F(f'{kind}_id'),
        'contract_id_value': F(f'{contract}_id'),
        'contract_number': F(f'{contract}__short_number'),
        'stock_contract_id': F(f'{stock_contract}_id'),
        'stock_contract_number': F(f'{stock_contract}__short_number'),
        'quantity': F('count'),
    }
    return lines.order_by().annotate(**fields).values(*fields)


def movement_chart(sources, page_number):
    periods = {}
    for kind, lines in sources.items():
        buckets = (lines.order_by().annotate(month=TruncMonth(f'{kind}__date'))
                   .values('month').annotate(total=Sum('count')))
        for entry in buckets:
            month = entry['month']
            index = month.year * 12 + month.month - 1
            periods.setdefault(index, {})[kind] = entry['total']
    if not periods:
        return None

    scale = max(max(totals.values()) for totals in periods.values()) or 1
    page = Paginator(range(max(periods), min(periods) - 1, -1), 12).get_page(page_number)
    ticks = []
    for index in reversed(page.object_list):
        year, month = divmod(index, 12)
        totals = periods.get(index, {})
        series = []
        for kind, label in MOVEMENT_LABELS.items():
            count = totals.get(kind, 0) if kind in sources else None
            series.append({'kind': kind, 'label': label, 'count': count,
                           'height': round(100 * (count or 0) / scale, 4)})
        ticks.append({'month': date(year, month + 1, 1), 'series': series})
    page.object_list = ticks
    return page


def card_origin(request, mobile):
    source = request.GET.get('source')
    document_id = request.GET.get('document', '')
    document_kind = MOVEMENT_DOCUMENTS.get(source)
    saved = QueryDict(request.GET.get('return_query', ''))
    params = QueryDict(mutable=True)
    origin = QueryDict(mutable=True)
    if (document_kind and document_id.isascii() and document_id.isdecimal()
            and len(document_id) <= 19 and can_view_movement(request.user, source)):
        section = document_kind
        origin['source'] = source
        origin['document'] = document_id
        fields = ('page',) if mobile else ('page', 'page_size')
        if mobile:
            path = reverse('mobile:document-detail', args=[document_kind, document_id])
        else:
            path = reverse(f'storage:details-{source}', args=[document_id])
    else:
        from_stock = source in ('stock', 'contract_stock') and request.user.has_perm('storage.view_storage')
        section = 'stock' if from_stock else 'menu'
        if from_stock:
            origin['source'] = source
        fields = ('category', 'page', 'contract')
        if mobile:
            search = saved.get('q') or saved.get('text_filter')
            if search:
                params['q'] = search
            if source == 'contract_stock' and from_stock:
                params['mode'] = 'contracts'
            path = reverse('mobile:stock') if from_stock else reverse('mobile:directory', args=['items'])
        else:
            fields += ('text_filter', 'page_size')
            name = 'storage_with_contract' if source == 'contract_stock' else 'storage'
            path = reverse(f'storage:{name if from_stock else "items"}')

    for key in fields:
        if key in saved:
            params[key] = saved[key]
    if params:
        origin['return_query'] = params.urlencode()
    return path + ('?' + params.urlencode() if params else ''), origin, section


def card_movements(request, item, query, mobile):
    sources = permitted_movements(request.user, item.pk)
    filters = MovementFilters(request.GET, sources)
    chart = request.GET.get('view') == 'chart'
    query = query.copy()
    if mobile or 'document' in query:
        query['section'] = 'movements'
    context = {'can_view_movements': bool(sources), 'movement_filters': filters, 'chart_view': chart}
    for key in filters.fields:
        if request.GET.get(key):
            query[key] = request.GET[key]
    page_size = 15 if mobile else desktop_page_size(request)
    table_query = query.copy()
    if not mobile and 'page_size' in request.GET:
        table_query['page_size'] = page_size
    context['table_query'] = table_query.urlencode()
    chart_query = query.copy()
    chart_query['view'] = 'chart'
    context['chart_query'] = chart_query.urlencode()

    if not sources or not filters.is_valid():
        return context

    data = filters.cleaned_data
    if data['movement']:
        selected = data['movement']
        sources = {selected: sources[selected]}
    for kind, lines in sources.items():
        if data['start_date']:
            lines = lines.filter(**{f'{kind}__date__gte': data['start_date']})
        if data['end_date']:
            lines = lines.filter(**{f'{kind}__date__lte': data['end_date']})
        sources[kind] = lines

    if chart:
        context['movement_chart'] = movement_chart(sources, request.GET.get('page'))
        return context

    first, *rest = [movement_rows(kind, lines) for kind, lines in sources.items()]
    rows = first.union(*rest, all=True) if rest else first
    rows = rows.order_by('-movement_date', 'movement_kind', '-document_id', '-line_id')
    page = Paginator(rows, page_size).get_page(request.GET.get('page'))
    for row in page:
        kind = row['movement_kind']
        document_id = row['document_id']
        row['operation'] = MOVEMENT_LABELS[kind]
        if mobile:
            row['document_url'] = reverse('mobile:document-detail', args=[MOVEMENT_DOCUMENTS[kind], document_id])
        else:
            row['document_url'] = reverse(f'storage:details-{kind}', args=[document_id])
    context['movement_page'] = page
    context['movement_pages'] = range(max(1, page.number - 3), min(page.paginator.num_pages, page.number + 3) + 1)
    return context


@require_safe
@permission_required('storage.view_item', raise_exception=True)
@vary_on_headers('X-WMS-Table-Resize')
def item_card(request, pk, mobile=False):
    item = get_object_or_404(Item.objects.select_related('manufacturer', 'category', 'unit'), pk=pk)
    back_url, origin, section = card_origin(request, mobile)
    if not mobile and request.headers.get('X-WMS-Table-Resize') == '1':
        context = card_movements(request, item, origin, mobile=False)
        return render(request, 'includes/item_card_movement_table.html', {'item': item, **context})

    movements_open = not mobile or request.GET.get('section') == 'movements'
    context = {
        'item': item,
        'title': item.description or item.article,
        'back_url': back_url,
        'source': origin.get('source', ''),
        'origin_document': origin.get('document', ''),
        'return_query': origin.get('return_query', ''),
        'section': section,
        'mobile_card': mobile,
        'movements_open': movements_open,
    }
    if request.user.has_perm('storage.view_storage') and (not mobile or not movements_open):
        context['stock_total'] = Storage.objects.filter(item_id=pk).aggregate(total=Sum('count', default=0))['total']
    if mobile:
        movement_query = origin.copy()
        for key in ('view', 'start_date', 'end_date', 'movement', 'page'):
            if key in request.GET:
                movement_query[key] = request.GET[key]
        context['overview_query'] = movement_query.urlencode()
        movement_query['section'] = 'movements'
        context['movement_query'] = movement_query.urlencode()
    if movements_open:
        context.update(card_movements(request, item, origin, mobile))
    template = 'mobile/item_card.html' if mobile else 'item_card.html'
    return render(request, template, context)


@require_safe
@never_cache
@permission_required('storage.view_item', raise_exception=True)
def item_card_image(request, name):
    directory, _, _ = name.partition('/')
    content_type = IMAGE_CONTENT_TYPES.get(Path(name).suffix.lower())
    if not content_type or directory not in ('item', 'manufacturer'):
        raise Http404
    model, attribute = (Item, 'photo') if directory == 'item' else (Manufacturer, 'logo')
    record = model.objects.filter(**{attribute: name}).only(attribute).first()
    if record is None:
        raise Http404
    try:
        image = getattr(record, attribute).open('rb')
    except FileNotFoundError as error:
        raise Http404 from error
    response = FileResponse(image, content_type=content_type)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response
