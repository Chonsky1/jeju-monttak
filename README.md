# 몬딱가게 (jeju-store-checkup)

> 우리 가게만 빠졌나? 동네와 비교해 진단하고, 자료가 모자라면 무엇을 더 가져오면 되는지 알려 드립니다.

제주 AI·빅데이터 활용 AI Agent 개발 챌린지 출품작 레포입니다. 비공개 레포입니다.

## 처음 온 팀원·AI 도구는 여기부터

1. **AI 도구를 쓴다면:** [AGENTS.md](AGENTS.md)를 먼저 읽게 하고, [docs/09_AI_시작_프롬프트.md](docs/09_AI_시작_프롬프트.md)에서 자기 역할의 프롬프트를 붙여 넣습니다. Claude Code는 `CLAUDE.md`를 통해 AGENTS.md를 자동으로 읽습니다.
2. **사람이 읽는다면:** [docs/00_프로젝트_지침.md](docs/00_프로젝트_지침.md) → [docs/01_역할과_업무분담.md](docs/01_역할과_업무분담.md) → [docs/02_공통_계약.md](docs/02_공통_계약.md) 순서로 봅니다.
3. **마감까지 매 작업마다:** 백엔드는 [backend/반영사항_백엔드.md](backend/반영사항_백엔드.md), 프론트엔드는 [frontend/반영사항_프론트엔드.md](frontend/반영사항_프론트엔드.md)를 먼저 읽고, 끝나면 같은 PR에서 갱신합니다. 지금 지켜야 할 결정과 반영 대기 목록이 여기에 있습니다.
4. 대회 운영진 답변은 [docs/05](docs/05_공식_답변_모음.md), 경쟁작은 [docs/06](docs/06_경쟁작.md), 배경 조사는 [docs/07](docs/07_배경_조사.md), 패키지·외부 주소 규칙은 [docs/08](docs/08_패키지_외부주소_관리.md)에 있습니다.

## 설치·실행·사용법

센터 PC 설치, 실행, 사장님 사용법, 운영자 설정, 오류 대처는 [docs/12_사용자_매뉴얼.md](docs/12_사용자_매뉴얼.md)를 봐 주세요. 결과를 읽는 법과 센터 활용 방안은 [docs/13_결과_설명자료.md](docs/13_결과_설명자료.md)에 있습니다.

## 대회 정보

| 항목 | 내용 |
|---|---|
| 대회 | 제주 AI·빅데이터 활용 AI Agent 개발 챌린지 |
| 주최 / 운영 | 제주테크노파크 / DAKER |
| 제출 마감 | 2026-11-20(금) 10:00. 이후 제출·수정 불가 |
| 기능 동결 | 2026-11-19(목) 정오 (팀 내부 기준) |
| 상호평가 | 11/23 ~ 11/27 |
| 수상 발표 | 11/30 |
| 시상식 | 12/7 (수상자 참석·발표 필수) |

## 대표 사용자

매출이 떨어진 사장님. 센터 좌석에 앉은 뒤, 코딩 없이 혼자 매출 진단을 끝냅니다.

## 핵심 흐름 6단계

1. 고민 입력
2. 되물음 (고민 구체화)
3. 비교 가능성 점검 (안 맞으면 고칠 방법 안내 후 재실행)
4. 내 가게 vs 지역·업종 증감 추세
5. 근거·한계가 붙은 한 장 보고서 (비교 가능 / 참고로만 / 보류)
6. 공개 데이터 동네 카드 (다음 이용자가 조건을 바꿔 재실행, 삭제 ON/OFF)

## 팀 역할과 담당 폴더

| 역할 | 직무 | 담당 폴더 |
|---|---|---|
| A | 백엔드(데이터) 엔지니어 | `backend/engine/`, `backend/data/`, `backend/tests/`(공동) |
| B | AI 엔지니어 | `backend/agent/`, `backend/cards/`, `backend/tests/`(공동) |
| C | 프론트엔드 엔지니어 (배포·문서 포함) | `frontend/`, `docs/` |

세부 업무는 [docs/01_역할과_업무분담.md](docs/01_역할과_업무분담.md)를 봅니다.

## 폴더 안내

최상위는 `backend/`와 `frontend/` 두 개로만 나눕니다. `docs/`는 팀 공용 문서입니다.

```
jeju-store-checkup/
├─ backend/    서버·데이터·계산·Agent
│  ├─ web/     Django 프로젝트 (settings·urls·views·models·admin)
│  ├─ engine/  agent/  cards/  data/  tests/
│  └─ 반영사항_백엔드.md
├─ frontend/   화면·보고서·설치 (C)
│  ├─ templates/  static/
│  └─ 반영사항_프론트엔드.md
└─ docs/       공용 문서
```

