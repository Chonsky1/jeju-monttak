"""E7. 허브 매쉬업 원본 → 동네·업종 월 합계 CSV (개발용 명령, 센터 실행 경로 아님).

실행 (레포 루트에서):
    python -m backend.engine.prepare_hub --biz I56111 --area "제주시 연동" --area "제주시 애월읍" \
        --out backend/data/hub_area_series.csv

- 입력: --raw-dir 안의 매쉬업 원본 전부 (기본 backend/data/raw/, git 무시 폴더)
- 출력: sample_area_series.csv와 같은 열. user_type은 "전체"(모든 이용자 구분의 합)
- 화면에는 동네별 달 개수·빠진 달만 쓴다. 금액·원본 행은 쓰지 않는다.
- 업종·동네는 팀이 정한다 (BE-002). 후보는 설계_기능명세.md 3부.
"""

import argparse
import csv
import sys
from decimal import Decimal
from pathlib import Path

from .mashup import SOURCE, build_area_series

DEFAULT_RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"
RAW_PATTERN = "*매쉬업결과_*.csv"
OUT_COLUMNS = ("ym", "area", "biz_cd", "biz_nm", "user_type", "amount", "source")
USER_TYPE_ALL = "전체"


def _month_range(first, last):
    months = []
    year, month = int(first[:4]), int(first[4:])
    while f"{year:04d}{month:02d}" <= last:
        months.append(f"{year:04d}{month:02d}")
        month += 1
        if month == 13:
            year, month = year + 1, 1
    return months


def _amount_text(value):
    if value is None:
        return ""  # 결측은 빈 칸 그대로
    if value == value.to_integral_value():
        return str(value.quantize(Decimal(1)))
    return str(value)


def write_area_csv(series_by_area, out_path):
    """E3 결과를 월 합계 CSV로 쓴다. 엑셀에서 한글이 깨지지 않게 utf-8(BOM)으로 쓴다."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(OUT_COLUMNS)
        for series in series_by_area.values():
            for ym in sorted(series.months):
                writer.writerow(
                    (ym, series.area, series.biz_cd, series.biz_nm, USER_TYPE_ALL,
                     _amount_text(series.months[ym]), SOURCE)
                )


def summarize(series_by_area):
    """동네별 달 개수·빠진 달·빈 금액 달. 금액은 넣지 않는다."""
    lines = []
    all_months = sorted({ym for s in series_by_area.values() for ym in s.months})
    for s in series_by_area.values():
        if not s.months:
            lines.append(f"{s.area}: 데이터 없음 (동네 이름·업종코드를 확인하세요)")
            continue
        missing = [m for m in _month_range(all_months[0], all_months[-1]) if m not in s.months]
        blank = [m for m, v in s.months.items() if v is None]
        lines.append(
            f"{s.area}: {len(s.months)}개월 ({min(s.months)}~{max(s.months)}), "
            f"빠진 달 {missing or '없음'}, 빈 금액 달 {blank or '없음'}"
        )
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(description="허브 매쉬업 → 동네·업종 월 합계 CSV")
    parser.add_argument("--biz", required=True, help="업종코드 (예: I56111)")
    parser.add_argument("--area", required=True, action="append", help='"시도명 읍면동명" (여러 번 가능)')
    parser.add_argument("--out", required=True, help="출력 CSV 경로")
    parser.add_argument("--raw-dir", default=str(DEFAULT_RAW_DIR), help="매쉬업 원본 폴더")
    args = parser.parse_args(argv)

    paths = sorted(Path(args.raw_dir).glob(RAW_PATTERN))
    if not paths:
        sys.stderr.write("매쉬업 원본 파일이 없습니다. --raw-dir을 확인하세요.\n")
        return 1

    series = build_area_series(paths, args.biz, args.area)
    write_area_csv(series, args.out)
    # 요약만 쓴다(금액·원본 행 없음).
    sys.stdout.write(f"원본 {len(paths)}개 → {args.out}\n")
    for line in summarize(series):
        sys.stdout.write(line + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
