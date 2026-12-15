@echo off
rem panel-stop.bat - stop the Sim390 System Control Panel.
rem Stops only the Python process running sim390panel.py; the mail relay,
rem rssgate.py and Sim390 itself are left alone.
powershell -NoProfile -Command "$p = Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe' or Name='python.exe'\" | Where-Object { $_.CommandLine -like '*sim390panel.py*' }; if ($p) { $p | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }; 'Panel stopped.' } else { 'The panel was not running.' }"
timeout /t 4 >nul
