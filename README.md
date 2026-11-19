# 몬딱가게

매출이 줄어든 제주 사장님이 묻는 한 가지에 답합니다. "우리 가게만 떨어진 걸까, 동네 전체가 떨어진 걸까?"

센터 PC에서 질문 몇 개에 답하고 월별 매출 CSV 하나를 올리면, 같은 동네·같은 업종의 카드 이용액 흐름과 같은 기간으로 견줘 결과를 한 장에 정리합니다. 숫자는 코드가 계산하고, AI(Gemini)는 질문 문장과 분석 순서만 거듭니다. 외부망이 막혀도 기본 질문으로 끝까지 갑니다.

제주 AI·빅데이터 활용 AI Agent 개발 챌린지 출품작, 팀 몬딱.

## 바로 쓰기

1. ZIP을 풉니다.
2. `install.bat` 더블클릭 (처음 한 번, 운영자 비밀번호를 정함)
3. `run.bat` 더블클릭 → 브라우저가 열립니다.

설치·사용·오류 대처는 [docs/사용자_매뉴얼.md](docs/사용자_매뉴얼.md)에 있습니다.

| 문서 | 내용 |
|---|---|
| [docs/사용자_매뉴얼.md](docs/사용자_매뉴얼.md) | 설치, 실행, 사장님 사용법, 운영자 설정, 오류, 제약 |
| [docs/결과_설명자료.md](docs/결과_설명자료.md) | 결과를 읽는 법, 계산 방식, 한계, 센터 활용 방안 |
| [docs/데이터_활용_명세.md](docs/데이터_활용_명세.md) | 쓰는 데이터와 출처, 전처리, 반출 기준, 외부 AI로 보내는 것 |
| `.env.example` | 외부 AI 설정 항목(키는 넣지 않음) |

## 어떻게 돌아가나

```
질문(동네 → 업종 → 궁금한 것 → 비교 기간 3·6·12개월 → 매출 종류 → 가게 변화)
  → 매출 CSV 올리기 → 확인 → 진단
  → 비교 가능 / 참고로만 / 보류(숫자 없이 고칠 방법, 최대 2번 다시)
  → 한 장 보고서(PNG)
```

- 증감률 = (최근 N개월 합 − 그 전 N개월 합) ÷ 그 전 N개월 합. 차이(%p) = 내 가게 − 동네·업종.
- 금액·점유율·원인은 말하지 않습니다. 내보내는 값은 증감률과 차이뿐입니다.
- 사장님 매출과 센터 데이터 값은 외부 AI로 보내지 않습니다. 끝내기·다시 켜기 때 작업 자료를 지웁니다.

## 구성

```
backend/
  web/      Django: 화면 주소, 요청 처리, 운영자 설정(admin)
  agent/    질문 고르기, 분석 계획, 보류 안내, 외부 AI 호출(ask_llm 한 곳)
  engine/   CSV 읽기, 월 합계, 비교·판정, 반출 검사
  data/     샘플 CSV, 허브 요약 파일 (공개 원본은 ZIP의 data/raw/에만)
  tests/    손계산 기대값 대조, 보류, 전송 경계, 삭제 테스트
frontend/
  templates/  화면 틀
  static/     CSS·JS·글꼴·Bootstrap (외부 CDN 없음)
package/    install.bat, run.bat, 제출 묶음 만들기(make_package.ps1)
docs/       제출 문서
```

센터 PC는 서명 없는 확장 모듈(`.pyd`·`.dll`) 실행을 막습니다. 그래서 실행용 패키지는 순수 Python만 씁니다: Django 5.2.19, whitenoise 6.12.0, waitress 3.0.2(+asgiref·sqlparse·tzdata). 계산은 표준 라이브러리 `csv`·`decimal`, 외부 AI 호출은 `urllib.request`로 합니다. Python은 python.org 공식 압축형 3.12.10을 ZIP에 넣습니다.

## 개발

```powershell
py -3.12 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python.exe manage.py test backend.tests
.venv\Scripts\waitress-serve.exe --host=127.0.0.1 --port=8000 backend.web.wsgi:application
```

제출 ZIP은 `package\make_package.ps1 -PythonZip <python-3.12.10-embed-amd64.zip> -DataDir backend\data\raw -Zip`으로 만듭니다(커밋된 파일만 들어감).

레포에 넣지 않는 것: 대회 제공 xlsx, 센터 데이터, 공개 데이터 원본 CSV(`backend/data/raw/`), API 키와 `.env`.

## 개발 기록

기획 지침, 역할 분담, 공통 계약, 비교 규칙, 운영진 답변, 설계 문서, 반영 기록은 [`archive/portfolio-docs`](../../tree/archive/portfolio-docs) 브랜치에 보관합니다.

대회 결과물은 제주빅데이터센터에 소속되고, 시상작은 팀명으로 센터에서 제공될 수 있습니다.
