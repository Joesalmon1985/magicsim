@echo off
rem Double-click me: you against XMage's own AI at its highest skill, on our three best Bracket 3 decks. It asks which deck you want.
title You against XMage's AI, Bracket 3
call "%~dp0race.cmd" play --xmage-b3 %*
echo.
pause
