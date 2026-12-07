@echo off
REM ===========================================================
REM TEKA EYE - Windows host build script
REM
REM Produces the distributable layout:
REM     TEKA_EYE_USB\
REM         TEKA_EYE.exe (+ frozen support files)
REM         config\
REM         assets\
REM         logs\
REM         documentation\
REM
REM USB usage policy: the bundle is launched MANUALLY by the owner
REM from the removable drive. No autorun.inf is created here and
REM none should ever be added to the bundle.
REM ===========================================================
setlocal
cd /d "%~dp0.."

echo [1/5] Creating isolated build environment...
if not exist .venv-build (
    python -m venv .venv-build || goto :fail
)
call .venv-build\Scripts\activate.bat || goto :fail

echo [2/5] Installing pinned dependencies...
python -m pip install --upgrade pip || goto :fail
python -m pip install -r requirements.txt || goto :fail
python -m pip install "pyinstaller>=6,<7" || goto :fail

echo [3/5] Building the windowed host bundle...
pyinstaller --clean --noconfirm packaging\teka_eye.spec --distpath dist --workpath build || goto :fail

echo [4/5] Assembling the TEKA_EYE_USB layout...
if exist TEKA_EYE_USB rmdir /s /q TEKA_EYE_USB
mkdir TEKA_EYE_USB
xcopy /E /I /Y dist\TEKA_EYE\* TEKA_EYE_USB\
mkdir TEKA_EYE_USB\config
mkdir TEKA_EYE_USB\assets
mkdir TEKA_EYE_USB\logs
mkdir TEKA_EYE_USB\documentation
if exist documentation xcopy /E /I /Y documentation\* TEKA_EYE_USB\documentation\
if exist assets xcopy /E /I /Y assets\* TEKA_EYE_USB\assets\

echo [5/5] Build complete.
echo Copy TEKA_EYE_USB to removable media and run TEKA_EYE.exe manually.
endlocal
exit /b 0

:fail
echo.
echo BUILD FAILED - fix the error above and re-run build_windows.bat.
endlocal
exit /b 1
