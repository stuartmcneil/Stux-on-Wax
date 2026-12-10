@echo off
cd /d "%~dp0"
title Stux on Wax - refreshing from Plex
echo Refreshing the Plex library and track lists (a few minutes; longer if lots has changed)...
echo.
python plex_to_stux.py --tracks > refresh_plex.log 2>&1
python match_vinyl_plex.py >> refresh_plex.log 2>&1
python wishlist.py >> refresh_plex.log 2>&1
type refresh_plex.log
echo.
echo Finished. This output is also saved in refresh_plex.log
echo Press any key to open the catalogue...
pause >nul
start "" "index.html"
