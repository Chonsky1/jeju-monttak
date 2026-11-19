@echo off
chcp 65001 >nul
rem 가게 건강검진 처음 설치 (설계_기능명세.md F9). 한 번만 실행한다.
rem 이 파일은 UTF-8(BOM 없음)로 저장하고 chcp 65001로 한글을 표시한다. 시스템 코드 페이지가 949든 65001(UTF-8 모드)이든 보이게(11/20 FE-039).
setlocal
set "ROOT=%~dp0"
set "PY=%ROOT%python\python.exe"
set PYTHONUTF8=1
set JEJU_DEV=

if not exist "%PY%" (
  echo [오류] python 폴더가 없습니다. ZIP 파일을 모두 푼 뒤 다시 실행해 주세요.
  goto :fail
)
if not exist "%ROOT%app\manage.py" (
  echo [오류] app 폴더가 없습니다. ZIP 파일을 모두 푼 뒤 다시 실행해 주세요.
  goto :fail
)

cd /d "%ROOT%app"
echo [1/3] 저장 공간을 준비합니다...
"%PY%" manage.py migrate -v 0 || goto :fail

echo [2/3] 지난 작업 데이터를 지웁니다...
"%PY%" manage.py clear_work || goto :fail

echo [3/3] 운영자 계정을 확인합니다...
"%PY%" manage.py shell -v 0 -c "import sys; from django.contrib.auth import get_user_model as g; sys.exit(0 if g().objects.filter(username='admin').exists() else 1)"
if not errorlevel 1 (
  echo 운영자 계정 admin이 이미 있습니다.
  goto :done
)
echo.
echo 운영자 계정(아이디 admin)을 만듭니다. 운영자 설정 화면에 들어갈 때 씁니다.
echo 비밀번호를 두 번 입력해 주세요. 입력하는 글자는 화면에 보이지 않습니다.
"%PY%" manage.py createsuperuser --username admin --email admin@localhost || goto :fail

:done
echo.
echo 설치가 끝났습니다. 이제 run.bat을 더블클릭해 실행해 주세요.
pause
exit /b 0

:fail
echo.
echo 설치하지 못했습니다. 위 메시지를 확인하고, 매뉴얼의 "오류가 날 때"를 봐 주세요.
pause
exit /b 1
