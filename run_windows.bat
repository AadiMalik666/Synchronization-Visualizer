@echo off
rem Builds the engine if needed and opens the GUI on Windows.
rem Needs Python 3 and MSYS2 gcc (ucrt64). The official build is "make" on Linux.
setlocal
cd /d "%~dp0"
if exist "C:\msys64\ucrt64\bin\gcc.exe" set "PATH=C:\msys64\ucrt64\bin;%PATH%"
if not exist build mkdir build
gcc -std=c11 -O2 -D_POSIX_C_SOURCE=200809L -Iinclude src\*.c -o build\syncviz.exe -pthread -static
if errorlevel 1 (
    echo The engine could not be built. Close any running copy and check that gcc is installed.
    pause
    exit /b 1
)
start "" pythonw gui\app.py
