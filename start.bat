@echo off
echo.
echo  ============================================================
echo   TESTINI — AI Portfolio Intelligence Platform
echo   Starting production-grade capstone prototype...
echo  ============================================================
echo.
cd /d "%~dp0"
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found. Install Python 3.10+ and try again.
    pause
    exit /b 1
)
echo Installing dependencies...
pip install -r requirements.txt -q
if not exist .env copy .env.example .env >nul
echo Server starting at http://localhost:8000
echo Configure GROQ_API_KEY inside .env if you want LLM explanations.
python -m uvicorn app.main:app --reload --port 8000
pause
