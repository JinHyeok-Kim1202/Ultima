@echo off
setlocal
cd /d %~dp0

if not exist .venv (
    echo [1/4] Python virtual environment creating...
    python -m venv .venv || goto :error
)

call .venv\Scripts\activate.bat || goto :error

echo [2/4] Installing dependencies...
python -m pip install -r requirements.txt || goto :error

if not exist .env (
    echo [3/4] Creating .env from .env.example...
    copy .env.example .env > nul
    echo.
    echo .env file has been created.
    echo Set DISCORD_BOT_TOKEN in .env, or set DISCORD_DRY_RUN=true for a local test.
    echo.
    pause
)

echo [4/4] Starting server at http://localhost:8000
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
exit /b 0

:error
echo.
echo Failed to start the project.
pause
exit /b 1
