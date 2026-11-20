# 몬딱가게

매출이 줄어든 제주 사장님이 묻는 한 가지에 답합니다. "우리 가게만 떨어진 걸까, 동네 전체가 떨어진 걸까?"

센터 PC에서 질문 몇 개에 답하고 월별 매출 CSV 하나를 올리면, 같은 동네·같은 업종의 카드 이용액 흐름과 같은 기간으로 견줘 결과를 한 장에 정리합니다. 숫자는 코드가 계산하고, AI(Gemini)는 질문 문장과 분석 순서만 거듭니다. 외부망이 막혀도 기본 질문으로 끝까지 갑니다.

제주 AI·빅데이터 활용 AI Agent 개발 챌린지 출품작, 팀 몬딱. 기획서는 [docs/몬딱가게_기획서.pdf](docs/몬딱가게_기획서.pdf)에 있습니다.

제출 문서: [설치·사용 매뉴얼](docs/00_설치_및_사용_매뉴얼.pdf) · [결과 설명자료](docs/01_결과_설명자료.pdf) · [데이터 활용 명세](docs/02_데이터_활용_명세.pdf)

## 실행

제출 ZIP을 풀면 맨 위에 `00_설치_및_사용_매뉴얼.pdf`가 있습니다. 화면 사진으로 순서를 안내합니다.

1. `install.bat` 더블클릭 (처음 한 번, 운영자 비밀번호를 정함)
2. `run.bat` 더블클릭 → 브라우저가 열립니다(`http://127.0.0.1:8000`, 이 PC 안에서만)

외부 AI는 Google Gemini API(`gemini-3.1-flash-lite`)를 씁니다. 제출 ZIP의 `app\.env`에는 평가용 키를 넣었고(사용 한도 설정, 평가 뒤 폐기), 레포에는 키가 없습니다. 레포에서 실행할 때는 `.env.example`을 `.env`로 복사해 `EXTERNAL_AI_API_KEY`를 채웁니다. 키가 없거나 인터넷이 막혀도 기본 질문으로 끝까지 진단합니다.

## 흐름

```
질문(동네 → 업종 → 궁금한 것 → 비교 기간 3·6·12개월 → 매출 종류 → 가게 변화)
  → 매출 CSV(ym, amount) 올리기 → 확인 → 진단
  → 비교 가능 / 참고로만 / 보류(숫자 없이 고칠 방법, 최대 2번 다시)
  → 한 장 보고서(PNG)
```

- 증감률 = (최근 N개월 합 − 그 전 N개월 합) ÷ 그 전 N개월 합. 차이(%p) = 내 가게 − 동네·업종.
- 금액·점유율·원인은 말하지 않습니다. 내보내는 값은 증감률과 차이뿐이고, 모든 출력은 반출 검사 함수 하나를 거칩니다.
- 사장님 매출과 센터 데이터 값은 외부 AI로 보내지 않습니다. 끝내기·다시 켜기 때 작업 자료를 지웁니다.

## 데이터

| 데이터 | 출처 | 쓰임 |
|---|---|---|
| 제주 권역별 카드 소비(BC카드), 2020-01~2026-09 | 제주관광빅데이터플랫폼, 공공누리 제1유형 | 최근 기간 동네·업종 비교 |
| 카드 매출과 매장수(허브 매쉬업), 2017-01~2021-05 | 제주데이터허브 공개 데이터 | 그 기간 비교 |
| 업종별 성별 카드 이용, 2018-01~2025-06 | 제주데이터허브 공개 데이터 | 업종 대응 확인 |
| 사장님 월별 매출 CSV | 사장님이 직접 올림 | 비교 대상, 끝내면 삭제 |

공개 데이터 원본은 레포에 올리지 않고 제출 ZIP의 `backend/data/raw/`에만 넣습니다.

## 구성

```
backend/
  web/      Django: 화면 주소, 요청 처리, 운영자 설정(admin)
  agent/    질문 고르기, 분석 계획, 보류 안내, 외부 AI 호출(ask_llm 한 곳)
  engine/   CSV 읽기, 월 합계, 비교·판정, 반출 검사
  data/     샘플 CSV, 허브 요약 파일
  tests/    손계산 기대값 대조, 보류, 전송 경계, 삭제 테스트
frontend/
  templates/  화면 틀
  static/     CSS·JS·글꼴·Bootstrap (외부 CDN 없음)
package/    install.bat, run.bat, 제출 묶음 만들기
docs/       기획서, 제출 문서 PDF
```

센터 PC는 서명 없는 확장 모듈(`.pyd`·`.dll`) 실행을 막아서, 실행용 패키지는 순수 Python만 씁니다.

| 이름 | 버전 | 라이선스 |
|---|---|---|
| Python (공식 압축형 배포판) | 3.12.10 | PSF |
| Django | 5.2.19 | BSD-3-Clause |
| whitenoise | 6.12.0 | MIT |
| waitress | 3.0.2 | ZPL-2.1 |
| asgiref · sqlparse · tzdata | 3.13.0 · 0.6.1 · 2026.6 | BSD · BSD · Apache-2.0 |
| Bootstrap (CSS) | 5.3.3 | MIT |
| 함렛 · IBM Plex Sans KR (글꼴) | 1.002 · 1.001 | SIL OFL 1.1 |

계산은 표준 라이브러리 `csv`·`decimal`, 외부 AI 호출은 `urllib.request`로 합니다.

## 개발

```powershell
py -3.12 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python.exe manage.py test backend.tests
.venv\Scripts\waitress-serve.exe --host=127.0.0.1 --port=8000 backend.web.wsgi:application
```

제출 ZIP은 `package\make_package.ps1 -PythonZip <python-3.12.10-embed-amd64.zip> -DataDir <공개 데이터 폴더> -Zip`으로 만듭니다(커밋된 파일만 들어감). 기획 지침, 비교 규칙, 운영진 답변 같은 개발 기록은 `archive/portfolio-docs` 브랜치에 있습니다.

대회 결과물은 제주빅데이터센터에 소속되고, 시상작은 팀명으로 센터에서 제공될 수 있습니다.
