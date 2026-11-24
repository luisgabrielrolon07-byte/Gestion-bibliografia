@echo off
rem Genera dist\GestionBibliografia\ (carpeta con el .exe) y dist\GestionBibliografia.zip.
rem Requiere PostgreSQL instalado en esta PC: se copian sus programas para la base integrada.
cd /d "%~dp0"
python -m pip install -r requirements-dev.txt || goto :error
python preparar_pgsql.py || goto :error
python -m PyInstaller --noconfirm --clean bibliografia.spec || goto :error
copy /y MANUAL.txt dist\GestionBibliografia\MANUAL.txt >nul
if exist config.example.ini copy /y config.example.ini dist\GestionBibliografia\config.example.ini >nul
if exist dist\GestionBibliografia.zip del dist\GestionBibliografia.zip
powershell -NoProfile -Command "Compress-Archive -Path dist\GestionBibliografia -DestinationPath dist\GestionBibliografia.zip" || goto :error
echo.
echo Listo: dist\GestionBibliografia\GestionBibliografia.exe
echo Para la Release de GitHub: dist\GestionBibliografia.zip
exit /b 0
:error
echo Fallo la generacion del ejecutable.
pause
exit /b 1
