@echo off
cd /d "%~dp0"
if not exist ".git" exit /b 0
git add -A >> refresh_plex.log 2>&1
git commit -m "Auto refresh %date%" >> refresh_plex.log 2>&1
git push origin main >> refresh_plex.log 2>&1
