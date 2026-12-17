@echo off
setlocal
cd /d "%~dp0"
docker info >nul 2>&1
if errorlevel 1 (
  echo Start Docker Desktop in Linux containers mode, then try again.
  pause
  exit /b 1
)
docker compose up -d --build
if errorlevel 1 (
  echo Review the Docker error above.
  pause
  exit /b 1
)
set "OH_PORT=8080"
if exist ".env" for /f "tokens=1,2 delims==" %%a in (.env) do if "%%a"=="OH_PORT" set "OH_PORT=%%b"
echo Waiting for openHAB on localhost. First launch may take several minutes.
for /l %%i in (1,1,120) do (
  curl.exe -fsS "http://127.0.0.1:%OH_PORT%/static/machine.html" >nul 2>&1 && goto ready
  timeout /t 3 /nobreak >nul
)
echo Run docker compose logs --tail 50 openhab
pause
exit /b 1
:ready
start "" "http://127.0.0.1:%OH_PORT%/static/machine.html"
echo For initial setup, open http://127.0.0.1:%OH_PORT%/
echo Stop the system with: docker compose down
pause
