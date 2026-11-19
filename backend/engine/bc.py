"""BC카드 외부 공개 데이터(제주관광빅데이터플랫폼 「제주 권역별 카드 소비」) → 동네·업종 월 합계 CSV.

- 원본: `BC카드 개인_업종별 데이터_*.csv` (UTF-8 BOM, 열 7개). 센터 담당자가 받아 `backend/data/raw/`에 둔다(데이터 활용 명세 12절).
- 업종: 사장님 세세분류(biz_cd)를 BC 큰 분류 5개 중 하나로 바꿔 그 분류의 합계를 쓴다(업종 대응표 biz_map, BE-020).
- 합계: 같은 동네·큰 분류·월의 행을 관광객 구분(도민·내국인 관광객·외국인 관광객)까지 모두 더한다(팀 결정 11/19).
- 출력 열은 sample_area_series.csv와 같은 E3 형식이다. biz_cd 열에는 사장님 업종코드를 그대로 써서 pipeline이 그대로 읽게 한다.
- 원본 행은 출력하지 않는다. 금액 칸이 비거나 숫자가 아니면 그 달을 빈 칸(알 수 없음)으로 둔다(0으로 채우지 않음).
"""

import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path

from . import biz_map
from .prepare_hub import OUT_COLUMNS, USER_TYPE_ALL, _amount_text

SOURCE = "bc_card"
RAW_PATTERN = "BC카드*업종별*.csv"


def find_raw(raw_dir):
    """raw_dir에서 BC 원본 하나를 찾는다. 여러 개면 이름순 마지막(기간이 가장 긴 최신본), 없으면 None."""
    found = sorted(Path(raw_dir).glob(RAW_PATTERN))
    return found[-1] if found else None


def build_bc_series(bc_path, area, biz_cd):
    """{ym: Decimal 또는 None}. 동네("제주시 연동")·업종이 BC에 없으면 빈 dict."""
    bc = biz_map.bc_of(biz_cd)
    if bc is None or " " not in area:
        return {}
    city, dong = area.split(" ", 1)
    months = {}
    with open(bc_path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            # 지역명은 "제주시 동지역"처럼 시로 시작한다. 제주시·서귀포시에 같은 동 이름이 있어 시까지 맞춘다.
            if row["읍면동명"].strip() != dong or not row["지역명"].startswith(city) or row["업종명"].strip() != bc["bc_nm"]:
                continue
            ym = row["기준연월"].strip()
            if ym in months and months[ym] is None:
                continue
            try:
                amount = Decimal(row["소비금액(원)"].replace(",", "").strip())
            except InvalidOperation:
                months[ym] = None
                continue
            months[ym] = months.get(ym, Decimal(0)) + amount
    return months


def write_bc_area_csv(bc_path, area, biz_cd, out_path):
    """BC 원본에서 동네·업종 하나의 월 합계 CSV를 쓴다. 쓴 달 수를 돌려준다(0이면 그 동네·업종이 BC에 없음)."""
    months = build_bc_series(bc_path, area, biz_cd)
    with open(out_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(OUT_COLUMNS)
        for ym in sorted(months):
            writer.writerow((ym, area, biz_cd, "", USER_TYPE_ALL, _amount_text(months[ym]), SOURCE))
    return len(months)
