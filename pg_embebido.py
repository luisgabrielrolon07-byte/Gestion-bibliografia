"""PostgreSQL embebido: la app lleva los programas de PostgreSQL y maneja su propio
servidor local, sin que el usuario tenga que instalar ni configurar nada.

- La primera vez crea el clúster de datos (initdb) en %LOCALAPPDATA%\\GestionBibliografia\\pgdata.
- Al abrir la app lo inicia (pg_ctl start) escuchando solo en 127.0.0.1.
- Al cerrar la app lo detiene (pg_ctl stop), salvo que ya estuviera en marcha antes.

Los binarios se buscan en <recursos>/pgsql/bin (los copia build.bat con preparar_pgsql.py)
y, en modo desarrollo, también en una instalación de PostgreSQL existente.
"""
import os
import re
import socket
import subprocess
from pathlib import Path

PUERTO_PREFERIDO = 54329
USUARIO = 'postgres'
_SIN_VENTANA = 0x08000000 if os.name == 'nt' else 0  # CREATE_NO_WINDOW: no abrir consolas
_PROGRAMAS = ('postgres.exe', 'pg_ctl.exe', 'initdb.exe') if os.name == 'nt' else ('postgres', 'pg_ctl', 'initdb')


class ErrorEmbebido(RuntimeError):
    pass


def _tiene_programas(carpeta):
    return carpeta and all((Path(carpeta) / p).is_file() for p in _PROGRAMAS)


def buscar_binarios(res_dir, desarrollo=True):
    """Devuelve la carpeta bin de PostgreSQL a usar, o None si no hay ninguna."""
    candidatas = [Path(res_dir) / 'pgsql' / 'bin']
    if desarrollo:
        if os.environ.get('PG_BIN'):
            candidatas.append(Path(os.environ['PG_BIN']))
        instaladas = Path(os.environ.get('ProgramFiles', r'C:\Program Files')) / 'PostgreSQL'
        versiones = sorted(instaladas.glob('*/bin'), key=lambda p: [int(x) for x in re.findall(r'\d+', p.parent.name)] or [0],
                           reverse=True)
        candidatas.extend(versiones)
    return next((c for c in candidatas if _tiene_programas(c)), None)


def carpeta_datos_por_defecto():
    base = Path(os.environ.get('LOCALAPPDATA') or Path.home())
    return base / 'GestionBibliografia' / 'pgdata'


def _puerto_libre(preferido):
    for puerto in (preferido, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(('127.0.0.1', puerto))
                return s.getsockname()[1]
            except OSError:
                continue
    raise ErrorEmbebido('No hay un puerto libre para iniciar PostgreSQL.')


class PostgresEmbebido:
    def __init__(self, bin_dir, data_dir=None, puerto_preferido=PUERTO_PREFERIDO, dbname='bibliografia'):
        self.bin_dir = Path(bin_dir)
        self.data_dir = Path(data_dir or carpeta_datos_por_defecto())
        self.log = self.data_dir.parent / f'{self.data_dir.name}.log'
        self.puerto_preferido = puerto_preferido
        self.dbname = dbname
        self.puerto = None
        self.propio = False  # True si este proceso inició el servidor (y debe detenerlo)

    def _programa(self, nombre):
        return str(self.bin_dir / (nombre + ('.exe' if os.name == 'nt' else '')))

    def _ejecutar(self, *args, timeout=120):
        r = subprocess.run(args, capture_output=True, text=True, errors='replace',
                           creationflags=_SIN_VENTANA, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr).strip()

    @property
    def inicializado(self):
        return (self.data_dir / 'PG_VERSION').is_file()

    def inicializar(self):
        """Crea el clúster de datos (solo la primera vez)."""
        self.data_dir.parent.mkdir(parents=True, exist_ok=True)
        base = [self._programa('initdb'), '-D', str(self.data_dir), '-U', USUARIO, '-A', 'trust', '-E', 'UTF8']
        # Orden alfabético en español (ICU); si no está disponible, orden simple.
        for extra in (['--locale-provider=icu', '--icu-locale=es', '--no-locale'], ['--no-locale']):
            codigo, salida = self._ejecutar(*base, *extra)
            if codigo == 0:
                break
            if self.data_dir.exists() and not self.inicializado:
                import shutil
                shutil.rmtree(self.data_dir, ignore_errors=True)
        else:
            raise ErrorEmbebido(f'No se pudo crear la base de datos local:\n{salida}')
        with open(self.data_dir / 'postgresql.conf', 'a', encoding='utf-8') as conf:
            conf.write("\n# Gestión de Bibliografía: servidor solo para esta PC\nlisten_addresses = '127.0.0.1'\n")

    def en_ejecucion(self):
        codigo, _ = self._ejecutar(self._programa('pg_ctl'), 'status', '-D', str(self.data_dir), timeout=30)
        return codigo == 0

    def _puerto_en_uso(self):
        try:
            lineas = (self.data_dir / 'postmaster.pid').read_text(encoding='utf-8', errors='replace').splitlines()
            return int(lineas[3])
        except (OSError, IndexError, ValueError):
            return None

    def iniciar(self):
        """Inicia el servidor (creándolo si hace falta) y devuelve los parámetros de conexión."""
        if self.propio and self.puerto and self.en_ejecucion():
            return self.parametros()  # ya lo inició este mismo objeto
        if not self.inicializado:
            self.inicializar()
        self.puerto = None
        if self.en_ejecucion():
            self.puerto, self.propio = self._puerto_en_uso(), False
        if not self.puerto:
            self.puerto = _puerto_libre(self.puerto_preferido)
            # stdout/stderr a DEVNULL: si se capturan, pg_ctl deja la tubería abierta
            # en el proceso postgres y la llamada no termina nunca.
            r = subprocess.run([self._programa('pg_ctl'), 'start', '-w', '-t', '60', '-D', str(self.data_dir),
                                '-l', str(self.log), '-o', f'-p {self.puerto}'],
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               creationflags=_SIN_VENTANA, timeout=90)
            if r.returncode != 0:
                raise ErrorEmbebido(f'No se pudo iniciar PostgreSQL. Detalle en:\n{self.log}\n\n{self._final_log()}')
            self.propio = True
        return self.parametros()

    def parametros(self):
        return {'host': '127.0.0.1', 'port': str(self.puerto), 'dbname': self.dbname,
                'user': USUARIO, 'connect_timeout': '10'}

    def detener(self):
        if self.propio:
            self._ejecutar(self._programa('pg_ctl'), 'stop', '-D', str(self.data_dir), '-m', 'fast', '-w', timeout=60)
            self.propio = False

    def _final_log(self, lineas=8):
        try:
            return '\n'.join(self.log.read_text(encoding='utf-8', errors='replace').splitlines()[-lineas:])
        except OSError:
            return ''
