@echo off
setlocal EnableExtensions

REM Prevent uv from creating hardlinks.
REM This avoids conflicts with OneDrive and other cloud-synced folders.
set "UV_LINK_MODE=copy"

REM Resolve the project root:
REM %~dp0 = m-wave\setup\
for %%I in ("%~dp0..") do set "PROJECT_ROOT=%%~fI"

cd /d "%PROJECT_ROOT%" || (
    echo Failed to change to project root.
    pause
    exit /b 1
)

set "VENV_DIR=%PROJECT_ROOT%\.venv"
set "VENV_PYTHON=%VENV_DIR%\Scripts\python.exe"

where uv >nul 2>nul
if errorlevel 1 (
    echo uv was not found on PATH.
    echo Install it first:
    echo https://docs.astral.sh/uv/getting-started/installation/
    pause
    exit /b 1
)

if not exist "%PROJECT_ROOT%\uv.lock" (
  echo uv.lock was not found.
  echo From thr project root, run: uv lock
  pause
  exit /b 1
)

echo Project root:
echo %PROJECT_ROOT%
echo.

echo Checking for virtual environment...

if not exist "%VENV_PYTHON%" (
    echo Virtual environment not found.
    echo Creating it with Python 3.11...

    uv venv ^
        --python 3.11 ^
        --prompt m-wave ^
        "%VENV_DIR%"

    if errorlevel 1 (
        echo Failed to create virtual environment.
        pause
        exit /b 1
    )
) else (
    echo Virtual environment found.
)

echo Synching locked dependencies and installing M-WAVE...

uv sync --locked --all-groups --python 3.11
if errorlevel 1 (
  echo Failed to sync dependencies from uv.lock
  echo Check that uv.lock matches pyproject.toml and Python 3.11 is available.
  pause
  exit /b 1
)

echo.
echo Virtual environment ready at:
echo %VENV_DIR%
echo.

echo To activate the environment from the project root, run:
echo .venv\Scripts\activate
echo.

echo To activate it while staying in the setup folder, run:
echo ..\.venv\Scripts\activate
echo.

echo To run the application as a Python package, run:
echo python -m m_wave
echo.

echo To run the installed package, run:
echo m-wave
echo.

pause
