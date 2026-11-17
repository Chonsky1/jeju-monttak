"""작업 데이터 삭제 (D11, docs/00 16-4).

삭제 대상 중 서버가 맡는 것: 실행 ID 폴더(업로드 원본 포함), 업로드 임시 파일, 세션.
결과 png는 브라우저에서 만들어 서버에 저장하지 않는다. media·캐시는 아직 쓰지 않는다.
"""
import re
import shutil

from django.conf import settings
from django.db import DatabaseError

RUN_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")  # uuid4().hex 모양만 허용


def delete_run(run_id):
    """실행 ID 폴더 하나를 지운다. 모양이 이상한 ID(../ 등)는 건드리지 않는다. 지웠으면 True."""
    if not isinstance(run_id, str) or not RUN_ID_PATTERN.match(run_id):
        return False
    run_dir = settings.RUNS_DIR / run_id
    if not run_dir.is_dir():
        return False
    shutil.rmtree(run_dir)
    return True


def _empty_dir(path):
    """폴더 안을 비운다(폴더 자체는 남김). 지운 항목 수를 돌려준다."""
    if not path.is_dir():
        return 0
    count = 0
    for child in path.iterdir():
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()
        count += 1
    return count


def clear_all_work():
    """지난 실행이 남긴 작업 데이터를 전부 지운다. run.bat이 서버를 켜기 전에 부른다."""
    from django.contrib.sessions.models import Session

    runs = _empty_dir(settings.RUNS_DIR)
    tmp = _empty_dir(settings.FILE_UPLOAD_TEMP_DIR)
    try:
        sessions, _ = Session.objects.all().delete()
    except DatabaseError:  # migrate 전이라 세션 표가 없으면 지울 것도 없다
        sessions = 0
    return {"runs": runs, "upload_tmp": tmp, "sessions": sessions}
