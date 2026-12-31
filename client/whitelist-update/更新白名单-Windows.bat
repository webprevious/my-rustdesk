@echo off
rem 更新 RustDesk 白名单（保留本机 ID）— 双击运行，会自动请求管理员权限
rem 需要与同目录的 Update-Whitelist.ps1 一起使用
net session >nul 2>&1
if errorlevel 1 (
  echo Requesting administrator privileges...
  echo Set UAC = CreateObject^("Shell.Application"^) > "%TEMP%\rdwl.vbs"
  echo UAC.ShellExecute "%~f0", "", "", "runas", 1 >> "%TEMP%\rdwl.vbs"
  cscript //nologo "%TEMP%\rdwl.vbs"
  del "%TEMP%\rdwl.vbs" >nul 2>&1
  exit /b
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Update-Whitelist.ps1"
echo.
pause
