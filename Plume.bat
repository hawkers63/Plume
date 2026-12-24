@echo off
REM ---------------------------------------------------------------------------
REM  Plume - French <-> English conversation helper
REM  Convenient source launcher. Double-click, or run from a terminal.
REM  Arguments are passed on, for example:  Plume.bat --import "notes.docx"
REM
REM  Plume starts without a console and this window closes at once (v2.10).
REM  To see a startup error, run this in a terminal instead:  py -3 plume.py
REM ---------------------------------------------------------------------------
setlocal

REM Stop if this folder cannot be reached (unlike cd, pushd accepts UNC paths),
REM then go back, so a relative --import path still means the caller's folder.
pushd "%~dp0" || exit /b 1
popd

REM Prefer the windowless py launcher; fall back to pythonw. Look on PATH only:
REM cmd would otherwise try the caller's folder first.
set "NoDefaultCurrentDirectoryInExePath=1"
set "PLUME_PYTHON="
where $PATH:pythonw >nul 2>nul && set "PLUME_PYTHON=pythonw"
where $PATH:pyw >nul 2>nul && set "PLUME_PYTHON=pyw -3"
if not defined PLUME_PYTHON (
    >&2 echo Plume needs Python 3.10 or newer: neither pyw nor pythonw is on PATH.
    exit /b 1
)
start "" %PLUME_PYTHON% "%~dp0plume.py" %*
endlocal
