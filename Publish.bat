@echo off
cd /d "%~dp0"
title Stux on Wax - publish to GitHub
where git >nul 2>&1 || (echo Git is not installed. Get it from https://git-scm.com/download/win then run this again. & pause & exit /b 1)
if not exist ".git" (
  echo First-time setup: linking this folder to github.com/stuartmcneil/Stux-on-Wax ...
  git init -b main >nul
  git remote add origin https://github.com/stuartmcneil/Stux-on-Wax.git
  echo Fetching what is already on GitHub...
  git fetch origin || (echo Could not reach GitHub - check your connection and try again. & pause & exit /b 1)
  git reset --soft origin/main >nul 2>&1 || git reset --soft origin/master >nul 2>&1
  git config core.autocrlf false
  echo Linked.
)
git config user.name >nul 2>&1 || git config user.name "Stuart McNeil"
git config user.email >nul 2>&1 || git config user.email "stuartmcneil@users.noreply.github.com"
git add -A
git commit -m "Refresh %date% %time:~0,5%" >nul 2>&1 && echo Committed changes. || echo Nothing has changed since the last publish.
echo Pushing to GitHub (a sign-in window may appear the first time)...
git push -u origin main
if errorlevel 1 (echo. & echo Push failed - see the message above. & pause & exit /b 1)
echo.
echo Published. The site updates in a minute or two: https://stuartmcneil.github.io/Stux-on-Wax/
pause
