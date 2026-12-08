from os.path import abspath
from pathlib import Path
from uuid import uuid4

from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.storage import FileSystemStorage
from django.db import models
from django.urls import reverse


IMAGE_EXTENSIONS = {'JPEG': '.jpg', 'PNG': '.png', 'WEBP': '.webp'}
IMAGE_CONTENT_TYPES = {'.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp'}


class ItemCardStorage(FileSystemStorage):
    @property
    def base_location(self):
        return getattr(settings, 'ITEM_CARD_MEDIA_ROOT', Path(settings.BASE_DIR).parent / 'wms-item-card-media')

    @property
    def location(self):
        return abspath(self.base_location)

    def url(self, name):
        return reverse('storage:item-card-image', kwargs={'name': name})


def item_card_image_path(instance, filename):
    return f'{instance._meta.model_name}/{uuid4().hex}{Path(filename).suffix.lower()}'


class ItemCardImageUpload(forms.ImageField):
    widget = forms.ClearableFileInput(attrs={'accept': ','.join(IMAGE_CONTENT_TYPES.values())})

    def to_python(self, data):
        if getattr(data, 'size', 0) > 10 * 1024 * 1024:
            raise ValidationError('Размер изображения должен быть не больше 10 МБ.')
        image = super().to_python(data)
        if image is None:
            return None

        extension = IMAGE_EXTENSIONS.get(image.image.format)
        if extension is None:
            raise ValidationError('Загрузите изображение в формате JPEG, PNG или WebP.')
        if image.image.width * image.image.height > 20_000_000:
            raise ValidationError('Разрешение изображения должно быть не больше 20 мегапикселей.')
        image.name = Path(image.name).stem + extension
        return image


class ExistingPhotoSelect(forms.Select):
    template_name = 'includes/existing_photo_select.html'

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        if value:
            option['attrs']['data-photo-url'] = reverse('storage:item-card-image', kwargs={'name': value})
        return option


class ItemCardImageField(models.ImageField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault('storage', ItemCardStorage())
        kwargs.setdefault('upload_to', item_card_image_path)
        super().__init__(*args, **kwargs)

    def formfield(self, **kwargs):
        kwargs.setdefault('form_class', ItemCardImageUpload)
        return super().formfield(**kwargs)
