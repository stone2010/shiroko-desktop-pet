@echo off
chcp 936 >nul
cd /d "%~dp0"

if exist ".venv\Scripts\pythonw.exe" goto run

echo ================================================
echo   砂狼白子 Q版桌宠 - 首次运行初始化
echo ================================================
echo.

where python >nul 2>nul
if errorlevel 1 goto nopython

echo [1/2] 创建虚拟环境 .venv ...
python -m venv .venv
if errorlevel 1 goto venvfail

echo [2/2] 安装依赖 PySide6（约 100MB，只需装一次）...
".venv\Scripts\python.exe" -m pip install --upgrade pip -q
".venv\Scripts\python.exe" -m pip install -r requirements.txt -q
if errorlevel 1 goto pipfail

echo.
echo 初始化完成，正在启动...
echo.
goto run

:nopython
echo [错误] 没找到 Python。
echo.
echo 请先安装 Python 3.9 或更新版本：
echo     https://www.python.org/downloads/
echo 安装时务必勾选 "Add Python to PATH"。
echo.
pause
exit /b 1

:venvfail
echo [错误] 虚拟环境创建失败。
pause
exit /b 1

:pipfail
echo [错误] 依赖安装失败，请检查网络后重试。
pause
exit /b 1

:run
start "" ".venv\Scripts\pythonw.exe" "%~dp0pet.py"
exit /b 0
