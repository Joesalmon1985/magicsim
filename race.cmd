@echo off
rem You against the three fastest pilots (Kinnan, Blue Farm, Sisay) on a new deal; every action is recorded.
rem Usage: race.cmd [rogthras^|sisay^|bluefarm^|kinnan] [--interactive]      race.cmd review      race.cmd list
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONHASHSEED=0
set COMMANDER_LAB_DETERMINISTIC=1
set PY="%~dp0..\CommanderAILab\.venv\Scripts\python.exe"
if "%~1"=="review" ( %PY% scripts\race.py review %2 & goto :eof )
if "%~1"=="list" ( %PY% scripts\race.py list & goto :eof )
set DECK=%~1
if "%DECK%"=="" set DECK=rogthras
%PY% scripts\race.py play %DECK% %2
