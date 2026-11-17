@echo off
rem 가게 건강검진 실행 (설계_기능명세.md F9). 쓸 때마다 더블클릭한다.
rem 이 파일은 CP949로 저장한다(한글 메시지).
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
