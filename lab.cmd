@echo off
rem Commander AI Laboratory command line. Examples:
rem   lab play                         (you vs three Claude opponents, configs\human-vs-3-claude.toml)
rem   lab sim --config configs\native-4.toml --games 20
rem   lab deck check decks\mine\licia.txt
rem   lab report runs
rem   lab export runs --out datasets\v1
"%~dp0.venv\Scripts\python.exe" -m commander_lab %*