| 폴더 | 내용 | 담당 |
|---|---|---|
| `frontend/` | 화면(`templates/`·`static/`): 업로드 → 질문 → 결과, 한 장 보고서(canvas png), 오류 안내 | C |
| `backend/web/` | Django 서버: 주소 연결, 요청 처리, 저장, 운영자 admin | 팀 확인 필요 (SH-009) |
| `backend/agent/` | Agent 흐름, 프롬프트, 도구, 외부 AI 전송 경계 | B |
| `backend/engine/` | 집계, 비교, 보류 판정, 반출 검사 | A |
| `backend/cards/` | 공개 데이터 동네 카드 | B |
| `backend/data/` | 공개 데이터와 샘플. 센터 데이터는 넣지 않음 | A |
| `backend/tests/` | 기대값·보류·전송 경계·삭제 테스트 | A·B |
| `docs/` | 지침, 역할, 공통 계약, 데이터 명세, 비교 규칙 | C (내용은 각 담당) |

## 기술 스택 (11/16 확정)

**확장 모듈 없는 구성**: Python(공식 배포판) + Django(템플릿·admin) + whitenoise + waitress + Bootstrap + 순수 JavaScript(canvas 보고서) + 표준 라이브러리(csv·dataclasses·sqlite3·urllib) + 외부 LLM 하나(Gemini 우선 테스트). 설치는 미리 만든 Python 폴더 + `install.bat` / `run.bat` 방식입니다. 상세와 이유는 [docs/00 16절](docs/00_프로젝트_지침.md), 패키지 목록은 [docs/08](docs/08_패키지_외부주소_관리.md)을 봅니다.

- 센터 PC는 서명 없는 Python 확장 모듈(`.pyd`·`.dll`) 실행을 제한합니다. 그래서 pandas·matplotlib·pydantic 같은 패키지를 쓰지 않고, 실행용 패키지는 순수 Python만 씁니다.
- Django는 `backend/web/`에만 있고, `backend/engine/`·`agent/`·`cards/`는 Django를 import하지 않는 순수 Python입니다.
- 서버는 하나만 띄웁니다. CSS·JS는 CDN이 아니라 `frontend/static/` 파일로 넣습니다.

## 작업 규칙 요약

- 상세 규칙은 [CONTRIBUTING.md](CONTRIBUTING.md)를 봅니다.
- `main`은 제출 기준, `develop`은 개발 통합 브랜치입니다. 작업 브랜치를 `develop`에서 만들어 `develop`으로 PR하고, 완료되면 `develop` → `main` PR로 합친 뒤 `main` 기준으로 제출합니다. 두 브랜치 모두 직접 푸시하지 않습니다.
- 브랜치는 `be/`·`fe/`·`docs/`로 시작하고, 커밋은 `[BE][A] 요약`·`[FE][C] 요약`처럼 영역+역할 접두어를 붙입니다.
- 이슈·PR에는 영역 라벨(`backend`/`frontend`/`docs`)을 답니다. 상세는 CONTRIBUTING 0절.
- 매일 저녁 통합합니다.

## 올리면 안 되는 것

| 올리면 안 되는 것 | 이유 |
|---|---|
| 대회 제공 "제주데이터허브 데이터목록" xlsx | DAKER 외부 배포·GitHub 업로드 금지 |
| 대회 제공 "제주빅데이터센터_예시데이터 및 컬럼확인용.xlsx" | 대회 제공 자료. 팀 확인 전까지 올리지 않음 |
| 센터 데이터 전부 (실제 CSV, 반출 승인 자료 포함) | 센터 데이터 반출·반입 규칙. `backend/data/center_private/`에만 둠 (git 무시) |
| 허브 등 데이터 API 키, 외부 AI 키, `.env` | 허브 키는 제출물 금지. 키는 `.env.example`처럼 이름만 남김 |
| `backend/data/raw/` 원본 대용량 다운로드 | 용량. 출처와 전처리 내용만 명세에 기록 |

`.gitignore`가 위 항목을 막지만, 커밋 전에 직접 한 번 더 확인합니다.

## 대회 출품작·결과물 소유권

- 대회 결과물은 제주빅데이터센터에 소속됩니다.
- 시상작은 제작자 이름(팀명)으로 센터에서 제공될 수 있습니다.
- 이 레포는 제출 준비용 비공개 작업 공간입니다.
- 대회 종료 후 레포 공개 여부와 라이선스: 팀 확인 필요
