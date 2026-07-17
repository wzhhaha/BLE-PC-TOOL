@echo off
setlocal
cd /d "%~dp0"
title BLE Tool - Build dist

echo.
echo ========================================
echo   Building BLE Tool into dist
echo ========================================
echo.

powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0build_exe.ps1"
set "BUILD_EXIT_CODE=%ERRORLEVEL%"
if errorlevel 1 goto build_failed

echo.
echo ========================================
echo   Build completed successfully
echo   Output directory: %~dp0dist
echo ========================================
echo.
if defined BLE_BUILD_NO_PAUSE exit /b 0
pause
exit /b 0

:build_failed
echo.
echo ========================================
echo   Build failed with exit code: %BUILD_EXIT_CODE%
echo   Review the error output above.
echo   If the EXE is locked, close the running BLE Tool first.
echo ========================================
echo.
if defined BLE_BUILD_NO_PAUSE exit /b %BUILD_EXIT_CODE%
pause
exit /b %BUILD_EXIT_CODE%
