# CoverStudio Pro AI — Panduan Build `.EXE` di GitHub Actions & Windows 11

**CoverStudio Pro AI** adalah aplikasi desktop Windows 11 (64-bit) bertema elegan *Obsidian & Champagne Gold* untuk membuat cover lagu lintas **12 genre musik**, **24 gaya aransemen studio**, serta pilihan **Suara Asli / Suara Cewek / Suara Cowok**.

---

## Opsi 1: Build `.EXE` Otomatis Langsung di GitHub (Tanpa Instal Python di PC)

Repository ini sudah dilengkapi workflow **GitHub Actions** (`.github/workflows/build-windows-exe.yml`) yang berjalan otomatis di server `windows-latest` untuk membangun:
- **`CoverStudioPro_Setup_Win11_x64.exe`** (Installer resmi Windows 11, sudah termasuk FFmpeg di dalamnya)
- **`CoverStudioPro_Portable_Win11_x64.zip`** (Versi portable tanpa instalasi)

### Cara Pakai di GitHub:
1. Buat repository baru di GitHub (bisa **Private** atau **Public**), lalu ekstrak isi `CoverStudioPro_Windows11` dan unggah/push ke branch `main`:
   ```bash
   git init
   git add .
   git commit -m "Initial commit CoverStudio Pro AI"
   git branch -M main
   git remote add origin https://github.com/USERNAME_ANDA/CoverStudioPro.git
   git push -u origin main
   ```
2. Buka tab **Actions** di GitHub → klik workflow **`Build CoverStudio Pro AI (.EXE Windows 11)`**.
   - Build berjalan otomatis setiap kali `push` ke `main`, atau bisa Anda picu kapan saja lewat tombol **Run workflow**.
   - Centang **`create_release`** (atau push tag versi seperti `git tag v1.0.0 && git push origin v1.0.0`) agar file `.exe` otomatis muncul di halaman **Releases**.
3. Setelah selesai (~3–5 menit), unduh **`CoverStudioPro-Windows11-x64`** pada bagian **Artifacts** (atau langsung dari halaman **Releases**), lalu jalankan **`CoverStudioPro_Setup_Win11_x64.exe`** di Windows 11 Anda.

---

## Opsi 2: Build Lokal di Windows 11 (1-Klik)

1. Ekstrak folder `CoverStudioPro_Windows11` dan pastikan **Python 3.10+** terinstal (`winget install Python.Python.3.11`).
2. Klik dua kali **`Build_EXE_dan_Installer_Win11.bat`** untuk membangun `dist\CoverStudioPro\CoverStudioPro.exe` dan `installer_output\CoverStudioPro_Setup_Win11_x64.exe`.
3. Atau klik dua kali **`Jalankan_Langsung_Win11.bat`** untuk langsung membuka aplikasi tanpa proses kompilasi.

## Opsional: Pemisahan Vokal AI Demucs v4 (GPU NVIDIA / CPU)

```bat
.venv\Scripts\pip.exe install -r requirements-ai-gpu.txt
```
