@echo off
rem panel-start.bat - start the Sim390 System Control Panel (keep beside sim390panel.py)
cd /d "%~dp0"
powershell -NoProfile -Command "if (Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe' or Name='python.exe'\" | Where-Object { $_.CommandLine -like '*sim390panel.py*' }) { exit 1 } else { exit 0 }"
if errorlevel 1 (
  echo The panel is already running. Use panel-stop.bat first if you want to restart it.
  goto :end
)
start "" pythonw sim390panel.py --lan --allow-control
echo Panel started. Open http://127.0.0.1:8390/ here, or http://<this-pc-address>:8390/ from another PC.
:end
timeout /t 4 >nul
