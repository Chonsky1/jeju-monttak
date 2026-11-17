"""운영자 설정(AppSetting)과 admin 테스트 (D7·D8). 실행: `python manage.py test backend.tests`"""
import os
import unittest

if "DJANGO_SETTINGS_MODULE" not in os.environ:
    raise unittest.SkipTest("Django 테스트는 `python manage.py test backend.tests`로 실행")

from django.contrib.auth.models import User
from django.test import TestCase

from backend.web.models import AppSetting

CHANGE_URL = "/admin/web/appsetting/1/change/"


class AppSettingTest(TestCase):
    def test_defaults_are_on(self):
        s = AppSetting.load()
        self.assertTrue(s.delete_enabled)
        self.assertTrue(s.external_ai_enabled)

    def test_always_one_row(self):
        AppSetting.load()
        AppSetting(external_ai_enabled=False).save()  # 새로 만들어도 pk=1을 덮어쓴다
        self.assertEqual(AppSetting.objects.count(), 1)
        self.assertFalse(AppSetting.load().external_ai_enabled)


class AppSettingAdminTest(TestCase):
    def setUp(self):
        AppSetting.load()
        self.operator = User.objects.create_superuser("operator", password="pw-for-test-only")

    def test_anonymous_cannot_open(self):
        response = self.client.get(CHANGE_URL)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response["Location"])

    def test_operator_turns_off_external_ai(self):
        self.client.force_login(self.operator)
        self.assertEqual(self.client.get(CHANGE_URL).status_code, 200)
        # 체크박스는 체크된 것만 전송된다: delete_enabled만 보내면 external_ai_enabled는 꺼짐
        self.client.post(CHANGE_URL, {"delete_enabled": "on"})
        s = AppSetting.load()
        self.assertTrue(s.delete_enabled)
        self.assertFalse(s.external_ai_enabled)

    def test_operator_cannot_add_or_delete(self):
        self.client.force_login(self.operator)
        self.assertEqual(self.client.get("/admin/web/appsetting/add/").status_code, 403)
        self.assertEqual(self.client.get("/admin/web/appsetting/1/delete/").status_code, 403)
        self.assertEqual(AppSetting.objects.count(), 1)
