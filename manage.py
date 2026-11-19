"""Django 관리 명령 입구. 레포 루트에서 `python manage.py <명령>`으로 실행한다.

예: python manage.py runserver (개발용), python manage.py test backend.tests
"""
import os
import sys


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.web.settings")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
