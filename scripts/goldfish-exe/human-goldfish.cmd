@echo off
rem Human goldfish benchmark (see docs\cedh\HUMAN-GOLDFISH.md in the main checkout).
rem   human-goldfish sisay list       the games: number, seat to join as, opponents, played or not
rem   human-goldfish sisay 3          play game 3
rem   human-goldfish sisay next       play the next game you have not finished
rem   human-goldfish sisay status
rem   human-goldfish sisay menu       pick from the list (what the exe runs)
if "%~1"=="" (
  echo Usage: human-goldfish ^<deck^> list ^| next ^| status ^| ^<number^>      deck: sisay ^(bluefarm, kinnan, rogthras when set up^)
  exit /b 2
)
set "MAIN=%~dp0..\CommanderAILab"
rem Readiness gate: a NOT-READY.txt next to this file (while Claude prepares a benchmark) means no game can start.
if exist "%~dp0NOT-READY.txt" (
  echo.
  echo   This goldfish benchmark is not ready yet: Claude is still preparing and checking the games.
  echo   Nothing has been started. Please try again later.
  echo.
  pause
  exit /b 3
)
set "DECK=%~1"
set "WHAT=%~2"
if "%WHAT%"=="" set "WHAT=list"
set "PY=%MAIN%\.venv\Scripts\python.exe"
if /i "%WHAT%"=="menu"   ("%PY%" "%MAIN%\scripts\human_goldfish.py" menu --deck %DECK% & exit /b)
if /i "%WHAT%"=="list"   ("%PY%" "%MAIN%\scripts\human_goldfish.py" list --deck %DECK% & exit /b)
if /i "%WHAT%"=="status" ("%PY%" "%MAIN%\scripts\human_goldfish.py" status --deck %DECK% & exit /b)
"%PY%" "%MAIN%\scripts\human_goldfish.py" play --deck %DECK% %WHAT%
