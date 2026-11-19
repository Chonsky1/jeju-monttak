"""AgentConfig: 외부 AI 스위치·키·모델·타임아웃·호출 상한.

web이 환경변수(.env)를 읽어 from_env()로 만든 뒤 session 함수에 넘긴다. agent는 환경변수를 직접 읽지 않는다.
미정 값(모델명·타임아웃·상한·변수 이름)은 이 파일 한 곳에만 둔다(BE-008, BE-011, R19).
"""

from dataclasses import dataclass
from typing import Callable, Optional

DEFAULT_PROVIDER = "gemini"
DEFAULT_TIMEOUT_SEC = 3.0  # 11/20 사용자 결정: 다음 버튼 지연을 줄이려 5→3초. BE-011: 11/17 실측(gemini-3.1-flash-lite, 실데이터 흐름 155건) 중앙 1.5초·상위 5% 2.3~4.1초·최대 8.6초 → 약 99% 포함
DEFAULT_MAX_CALLS = 8  # 질문 최대 6 + 계획 1 + 여유 1, 팀 확인 필요


@dataclass(frozen=True)
class AgentConfig:
    enabled: bool = True  # SH-008: 기본 켜짐, 운영자가 끔
    api_key: str = ""
    provider: str = DEFAULT_PROVIDER
    model: str = ""
    timeout_sec: float = DEFAULT_TIMEOUT_SEC
    max_calls: int = DEFAULT_MAX_CALLS
    sample_mode: bool = False  # 샘플 동네·업종(sample_only)을 선택지에 보여 줄지. 시연용, web이 정한다
    adapter: Optional[Callable] = None  # 테스트에서 가짜 어댑터를 끼울 때만 쓴다

    @property
    def ai_on(self):
        """외부 AI를 쓸 수 있는 설정인지. 꺼짐·키 없음·모델 없음이면 False."""
        return self.enabled and (self.adapter is not None or bool(self.api_key and self.model))


def _flag(text, default):
    if text is None or text.strip() == "":
        return default
    return text.strip().lower() in ("1", "true", "yes", "on")


def _number(text, default, kind):
    try:
        value = kind(text)
    except (TypeError, ValueError):
        return default
    return value if value > 0 else default


def from_env(env, sample_mode=False):
    """환경변수 mapping(os.environ 등)에서 AgentConfig를 만든다. 틀린 값은 기본값으로 둔다."""
    return AgentConfig(
        enabled=_flag(env.get("EXTERNAL_AI_ENABLED"), True),
        api_key=(env.get("EXTERNAL_AI_API_KEY") or "").strip(),
        provider=(env.get("EXTERNAL_AI_PROVIDER") or DEFAULT_PROVIDER).strip().lower(),
        model=(env.get("EXTERNAL_AI_MODEL") or "").strip(),
        timeout_sec=_number(env.get("EXTERNAL_AI_TIMEOUT_SEC"), DEFAULT_TIMEOUT_SEC, float),
        max_calls=_number(env.get("EXTERNAL_AI_MAX_CALLS"), DEFAULT_MAX_CALLS, int),
        sample_mode=sample_mode,
    )
