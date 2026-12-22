@echo off
rem Starts the downloader on Windows and installs Python first if it is missing.
rem Double-click it, or run: start.bat "<Google Drive link>" --to "<destination>"
setlocal

call :find_python
if defined PY goto run

echo Python is not installed. Installing it now...
winget install --exact --id Python.Python.3.14 --source winget --scope user --silent --accept-package-agreements --accept-source-agreements
call :find_python
if defined PY goto run

echo.
echo Python could not be installed automatically.
echo Install it from https://www.python.org/downloads/ and run start.bat again.
if "%~1"=="" pause
exit /b 1

:run
%PY% "%~dp0main.py" %*
set "RESULT=%ERRORLEVEL%"
if "%~1"=="" pause
exit /b %RESULT%

:find_python
rem Windows has a fake python command that only opens the Store, so run each one to check it.
set "PY="
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do call :try_python "%%D\python.exe"
if not defined PY call :try_python python
if not defined PY call :try_python py
exit /b 0

:try_python
%1 -c "import sys; sys.exit(sys.version_info[:2] < (3, 8))" >nul 2>&1
if not errorlevel 1 set PY=%1
exit /b 0
