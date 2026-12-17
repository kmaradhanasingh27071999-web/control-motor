@echo off
pip install pyserial pyinstaller
pyinstaller --onefile --windowed --name EncoderGUI encoder_gui.py
echo.
echo EncoderGUI.exe yahan milega: dist\EncoderGUI.exe
pause
