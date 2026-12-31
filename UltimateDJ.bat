@echo off
title Ultimate DJ - Launching...
color 0A

echo.
echo  ============================================
echo       ULTIMATE DJ TOOL - Launcher
echo  ============================================
echo.

:: The project environment first, then any Python 3.11+
set "PYARG="
set "PY="
if exist "%~dp0.venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe" && goto :found
where py.exe >nul 2>&1 && py -3.12 -c "" >nul 2>&1 && set "PY=py" && set "PYARG=-3.12" && goto :found
where python3.12.exe >nul 2>&1 && set "PY=python3.12.exe" && goto :found
where python3.11.exe >nul 2>&1 && set "PY=python3.11.exe" && goto :found
where python3.exe >nul 2>&1 && set "PY=python3.exe" && goto :found
where python.exe >nul 2>&1 && set "PY=python.exe" && goto :found

echo  [ERROR] Python not found. Install Python 3.11+ from python.org
echo.
pause
exit /b 1

:found
echo  Python: %PY%

:: Run the app (deps.py handles auto-install)
"%PY%" %PYARG% "%~dp0run.py"

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo  [ERROR] App exited with error code %ERRORLEVEL%
    echo  Check the console output above for details.
    echo.
    pause
)
