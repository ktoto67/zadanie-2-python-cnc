@echo off
setlocal
set "PYTHON_EXE="

if exist ".venv\Scripts\python.exe" (
    set "PYTHON_EXE=.venv\Scripts\python.exe"
) else if exist "..\.venv\Scripts\python.exe" (
    set "PYTHON_EXE=..\.venv\Scripts\python.exe"
) else (
    where python >nul 2>nul
    if not errorlevel 1 (
        set "PYTHON_EXE=python"
    )
)

if "%PYTHON_EXE%"=="" (
    echo Chyba: Python alebo virtualne prostredie .venv nebolo najdene.
    exit /b 1
)

"%PYTHON_EXE%" build_exe.py
if errorlevel 1 exit /b %errorlevel%

echo Hotovo: dist\Artem_Lavrishko_Zadanie2.exe
