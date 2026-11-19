"""진단 입구. web·agent는 이 파일의 함수만 부른다.

- diagnose(): 내 가게 vs 동네. E1 읽기 → E4 정리 → E5 비교·보류 → E6 반출 검사.
- area_trend(): 사장님 자료 없이 동네·업종 흐름만. E1 → E4 → E5(trend) → E6.
지역 파일은 월 합계 형식(engine E3, prepare_hub 결과 또는 샘플)이다.
"""

from . import biz_map
from .compare import compare, trend
from .csv_io import read_csv_rows
from .errors import EngineError
from .export_check import export_check
from .normalize import normalize_area_series, normalize_owner

OWNER_COLUMNS = ("ym", "amount")
AREA_COLUMNS = ("ym", "area", "biz_cd", "amount", "source")

LIMIT_SAMPLE = "샘플 기능 검증 데이터입니다."

# 출처 코드(지역 파일 source 열) → 화면에 보일 이름. 화면은 sources[].name을 그대로 보여 준다(docs/02 §2).
SOURCE_LABELS = {
    "sample": "샘플 동네 데이터",
    "hub_mashup": "제주데이터허브 매쉬업",
    "bc_card": "제주관광빅데이터플랫폼 「제주 권역별 카드 소비」",  # 11/19 C 결정(SH-019)
}


def _add_sample_and_source(result, area_rows, area_series, area, biz_cd, is_sample):
    """샘플 표시와 출처(지역 데이터 이름·기간)를 결과에 붙인다."""
    if is_sample:
        result.limits.insert(0, LIMIT_SAMPLE)

    if area_series:
        source_code = next(
            row["source"].strip()
            for _, row in area_rows
            if row["area"].strip() == area and row["biz_cd"].strip() == biz_cd
        )
        months = sorted(area_series)
        # name은 화면용 이름, source는 코드(카드 저장 R7 판정 등 코드가 쓰는 값)
        result.sources.append({
            "name": SOURCE_LABELS.get(source_code, source_code),
            "source": source_code,
            "period": f"{months[0]}~{months[-1]}",
            "unit": "원",
        })
        if source_code == "bc_card":
            bc = biz_map.bc_of(biz_cd)
            guess = " 업종 대응은 공식 목록에 없어 추정한 것입니다." if not bc["confirmed"] else ""
            result.limits.append(f"동네 자료는 BC카드 큰 분류 「{bc['bc_nm']}」 전체 합계입니다(세부 업종 구분 없음).{guess}")
        elif source_code == "hub_mashup":
            result.limits.append(f"동네 자료는 제주데이터허브 매쉬업의 같은 동네·업종 카드 이용액이며, {months[-1][:4]}년 {int(months[-1][4:])}월까지만 있습니다.")


def last_month(csv_path, area=None, biz_cd=None):
    """파일의 마지막 연월. area·biz_cd를 주면 지역 파일에서 그 동네·업종만 본다. 없거나 읽을 수 없으면 None.

    web이 지역 자료를 고를 때 쓴다(사장님 기간이 허브 매쉬업 기간 안이면 허브). 읽기 오류는 진단 단계에서 다시 알린다.
    """
    try:
        if area is None:
            series = normalize_owner(read_csv_rows(csv_path, OWNER_COLUMNS))
        else:
            series = normalize_area_series(read_csv_rows(csv_path, AREA_COLUMNS), area, biz_cd)
    except EngineError:
        return None
    return max(series) if series else None


def diagnose(owner_csv_path, area_csv_path, area, biz_cd, owner_amount_kind, *, is_sample, span=3):
    """사장님 CSV와 지역 파일로 비교 결과(ComparisonResult)를 만든다.

    owner_amount_kind: 'card'(카드 매출) 또는 'total'(총매출). agent가 되물음으로 받는다.
    span: 비교 기간(3·6·12개월). 최근 span개월 합 vs 그 전 span개월 합.
    is_sample: 샘플 데이터면 True. 결과 limits에 "샘플 기능 검증"을 붙인다(AGENTS.md 4절).
    입력 파일이 이상하면 errors.EngineError를 낸다.
    """
    owner_rows = read_csv_rows(owner_csv_path, OWNER_COLUMNS)
    area_rows = read_csv_rows(area_csv_path, AREA_COLUMNS)

    my_series = normalize_owner(owner_rows)
    area_series = normalize_area_series(area_rows, area, biz_cd)

    result = compare(my_series, area_series, owner_amount_kind, span)
    _add_sample_and_source(result, area_rows, area_series, area, biz_cd, is_sample)
    return export_check(result)


def area_trend(area_csv_path, area, biz_cd, *, is_sample, span=3):
    """사장님 자료 없이 동네·업종 흐름(최근 span개월 합 vs 직전 span개월 합)을 낸다.

    결과는 diagnose()와 같은 ComparisonResult 모양이다.
    status는 reference_only(계산됨) 또는 hold, my_change_pct·gap_pp는 항상 None.
    동네·업종이 파일에 없으면 hold(INSUFFICIENT_COMMON_MONTHS). 파일이 이상하면 EngineError.
    """
    area_rows = read_csv_rows(area_csv_path, AREA_COLUMNS)
    area_series = normalize_area_series(area_rows, area, biz_cd)

    result = trend(area_series, span)
    _add_sample_and_source(result, area_rows, area_series, area, biz_cd, is_sample)
    return export_check(result)
