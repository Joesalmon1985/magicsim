@echo off
rem Double-click me: you against the new pilot on its three best Bracket 4 decks, a new deal every time. It asks which deck you want.
title You against the best Bracket 4 decks
call "%~dp0race.cmd" play --b4 %*
echo.
pause
