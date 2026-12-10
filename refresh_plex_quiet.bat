@echo off
cd /d "%~dp0"
python plex_to_stux.py --tracks > refresh_plex.log 2>&1
python match_vinyl_plex.py >> refresh_plex.log 2>&1
python wishlist.py >> refresh_plex.log 2>&1
call publish_quiet.bat
