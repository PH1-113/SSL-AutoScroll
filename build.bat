@echo off
cd /d "%~dp0"
setlocal enabledelayedexpansion

echo ========================================
echo   AutoScroll Build Script
echo ========================================
echo.

echo [0/3] Detecting Python...
set "PY="

where py >nul 2>&1
if not errorlevel 1 (
    py --version >nul 2>&1
    if not errorlevel 1 (
        set "PY=py"
    )
)

if "%PY%"=="" (
    where python >nul 2>&1
    if not errorlevel 1 (
        python --version >nul 2>&1
        if not errorlevel 1 (
            set "PY=python"
        )
    )
)

if "%PY%"=="" (
    echo ERROR: Python not found.
    pause
    exit /b 1
)

echo Using Python: %PY%
%PY% --version
if errorlevel 1 (
    echo ERROR: Python execution failed.
    pause
    exit /b 1
)

echo.
echo [1/3] Upgrading pip...
%PY% -m pip install --upgrade pip
if errorlevel 1 (
    echo ERROR: Failed to upgrade pip.
    pause
    exit /b 1
)

echo [2/3] Installing dependencies...
%PY% -m pip install playwright pyinstaller pyyaml
if errorlevel 1 (
    echo ERROR: Failed to install dependencies.
    pause
    exit /b 1
)

echo [3/3] Building exe (1-3 minutes)...
%PY% -m PyInstaller --clean --noconfirm build.spec
if errorlevel 1 (
    echo ERROR: Build failed.
    pause
    exit /b 1
)

echo.
echo ========================================
echo   Build complete
echo   Output: dist\AutoScroll.exe
echo ========================================
echo.
echo Note: This tool uses system Edge or Chrome.
echo.
pause