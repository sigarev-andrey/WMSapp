from django import template
from django.templatetags.static import static

register = template.Library()

# Bump this revision when releasing changed UI styles or scripts.
GUI_ASSET_VERSION = '2.0.6'


@register.simple_tag
def gui_static(path):
    url = static(path)
    separator = '&' if '?' in url else '?'
    return f'{url}{separator}v={GUI_ASSET_VERSION}'


@register.filter(name='has_group')
def has_group(user, group_name):
    return user.groups.filter(name=group_name).exists()
