@echo off
rem Buduje "Konwerter Minecraft (Rust).exe" z kodu w folderze rust\
cd /d "%~dp0rust"
where cargo >nul 2>&1 || set "PATH=%USERPROFILE%\.cargo\bin;%PATH%"
python tools\gen_data.py
cargo build --release || (echo Blad kompilacji & pause & exit /b 1)
copy /y "target\release\konwerter.exe" "..\Konwerter Minecraft (Rust).exe" >nul
echo Gotowe: Konwerter Minecraft (Rust).exe
pause
