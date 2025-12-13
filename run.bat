<<<<<<< HEAD
@echo off
title Cancer Insight Lab
cd /d "%~dp0"

echo [1/3] Activating virtual environment...
call venv\Scripts\activate

echo [2/3] Starting Streamlit UI in background...
start "Streamlit" /min cmd /c "streamlit run ui.py --server.port=8501 --server.headless=true"

echo [3/3] Waiting for UI to be ready...
:check
timeout /t 1 >nul
tasklist /fi "windowtitle eq Streamlit*" | find /i "cmd.exe" >nul
if errorlevel 1 goto check

:: Ждём дополнительно 2 секунды на инициализацию Streamlit
timeout /t 2 >nul

echo [OK] Opening browser...
start http://localhost:8501

echo [DONE] Ready! Ask questions in the terminal below.
=======
@echo off
title Cancer Insight Lab
cd /d "%~dp0"

echo [1/3] Activating virtual environment...
call venv\Scripts\activate

echo [2/3] Starting Streamlit UI in background...
start "Streamlit" /min cmd /c "streamlit run ui.py --server.port=8501 --server.headless=true"

echo [3/3] Waiting for UI to be ready...
:check
timeout /t 1 >nul
tasklist /fi "windowtitle eq Streamlit*" | find /i "cmd.exe" >nul
if errorlevel 1 goto check

:: Ждём дополнительно 2 секунды на инициализацию Streamlit
timeout /t 2 >nul

echo [OK] Opening browser...
start http://localhost:8501

echo [DONE] Ready! Ask questions in the terminal below.
>>>>>>> c333827 (Add ENTERPRISE.md and update README)
cmd /c "python agent.py"