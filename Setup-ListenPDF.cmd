@echo off
setlocal
pushd "%~dp0" || exit /b 1

if not exist ".venv\Scripts\python.exe" (
    py -3.13 -m venv .venv
    if errorlevel 1 goto python_needed
)

".venv\Scripts\python.exe" -m pip install -r "backend\requirements.txt"
if errorlevel 1 goto setup_failed

echo.
echo Python dependencies installed.
if exist "listenpdf.exe" (
    echo Open listenpdf.exe to start ListenPDF.
) else (
    echo For development, install the prerequisites listed in README.md.
    echo Then run npm ci and npm run tauri dev from this folder.
    echo For the ready-to-run Windows app, download the ZIP from:
    echo https://github.com/CharmanY1n/ListenPDF/releases/latest
)
pause
popd
exit /b 0

:python_needed
echo Install Python 3.13 for Windows x64 with the Python launcher, then run setup again.
goto setup_failed

:setup_failed
echo ListenPDF setup could not finish. See the message above and try again.
pause
popd
exit /b 1
