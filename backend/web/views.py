"""요청을 받아 엔진·Agent를 부르고 결과를 돌려주는 곳.

엔진(backend/engine/)은 Django를 모른다. Django와 엔진을 잇는 일은 이 파일만 한다.
응답·로그에는 업로드 데이터 값, 원본 행, 원래 파일명을 넣지 않는다. 오류는 코드와 줄 번호만.
"""
import shutil
import uuid

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST

from backend.engine.errors import EngineError
from backend.engine.pipeline import diagnose

from .cleanup import delete_run

# ── web 입력 오류 코드 (사용자 문구는 C가 코드별로 작성) ──
NO_FILE = "NO_FILE"  # 매출 파일을 올리지 않음
NOT_CSV = "NOT_CSV"  # 확장자가 .csv가 아님
FILE_TOO_LARGE = "FILE_TOO_LARGE"  # MAX_OWNER_FILE_BYTES 초과
BAD_CHOICE = "BAD_CHOICE"  # 동네·업종·매출 종류가 비었거나 허용 값이 아님
AREA_DATA_NOT_READY = "AREA_DATA_NOT_READY"  # 그 동네·업종의 지역 파일이 아직 없음

MAX_OWNER_FILE_BYTES = 1024 * 1024  # 월 매출 CSV는 수십 줄이라 1MB면 충분
OWNER_AMOUNT_KINDS = ("card", "total")
MAX_CHOICE_LEN = 50

# 지역 월 합계 파일 (engine E3 형식)
SAMPLE_AREA = ("샘플동", "S00000")
SAMPLE_AREA_CSV = settings.BASE_DIR / "backend" / "data" / "sample_area_series.csv"
HUB_AREA_CSV = settings.BASE_DIR / "backend" / "data" / "hub_area_series.csv"  # BE-002 결정 후 생성

# "샘플로 먼저 해 보기": 파일 없이 sample 값만 보내면 동봉 샘플 매출 파일을 쓴다(심사·시연용)
SAMPLE_OWNER_CSV = {
    "normal": settings.BASE_DIR / "backend" / "data" / "sample_owner_normal.csv",
    "missing_apr": settings.BASE_DIR / "backend" / "data" / "sample_owner_missing_apr.csv",
}


@ensure_csrf_cookie
def index(request):
    """첫 화면. 템플릿은 frontend/templates/index.html (C 담당).

    csrftoken 쿠키를 함께 준다. 화면 JS는 fetch POST 때 이 값을 X-CSRFToken 헤더에 넣는다.
    """
    return render(request, "index.html")


def _error(code, status=400, run_id=None, line=None):
    return JsonResponse({"run_id": run_id, "error": {"code": code, "line": line}}, status=status)


def _pick_area_csv(area, biz_cd):
    """(지역 파일 경로, 샘플 여부)를 고른다. 없으면 (None, False)."""
    if (area, biz_cd) == SAMPLE_AREA:
        return SAMPLE_AREA_CSV, True
    if HUB_AREA_CSV.exists():
        return HUB_AREA_CSV, False
    return None, False


def new_run_dir():
    """실행 ID와 그 폴더를 만든다. 작업 데이터는 이 폴더에만 둔다(D11)."""
    run_id = uuid.uuid4().hex
    run_dir = settings.RUNS_DIR / run_id
    run_dir.mkdir(parents=True)
    return run_id, run_dir


def remember_run(request, run_id):
    """세션에는 실행 ID만 둔다. '끝내기'에서 이 목록의 폴더를 지운다."""
    run_ids = request.session.get("run_ids", [])
    run_ids.append(run_id)
    request.session["run_ids"] = run_ids


@require_POST
def api_diagnose(request):
    """사장님 매출 CSV를 받아 진단하고 비교 결과(docs/02 §2)를 JSON으로 돌려준다.

    sample=normal|missing_apr를 보내면 파일 없이 동봉 샘플로 진단한다. 동네·업종은 샘플로 고정한다.
    """
    # 1) 입력 검사
    sample = request.POST.get("sample", "").strip()
    upload = None
    if sample:
        if sample not in SAMPLE_OWNER_CSV:
            return _error(BAD_CHOICE)
        area, biz_cd = SAMPLE_AREA
    else:
        upload = request.FILES.get("owner_file")
        if upload is None:
            return _error(NO_FILE)
        if not upload.name.lower().endswith(".csv"):
            return _error(NOT_CSV)
        if upload.size > MAX_OWNER_FILE_BYTES:
            return _error(FILE_TOO_LARGE)
        area = request.POST.get("area", "").strip()
        biz_cd = request.POST.get("biz_cd", "").strip()

    kind = request.POST.get("owner_amount_kind", "").strip() or ("card" if sample else "")
    if not area or not biz_cd or len(area) > MAX_CHOICE_LEN or len(biz_cd) > MAX_CHOICE_LEN:
        return _error(BAD_CHOICE)
    if kind not in OWNER_AMOUNT_KINDS:
        return _error(BAD_CHOICE)

    area_csv, is_sample = _pick_area_csv(area, biz_cd)
    if area_csv is None:
        return _error(AREA_DATA_NOT_READY)

    # 2) 실행 ID 폴더에 저장. 원래 파일명은 쓰지 않는다. 샘플도 복사해 두어 삭제 경로를 같게 한다.
    run_id, run_dir = new_run_dir()
    owner_csv = run_dir / "owner.csv"
    if upload is None:
        shutil.copyfile(SAMPLE_OWNER_CSV[sample], owner_csv)
    else:
        with open(owner_csv, "wb") as f:
            for chunk in upload.chunks():
                f.write(chunk)

    # 3) 엔진 호출
    try:
        result = diagnose(owner_csv, area_csv, area, biz_cd, kind, is_sample=is_sample)
    except EngineError as e:
        shutil.rmtree(run_dir, ignore_errors=True)  # 못 쓰는 파일은 바로 지운다
        return _error(e.code, line=e.line)

    remember_run(request, run_id)
    return JsonResponse({"run_id": run_id, "result": result.to_dict()})


@require_POST
def api_end(request):
    """'끝내기': 이 세션이 만든 실행 폴더를 모두 지우고 세션을 비운다.

    주소로 실행 ID를 받지 않는다. 세션에 적힌 ID만 지우므로 남의 실행은 지울 수 없다.
    """
    deleted = sum(delete_run(run_id) for run_id in request.session.get("run_ids", []))
    request.session.flush()
    return JsonResponse({"deleted_runs": deleted})
