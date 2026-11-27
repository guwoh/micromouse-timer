@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
    python setup_app.py %*
) else (
    py -3 setup_app.py %*
)
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" echo Setup failed. Check Python 3.11+ and the messages above.
pause
exit /b %RESULT%
