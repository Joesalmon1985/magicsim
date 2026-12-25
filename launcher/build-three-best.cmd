@echo off
rem Builds "Play the 3 best pilots.exe" into the folder above with the C# compiler that ships with Windows.
cd /d "%~dp0.."
"%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /optimize+ /out:"Play the 3 best pilots.exe" /reference:System.Windows.Forms.dll launcher\PlayThreeBest.cs
