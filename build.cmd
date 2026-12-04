@echo off
setlocal
cd /d "%~dp0"
python -m pip install -r requirements.txt pyinstaller==6.22.3 || exit /b 1
python -m unittest discover -s tests || exit /b 1
python -m PyInstaller --noconfirm --onefile --windowed --name MADE90-Lighting --collect-submodules comtypes.gen --add-data "backend/panel/lamps.json;panel" backend/made90_live.py || exit /b 1
python -m PyInstaller --noconfirm --onefile --windowed --name MADE90-Panel --icon backend/panel/panel.ico --add-data "backend/panel;panel" backend/made90_panel.py || exit /b 1
python -m PyInstaller --noconfirm --onefile --console --name made90ctl --add-data "backend/panel/lamps.json;panel" backend/made90ctl.py || exit /b 1
python packaging/package.py
