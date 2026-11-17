<#
  제출용 묶음 만들기 (설계_기능명세.md F9). 개발 PC에서만 실행한다. 센터 PC에서는 pip을 쓰지 않는다.

  사용법 (레포 루트에서):
    powershell -ExecutionPolicy Bypass -File package\make_package.ps1 -PythonZip <python-3.12.9-embed-amd64.zip 경로> [-Zip]

  결과: build\가게건강검진\ (git에 올라가지 않음). -Zip이면 build\가게건강검진.zip 도 만든다.
  이 파일은 UTF-8(BOM)으로 저장한다(Windows PowerShell 5.1이 한글을 읽도록).
#>
param(
    [Parameter(Mandatory = $true)][string]$PythonZip,
    [string]$OutName = "가게건강검진",
    [switch]$Zip
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Out = Join-Path $Root "build\$OutName"
$VenvPy = Join-Path $Root ".venv\Scripts\python.exe"

if (-not (Test-Path $PythonZip)) { throw "압축형 Python zip이 없습니다: $PythonZip" }
if (-not (Test-Path $VenvPy)) { throw "개발용 .venv가 없습니다. backend/web/README.md의 개발 실행 순서대로 만든 뒤 다시 실행하세요." }
if (git status --porcelain --untracked-files=no) { Write-Warning "커밋하지 않은 변경은 묶음에 들어가지 않습니다(git archive HEAD)." }

if (Test-Path $Out) { Remove-Item -Recurse -Force $Out }
New-Item -ItemType Directory -Force $Out | Out-Null

Write-Host "[1/6] 압축형 Python 풀기"
Expand-Archive -Path $PythonZip -DestinationPath (Join-Path $Out "python")

Write-Host "[2/6] 실행용 패키지 넣기 (requirements.txt, 순수 Python만)"
$env:PYTHONUTF8 = "1"
& $VenvPy -m pip install --disable-pip-version-check -q --no-deps --only-binary=:all: `
    --target (Join-Path $Out "python\site-packages") -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "패키지 설치 실패" }
# pip이 만드는 실행 파일(bin\*.exe)은 서명 없는 exe라 넣지 않는다. run.bat은 python.exe로만 실행한다.
Remove-Item -Recurse -Force (Join-Path $Out "python\site-packages\bin") -ErrorAction SilentlyContinue

Write-Host "[3/6] 경로 설정(python312._pth)"
# 경로는 _pth 파일 위치 기준. ..\app 으로 앱 코드를 찾는다.
Set-Content -Encoding Ascii -Path (Join-Path $Out "python\python312._pth") `
    -Value @("python312.zip", ".", "site-packages", "..\app")

Write-Host "[4/6] 앱 코드 넣기 (git에 올라간 파일만)"
$tmp = Join-Path $env:TEMP "jeju_app_$PID.zip"
git archive --format=zip -o $tmp HEAD
if ($LASTEXITCODE -ne 0) { throw "git archive 실패" }
Expand-Archive -Path $tmp -DestinationPath (Join-Path $Out "app")
Remove-Item $tmp

Write-Host "[5/6] 설치·실행 파일 복사"
Copy-Item (Join-Path $PSScriptRoot "install.bat"), (Join-Path $PSScriptRoot "run.bat"), (Join-Path $PSScriptRoot "serve.py") $Out

Write-Host "[6/6] 확장 모듈·실행 파일 검사 (site-packages)"
$bad = Get-ChildItem (Join-Path $Out "python\site-packages") -Recurse -Include *.pyd, *.dll, *.exe
if ($bad) { throw "site-packages에 확장 모듈·실행 파일이 있습니다(SH-010): $($bad.Name -join ', ')" }

if ($Zip) {
    $zipPath = "$Out.zip"
    if (Test-Path $zipPath) { Remove-Item -Force $zipPath }
    Compress-Archive -Path $Out -DestinationPath $zipPath
    Write-Host "ZIP: $zipPath ($([math]::Round((Get-Item $zipPath).Length / 1MB, 1)) MB)"
}
Write-Host "완료: $Out"
