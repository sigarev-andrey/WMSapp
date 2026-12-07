from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


class DesktopMessagesTests(TestCase):
    def test_invalid_login_displays_inline_feedback(self):
        response = self.client.post(reverse('storage:login'), {
            'username': 'missing-user',
            'password': 'incorrect-password',
        })

        self.assertContains(response, 'class="desktop-message desktop-message-error"')
        self.assertContains(response, 'Неправильное имя пользователя или пароль')
        self.assertNotContains(response, 'class="alert ')

    def test_table_resize_leaves_inline_error_for_the_next_navigation(self):
        user = get_user_model().objects.create_superuser('desktop-messages')
        self.client.force_login(user)
        url = reverse('storage:categories')
        response = self.client.post(reverse('storage:add-category'), {'name': ''})
        self.assertRedirects(response, url, fetch_redirect_response=False)

        resized = self.client.get(url, headers={'X-WMS-Table-Resize': '1'})
        self.assertNotContains(resized, 'class="desktop-messages"')

        response = self.client.get(url)
        self.assertContains(response, 'class="desktop-message desktop-message-error"')
        self.assertNotContains(response, 'class="alert ')
