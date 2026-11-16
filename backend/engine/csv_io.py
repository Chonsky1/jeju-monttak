"""E1. CSV 읽기 (backend/engine/설계_기능명세.md).

- utf-8(BOM 포함)로 먼저 읽고, 디코딩 오류가 나면 cp949로 읽는다.
  (순서가 반대면 utf-8 파일이 cp949로 오류 없이 깨진 채 읽힐 수 있다.)
- 필요한 열이 없으면 멈춘다. 열이 더 있는 것은 허용한다.
- 행 내용을 print·로그로 남기지 않는다(원본 행 출력 금지).
"""

import csv
import io

from .errors import EMPTY_FILE, ENCODING_UNKNOWN, HEADER_MISMATCH, EngineError

ENCODINGS = ("utf-8-sig", "cp949")


def _decode(raw):
    for encoding in ENCODINGS:
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise EngineError(ENCODING_UNKNOWN)


def iter_csv_rows(path, required_columns):
    """CSV를 한 줄씩 (줄 번호, {열 이름: 문자열})로 돌려준다. 큰 파일(허브 매쉬업)용.

    줄 번호는 헤더를 1번 줄로 센 파일 기준 번호다(오류 안내용).
    데이터 행이 하나도 없어도 오류를 내지 않는다(빈 파일 검사는 read_csv_rows).
    """
    with open(path, "rb") as f:
        text = _decode(f.read())

    reader = csv.DictReader(io.StringIO(text, newline=""))
    header = [name.strip() for name in (reader.fieldnames or [])]
    missing = [col for col in required_columns if col not in header]
    if missing:
        raise EngineError(HEADER_MISMATCH, line=1)
    reader.fieldnames = header

    for row in reader:
        # 완전히 빈 줄은 건너뛴다(엑셀 저장 시 끝에 생기는 빈 줄).
        if all((value or "").strip() == "" for value in row.values()):
            continue
        yield reader.line_num, row


def read_csv_rows(path, required_columns):
    """CSV 전체를 (줄 번호, {열 이름: 문자열}) 목록으로 돌려준다. 작은 파일(사장님 CSV)용."""
    rows = list(iter_csv_rows(path, required_columns))
    if not rows:
        raise EngineError(EMPTY_FILE)
    return rows
