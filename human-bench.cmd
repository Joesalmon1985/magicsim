@echo off
rem Blind human-versus-CSI-001 Blue Farm goldfish benchmark. See docs\cedh\bluefarm\human-benchmark.md.
rem   human-bench next      play the next game (asks before each further game)
rem   human-bench status    how far you are
"%~dp0.venv\Scripts\python.exe" "%~dp0scripts\human_bench.py" %*
