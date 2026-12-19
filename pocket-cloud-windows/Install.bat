@echo off
setlocal EnableExtensions
cd /d "%~dp0"

echo ============================================================
echo   PocketVault Windows - Transparent Guided Installer
echo ============================================================
echo.
echo Everything stays inside this folder:
echo   %CD%
echo No system files or Windows Registry startup entries are changed.
echo.

echo [Step 1/4] Checking Python 3.10+...
set "PY_CMD="
where py >nul 2>&1 && (
  py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1 && set "PY_CMD=py -3"
)
if not defined PY_CMD (
  where python >nul 2>&1 && (
    python -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1 && set "PY_CMD=python"
  )
)
if not defined PY_CMD (
  echo.
  echo Python 3.10 or newer was not found on this PC.
  echo Please install Python from the official website:
  echo   https://www.python.org/downloads/
  echo IMPORTANT: Check "Add python.exe to PATH" during installation, then run Install.bat again.
  pause
  exit /b 1
)
echo Found Python via: %PY_CMD%
echo.

echo [Step 2/4] Creating private Python virtual environment (.venv)...
if not exist ".venv\Scripts\python.exe" (
  %PY_CMD% -m venv .venv
  if errorlevel 1 (
    echo Failed to create .venv.
    pause
    exit /b 1
  )
)
echo Installing required open-source packages from requirements.txt...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\pip.exe" install -r requirements.txt
if errorlevel 1 (
  echo Failed to install Python dependencies. Check your internet connection.
  pause
  exit /b 1
)
echo.

echo [Step 3/4] Cloudflare Tunnel tool (needed only for Internet Phone Link)...
if not exist "bin" mkdir "bin"
if exist "bin\cloudflared.exe" (
  echo bin\cloudflared.exe is already present.
) else (
  echo Optional: Download official cloudflared.exe from Cloudflare's GitHub?
  echo   https://github.com/cloudflare/cloudflared/releases/latest
  choice /C YN /M "Download official cloudflared.exe now (choose N for Local/Wi-Fi only)"
  if errorlevel 2 (
    echo Skipped cloudflared download. You can install it later inside Settings.
  ) else (
    powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-WebRequest -Uri 'https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe' -OutFile 'bin\cloudflared.exe'"
    if errorlevel 1 (
      echo Warning: Could not download cloudflared.exe. You can retry inside the app Settings.
    ) else (
      echo Downloaded bin\cloudflared.exe successfully.
    )
  )
)
echo.

echo [Step 4/4] Creating Desktop Shortcut...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ws = New-Object -ComObject WScript.Shell; $s = $ws.CreateShortcut([Environment]::GetFolderPath('Desktop') + '\PocketVault.lnk'); $s.TargetPath = '%CD%\Start-PocketVault.vbs'; $s.WorkingDirectory = '%CD%'; $s.Description = 'PocketVault Personal Cloud & Stream'; $s.Save()"
echo Desktop shortcut created: PocketVault
echo.
echo Installation complete! Opening PocketVault Setup Wizard now...
start "" "%CD%\Start-PocketVault.vbs"
exit /b 0
