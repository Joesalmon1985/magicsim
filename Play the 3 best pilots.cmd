@echo off
rem Double-click me: you against the three best pilots (Hashaton, Sisay, Kinnan), a new deal every time. It asks which deck you want.
title You against the three best pilots
call "%~dp0race.cmd" %*
echo.
pause
