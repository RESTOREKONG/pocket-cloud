@echo off
setlocal
cd /d "%~dp0"

if exist "%~dp0PocketVault.exe" (
  start "" "%~dp0PocketVault.exe" %*
  exit /b 0
)

if not exist "%~dp0.venv\Scripts\python.exe" (
  echo PocketVault is not installed yet. Running Install.bat...
  call "%~dp0Install.bat"
  exit /b %errorlevel%
)

if exist "%~dp0.venv\Scripts\pythonw.exe" (
  start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0host\launcher.py" %*
) else (
  "%~dp0.venv\Scripts\python.exe" "%~dp0host\launcher.py" %*
)
exit /b 0
