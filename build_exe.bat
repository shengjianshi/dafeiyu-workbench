@echo off
cd /d "%~dp0"
echo [1/4] Building onedir (spec: FatFishWorkbench-dir.spec, 含 QtWebEngine)...
python -m PyInstaller --noconfirm --clean FatFishWorkbench-dir.spec
if errorlevel 1 (
  echo BUILD FAILED. See messages above.
  pause
  exit /b 1
)
echo [2/4] Installing to %%LOCALAPPDATA%%\FatFishWorkbench...
powershell -NoProfile -Command "$d = Join-Path $env:LOCALAPPDATA 'FatFishWorkbench'; if (Test-Path $d) { Remove-Item $d -Recurse -Force }; New-Item -ItemType Directory -Path $d -Force | Out-Null; Copy-Item 'dist\FatFishWorkbench\*' $d -Recurse -Force"
echo [3/4] Creating desktop shortcut...
powershell -NoProfile -Command "$d = Join-Path $env:LOCALAPPDATA 'FatFishWorkbench'; $exe = Join-Path $d 'FatFishWorkbench.exe'; $lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) (-join ([char]0x5927,[char]0x80A5,[char]0x9C7C,[char]0x5DE5,[char]0x4F5C,[char]0x53F0) + '.lnk'); $w = New-Object -ComObject WScript.Shell; $s = $w.CreateShortcut($lnk); $s.TargetPath = $exe; $s.WorkingDirectory = $d; $s.IconLocation = \"$exe,0\"; $s.Save()"
echo [4/4] Done. Desktop shortcut points at %LOCALAPPDATA%\FatFishWorkbench
pause
