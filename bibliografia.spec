# Especificación de PyInstaller. Generar con: build.bat
# Produce la carpeta dist\GestionBibliografia\ con GestionBibliografia.exe y, dentro de
# _internal\, Python, las bibliotecas, las fotos y PostgreSQL integrado (pgsql\).
# Es una carpeta y no un solo .exe: con PostgreSQL adentro, un .exe único tendría que
# descomprimir ~65 MB cada vez que se abre.
a = Analysis(
    ['app.py'],
    datas=[('MANUAL.txt', '.'), ('imagenes', 'imagenes'), ('pgsql', 'pgsql')],
    hiddenimports=['psycopg_binary'],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name='GestionBibliografia',
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name='GestionBibliografia', upx=False)
