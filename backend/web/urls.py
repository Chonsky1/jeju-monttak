"""주소 안내판. 주소마다 어떤 view가 처리할지 정한다."""
from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path("api/diagnose", views.api_diagnose, name="api_diagnose"),
    path("api/end", views.api_end, name="api_end"),
]
