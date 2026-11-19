"""요청을 받아 엔진·Agent를 부르고 결과를 돌려주는 곳.

엔진(backend/engine/)은 Django를 모른다. Django와 엔진을 잇는 일은 이 파일만 한다.
응답·로그에는 업로드 데이터 값, 원본 행, 원래 파일명을 넣지 않는다. 오류는 코드와 줄 번호만.
"""
import dataclasses
import json
import os
import shutil
import uuid

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST

from backend.agent import config as agent_config, run as agent_run, session as agent_session
from backend.engine import bc
from backend.engine.errors import EngineError
from backend.engine.pipeline import diagnose, last_month

from .cleanup import RUN_ID_PATTERN, delete_run
from .models import AppSetting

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
RAW_DATA_DIR = settings.BASE_DIR / "backend" / "data" / "raw"  # 공개 데이터 원본(git 무시, ZIP에는 넣음). BC카드 원본을 여기서 찾는다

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


def _pick_area_csv(area, biz_cd, run_dir, owner_csv=None):
    """(지역 파일 경로, 샘플 여부)를 고른다. 없으면 (None, False).

    순서: 샘플 → 허브 매쉬업(사장님 매출 마지막 달이 허브 기간 안일 때) → BC카드(메인 데이터, SH-016) → 허브.
    BC는 원본에서 그 동네·업종만 뽑아 실행 폴더에 쓴다.
    """
    if (area, biz_cd) == SAMPLE_AREA:
        return SAMPLE_AREA_CSV, True
    if owner_csv and HUB_AREA_CSV.exists() and area and biz_cd:
        owner_last, hub_last = last_month(owner_csv), last_month(HUB_AREA_CSV, area, biz_cd)
        if owner_last and hub_last and owner_last <= hub_last:
            return HUB_AREA_CSV, False
    bc_raw = bc.find_raw(RAW_DATA_DIR)
    if bc_raw and area and biz_cd:
        bc_csv = run_dir / "area_bc.csv"
        if bc.write_bc_area_csv(bc_raw, area, biz_cd, bc_csv):
            return bc_csv, False
        bc_csv.unlink()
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

    # 2) 실행 ID 폴더에 저장. 원래 파일명은 쓰지 않는다. 샘플도 복사해 두어 삭제 경로를 같게 한다.
    run_id, run_dir = new_run_dir()
    owner_csv = run_dir / "owner.csv"
    if upload is None:
        shutil.copyfile(SAMPLE_OWNER_CSV[sample], owner_csv)
    else:
        with open(owner_csv, "wb") as f:
            for chunk in upload.chunks():
                f.write(chunk)
    area_csv, is_sample = _pick_area_csv(area, biz_cd, run_dir, owner_csv)
    if area_csv is None:
        shutil.rmtree(run_dir, ignore_errors=True)
        return _error(AREA_DATA_NOT_READY)

    # 3) 엔진 호출
    try:
        result = diagnose(owner_csv, area_csv, area, biz_cd, kind, is_sample=is_sample)
    except EngineError as e:
        shutil.rmtree(run_dir, ignore_errors=True)  # 못 쓰는 파일은 바로 지운다
        return _error(e.code, line=e.line)

    remember_run(request, run_id)
    return JsonResponse({"run_id": run_id, "result": result.to_dict()})


# ── Agent 연결 (B의 backend/agent/ 입구 4개를 서버가 전달만 한다) ──
CONCERN_TYPE = "sales_drop"
NOT_YOUR_RUN = "NOT_YOUR_RUN"  # 이 세션이 만든 실행 ID가 아님
UNSUPPORTED = "UNSUPPORTED"  # 아직 지원하지 않는 요청(switch_source 등)


def _agent_config(sample_mode):
    """환경변수 + 운영자 설정. 둘 다 켜져 있을 때만 외부 AI를 쓴다(D8). 꺼지면 규칙 기반으로 끝까지 간다."""
    config = agent_config.from_env(os.environ, sample_mode=sample_mode)
    if not AppSetting.load().external_ai_enabled:
        config = dataclasses.replace(config, enabled=False)
    return config


def _save_session(run_dir, session, sample_mode):
    # 세션에는 슬롯 값만 있다(agent가 보장). 이 파일은 실행 폴더 안이라 끝내기 때 함께 지워진다.
    (run_dir / "session.json").write_text(
        json.dumps({"agent": session.to_dict(), "sample": sample_mode}, ensure_ascii=False), encoding="utf-8")


def _load_session(request):
    """(run_dir, session, sample_mode). 내 세션이 만든 실행 ID만 받는다. 아니면 (None, 오류 응답, None)."""
    run_id = request.POST.get("run_id", "")
    if not RUN_ID_PATTERN.match(run_id) or run_id not in request.session.get("run_ids", []):
        return None, _error(NOT_YOUR_RUN, status=404), None
    run_dir = settings.RUNS_DIR / run_id
    try:
        saved = json.loads((run_dir / "session.json").read_text(encoding="utf-8"))
        return run_dir, agent_session.AgentSession.from_dict(saved["agent"]), saved["sample"]
    except (OSError, ValueError, KeyError, TypeError):
        return None, _error(NOT_YOUR_RUN, status=404), None


