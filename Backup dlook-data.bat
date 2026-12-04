@echo off
rem E-paper D Look Conductor - back up the D Look project's data
rem (dlook-data\) to a dated zip next to this repository folder, e.g.
rem ..\dlook-data-20261204-1830.zip. The zip holds everything the D Look UI
rem keeps: CSV files, the timeline and unit assignment (show.json), the undo
rem history and this PC's fleet.json if there is one. Unzip it into a fresh
rem clone on another PC (so that dlook-data\files\... exists there) and
rem Start D Look Conductor.bat shows the same project.
title Backup dlook-data
cd /d "%~dp0"
if not exist "dlook-data\" (
  echo No dlook-data folder here yet - nothing to back up.
  pause
  exit /b 1
)
for /f "tokens=1-5 delims=/:. " %%a in ("%date% %time%") do set STAMP=%%a%%b%%c-%%d%%e
set STAMP=%STAMP: =0%
set OUT=..\dlook-data-%STAMP%.zip
powershell -NoProfile -Command "Compress-Archive -Path 'dlook-data' -DestinationPath '%OUT%' -Force"
if errorlevel 1 (
  echo Backup failed.
  pause
  exit /b 1
)
for %%F in ("%OUT%") do echo Saved %%~fF (%%~zF bytes)
pause
