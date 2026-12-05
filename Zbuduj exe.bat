@echo off
rem Buduje "Konwerter Minecraft.exe" (jeden plik) z kodu w tym folderze.
cd /d "%~dp0"
python -m pip install --quiet pyinstaller numpy tkinterdnd2 customtkinter pillow
python -m PyInstaller --noconfirm --onefile --windowed --name "Konwerter Minecraft" --icon konwerter.ico ^
  --add-data "konwerter.ico;." --collect-all tkinterdnd2 --collect-data customtkinter ^
  --hidden-import jezyki_a --hidden-import jezyki_b --hidden-import jezyki_c --hidden-import jezyki_d ^
  --hidden-import konwerter_swiat --hidden-import konwerter_schem --hidden-import ikona ^
  --exclude-module matplotlib --exclude-module pandas --exclude-module scipy --exclude-module pytest ^
  --distpath dist --workpath build konwerter.py
copy /y "dist\Konwerter Minecraft.exe" "Konwerter Minecraft.exe" >nul
rmdir /s /q build dist
echo Gotowe: Konwerter Minecraft.exe
pause
