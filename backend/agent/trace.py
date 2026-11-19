"""G10. 실행 기록. 단계·id·코드만 남긴다.

슬롯 값 외의 사용자 입력, 숫자 결과, 파일명, 외부 AI 요청·응답 원문은 남기지 않는다(반출 거절 사유 차단).
그래서 허용한 키만 받고, 값도 짧은 코드·불리언·작은 정수만 받는다.
"""

ALLOWED_KEYS = {
    "question_id", "plan_id", "made_by", "validated", "violations", "tool", "status",
    "codes", "task", "provider", "ok", "sec", "fail", "fallback", "blocked", "skipped_reason",
    "agent_hold_reasons", "change", "source",
}


def _is_code(value):
    if value is None or isinstance(value, bool):
        return True
    if isinstance(value, (int, float)):
        return True
    if isinstance(value, str):
        return len(value) <= 40 and all(ch.isalnum() or ch in "_.-" for ch in value)
    if isinstance(value, (list, tuple)):
        return all(_is_code(v) for v in value)
    return False


def add(session, step, **codes):
    """session.trace에 한 줄 추가. 허용하지 않은 키나 코드가 아닌 값이면 ValueError."""
    for key, value in codes.items():
        if key not in ALLOWED_KEYS:
            raise ValueError(f"trace에 쓸 수 없는 키: {key}")
        if not _is_code(value):
            raise ValueError(f"trace 값은 코드만: {key}")
    entry = {"step": step}
    entry.update({k: list(v) if isinstance(v, tuple) else v for k, v in codes.items()})
    session.trace.append(entry)
