# backend/web/ — Django 서버 (담당: 팀 확인 필요, SH-009)

화면 요청을 받아 엔진·Agent를 부르고, 결과를 템플릿에 넘기는 Django 프로젝트입니다. 상세는 `docs/00` 16절.

## 맡는 일

| 일 | 내용 |
|---|---|
| 주소·화면 연결 | 업로드 → 질문 → 점검 → 결과 화면의 urls·views |
| 엔진·Agent 호출 | `backend/engine/`·`agent/`·`cards/`의 함수를 불러 결과를 받음 |
| 저장 | SQLite. 동네 카드, 운영자 설정(삭제 ON/OFF, 외부 AI 스위치), 실행 기록 |
| 운영자 기능 | Django admin. 삭제 OFF·외부 AI 끄기는 운영자만 |
| 실행 | waitress, `DEBUG=False`, whitenoise로 정적 파일 서빙, `127.0.0.1`만 |

## 규칙

- Django를 import하는 곳은 이 폴더뿐입니다. `engine/`·`agent/`·`cards/`는 순수 Python이고, 이 폴더가 그것들을 불러 씁니다.
- 템플릿 경로는 `frontend/templates/`, 정적 파일 경로는 `frontend/static/`으로 settings에서 지정합니다.
- 모델·마이그레이션은 이 폴더 담당자 한 명만 만듭니다. 다른 사람은 PR 설명에 요청만 적습니다.
- 작업 데이터는 실행 ID별 임시 폴더에 두고, 세션에는 실행 ID만 둡니다. 삭제 대상은 `docs/00` 16-4.
- 확장 모듈이 든 패키지를 쓰지 않습니다. 실행용 패키지는 Django, whitenoise, waitress와 그 순수 Python 하위 의존성뿐입니다.
- 오류 화면·로그에 업로드 데이터 값이나 원본 행을 남기지 않습니다.
