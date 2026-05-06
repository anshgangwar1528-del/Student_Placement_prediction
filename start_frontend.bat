@echo off
echo Starting React Frontend...
echo Make sure you navigate to http://localhost:5173/ in your browser!
cd /d "%~dp0frontend"
node ".\node_modules\vite\bin\vite.js"
pause
