# backend/web/ — Django 서버 (담당: A, SH-009)

화면 요청을 받아 엔진·Agent를 부르고, 결과를 화면에 넘기는 Django 프로젝트입니다. 상세는 `docs/00` 16절.

## 맡는 일

| 일 | 내용 |
|---|---|
| 주소·화면 연결 | 업로드 → 질문 → 점검 → 결과 화면의 urls·views |
| 엔진·Agent 호출 | `backend/engine/`·`agent/`·`cards/`의 함수를 불러 결과를 받음 |
| 저장 | SQLite(`runtime/db.sqlite3`). 동네 카드, 운영자 설정(삭제 ON/OFF, 외부 AI 스위치), 실행 기록 |
| 운영자 기능 | Django admin. 삭제 OFF·외부 AI 끄기는 운영자만 |
| 실행 | waitress, `DEBUG=False`, whitenoise로 정적 파일 서빙, `127.0.0.1`만 |

## 규칙

- Django를 import하는 곳은 이 폴더뿐입니다. `engine/`·`agent/`·`cards/`는 순수 Python이고, 이 폴더가 그것들을 불러 씁니다.
- 템플릿 경로는 `frontend/templates/`, 정적 파일 경로는 `frontend/static/`으로 settings에서 지정합니다.
- 모델·마이그레이션은 이 폴더 담당자(A) 한 명만 만듭니다. 다른 사람은 PR 설명에 요청만 적습니다.
- 작업 데이터는 실행 ID별 임시 폴더에 두고, 세션에는 실행 ID만 둡니다. 삭제 대상은 `docs/00` 16-4.
- 확장 모듈이 든 패키지를 쓰지 않습니다. 실행용 패키지는 레포 루트 `requirements.txt`뿐입니다.
- 오류 화면·응답·로그에 업로드 데이터 값, 원본 행, 원래 파일명을 남기지 않습니다. 오류는 코드와 줄 번호만.

## 파일

| 파일 | 하는 일 |
|---|---|
| `settings.py` | 설정. DEBUG 기본 꺼짐(개발 때만 `JEJU_DEV=1`), 실행 중 생기는 파일은 전부 `runtime/`(git 제외) |
| `urls.py` | 주소 목록 |
| `views.py` | 요청 처리. 엔진과 Django를 잇는 유일한 곳 |
| `cleanup.py` | 작업 데이터 삭제 |
| `models.py` | 운영자 설정 `AppSetting`(한 줄): `delete_enabled`(결과 삭제), `external_ai_enabled`(외부 AI). 기본 둘 다 켜짐 |
| `admin.py` | 관리자 화면 `/admin/`. 운영자 로그인 후 스위치만 바꿀 수 있음(추가·삭제 막음) |
| `management/commands/clear_work.py` | 서버 켜기 전 청소 명령 |
| `wsgi.py` | waitress 입구 |

## 운영자 설정 읽는 법 (B·views용)

`agent/`·`cards/`는 Django를 import하지 않으므로 설정을 직접 읽지 않습니다. views가 읽어서 인자로 넘깁니다.

```python
from backend.web.models import AppSetting

s = AppSetting.load()
s.external_ai_enabled   # False면 ask_llm()을 부르지 않고 규칙 기반으로
s.delete_enabled        # False면 동네 카드 등 저장 결과를 지우지 않음(운영자만 끔)
```

- 업로드 파일·실행 폴더·세션 삭제(`/api/end`, `clear_work`)는 `delete_enabled`와 상관없이 항상 합니다(D11).

## 주소 (화면 JS용)

POST는 모두 `X-CSRFToken` 헤더가 필요합니다. 값은 첫 화면(`/`)이 주는 `csrftoken` 쿠키에서 읽습니다.

| 주소 | 방식 | 보내는 것 | 돌려주는 것 |
|---|---|---|---|
| `/` | GET | | 첫 화면 + `csrftoken` 쿠키 |
| `/api/diagnose` | POST (multipart) | `owner_file`(CSV, 1MB 이하), `area`, `biz_cd`, `owner_amount_kind`(`card`·`total`) | 성공: `{"run_id", "result"}` (`result`는 docs/02 §2) / 오류(400): `{"run_id": null, "error": {"code", "line"}}` |
| `/api/diagnose` (샘플) | POST | `sample`(`normal`·`missing_apr`), `owner_amount_kind`(생략하면 `card`). 파일·동네·업종은 보내지 않아도 됨 | 위와 같음. `normal`은 비교 결과, `missing_apr`는 4월 누락 보류. 그 밖의 `sample` 값은 `BAD_CHOICE` |
| `/api/end` | POST | | `{"deleted_runs": n}`. 이 세션의 실행 폴더를 지우고 세션을 비움 |
| `/api/agent/start` | POST | `sample=1`(샘플 동네·업종을 선택지에 보임, 생략 가능) | `{"run_id", "step"}`. `step`은 Agent의 첫 질문 |
| `/api/agent/answer` | POST | `run_id`, `question_id`, `value`(선택지 값) **또는** `other_text`(기타 입력) | `{"run_id", "step"}`. 다음 질문, 다 물었으면 `step.kind="ready"`(확인), 지원하지 않는 고민이면 `"unsupported"` |
| `/api/agent/run` | POST (multipart) | `run_id` + `owner_file`(CSV) **또는** `sample=normal\|missing_apr`. 동네 흐름만 보기 계획이면 파일 없이 | `{"run_id", "result"}`. `result.kind`는 `result`·`hold`·`error`(아래) |
| `/api/agent/rerun` | POST | `run_id`, `kind=reupload`(+ 새 `owner_file` 또는 `sample`, 진단부터 다시) **또는** `kind=reask`(+ `question_id`, 그 질문부터 다시) | reupload: `{"result"}`, reask: `{"step"}`. `switch_source`는 `UNSUPPORTED` |
| `/admin/` | GET | | 운영자 설정 화면. 로그인 안 했으면 로그인 화면으로 보냄 |

