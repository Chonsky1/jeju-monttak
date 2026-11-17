"""G9. 외부 AI 호출. 외부 LLM은 이 파일의 ask_llm() 한 곳에서만 부른다(docs/00 16절).

순서: 꺼짐·상한 확인 → request.build → guard.check_outgoing → 어댑터 → JSON 파싱 → dict 또는 None.
실패(타임아웃·HTTP 오류·JSON 아님·차단)는 모두 None. 재시도 0회. 호출부가 규칙 기반으로 간다(D8).
이전 대화 기록은 보내지 않는다. 매번 현재 슬롯만 담은 독립 요청이다.
"""

import json
import time
import urllib.error
import urllib.request

from . import guard, request, slots, trace

SCHEMA_FILE = {"clarify": "schemas/clarify.schema.json", "plan": "schemas/plan.schema.json"}

# Gemini generateContent 주소. docs/08 외부 주소 등록부에 올릴 대상(BE-008 확정 때 C와 함께 반영).
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def reduced_schema(schema):
    """Gemini responseSchema용 축약본: type·enum·required·properties·items만 남긴다. 전체 검사는 로컬에서 한다."""
    if isinstance(schema, dict):
        out = {}
        for key in ("type", "enum", "required"):
            if key in schema:
                out[key] = schema[key]
        if "properties" in schema:
            out["properties"] = {k: reduced_schema(v) for k, v in schema["properties"].items()}
        if "items" in schema:
            out["items"] = reduced_schema(schema["items"])
        return out
    return schema


def gemini_adapter(prompt, req_json, schema, config):
    """Gemini 호출. 응답 첫 후보의 텍스트를 돌려준다. 실패하면 예외를 그대로 올린다(ask_llm이 잡음)."""
    payload = {
        "systemInstruction": {"parts": [{"text": prompt}]},
        "contents": [{"role": "user", "parts": [{"text": req_json}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseSchema": schema,
            "temperature": 0,
        },
    }
    req = urllib.request.Request(
        GEMINI_URL.format(model=config.model),
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": config.api_key},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=config.timeout_sec) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    return body["candidates"][0]["content"]["parts"][0]["text"]


# 예비 어댑터(OpenAI 또는 Claude 중 1개)는 BE-008 결정 뒤 같은 모양으로 추가한다.
ADAPTERS = {"gemini": gemini_adapter}


def _fail_code(exc):
    if isinstance(exc, urllib.error.HTTPError):
        return f"http_{exc.code}"
    if isinstance(exc, (TimeoutError, urllib.error.URLError)):
        return "timeout_or_network"
    if isinstance(exc, (ValueError, KeyError, IndexError, TypeError)):
        return "bad_response"
    return "error"


def ask_llm(task, session, config):
    """외부 AI에 task('clarify'·'plan')를 묻는다. 쓸 수 있는 dict 또는 None."""
    if not config.ai_on:
        return None
    if session.llm_calls >= config.max_calls:
        trace.add(session, "llm", task=task, ok=False, fail="max_calls", fallback=True)
        return None
    adapter = config.adapter or ADAPTERS.get(config.provider)
    if adapter is None:
        trace.add(session, "llm", task=task, ok=False, fail="no_adapter", fallback=True)
        return None

    req = request.build(session, task)
    prompt = slots.load_text(f"prompts/{task}.txt")
    body = guard.compose(prompt, req)
    try:
        guard.check_outgoing(req, body, prompt)
    except guard.OutgoingBlocked as blocked:
        trace.add(session, "llm", task=task, ok=False, blocked=blocked.item, fallback=True)
        return None

    session.llm_calls += 1
    started = time.monotonic()
    try:
        text = adapter(prompt, req.to_json(), reduced_schema(slots.load(SCHEMA_FILE[task])), config)
        answer = json.loads(text)
        if not isinstance(answer, dict):
            raise ValueError("not an object")
    except Exception as exc:  # 어떤 실패든 규칙 기반으로 간다
        sec = round(time.monotonic() - started, 2)
        trace.add(session, "llm", task=task, provider=config.provider, ok=False, sec=sec,
                  fail=_fail_code(exc), fallback=True)
        return None
    sec = round(time.monotonic() - started, 2)
    trace.add(session, "llm", task=task, provider=config.provider, ok=True, sec=sec)
    return answer
