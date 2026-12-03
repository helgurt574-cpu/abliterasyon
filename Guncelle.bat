@echo off
rem Abliteration Lab: GitHub'daki en yeni surume gunceller (kurulum ve sonuclar kalir). Cift tiklayin.
chcp 65001 >nul
title Abliteration Lab guncelleme
if not exist "%~dp0.venv\Scripts\python.exe" (echo Once Kur.bat ile kurun. & pause & exit /b 1)
"%~dp0.venv\Scripts\python.exe" "%~dp0kurulum\guncelle.py"
set KOD=%ERRORLEVEL%
echo.
if not "%ABL_SESSIZ%"=="1" pause
exit /b %KOD%
