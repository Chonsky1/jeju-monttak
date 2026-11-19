@echo off
chcp 65001 >nul
rem 가게 건강검진 실행 (설계_기능명세.md F9). 쓸 때마다 더블클릭한다.
rem 이 파일은 UTF-8(BOM 없음)로 저장하고 chcp 65001로 한글을 표시한다. 시스템 코드 페이지가 949든 65001(UTF-8 모드)이든 보이게(11/20 FE-039).
setlocal
set "ROOT=%~dp0"
set "PY=%ROOT%python\python.exe"
set PYTHONUTF8=1
rem DEBUG를 켜지 않는다(docs/00 16-2)
set JEJU_DEV=

if not exist "%PY%" (
  echo [오류] python 폴더가 없습니다. ZIP 파일을 모두 푼 뒤 다시 실행해 주세요.
  goto :fail
)

cd /d "%ROOT%app"
echo 지난 실행의 작업 데이터를 지웁니다...
"%PY%" manage.py clear_work || goto :fail
"%PY%" manage.py migrate -v 0 || goto :fail

"%PY%" "%ROOT%serve.py"
exit /b 0

:fail
echo.
echo 실행하지 못했습니다. 위 메시지를 확인하고, 매뉴얼의 "오류가 날 때"를 봐 주세요.
pause
exit /b 1