def _owner_csv(request, run_dir, session):
    """사장님 매출 파일 경로. 업로드(owner_file) 또는 동봉 샘플(sample=normal|missing_apr). 필요 없으면 None, 오류면 응답."""
    sample = request.POST.get("sample", "").strip()
    upload = request.FILES.get("owner_file")
    owner_csv = run_dir / "owner.csv"
    if sample:
        if sample not in SAMPLE_OWNER_CSV:
            return _error(BAD_CHOICE)
        shutil.copyfile(SAMPLE_OWNER_CSV[sample], owner_csv)
    elif upload is not None:
        if not upload.name.lower().endswith(".csv"):
            return _error(NOT_CSV)
        if upload.size > MAX_OWNER_FILE_BYTES:
            return _error(FILE_TOO_LARGE)
        with open(owner_csv, "wb") as f:
            for chunk in upload.chunks():
                f.write(chunk)
    elif (session.hold_codes or session.slots.get("changes") in agent_run.CHANGE_HOLD
          or (session.plan and any(s["tool"] == "area_trend" for s in session.plan["steps"]))):
        return None  # 동네 흐름만 보기, 또는 되물음·가게 변화로 이미 보류가 난 경우: 파일을 읽기 전에 끝나므로 필요 없다
    elif not owner_csv.exists():
        return _error(NO_FILE)
    return owner_csv


def _run_agent(request, run_dir, session, sample_mode, call):
    """call(owner_csv, area_csv, is_sample, config)을 부르고 AgentResult를 JSON으로. ValueError(형식 오류)는 BAD_CHOICE."""
    owner_csv = _owner_csv(request, run_dir, session)
    if isinstance(owner_csv, JsonResponse):
        return owner_csv
    area, biz_cd = session.slots.get("area"), session.slots.get("biz_cd")
    area_csv, is_sample = _pick_area_csv(area, biz_cd, run_dir, owner_csv)
    if area_csv is None and area and biz_cd:  # 동네·업종이 비어 있으면(보류) agent가 파일을 읽기 전에 보류로 끝낸다
        return _error(AREA_DATA_NOT_READY)
    try:
        result = call(owner_csv, area_csv, is_sample, _agent_config(sample_mode))
    except ValueError:
        return _error(BAD_CHOICE)
    _save_session(run_dir, session, sample_mode)
    return JsonResponse({"run_id": run_dir.name, "result": result.to_dict()})


@require_POST
def api_agent_start(request):
    """진료 시작. sample=1이면 샘플 동네·업종을 선택지에 보여 준다. 첫 질문(step)을 돌려준다."""
    sample_mode = request.POST.get("sample", "") == "1"
    run_id, run_dir = new_run_dir()
    remember_run(request, run_id)
    session, step = agent_session.start(CONCERN_TYPE, _agent_config(sample_mode), run_id=run_id)
    _save_session(run_dir, session, sample_mode)
    return JsonResponse({"run_id": run_id, "step": step.to_dict()})


@require_POST
def api_agent_answer(request):
    """질문 하나에 답한다: question_id와 value(선택지) 또는 other_text(기타 입력) 중 하나."""
    run_dir, session, sample_mode = _load_session(request)
    if run_dir is None:
        return session
    value, other = request.POST.get("value"), request.POST.get("other_text")
    try:
        session, step = agent_session.answer(
            session, request.POST.get("question_id", ""), _agent_config(sample_mode), value=value, other_text=other)
    except ValueError:
        return _error(BAD_CHOICE)
    _save_session(run_dir, session, sample_mode)
    return JsonResponse({"run_id": run_dir.name, "step": step.to_dict()})


@require_POST
def api_agent_run(request):
    """계획 실행(진단). 매출 파일은 owner_file 업로드 또는 sample=normal|missing_apr. 동네 흐름만 보기는 파일이 필요 없다."""
    run_dir, session, sample_mode = _load_session(request)
    if run_dir is None:
        return session
    return _run_agent(request, run_dir, session, sample_mode,
                      lambda owner, area, is_sample, config: agent_session.run(session, owner, area, is_sample, config))


@require_POST
def api_agent_rerun(request):
    """보류 뒤 다시 하기: kind=reupload(새 파일로 진단부터) | reask(question_id를 다시 묻기). switch_source는 아직 없다."""
    run_dir, session, sample_mode = _load_session(request)
    if run_dir is None:
        return session
    kind = request.POST.get("kind", "")
    if kind == "switch_source":
        return _error(UNSUPPORTED)
    if kind == "reask":
        try:
            session, step = agent_session.rerun(
                session, {"kind": "reask", "question_id": request.POST.get("question_id", "")}, _agent_config(sample_mode))
        except ValueError:
            return _error(BAD_CHOICE)
        _save_session(run_dir, session, sample_mode)
        return JsonResponse({"run_id": run_dir.name, "step": step.to_dict()})
    if kind != "reupload":
        return _error(BAD_CHOICE)
    return _run_agent(request, run_dir, session, sample_mode,
                      lambda owner, area, is_sample, config: agent_session.rerun(
                          session, {"kind": "reupload"}, config, owner, area, is_sample))


@require_POST
def api_end(request):
    """'끝내기': 이 세션이 만든 실행 폴더를 모두 지우고 세션을 비운다.

    주소로 실행 ID를 받지 않는다. 세션에 적힌 ID만 지우므로 남의 실행은 지울 수 없다.
    """
    deleted = sum(delete_run(run_id) for run_id in request.session.get("run_ids", []))
    request.session.flush()
    return JsonResponse({"deleted_runs": deleted})
