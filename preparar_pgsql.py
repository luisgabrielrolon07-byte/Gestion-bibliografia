"""Copia a ./pgsql solo los archivos de PostgreSQL que necesita la app para su base
integrada (servidor, initdb, pg_ctl, herramientas de respaldo y sus bibliotecas).
Lo ejecuta build.bat antes de PyInstaller. Origen: PG_HOME o la instalación más
nueva en "C:\\Program Files\\PostgreSQL". No incluye pgAdmin, StackBuilder ni documentación.

Uso: python preparar_pgsql.py [carpeta_de_postgresql]
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

DESTINO = Path(__file__).resolve().parent / 'pgsql'

# Programas de bin/ que se copian (además de todas las .dll menos las de StackBuilder).
PROGRAMAS = {'postgres.exe', 'pg_ctl.exe', 'initdb.exe', 'pg_dump.exe', 'pg_restore.exe',
             'pg_dumpall.exe', 'psql.exe', 'pg_isready.exe'}
DLL_EXCLUIDAS = re.compile(r'^(wx.*|testplug|libcurl)\.dll$', re.I)
# Runtime de Visual C++: se copia junto a los programas por si la PC no lo tiene instalado.
RUNTIME_VC = ('vcruntime140.dll', 'vcruntime140_1.dll', 'msvcp140.dll')
SHARE_EXCLUIDO = {'locale', 'doc', 'man'}  # traducciones de mensajes y documentación


def buscar_origen(argv):
    if len(argv) > 1:
        return Path(argv[1])
    if os.environ.get('PG_HOME'):
        return Path(os.environ['PG_HOME'])
    base = Path(os.environ.get('ProgramFiles', r'C:\Program Files')) / 'PostgreSQL'
    versiones = sorted((p for p in base.glob('*') if (p / 'bin' / 'postgres.exe').is_file()),
                       key=lambda p: [int(x) for x in re.findall(r'\d+', p.name)] or [0], reverse=True)
    return versiones[0] if versiones else None


def detener_servidor_de_desarrollo():
    """Si quedó corriendo la base integrada desde ./pgsql (p. ej. la app se cerró de golpe),
    la detiene: si no, Windows bloquea sus archivos y no se pueden reemplazar."""
    pg_ctl = DESTINO / 'bin' / 'pg_ctl.exe'
    if not pg_ctl.is_file():
        return
    from pg_embebido import carpeta_datos_por_defecto
    datos = carpeta_datos_por_defecto()
    estado = subprocess.run([str(pg_ctl), 'status', '-D', str(datos)], capture_output=True)
    if estado.returncode == 0:
        print(f'Deteniendo la base integrada en ejecución ({datos})...')
        subprocess.run([str(pg_ctl), 'stop', '-D', str(datos), '-m', 'fast', '-w'], capture_output=True)


def copiar(origen):
    detener_servidor_de_desarrollo()
    if DESTINO.exists():
        try:
            shutil.rmtree(DESTINO)
        except PermissionError as exc:
            raise SystemExit(f'No se pudo reemplazar {DESTINO}: hay un programa usándola ({exc.filename}).\n'
                             'Cerrá la app (y cualquier PostgreSQL iniciado desde esa carpeta) y volvé a ejecutar build.bat.')
    (DESTINO / 'bin').mkdir(parents=True)
    for archivo in (origen / 'bin').iterdir():
        nombre = archivo.name.lower()
        if nombre in PROGRAMAS or (nombre.endswith('.dll') and not DLL_EXCLUIDAS.match(archivo.name)):
            shutil.copy2(archivo, DESTINO / 'bin')
    system32 = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32'
    for dll in RUNTIME_VC:
        if (system32 / dll).is_file() and not (DESTINO / 'bin' / dll).exists():
            shutil.copy2(system32 / dll, DESTINO / 'bin')
    # lib/: solo las bibliotecas que carga el servidor (conversiones, idiomas, plpgsql...)
    (DESTINO / 'lib').mkdir()
    for archivo in (origen / 'lib').glob('*.dll'):
        shutil.copy2(archivo, DESTINO / 'lib')
    shutil.copytree(origen / 'share', DESTINO / 'share',
                    ignore=lambda carpeta, nombres: [n for n in nombres if Path(carpeta) == origen / 'share'
                                                     and n in SHARE_EXCLUIDO])
    for licencia in ('server_license.txt',):
        if (origen / licencia).is_file():
            shutil.copy2(origen / licencia, DESTINO)


def tamano_mb(carpeta):
    return sum(f.stat().st_size for f in carpeta.rglob('*') if f.is_file()) / 1024 / 1024


def main(argv):
    origen = buscar_origen(argv)
    if not origen or not (origen / 'bin' / 'postgres.exe').is_file():
        print('No se encontró PostgreSQL. Instalalo (https://www.postgresql.org/download/windows/) '
              'o indicá la carpeta: python preparar_pgsql.py "C:\\ruta\\a\\PostgreSQL\\17"')
        return 1
    copiar(origen)
    print(f'PostgreSQL copiado desde {origen} a {DESTINO} ({tamano_mb(DESTINO):.0f} MB)')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
