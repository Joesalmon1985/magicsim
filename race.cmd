@echo off
rem You against the three best pilots (Hashaton, Sisay, Kinnan), each on its own deck. A new deal every time; every action is recorded.
rem   race.cmd                      asks which deck you want
rem   race.cmd rogsi                bluefarm, kinnan, sisay, rogthras, rogsi or hashaton
rem   race.cmd "Ral V2"             any deck in your XMage deck folder, by its name or a part of it
rem     --no-mirror                 if you bring one of their decks, the next best pilot plays instead of that one
rem     --goldfish                  they race and stop nobody
rem   race.cmd review      race.cmd list
rem   race.cmd deal tr-r14-ia-seen-05 sisay     (a recorded training game again, you in that deck's seat)
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONHASHSEED=0
set COMMANDER_LAB_DETERMINISTIC=1
set LAB_PYTHON=%~dp0..\CommanderAILab\.venv\Scripts\python.exe
if not exist "%LAB_PYTHON%" echo I can't find Python at %LAB_PYTHON%. Has a folder been moved or renamed?
if not exist "%LAB_PYTHON%" exit /b 2
"%LAB_PYTHON%" scripts\race.py %*
