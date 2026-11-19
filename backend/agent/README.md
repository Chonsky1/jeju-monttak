# backend/agent/ — Agent (담당: B)

고민을 질문으로 바꾸고, 분석 계획을 세우고, 외부 AI에 보내는 요청을 지키는 부분입니다. Django를 import하지 않는 순수 Python으로 작성합니다. 외부 LLM 호출은 이 폴더의 `ask_llm()` 한 곳에서만 합니다(docs/00 16절).

## Agent 흐름

| 단계 | 내용 |
|---|---|
| 1 | 고민 입력 받기 |
| 2 | 되물음: 고민을 지역·업종·기간 같은 질문으로 구체화 |
| 3 | 데이터 선택 |
| 4 | 분석 계획: 등록된 도구를 조건 분기로 엮음 |
| 5 | 계획 검증: 등록되지 않은 도구, 허용되지 않은 순서를 막음 |
| 6 | `backend/engine/` 호출 → 비교 결과 받기 |
| 7 | 보류이면 고칠 방법 안내 → 고친 뒤 재실행 |
| 8 | 결과를 근거·한계가 붙은 문장으로 정리 |

## 되물음·계획 형식 (BE-006 초안, 11/16)

LLM은 **고르기만** 합니다. 다음에 물을 질문을 목록에서 고르고, 계획을 정해진 4개 중에서 고릅니다. 숫자 계산과 갈래 선택은 코드가 합니다. 외부 AI가 없으면 같은 파일의 규칙대로 똑같은 모양으로 동작합니다.

### 파일 지도

| 파일 | 내용 | 누가 읽나 |
|---|---|---|
| `schemas/slots.json` | 되물음으로 채울 빈칸 5개(동네·업종·목적·매출 종류·가게 변화)와 묻지 않는 것 | agent, C(화면) |
| `schemas/clarify.schema.json` | 되물음 응답 모양 (다음 질문 id 고르기) | agent, 외부 AI |
| `schemas/plan.schema.json` | 분석 계획 모양 (도구·갈래·이유) | agent, 외부 AI |
| `fallback/questions.json` | 질문 6개(선택지 버튼 + 기타 입력), 보류 사유별 다시 할 일 | agent, C(화면 문구) |
| `fallback/supplement.json` | 데이터 보강(SH-017): 보류 코드 × 빠진 쪽별 보강 후보 순서·문구, 재판정 상한 `max_reruns`, 최종 보류 문장, 자료 변경 한계 문장 | agent, C(화면 문구) |
| `fallback/tools.json` | 계획이 부를 수 있는 도구 7개와 담당(A·B) | agent, A |
| `fallback/plans.json` | 답 → 계획 결정표, 기본 계획 4개, 순서 규칙 R1~R10 | agent, 테스트 |
| `dictionaries/areas.json`, `biz.json` | '기타'로 입력한 말을 동네·업종으로 맞추는 사전(시연 후보만) | agent |
| `examples/example1_card.json`, `example2_total.json` | 같은 고민, 매출 종류만 다른 두 시나리오 | 팀 확인, 테스트 |

### 보류 안내 → 다시 하기 요청 (화면 연결용, 11/19)

결과가 `hold`이면 `result.hold_guide`에 사유마다 `{code, action, text, question_id}` 1개가 옵니다. 화면은 버튼을 누르면 `action`에 따라 `POST /api/agent/rerun`을 아래처럼 보냅니다(서버 규격은 `backend/web/README.md` "주소"). **`action` 값을 `kind`에 그대로 넣으면 안 되는 경우가 있습니다.**

| `action` | 보낼 요청 | 비고 |
|---|---|---|
| `reupload` | `kind=reupload` + 새 `owner_file`(또는 `sample`) | 진단부터 다시 |
| `reask` | `kind=reask` + `question_id`(안내에 들어 있음) | 그 질문부터 다시 |
| `suggest_trend_only` | **`kind=reask`** + `question_id`(안내에 들어 있음, `q_purpose`) | 목적 질문에서 '흐름만'을 고르게 함. `kind=suggest_trend_only`로 보내면 `BAD_CHOICE` |
| `switch_source` | 보내지 않음 | 동결 버전에서는 `UNSUPPORTED`. 제안 자료가 없어 안내에도 나오지 않음 |

- 대응의 근거는 `fallback/supplement.json`의 `actions.<action>.rerun`입니다.
- `hold_guide`가 비어 있으면 최종 보류입니다(쓸 수 있는 후보가 없거나, 재판정 2번을 다 씀 → `reruns_left=0`). 다시 하기 버튼을 보이지 않습니다.

### 흐름

| 단계 | 하는 일 | 외부 AI가 있을 때 | 없을 때 |
|---|---|---|---|
| 되물음 | 빈 슬롯을 채움 | 질문 id 고르기·말투 다듬기 | `questions.json`의 order 순서 |
| 계획 | 슬롯으로 계획 고르기 | `plan.schema.json` 모양으로 응답 → 스키마·R1~R10 검사 | `plans.json` 결정표 |
| 실행 | `check_answers` → `diagnose()` → 갈래 | 같음 (코드) | 같음 |
| 보류 | `supplement.json`에서 사유마다 쓸 수 있는 첫 후보 1개 → 다시 올리기·다시 묻기·흐름 보기·자료 바꾸기. 재판정 최대 2번, 후보가 없거나 상한을 넘으면 최종 보류(안내 없음, 이유·필요한 자료 문장) | 같음 (외부 AI 쓰지 않음) | 같음 |
| 결과 문장 | 로컬 템플릿 (숫자는 결과에서 그대로) | LLM 쓰지 않음 | 같음 |

