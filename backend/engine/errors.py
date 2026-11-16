"""입력 오류 코드.

오류(파일을 못 읽음·형식이 틀림)는 비교를 멈춘다. 보류(읽었지만 비교하면 안 됨)와 다르다.
오류 메시지에는 파일명·데이터 값을 넣지 않는다. 줄 번호만 넣는다(반출·전송 경계).
사용자에게 보일 문구는 C가 코드별로 작성한다.
"""

ENCODING_UNKNOWN = "ENCODING_UNKNOWN"  # utf-8·cp949 모두로 읽지 못함
HEADER_MISMATCH = "HEADER_MISMATCH"  # 필요한 열이 없음
EMPTY_FILE = "EMPTY_FILE"  # 데이터 행이 없음
BAD_YM = "BAD_YM"  # 연월 형식이 틀림
BAD_AMOUNT = "BAD_AMOUNT"  # 금액이 숫자가 아님
DUPLICATE_MONTH = "DUPLICATE_MONTH"  # 같은 달이 두 번 나옴
MASHUP_SUBTOTAL_FOUND = "MASHUP_SUBTOTAL_FOUND"  # 매쉬업 분류 열에 '전체'류 값이 있음(중복 합산 위험)


class EngineError(Exception):
    """엔진 입력 오류. code와 (있으면) 줄 번호만 가진다."""

    def __init__(self, code, line=None):
        self.code = code
        self.line = line
        super().__init__(code if line is None else f"{code} (line {line})")
