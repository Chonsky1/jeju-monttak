"""주소 안내판. 주소마다 어떤 view가 처리할지 정한다."""
from django.contrib import admin
from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path("admin/", admin.site.urls),  # 운영자 설정(로그인 필요)
    path("api/diagnose", views.api_diagnose, name="api_diagnose"),
    path("api/agent/start", views.api_agent_start, name="api_agent_start"),
    path("api/agent/answer", views.api_agent_answer, name="api_agent_answer"),
    path("api/agent/run", views.api_agent_run, name="api_agent_run"),
    path("api/agent/rerun", views.api_agent_rerun, name="api_agent_rerun"),
    path("api/end", views.api_end, name="api_end"),
]
