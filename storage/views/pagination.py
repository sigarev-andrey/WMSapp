from contextlib import closing
from copy import copy

from django.core.exceptions import TooManyFieldsSent, ValidationError
from django.http import QueryDict
from django.utils.cache import patch_vary_headers


def desktop_page_size(request, default=15, minimum=1, maximum=50):
    try:
        page_size = int(request.GET.get('page_size', ''))
    except ValueError:
        return default
    return max(minimum, min(page_size, maximum))


class DesktopPaginationMixin:
    paginate_by = 10
    page_kwarg = 'page'
    min_page_size = 1
    max_page_size = 50
    reveal_filter_fields = ()

    def get_paginate_by(self, queryset):
        return desktop_page_size(self.request, self.paginate_by, self.min_page_size, self.max_page_size)

    def render_to_response(self, context, **response_kwargs):
        response = super().render_to_response(context, **response_kwargs)
        patch_vary_headers(response, ('X-WMS-Table-Resize',))
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        try:
            row_id = int(self.request.GET.get('new_row', ''))
        except ValueError:
            row_id = None
        if row_id and row_id > 0:
            context['current_id'] = row_id

        if context.get('is_paginated'):
            page = context['page_obj']
            query = self.request.GET.copy()
            query.pop(self.page_kwarg, None)
            query.pop('new_row', None)
            if 'page_size' in query:
                query['page_size'] = page.paginator.per_page
            context['pagination_query'] = query.urlencode()
            context['pagination_pages'] = range(
                max(1, page.number - 3), min(page.paginator.num_pages, page.number + 3) + 1
            )
        return context

    def get_pagination_queryset(self):
        return self.get_queryset()

    @classmethod
    def new_row_url(cls, request, url, row_id, *, document=None):
        # Reuse the destination's sort, filters and page size without mutating the POST request.
        view = cls()
        view.setup(copy(request))
        view.object = document
        if not view.has_permission():
            return url

        try:
            previous = QueryDict(request.POST.get('return_query', '').lstrip('?'))
        except TooManyFieldsSent:
            previous = QueryDict()
        query = QueryDict(mutable=True)
        if 'page_size' in previous:
            query['page_size'] = previous['page_size']
        view.request.GET = query

        for field in view.reveal_filter_fields:
            value = previous.get(field)
            if not value:
                continue
            query[field] = value
            try:
                includes_row = view.get_pagination_queryset().filter(pk=row_id).exists()
            except (OverflowError, TypeError, ValueError, ValidationError):
                includes_row = False
            if not includes_row:
                query.pop(field, None)

        queryset = view.get_pagination_queryset()
        page_size = view.get_paginate_by(queryset)
        with closing(queryset.values_list('pk', flat=True).iterator()) as row_ids:
            position = next((index for index, pk in enumerate(row_ids) if pk == row_id), None)
        if position is None:
            return url

        if 'page_size' in query:
            query['page_size'] = page_size
        query[view.page_kwarg] = position // page_size + 1
        query['new_row'] = row_id
        return f'{url}?{query.urlencode()}#current-row'


class RevealCreatedRowMixin:
    def get_success_url(self):
        return self.destination_view.new_row_url(
            self.request, super().get_success_url(), self.object.pk,
        )
