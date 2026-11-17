"""python manage.py clear_work — 지난 실행의 작업 데이터를 지운다.

run.bat이 서버를 켜기 직전에 부른다(docs/00 16-3 "시작할 때 이전 실행의 임시 데이터를 먼저 지운다").
화면에는 지운 개수만 찍는다. 파일 이름·내용은 찍지 않는다.
"""
from django.core.management.base import BaseCommand

from backend.web.cleanup import clear_all_work


class Command(BaseCommand):
    help = "지난 실행의 작업 데이터(실행 폴더·업로드 임시 파일·세션)를 지운다"

    def handle(self, *args, **options):
        n = clear_all_work()
        self.stdout.write(f"작업 데이터 삭제: 실행 폴더 {n['runs']}개, 임시 파일 {n['upload_tmp']}개, 세션 {n['sessions']}개")
