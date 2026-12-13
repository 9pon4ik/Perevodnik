@echo off
title Hiko
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || goto folder_error
if not exist "run.py" (
    echo Extract the entire ZIP file before opening START.bat.
    goto failed
)

rem Only use installed interpreters, including on PCs with Python Install Manager.
set "PYTHON_MANAGER_AUTOMATIC_INSTALL=false"
set "PYLAUNCHER_ALLOW_INSTALL="
set "PYLAUNCHER_ALWAYS_INSTALL="
set "PYLAUNCHER_DRYRUN="
set "ready="
set "args="
if exist "%~dp0runtime\python.exe" (
    set "runner=%~dp0runtime\python.exe"
    goto run
)
set "args=-3"
for %%P in (py.exe) do set "runner=%%~$PATH:P"
if defined runner call :probe
if defined ready goto run

set "args="
for %%P in (python.exe) do set "runner=%%~$PATH:P"
rem Skip the Microsoft Store placeholder.
if /i "%runner%"=="%LOCALAPPDATA%\Microsoft\WindowsApps\python.exe" set "runner="
if defined runner call :probe
if defined ready goto run

for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*" "%ProgramFiles%\Python3*" "%LOCALAPPDATA%\Python\pythoncore-3.*") do (
    if not defined ready if exist "%%~fD\python.exe" (
        set "runner=%%~fD\python.exe"
        call :probe
    )
)
if defined ready goto run

echo Hiko needs Python 3.10 or later.
echo Install Python from https://www.python.org/downloads/windows/
echo Enable the Python launcher or add Python to PATH, then reopen START.bat.
goto failed

:probe
"%runner%" %args% -E -s -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1 && set "ready=1"
exit /b

:run
echo Starting Hiko. Keep this window open while the bot is running.
"%runner%" %args% -E -s -X utf8 run.py %*
set "result=%errorlevel%"
popd
if not "%result%"=="0" pause
exit /b %result%

:failed
popd
pause
exit /b 1

:folder_error
echo Cannot open the Hiko folder. Extract the ZIP to a local folder.
pause
exit /b 1
