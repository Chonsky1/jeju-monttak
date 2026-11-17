"""waitress가 서버를 켤 때 쓰는 입구. 예: waitress-serve --host=127.0.0.1 --port=8000 backend.web.wsgi:application"""
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.web.settings")

application = get_wsgi_application()
