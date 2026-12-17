@echo off
chcp 65001 >nul
cd /d "%~dp0"

rem 优先用 pythonw（不带黑框）；没有就退回 python
where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw "%~dp0main.py"
) else (
    python "%~dp0main.py"
)
