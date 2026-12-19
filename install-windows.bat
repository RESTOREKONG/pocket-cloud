@echo off
setlocal EnableExtensions
set "TARGET_DIR=%USERPROFILE%\pocket-cloud"
set "ZIP_PATH=%TEMP%\pocket-cloud-windows.zip"
set "STAGE_DIR=%TEMP%\pocket-cloud-win-stage"

echo ============================================================
echo   pocket-cloud Windows - One-Line Installer
echo ============================================================
echo Install folder: %TARGET_DIR%
echo.

if exist "%STAGE_DIR%" rmdir /s /q "%STAGE_DIR%"
if exist "%ZIP_PATH%" del /f /q "%ZIP_PATH%"

echo [1/3] Downloading latest pocket-cloud Windows release...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; $rel = Invoke-RestMethod -Uri 'https://api.github.com/repos/RESTOREKONG/pocket-cloud/releases/latest' -Headers @{'User-Agent'='pocket-cloud-installer'}; $asset = $rel.assets | Where-Object { $_.name -like 'pocket-cloud-windows-*.zip' } | Select-Object -First 1; if (-not $asset) { throw 'Release asset not found.' }; Write-Host ('Downloading ' + $asset.name); Invoke-WebRequest -Uri $asset.browser_download_url -OutFile '%ZIP_PATH%'"
if errorlevel 1 (
  echo Download failed. Check your internet connection or download manually from:
  echo   https://github.com/RESTOREKONG/pocket-cloud/releases/latest
  pause
  exit /b 1
)

echo [2/3] Extracting into %TARGET_DIR% (preserving existing data)...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; Expand-Archive -Path '%ZIP_PATH%' -DestinationPath '%STAGE_DIR%' -Force; $exe = Get-ChildItem -Path '%STAGE_DIR%' -Filter 'PocketVault.exe' -Recurse | Select-Object -First 1; if (-not $exe) { throw 'PocketVault.exe not found inside ZIP.' }; $src = $exe.Directory.FullName; New-Item -ItemType Directory -Force -Path '%TARGET_DIR%' | Out-Null; Get-ChildItem -Path $src -Force | Where-Object { $_.Name -notin @('config','storage','logs','run','bin') } | ForEach-Object { Copy-Item -Path $_.FullName -Destination '%TARGET_DIR%' -Recurse -Force }"
if errorlevel 1 (
  echo Extraction failed.
  pause
  exit /b 1
)

del /f /q "%ZIP_PATH%" >nul 2>&1
rmdir /s /q "%STAGE_DIR%" >nul 2>&1

echo [3/3] Creating Desktop shortcut and launching pocket-cloud...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ws = New-Object -ComObject WScript.Shell; $s = $ws.CreateShortcut([Environment]::GetFolderPath('Desktop') + '\pocket-cloud.lnk'); $s.TargetPath = '%TARGET_DIR%\PocketVault.exe'; $s.WorkingDirectory = '%TARGET_DIR%'; $s.Description = 'pocket-cloud Personal Server'; $s.Save()"

start "" "%TARGET_DIR%\PocketVault.exe"
echo Installed to %TARGET_DIR%!
exit /b 0