- 오류 코드: 엔진 코드(`backend/engine/errors.py`) + web 코드 `NO_FILE`·`NOT_CSV`·`FILE_TOO_LARGE`·`BAD_CHOICE`·`AREA_DATA_NOT_READY`. 사용자 문구는 C가 코드별로 씁니다.
- `sample`을 보내면 `owner_file`·`area`·`biz_cd`는 무시하고 `backend/data/sample_owner_<sample>.csv` + 샘플 동네(`샘플동`·`S00000`)로 진단합니다. 샘플 파일도 실행 폴더에 복사하므로 '끝내기'로 함께 지워집니다. "4월 누락 → 보류 → 다시 올리기" 시연은 `missing_apr` 다음 `normal`을 보내면 됩니다.
- `result.sources[]`: `name`은 화면에 그대로 보일 이름(`샘플 동네 데이터`·`제주데이터허브 매쉬업`), `source`는 코드(`sample`·`hub_mashup`).
- `area="샘플동"`, `biz_cd="S00000"`이면 샘플 지역 파일을 쓰고 결과 `limits`에 "샘플 기능 검증"이 붙습니다. 실제 동네는 `backend/data/hub_area_series.csv`(BE-002 결정 후 생성)가 있어야 합니다.
- **Agent 연결(11/19, BE-021).** 서버는 `backend/agent/session.py`의 `start`·`answer`·`run`·`rerun`을 전달만 합니다. 상태는 `runtime/runs/<run_id>/session.json`에 두고 '끝내기'에서 함께 지웁니다. `run_id`는 이 브라우저 세션이 만든 것만 받습니다(아니면 404 `NOT_YOUR_RUN`).
- `step`·`result`는 **Agent가 만든 모양 그대로**입니다(`Step.to_dict()`·`AgentResult.to_dict()`, 설명은 `backend/agent/README.md`). `step.kind`: `question`(`question_id`·`text`·`choices[{label,value}]`·`extra_choice`·`allow_other`·`help`·`made_by`) / `ready`(`plan_summary`·`why`·`answers`) / `unsupported`. `result.kind`: `result`(`comparison`·`sentences`·`card_offer`) / `hold`(`comparison`·`hold_guide[{code,action,text,question_id}]`·`reruns_left`) / `error`(`error_code`). `comparison`은 docs/02 §2 모양입니다.
- 외부 AI는 환경변수(`EXTERNAL_AI_*`)와 운영자 설정(`/admin/`)이 **둘 다** 켜져 있을 때만 씁니다. 하나라도 꺼져 있으면 규칙 기반으로 끝까지 갑니다(`step.made_by="rule"`).
- 기존 `/api/diagnose`는 그대로 남겨 두었습니다(Agent 없이 진단만 할 때).
- **`.env` 읽기(BE-022).** 서버가 켜질 때 `manage.py`와 같은 폴더의 `.env`에서 `EXTERNAL_AI_`로 시작하는 줄만 환경변수로 옮깁니다(`settings.py`의 `load_env_file`). 이미 컴퓨터에 설정된 값이 우선이고, 파일이 없거나 깨져도 조용히 넘어가며 값은 어디에도 출력하지 않습니다. `JEJU_DEV` 같은 다른 이름은 읽지 않습니다(디버그 모드가 파일 때문에 켜지지 않게). 키와 모델이 둘 다 있고 운영자 설정이 켜져 있을 때만 외부 AI를 씁니다.

## 개발할 때 실행

레포 루트에서 실행합니다.

```
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py clear_work
.venv\Scripts\waitress-serve --host=127.0.0.1 --port=8000 backend.web.wsgi:application
```

- `requirements.txt`는 버전 고정 줄만 둡니다(Windows 기본 인코딩 cp949에서 `pip install -r`이 한글 주석 때문에 실패하므로). 설명: 실행용 패키지(센터 설치 대상)이며 모두 순수 Python(`py3-none-any`). 11/17 Windows 11 + Python 3.12에서 설치 확인. 버전을 바꾸면 docs/08 5곳을 함께 고칩니다.

브라우저에서 `http://127.0.0.1:8000/`을 엽니다. 개발 중 자세한 오류 화면이 필요하면 `set JEJU_DEV=1` 뒤 `python manage.py runserver`(센터·심사 실행 경로에는 넣지 않음).

## 테스트

```
.venv\Scripts\python manage.py test backend.tests
```

엔진 테스트와 서버 테스트가 함께 돕니다. Django가 없는 환경에서 `python -m unittest discover -s backend/tests -t .`로 돌리면 서버 테스트만 건너뜁니다.
