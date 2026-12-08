from django.contrib.auth.mixins import PermissionRequiredMixin
from django.views.generic import ListView, DetailView, CreateView, UpdateView, DeleteView
from .pagination import DesktopPaginationMixin, RevealSavedRowMixin
from ..forms import ReleaseForm, ItemInReleaseForm, FilterForm
from .data_processing import clean_filters
from django.shortcuts import redirect, get_object_or_404
from django.db.models import F
from django.urls import reverse_lazy, reverse
from django.contrib import messages
from django.core.paginator import Paginator
from ..models import Release, ItemInRelease, Item, Storage, Contract
from ..logic import ReleaseService


class ReleaseListView(PermissionRequiredMixin, DesktopPaginationMixin, ListView):
    permission_required = 'storage.view_release'
    model = Release
    template_name = 'releases.html'
    context_object_name = 'releases'

    def get_queryset(self):
        supplies = Release.objects.order_by('-date', 'pk')
        filters = {
            'name__icontains': self.request.GET.get('text_filter')
        }
        filters = clean_filters(filters)
        if filters:
            supplies = supplies.filter(**filters)
        return supplies
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        html_queries = {
            'text_filter': self.request.GET.get('text_filter')
        }
        html_queries = clean_filters(html_queries)
        context['filter_form'] = FilterForm(initial=html_queries)
        context['filters'] = html_queries
        return context
    

class ReleaseDetailView(PermissionRequiredMixin, DesktopPaginationMixin, DetailView):
    permission_required = 'storage.view_iteminrelease'
    model = Release
    template_name = 'details_release.html'
    context_object_name = 'release'

    def get_pagination_queryset(self):
        return self.object.iteminrelease_set.select_related('item').order_by('item', 'pk')

    def get_context_data(self, **kwargs):
        items_list = self.get_pagination_queryset()
        paginator = Paginator(items_list, self.get_paginate_by(items_list))
        page_obj = paginator.get_page(self.request.GET.get(self.page_kwarg, 1))
        return super().get_context_data(
            items=page_obj,
            page_obj=page_obj,
            is_paginated=page_obj.has_other_pages(),
            paginator=paginator,
            **kwargs,
        )


class ReleaseCreateView(PermissionRequiredMixin, RevealSavedRowMixin, CreateView):
    destination_view = ReleaseListView
    permission_required = 'storage.add_release'
    model = Release
    form_class = ReleaseForm
    template_name = 'add_release.html'
    success_url = reverse_lazy('storage:releases')

    def form_invalid(self, form):
        messages.error(self.request, form.errors.as_data())
        return redirect('storage:releases')


class ReleaseUpdateView(PermissionRequiredMixin, RevealSavedRowMixin, UpdateView):
    destination_view = ReleaseListView
    permission_required = 'storage.edit_release'
    model = Release
    form_class = ReleaseForm
    template_name = 'edit_release.html'
    success_url = reverse_lazy('storage:releases')

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, 'ВВыдача успешно изменена')
        return response

    def form_invalid(self, form):
        messages.error(self.request, form.errors.as_data())
        return redirect('release')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['id'] = self.object.id
        return context
    

class ReleaseDeleteView(PermissionRequiredMixin, DeleteView):
    permission_required = 'storage.delete_release'
    model = Release
    template_name = 'delete.html'
    success_url = reverse_lazy('storage:releases')

    def post(self, request, *args, **kwargs):
        try:
            return self.delete(request, *args, **kwargs)
        except Exception as e:
            messages.error(self.request, e.args[0])
        return redirect(self.success_url)


class ItemInReleaseCreateView(PermissionRequiredMixin, CreateView):
    permission_required = 'storage.add_iteminrelease'
    model = ItemInRelease
    form_class = ItemInReleaseForm
    template_name = 'add_item_in_release.html'
    
    def form_valid(self, form):
        release = get_object_or_404(Release, pk=self.kwargs['pk'])
        item = form.cleaned_data['item']
        count = form.cleaned_data['count']

        form.instance.release = release

        try:
            line = ReleaseService.add_item(release, item, count)
        except Exception as e:
            messages.error(self.request, f'Ошибка: {e}')
            return redirect('storage:details-release', pk=release.pk)

        url = reverse('storage:details-release', kwargs={'pk': release.pk})
        return redirect(ReleaseDetailView.new_row_url(self.request, url, line.pk, document=release))
    
    def get_success_url(self):
        return reverse('storage:details-release', kwargs={'pk': self.object.release.pk})

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['release_pk'] = self.kwargs['pk']
        return context


class ItemInReleaseDeleteView(PermissionRequiredMixin, DeleteView):
    permission_required = 'storage.delete_iteminrelease'
    model = ItemInRelease
    template_name = 'delete.html'
    
    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        release_pk = self.object.release.pk
        
        try:
            # use service layer
            ReleaseService.delete_item(self.object)
            messages.success(self.request, 'Позиция удалёна из выдачи')
        except Exception as e:
            messages.error(self.request, f'Ошибка: {e}')
        
        return redirect('storage:details-release', pk=release_pk)