### 정해서 쓴 것 (추천안, 팀 확인 필요)

- 슬롯은 로컬 규칙과 선택지로 채운다. 외부 AI는 고민 원문을 받지 않는다(BE-007 추천안).
- 결과 문장은 로컬 템플릿으로 만든다. 결과 수치를 외부 AI로 보내지 않기 위해서다(BE-015).
- `purpose`(확인하고 싶은 것)를 슬롯에 넣는다. 같은 고민이라도 목적과 자료에 따라 계획이 달라진다.
- 되물음은 선택지 버튼 + 기타 입력(SH-012, 화면은 C).

### A와 합의할 것 (SH-012)

- 매출 종류 값 `card`·`total`을 `diagnose(owner_amount_kind=…)`에 그대로 넘긴다.
- 되물음에서 나오는 보류 사유 3종(`MULTIPLE_BIZ_MAPPING`, `AREA_BOUNDARY_MISMATCH`, `STATUS_OR_CHANNEL_CHANGE`)을 넘기는 방법: `diagnose()`에 인자로 넘길지, agent가 `diagnose()` 전에 보류로 끝낼지.
- 사장님 자료 없이 동네 흐름만 보는 함수(`area_trend`) 이름과 결과 형식. 동네 월 합계는 E3(`mashup.build_area_series`)로 이미 만들 수 있고, E8(제주 전체 기준선)은 지역 열이 없어 참고용으로만 덧붙인다.
- 동네 값은 SH-011 제안대로 `"시 읍면동"`(예: `제주시 연동`)으로 쓴다(`dictionaries/areas.json`).

## 프롬프트

- 되물음 질문 세트, 분석 계획 형식, 문장 정리 프롬프트를 이 폴더에 둡니다.
- 프롬프트는 ZIP 제출물에 포함됩니다.
- 사용 AI 모델과 AI 활용 범위는 기획서에 명시해야 합니다. 모델: Gemini 우선 테스트 중(BE-008).
- 프롬프트 파일(`prompts/`)은 11/17 `ask_llm()`과 함께 만듭니다. 응답 모양은 위 `schemas/`를 따릅니다.

## 도구

- 도구는 등록된 것만 부릅니다.
- 도구 목록과 입출력은 [../docs/02_공통_계약.md](../../docs/02_공통_계약.md)와 맞춥니다.

## 외부 AI 전송 경계

| 규칙 | 내용 |
|---|---|
| 보내지 않는 것 | 센터 데이터에서 나온 값(원본·조회·집계) |
| 보내는 것 | 지역, 업종, 고민 유형 등 허용 항목으로 다시 구성한 요청 |
| 적용 범위 | 질문, 파일명, 오류, 대화 등 모든 요청 |
| 질문 문장 | 센터 실제 값이 들어가면 전송으로 봄 |
| 외부 AI 없을 때 | 대체 경로로 동작 (`EXTERNAL_AI_ENABLED=false`) |
| 로컬 LLM | 이번 제출에서 제외 |
| 허용 항목 목록 | 팀 확인 필요. 센터 심의 대상이라 사전 확정 불가 |

## 코드 (11/17, 명세 v3.1)

상세 명세는 [설계_기능명세.md](설계_기능명세.md).

| 파일 | 하는 일 |
|---|---|
| `session.py` | web이 부르는 입구 4개 `start`·`answer`·`run`·`rerun`, `AgentSession`·`Step`·`AgentResult` |
| `config.py` | `AgentConfig`, `from_env()` (외부 AI 스위치·키·모델·타임아웃·상한) |
| `slots.py` | 형식 파일 읽기, 선택지, 사전 매칭 |
| `clarify.py` | 다음 질문 고르기(규칙 / 외부 AI) |
| `plan.py` | 결정표, 계획 검증(스키마 + R1~R11), 계획 요약 |
| `run.py` | `check_answers` → `diagnose` → 갈래, `explain_hold` |
| `report_text.py` | 결과 문장 템플릿, 금지 표현·숫자 검사 |
| `request.py` · `guard.py` · `llm.py` | 외부 AI 요청 상자 · 보내기 전 검사 · 호출(Gemini) |
| `trace.py` | 실행 기록(코드만) |

테스트: `python -m unittest discover -s backend/tests -t .` (레포 루트)

## 할 일

1. 되물음 질문 세트와 계획 형식 초안을 만든다. (11/16, 완료)
2. 계획 검증, 고침→재실행, 외부 AI 없을 때 대체 경로, 전송 검사를 만든다. (11/17, 완료 — `test_agent_*.py`)
3. A의 `area_trend`를 연결하고 `tools.json`의 `available`을 켰다. (11/17, `be/agent-trend` — A의 `be/engine-trend` 위)
4. Gemini 키로 실제 호출을 확인하고 BE-008에 기록한다. 평가용 키 한도와 제출 방식을 확정한다. (11/18~19)
