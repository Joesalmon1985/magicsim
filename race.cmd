@echo off
rem You against the three fastest pilots (Kinnan, Blue Farm, Sisay) on a new deal; every action is recorded.
rem Usage: race.cmd [rogthras^|sisay^|bluefarm^|kinnan] [--interactive]      race.cmd review      race.cmd list
rem        race.cmd deal tr-r14-ia-seen-05 sisay     (a recorded training game again, you in that deck's seat)
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONHASHSEED=0
set COMMANDER_LAB_DETERMINISTIC=1
set PY="%~dp0..\CommanderAILab\.venv\Scripts\python.exe"
if "%~1"=="review" ( %PY% scripts\race.py review %2 & goto :eof )
if "%~1"=="deal" ( %PY% scripts\race.py deal %2 %3 & goto :eof )
if "%~1"=="list" ( %PY% scripts\race.py list & goto :eof )
if "%~1"=="play" shift /1
set DECK=%~1
if "%DECK%"=="" set DECK=rogthras
%PY% scripts\race.py play %DECK% %2
