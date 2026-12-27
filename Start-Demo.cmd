@echo off
cd /d "%~dp0"
docker compose build api && docker compose up --no-build --wait --wait-timeout 240
if errorlevel 1 (
  echo Start fehlgeschlagen. Bitte Docker Desktop und die Ausgabe oben pruefen.
  pause
  exit /b 1
)
start "" http://127.0.0.1:8062
echo Beenden mit docker compose down
