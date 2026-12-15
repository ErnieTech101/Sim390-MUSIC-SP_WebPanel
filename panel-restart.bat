@echo off
rem panel-restart.bat - stop the panel, then start it again (after copying in a new version)
cd /d "%~dp0"
call panel-stop.bat
call panel-start.bat
