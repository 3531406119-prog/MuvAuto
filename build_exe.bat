@echo off
rem 打一个单文件 exe，产物在 dist\MuvAuto.exe
rem 双击即可；第一次会自动装 pyinstaller。
setlocal
cd /d "%~dp0"

set "PY="
for %%P in (
  "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
  "%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
  "C:\Python312\python.exe"
  "C:\Python311\python.exe"
) do if exist %%P set "PY=%%~P"
if not defined PY for /f "delims=" %%P in ('where python 2^>nul') do set "PY=%%P"
if not defined PY (
  echo [build] 找不到 python.exe，先装 Python 3.11 / 3.12。
  pause
  exit /b 1
)

"%PY%" -m pip install --quiet --upgrade pyinstaller || goto :fail

rem --onefile      单文件，双击就跑
rem --windowed     不带黑框控制台
rem --add-data     把 assets\ 里的模板一起塞进去（打包后从 _MEIPASS 读）
"%PY%" -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name MuvAuto --paths . ^
  --add-data "assets;assets" ^
  --collect-submodules muvauto ^
  run.py || goto :fail

echo.
echo [build] 好了：%CD%\dist\MuvAuto.exe
echo [build] 把这个 exe 和 extensions\ 放进同一个文件夹就能用。
pause
exit /b 0

:fail
echo.
echo [build] 失败了，看上面的报错。
pause
exit /b 1
