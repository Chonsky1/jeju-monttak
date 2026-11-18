"""업종 대응표(BE-020): 허브 매쉬업 세세분류 ↔ 성별 카드 업종명 ↔ BC카드 큰 분류.

표는 같은 폴더의 biz_map.json(코드·이름만). engine·agent 어디서나 이 함수들로 읽는다.
- 이름 대조는 공백·쉼표·'?'를 지운 뒤 한다. 성별 카드에는 쉼표가 빠진 이름
  ("피자 햄버거 …")과 글자가 깨진 이름("기타음?식료품…")이 있다.
- BC용 코드(bc_cd)는 팀이 정한 코드다(KSIC 앞자리 + 000). 실제 KSIC 세세분류 코드와 겹치지 않는다.
- 근거는 제주관광빅데이터플랫폼 BC카드 소비 데이터의 "업종 분류 기준"(biz_map.json _about).
  공식 포함 목록에 이름이 있으면 confirmed true, 없어서 추정한 줄은 false다.

점검 (개발용, 레포 루트에서). 원본 파일의 업종 이름이 표와 맞는지 개수·이름만 보여 준다:
    python -m backend.engine.biz_map --hub <매쉬업 csv> ... --gender <성별 카드 csv> --bc <BC카드 csv>
"""

import argparse
import json
import re
import sys
from functools import lru_cache
from pathlib import Path

from .csv_io import iter_csv_rows

TABLE_PATH = Path(__file__).resolve().parent / "biz_map.json"
_DROP = re.compile(r"[\s,?]")


def norm_name(text):
    """이름 대조용: 공백·쉼표·'?'를 지운다."""
    return _DROP.sub("", text or "")


@lru_cache(maxsize=None)
def _table():
    with open(TABLE_PATH, encoding="utf-8") as f:
        return json.load(f)


def entries():
    """세세분류 업종 목록 [{biz_cd, biz_nm, hub_major, bc_cd, basis, confirmed, note?}] (바꾸지 말 것)."""
    return _table()["biz"]


def bc_categories():
    """BC 큰 분류 목록 [{bc_cd, bc_nm}]."""
    return _table()["bc"]


def by_code(biz_cd):
    return next((e for e in entries() if e["biz_cd"] == biz_cd), None)


def code_of_name(name):
    """허브·성별 카드 업종명 → 세세분류 코드. 없으면 None."""
    key = norm_name(name)
    return next((e["biz_cd"] for e in entries() if norm_name(e["biz_nm"]) == key), None)


def bc_of(biz_cd):
    """세세분류 코드 → {bc_cd, bc_nm, confirmed}. 대응 없음(basis none)·모르는 코드는 None."""
    e = by_code(biz_cd)
    if e is None or e["bc_cd"] is None:
        return None
    bc = next(c for c in bc_categories() if c["bc_cd"] == e["bc_cd"])
    return {"bc_cd": bc["bc_cd"], "bc_nm": bc["bc_nm"], "confirmed": e["confirmed"]}


def bc_code_of_name(bc_nm):
    """BC카드 업종명 → BC용 코드. 없으면 None(BC 변환기용)."""
    key = norm_name(bc_nm)
    return next((c["bc_cd"] for c in bc_categories() if norm_name(c["bc_nm"]) == key), None)


def members(bc_cd):
    """BC 큰 분류에 대응시킨 세세분류 코드 목록."""
    return [e["biz_cd"] for e in entries() if e["bc_cd"] == bc_cd]


def _distinct(paths, columns):
    """원본 파일들에서 열 값 조합의 종류만 모은다(행 내용은 남기지 않음)."""
    seen = set()
    for path in paths:
        for _, row in iter_csv_rows(path, columns):
            seen.add(tuple((row.get(c) or "").strip() for c in columns))
    return seen


def check(hub_paths=(), gender_path=None, bc_path=None):
    """원본 업종 이름과 표를 대조해 요약 줄 목록을 돌려준다(개수·업종 이름만)."""
    lines = []
    if hub_paths:
        hub = _distinct(hub_paths, ("업종코드", "업종명", "업종명 대분류"))
        codes = {c for c, _, _ in hub}
        missing = sorted(codes - {e["biz_cd"] for e in entries()})
        diff = sorted({
            c for c, n, m in hub
            if by_code(c) and (norm_name(n) != norm_name(by_code(c)["biz_nm"]) or m != by_code(c)["hub_major"])
        })
        lines.append(f"허브: 업종 {len(codes)}개, 표에 없음 {missing or '없음'}, 이름·대분류 다름 {diff or '없음'}")
    if gender_path:
        names = {n for (n,) in _distinct([gender_path], ("biz_nm",))}
        unmatched = sorted(n for n in names if code_of_name(n) is None)
        lines.append(f"성별 카드: 업종명 {len(names)}개, 대응 안 됨 {unmatched or '없음'}")
    if bc_path:
        names = {n for (n,) in _distinct([bc_path], ("업종명",))}
        unmatched = sorted(n for n in names if bc_code_of_name(n) is None)
        lines.append(f"BC카드: 업종명 {len(names)}개, 대응 안 됨 {unmatched or '없음'}")
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(description="업종 대응표와 원본 업종 이름 대조")
    parser.add_argument("--hub", action="append", default=[], help="허브 매쉬업 CSV (여러 번 가능)")
    parser.add_argument("--gender", help="허브 업종별 성별 카드 CSV")
    parser.add_argument("--bc", help="BC카드 개인_업종별 CSV")
    args = parser.parse_args(argv)
    for line in check(args.hub, args.gender, args.bc):
        sys.stdout.write(line + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
