@echo off
rem E-paper D Look Conductor - double-click to start the Conductor for the
rem "D Look" project (one garment, 34 boards, a 30-minute timeline, no
rem music). The same program as Start Conductor.bat, but a separate
rem application: its own window title, its own port (8768; the PC show's is
rem 8765, the exhibition's 8766, Kunitachi's 8767), its own data folder
rem (dlook-data\, kept out of git) and a D LOOK badge on the page, so it can
rem never be mixed up with the other shows.
rem
rem Never run this and another Conductor against the fleet at the same time:
rem two Conductors "correct" each other's T0 and fight.
rem
rem It serves http://127.0.0.1:8768 (this PC only) and opens it in the
rem default browser. Keep this window open while you work; close it (or
rem press Ctrl+C) to stop the UI. Starting it twice just opens the page again.
title E-paper D Look Conductor
cd /d "%~dp0"

set PY=python
where python >nul 2>nul
if errorlevel 1 (
  where py >nul 2>nul
  if errorlevel 1 (
    echo Python 3.9 or newer was not found. Install it from https://www.python.org/ and try again.
    pause
    exit /b 1
  )
  set PY=py -3
)

%PY% -m conductor serve --workspace dlook-data --port 8768 --label "D LOOK" --open
if errorlevel 1 pause
