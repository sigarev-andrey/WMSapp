from django import template
from django.http import QueryDict
from django.templatetags.static import static
from django.urls import reverse

register = template.Library()

# Bump this revision when releasing changed UI styles or scripts.
GUI_ASSET_VERSION = '2.0.13'


@register.simple_tag
def gui_static(path):
    url = static(path)
    separator = '&' if '?' in url else '?'
    return f'{url}{separator}v={GUI_ASSET_VERSION}'


@register.simple_tag(takes_context=True)
def item_card_link(context, item_id, source='items', mobile=False, document_id=None):
    name = 'mobile:item-detail' if mobile else 'storage:details-item'
    path = reverse(name, args=[item_id])
    params = QueryDict(mutable=True)
    if source != 'items':
        params['source'] = source
    if document_id is not None:
        params['document'] = document_id
        params['section'] = 'movements'
    request = context['request']
    if request.GET:
        params['return_query'] = request.GET.urlencode()
    return f'{path}?{params.urlencode()}' if params else path


@register.filter(name='has_group')
def has_group(user, group_name):
    return user.groups.filter(name=group_name).exists()
