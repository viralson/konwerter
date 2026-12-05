@echo off
cd /d "%~dp0"
python -c "import numpy, tkinterdnd2, customtkinter, PIL" >nul 2>&1 || (
  echo Instaluje potrzebne dodatki ^(numpy, tkinterdnd2, customtkinter, pillow^)...
  python -m pip install --quiet numpy tkinterdnd2 customtkinter pillow
)
start "" pythonw "%~dp0konwerter.py" %*
