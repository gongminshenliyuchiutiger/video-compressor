@echo off
echo Building Video Compression Tool...
pyinstaller --noconfirm --clean video-compressor.spec
echo Build Complete. Executable is in dist/video-compressor.exe
pause
