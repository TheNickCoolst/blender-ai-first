@echo off
rem Windows: double-click to start the GUI (T3 Code with the live 3D view of Blender).
cd /d "%~dp0.."
where py >nul 2>nul && (py -3 gui\t3code.py run %*) || (python gui\t3code.py run %*)
if errorlevel 1 pause
