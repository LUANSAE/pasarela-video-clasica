@echo off
setlocal
cd /d "%~dp0"
set "PYTHONW="
if exist "%~dp0Python\pythonw.exe" set "PYTHONW=%~dp0Python\pythonw.exe"
if not defined PYTHONW if exist "%~dp0.dev-portable" call :portable
if not defined PYTHONW if exist "%~dp0.venv\Scripts\pythonw.exe" set "PYTHONW=%~dp0.venv\Scripts\pythonw.exe"
if not defined PYTHONW (
    echo No se encontro Python. Extrae el ZIP portable o sigue el README.
    pause
    exit /b 1
)
start "" "%PYTHONW%" -B "%~dp0clasica.py"
exit /b

:portable
set /p PORTABLE=<"%~dp0.dev-portable"
if exist "%PORTABLE%\Python\pythonw.exe" (
    set "PYTHONW=%PORTABLE%\Python\pythonw.exe"
    set "PYTHONPATH=%PORTABLE%"
    set "PASARELA_MOTOR=%PORTABLE%\motor"
)
exit /b
