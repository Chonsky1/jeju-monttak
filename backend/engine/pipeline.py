"""diagnose(): 진단 한 번을 처음부터 끝까지 잇는다. web·agent는 이 함수만 부른다.

E1 읽기 → E4 정리 → E5 비교·보류 → E6 반출 검사.
허브 매쉬업 원본 연결(E2·E3·E7)은 아직 없다. 지금은 월 합계로 된 지역 파일을 받는다.
"""

from .compare import compare
from .csv_io import read_csv_rows
from .export_check import export_check
from .normalize import normalize_area_series, normalize_owner

OWNER_COLUMNS = ("ym", "amount")
AREA_COLUMNS = ("ym", "area", "biz_cd", "amount", "source")

LIMIT_SAMPLE = "샘플 기능 검증 데이터입니다."


def diagnose(owner_csv_path, area_csv_path, area, biz_cd, owner_amount_kind, *, is_sample):
    """사장님 CSV와 지역 파일로 비교 결과(ComparisonResult)를 만든다.

    owner_amount_kind: 'card'(카드 매출) 또는 'total'(총매출). agent가 되물음으로 받는다.
    is_sample: 샘플 데이터면 True. 결과 limits에 "샘플 기능 검증"을 붙인다(AGENTS.md 4절).
    입력 파일이 이상하면 errors.EngineError를 낸다.
    """
    owner_rows = read_csv_rows(owner_csv_path, OWNER_COLUMNS)
    area_rows = read_csv_rows(area_csv_path, AREA_COLUMNS)

    my_series = normalize_owner(owner_rows)
    area_series = normalize_area_series(area_rows, area, biz_cd)

    result = compare(my_series, area_series, owner_amount_kind)

    if is_sample:
        result.limits.insert(0, LIMIT_SAMPLE)

    if area_series:
        source_name = next(
            row["source"].strip()
            for _, row in area_rows
            if row["area"].strip() == area and row["biz_cd"].strip() == biz_cd
        )
        months = sorted(area_series)
        result.sources.append({"name": source_name, "period": f"{months[0]}~{months[-1]}", "unit": "원"})

    return export_check(result)
