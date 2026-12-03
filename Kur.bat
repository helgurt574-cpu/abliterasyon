@echo off
rem Abliteration Lab: Windows kurulumu. Bu dosyaya cift tiklayin.
rem Secenekler (istege bagli): --cpu  --kisayol-yok  --test  --llama cuda^|vulkan^|cpu
chcp 65001 >nul
title Abliteration Lab kurulumu
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0kurulum\kur_windows.ps1" %*
set KOD=%ERRORLEVEL%
echo.
if "%KOD%"=="0" (echo Kurulum bitti. Masaustundeki "Abliteration Lab" kisayolu ile acin.) else (echo Kurulum hata ile durdu. Yukarida !! ile baslayan satira bakin.)
if not "%ABL_SESSIZ%"=="1" pause
exit /b %KOD%
