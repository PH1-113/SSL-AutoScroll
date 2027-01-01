@echo off
cd /d "%~dp0"

set "PY="
where py >nul 2>&1
if not errorlevel 1 (
    py --version >nul 2>&1
    if not errorlevel 1 set "PY=py"
)
if not defined PY (
    where python >nul 2>&1
    if not errorlevel 1 (
        python --version >nul 2>&1
        if not errorlevel 1 set "PY=python"
    )
)
if not defined PY (
    echo ERROR: Python not found.
    pause
    exit /b 1
)

echo Using %PY%
%PY% -m pip install playwright pyinstaller -i https://pypi.tuna.tsinghua.edu.cn/simple --default-timeout=60
if errorlevel 1 (
    %PY% -m pip install playwright pyinstaller --default-timeout=60
    if errorlevel 1 (
        echo ERROR: pip install failed.
        pause
        exit /b 1
    )
)

%PY% -m PyInstaller --clean --noconfirm build.spec
if errorlevel 1 (
    echo ERROR: Build failed.
    pause
    exit /b 1
)

echo Build complete: dist\AutoScroll.exe
pause