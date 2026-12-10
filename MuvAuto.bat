@echo off
rem Double-click to launch MuvAuto.
rem Uses pythonw.exe so no console window pops up over the game.
setlocal
cd /d "%~dp0"

set "PYW="
for %%P in (
  "%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe"
  "%LOCALAPPDATA%\Programs\Python\Python311\pythonw.exe"
  "C:\Python312\pythonw.exe"
  "C:\Python311\pythonw.exe"
) do if exist %%P set "PYW=%%~P"

if not defined PYW for /f "delims=" %%P in ('where pythonw 2^>nul') do set "PYW=%%P"

if defined PYW goto :run_pyw

where python >nul 2>nul
if errorlevel 1 goto :no_python

echo [MuvAuto] pythonw.exe not found, falling back to python.exe
python run.py %*
pause
exit /b 0

:run_pyw
start "" "%PYW%" run.py %*
exit /b 0

:no_python
echo [MuvAuto] Python not found. Install Python 3.11 or 3.12 first.
pause
exit /b 1
