from django.apps import AppConfig


class WebConfig(AppConfig):
    """backend/web/ 앱. 모델·마이그레이션은 이 앱 하나에만 둔다(SH-009)."""

    name = "backend.web"
    label = "web"
    verbose_name = "몬딱가게"
    default_auto_field = "django.db.models.BigAutoField"
