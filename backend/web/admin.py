"""관리자 화면(/admin). 운영자 계정으로 로그인해야 들어올 수 있다(install.bat이 만듦, FE-009)."""
from django.contrib import admin

from .models import AppSetting


@admin.register(AppSetting)
class AppSettingAdmin(admin.ModelAdmin):
    list_display = ("__str__", "delete_enabled", "external_ai_enabled", "updated_at")

    # 설정은 한 줄뿐이다. 새로 만들거나 지우지 못하게 하고 스위치만 바꾸게 한다.
    def has_add_permission(self, request):
        return not AppSetting.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False
