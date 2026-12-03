@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion

echo ============================================================================
echo   CoverStudio Pro AI — Pembangun Otomatis .EXE & Installer Windows 11 (x64)
echo ============================================================================
echo.

cd /d "%~dp0"

REM 1. Cek Python 3.10+
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python 3.10+ belum terinstal di Windows 11 Anda.
    echo         Silakan instal Python dari https://www.python.org/downloads/
    echo         atau jalankan: winget install Python.Python.3.11
    pause
    exit /b 1
)

REM 2. Cek & Instal FFmpeg otomatis via winget jika belum ada
ffmpeg -version >nul 2>&1
if errorlevel 1 (
    echo [INFO] FFmpeg belum ditemukan. Mencoba instalasi otomatis via winget...
    winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements
    echo [INFO] Jika FFmpeg baru diinstal, tutup dan buka ulang script ini setelah selesai.
) else (
    echo [OK] FFmpeg terdeteksi.
)

REM 3. Buat virtual environment & instal dependensi
if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Membuat lingkungan virtual Python (.venv)...
    python -m venv .venv
)

echo [2/4] Menginstal dependensi PySide6, NumPy, SciPy, dan PyInstaller...
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\pip.exe install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Gagal menginstal dependensi Python. Periksa koneksi internet Anda.
    pause
    exit /b 1
)

REM 4. Kompilasi CoverStudioPro.exe via PyInstaller
echo [3/4] Membangun aplikasi native Windows 11 (CoverStudioPro.exe)...
.venv\Scripts\pyinstaller.exe --noconfirm --clean packaging\CoverStudioPro.spec
if errorlevel 1 (
    echo [ERROR] Kompilasi PyInstaller gagal.
    pause
    exit /b 1
)
echo [OK] Aplikasi siap di: dist\CoverStudioPro\CoverStudioPro.exe

REM 5. Kompilasi Installer Setup .EXE via Inno Setup 6 (otomatis deteksi)
echo [4/4] Mencari Inno Setup 6 untuk membuat Installer Setup (.exe)...
set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"

if "%ISCC%"=="" (
    echo [INFO] Inno Setup 6 belum terinstal. Mencoba instalasi via winget...
    winget install --id JRSoftware.InnoSetup -e --accept-source-agreements --accept-package-agreements >nul 2>&1
    if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
    if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
)

if not "%ISCC%"=="" (
    "%ISCC%" packaging\CoverStudioPro_Setup.iss
    echo.
    echo ============================================================================
    echo   BERHASIL! Installer Windows 11 selesai dibuat:
    echo   installer_output\CoverStudioPro_Setup_Win11_x64.exe
    echo ============================================================================
) else (
    echo.
    echo ============================================================================
    echo   BERHASIL! Aplikasi .EXE portable siap dijalankan:
    echo   dist\CoverStudioPro\CoverStudioPro.exe
    echo   (Instal Inno Setup 6 jika ingin mengemas menjadi file Setup Installer .exe)
    echo ============================================================================
)

pause
