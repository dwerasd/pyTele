@echo off
setlocal

cd /d "%~dp0"
if errorlevel 1 exit /b %errorlevel%

if exist "build\" (
    echo 빌드 폴더가 이미 존재합니다: %~dp0build 1>&2
    exit /b 1
)

if exist "dist\" (
    echo dist 폴더가 이미 존재합니다: %~dp0dist 1>&2
    exit /b 1
)

set "PYTHON=%~dp0.venv\Scripts\python.exe"
if not exist "%PYTHON%" (
    echo venv Python을 찾을 수 없습니다: %PYTHON% 1>&2
    exit /b 1
)

"%PYTHON%" --version >nul 2>&1
set "PYVER_CODE=%errorlevel%"
if not "%PYVER_CODE%"=="0" (
    echo venv Python을 실행할 수 없습니다: %PYTHON% 1>&2
    exit /b %PYVER_CODE%
)

"%PYTHON%" -c "import PyInstaller, sys; version=tuple(map(int, PyInstaller.__version__.split('.')[:2])); sys.exit(0 if version >= (6, 15) else 1)" >nul 2>&1
set "VER_CODE=%errorlevel%"
if "%VER_CODE%"=="0" goto build

"%~dp0.venv\Scripts\python.exe" -m pip install "pyinstaller>=6.15"
set "INSTALL_CODE=%errorlevel%"
if not "%INSTALL_CODE%"=="0" exit /b %INSTALL_CODE%

:build
if exist "pyTele.exe" del /f /q "pyTele.exe"
if exist "pyTele.exe" (
    echo 기존 pyTele.exe 를 제거할 수 없습니다. 1>&2
    exit /b 1
)
"%~dp0.venv\Scripts\python.exe" -m PyInstaller --onefile --name pyTele --distpath . --workpath build --specpath build main.py
set "BUILD_CODE=%errorlevel%"
if not "%BUILD_CODE%"=="0" exit /b %BUILD_CODE%

if not exist "pyTele.exe" (
    echo 빌드 결과 pyTele.exe를 찾을 수 없습니다. 1>&2
    exit /b 1
)

rmdir /s /q "build"
set "CLEAN_CODE=%errorlevel%"
if not "%CLEAN_CODE%"=="0" (
    echo build 폴더를 정리할 수 없습니다. 1>&2
    exit /b %CLEAN_CODE%
)
if exist "build\" (
    echo build 폴더를 정리할 수 없습니다. 1>&2
    exit /b 1
)

exit /b 0
