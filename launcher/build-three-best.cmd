@echo off
rem Builds "Play the 3 best pilots.exe" into the folder above with the C# compiler that ships with Windows.
rem   build-three-best.cmd current      "Play the 3 best pilots (current).exe", for the play folder CommanderAILab-race-current
cd /d "%~dp0.."
set NAME=Play the 3 best pilots
set MORE=
if "%~1"=="current" set NAME=Play the 3 best pilots (current)
if "%~1"=="current" set MORE=/define:CURRENT
"%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /optimize+ %MORE% /out:"%NAME%.exe" /reference:System.Windows.Forms.dll launcher\PlayThreeBest.cs
