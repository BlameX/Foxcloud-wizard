@echo off
echo Installing dependencies...
pip install requests pyinstaller

echo.
echo Building executable...
pyinstaller --onefile --console --name WorkerBot --clean --noconfirm --hidden-import=requests --hidden-import=urllib3 --hidden-import=certifi --hidden-import=charset_normalizer --hidden-import=idna worker_bot_simple.py

echo.
echo ========================================
echo Build complete!
echo Executable: dist\WorkerBot.exe
echo ========================================
pause
