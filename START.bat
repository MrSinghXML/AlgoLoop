@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
if exist "runtime\python.exe" goto launch
if exist "AlgoLoop\runtime\python.exe" goto nested
if not exist "AlgoLoop-Windows-x64.zip" goto missing
if exist "AlgoLoop" goto missing
if not exist "%SystemRoot%\System32\tar.exe" goto missing
echo Extracting AlgoLoop. This can take a minute...
"%SystemRoot%\System32\tar.exe" -xf "AlgoLoop-Windows-x64.zip"
if errorlevel 1 goto missing
:nested
cd /d "AlgoLoop" || goto missing
:launch
if not exist "portable.py" goto missing
if not exist "runtime\python312._pth" goto missing
if not exist "v2\web\dist\index.html" goto missing
set "PYTHONPATH="
set "PYTHONHOME="
set "VIRTUAL_ENV="
set "PATH=%CD%\runtime;%CD%\runtime\DLLs;%SystemRoot%\System32;%SystemRoot%"
set "TCL_LIBRARY=%CD%\runtime\tcl\tcl8.6"
set "TK_LIBRARY=%CD%\runtime\tcl\tk8.6"
set "NUMBA_CACHE_DIR=%CD%\storage\numba"
echo Starting AlgoLoop using the included Python...
if /i "%~1"=="--check" goto check
"runtime\python.exe" -B -u portable.py
goto result
:check
"runtime\python.exe" -B -u portable.py --check
:result
set "rc=%errorlevel%"
if "%rc%"=="0" goto done
echo AlgoLoop could not start. See the message above.
if /i not "%~1"=="--check" pause
goto done
:missing
echo Extract the complete AlgoLoop ZIP to a writable local folder and run START.bat inside it.
echo Keep the included runtime, source files and web folder together.
set "rc=1"
if /i not "%~1"=="--check" pause
:done
popd
exit /b %rc%
