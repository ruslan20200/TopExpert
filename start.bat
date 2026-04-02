@echo off
echo =========================================
echo TopExpert Telegram Bots Launcher
echo =========================================

echo Stopping any previously running bot instances...
taskkill /FI "WINDOWTITLE eq Admin Bot" /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq Test Bot" /F >nul 2>&1
timeout /t 2 /nobreak >nul

cd ..
echo Installing dependencies from requirements.txt...
pip install -r topexpert\requirements.txt

echo.
echo Starting Admin Bot in a new window...
start "Admin Bot" cmd /k "python -m topexpert.admin_bot"

echo Starting Test Bot in a new window...
start "Test Bot" cmd /k "python -m topexpert.test_bot"

echo.
echo Both bots have been launched successfully!
echo You can check the new console windows for their logs.
pause
