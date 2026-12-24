@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

cd /d "%~dp0"

set "HOST=127.0.0.1"
set "PORT=8000"
set "URL=http://%HOST%:%PORT%"
set "VENV_DIR=.venv"
set "STAMP_FILE=%VENV_DIR%\.requirements.sha256"

echo.
echo ==============================================
echo   DocuLens 원클릭 실행을 시작합니다
echo ==============================================
echo.

REM 1. Detect Python 3 (py -3 or python)
set "PY_CMD="
where py >nul 2>&1
if %ERRORLEVEL%==0 (
  py -3 --version >nul 2>&1
  if !ERRORLEVEL!==0 set "PY_CMD=py -3"
)
if not defined PY_CMD (
  where python >nul 2>&1
  if !ERRORLEVEL!==0 (
    python --version >nul 2>&1
    if !ERRORLEVEL!==0 set "PY_CMD=python"
  )
)
if not defined PY_CMD (
  echo [안내] Python 3가 설치되어 있지 않습니다.
  echo   아래 공식 페이지에서 Python 3.11 이상을 설치해 주세요.
  echo   설치 시 "Add Python to PATH" 옵션을 꼭 체크하세요!
  echo   https://www.python.org/downloads/
  echo.
  pause
  exit /b 1
)
for /f "delims=" %%v in ('%PY_CMD% --version') do echo [1/4] Python 확인 완료: %%v

REM 2. Create virtual environment if missing
if not exist "%VENV_DIR%\Scripts\python.exe" (
  echo [2/4] 전용 실행 환경^(.venv^)을 처음 만드는 중입니다...
  %PY_CMD% -m venv "%VENV_DIR%"
  if errorlevel 1 (
    echo [오류] 가상환경 생성에 실패했습니다.
    pause
    exit /b 1
  )
) else (
  echo [2/4] 기존 실행 환경^(.venv^)을 사용합니다.
)

REM 3. Install or update dependencies when requirements.txt changes
for /f "delims=" %%h in ('"%VENV_DIR%\Scripts\python.exe" -c "import hashlib, pathlib; print(hashlib.sha256(pathlib.Path('requirements.txt').read_bytes()).hexdigest())"') do set "REQ_HASH=%%h"
set "PREV_HASH="
if exist "%STAMP_FILE%" set /p PREV_HASH=<"%STAMP_FILE%"

if not "%REQ_HASH%"=="%PREV_HASH%" (
  echo [3/4] 필요한 프로그램을 설치하고 있습니다 ^(최초 1회 약 1분 소요^)...
  "%VENV_DIR%\Scripts\python.exe" -m pip install --upgrade pip -q
  "%VENV_DIR%\Scripts\pip.exe" install -r requirements.txt -q
  if errorlevel 1 (
    echo [오류] 패키지 설치 중 문제가 발생했습니다. 인터넷 연결을 확인해 주세요.
    pause
    exit /b 1
  )
  > "%STAMP_FILE%" echo %REQ_HASH%
) else if not exist "%VENV_DIR%\Scripts\uvicorn.exe" (
  echo [3/4] 실행 서버^(uvicorn^)를 설치하고 있습니다...
  "%VENV_DIR%\Scripts\pip.exe" install -r requirements.txt -q
  > "%STAMP_FILE%" echo %REQ_HASH%
) else (
  echo [3/4] 필요한 프로그램이 이미 모두 준비되어 있습니다.
)

REM 4. Create default .env file if missing
if not exist ".env" if exist ".env.example" (
  copy /Y ".env.example" ".env" >nul
  echo [4/4] 기본 설정 파일^(.env^)을 자동으로 생성했습니다.
) else (
  echo [4/4] 설정 파일^(.env^) 준비 완료.
)

REM Open browser after 2 seconds in background
if not "%DOCULENS_NO_BROWSER%"=="1" (
  start "" /b cmd /c "timeout /t 2 /nobreak >nul && start %URL%"
)

echo.
echo   DocuLens 주소: %URL%
echo   잠시 후 기본 브라우저가 자동으로 열립니다.
echo   종료하려면 이 창에서 Ctrl + C 를 누르세요.
echo.

"%VENV_DIR%\Scripts\uvicorn.exe" app.main:app --host %HOST% --port %PORT%
pause
