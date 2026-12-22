"""Gestión de bibliografía de las materias. Python 3 + Tkinter + PostgreSQL (psycopg)."""
import configparser
import re
import subprocess
import sys
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox

import psycopg
from psycopg import sql

from pg_embebido import ErrorEmbebido, PostgresEmbebido, buscar_binarios
from material import MaterialModule
from bibliografia import BibliografiaModule

# Carpeta del programa (junto al .exe cuando está empaquetado) y carpeta de recursos.
APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parent
RES_DIR = Path(getattr(sys, '_MEIPASS', APP_DIR))

ESQUEMA = '''
CREATE TABLE IF NOT EXISTS facultades (
    id SERIAL PRIMARY KEY,
    codigo VARCHAR(20) NOT NULL,
    nombre VARCHAR(120) NOT NULL,
    activo BOOLEAN NOT NULL DEFAULT TRUE);
CREATE UNIQUE INDEX IF NOT EXISTS facultades_codigo_uk ON facultades (upper(codigo));
CREATE TABLE IF NOT EXISTS carreras (
    id SERIAL PRIMARY KEY,
    codigo VARCHAR(20) NOT NULL,
    nombre VARCHAR(120) NOT NULL,
    facultad_id INTEGER REFERENCES facultades(id));
CREATE UNIQUE INDEX IF NOT EXISTS carreras_codigo_uk ON carreras (upper(codigo));
ALTER TABLE carreras ADD COLUMN IF NOT EXISTS activo BOOLEAN NOT NULL DEFAULT TRUE;
-- Módulo Materia: cada materia pertenece a una carrera.
CREATE TABLE IF NOT EXISTS materias (
    id SERIAL PRIMARY KEY,
    codigo VARCHAR(20) NOT NULL,
    nombre VARCHAR(120) NOT NULL,
    semestre INTEGER NOT NULL DEFAULT 1 CHECK (semestre BETWEEN 1 AND 12),
    carrera_id INTEGER NOT NULL REFERENCES carreras(id));
ALTER TABLE materias ADD COLUMN IF NOT EXISTS semestre INTEGER NOT NULL DEFAULT 1
    CHECK (semestre BETWEEN 1 AND 12);
ALTER TABLE materias ADD COLUMN IF NOT EXISTS activo BOOLEAN NOT NULL DEFAULT TRUE;
-- Módulo Material: autores, editoriales y material bibliográfico.
CREATE TABLE IF NOT EXISTS autores (
    id SERIAL PRIMARY KEY,
    nombre VARCHAR(80) NOT NULL,
    apellido VARCHAR(80) NOT NULL DEFAULT '',
    activo BOOLEAN NOT NULL DEFAULT TRUE);
CREATE TABLE IF NOT EXISTS editoriales (
    id SERIAL PRIMARY KEY,
    nombre VARCHAR(120) NOT NULL,
    activo BOOLEAN NOT NULL DEFAULT TRUE);
CREATE UNIQUE INDEX IF NOT EXISTS autores_nombre_uk ON autores (upper(nombre), upper(apellido));
CREATE UNIQUE INDEX IF NOT EXISTS editoriales_nombre_uk ON editoriales (upper(nombre));
CREATE TABLE IF NOT EXISTS materiales (
    id SERIAL PRIMARY KEY,
    codigo VARCHAR(20) NOT NULL,
    titulo VARCHAR(200) NOT NULL,
    tipo VARCHAR(20) NOT NULL DEFAULT 'Libro',
    isbn VARCHAR(13),
    norma_iso VARCHAR(40),
    anio INTEGER CHECK (anio BETWEEN 1450 AND 2100),
    autor_id INTEGER REFERENCES autores(id),
    editorial_id INTEGER REFERENCES editoriales(id),
    activo BOOLEAN NOT NULL DEFAULT TRUE);
ALTER TABLE materiales ADD COLUMN IF NOT EXISTS isbn VARCHAR(13);
ALTER TABLE materiales ADD COLUMN IF NOT EXISTS norma_iso VARCHAR(40);
CREATE UNIQUE INDEX IF NOT EXISTS materiales_codigo_uk ON materiales (upper(codigo));
CREATE UNIQUE INDEX IF NOT EXISTS materiales_isbn_uk ON materiales (isbn) WHERE isbn IS NOT NULL;
-- PB-09: el mismo título con el mismo autor, editorial y año es un registro duplicado.
CREATE UNIQUE INDEX IF NOT EXISTS materiales_duplicado_uk
    ON materiales (upper(titulo), autor_id, editorial_id, anio);
-- Módulo Bibliografía: qué material usa cada materia (básica o complementaria).
CREATE TABLE IF NOT EXISTS bibliografia (
    id SERIAL PRIMARY KEY,
    materia_id INTEGER NOT NULL REFERENCES materias(id),
    material_id INTEGER NOT NULL REFERENCES materiales(id),
    tipo VARCHAR(15) NOT NULL DEFAULT 'Básica' CHECK (tipo IN ('Básica', 'Complementaria')),
    UNIQUE (materia_id, material_id));
'''

TIPOS_MATERIAL = ('Libro', 'Revista', 'Artículo', 'Tesis', 'Recurso web', 'Otro')
TIPOS_BIBLIOGRAFIA = ('Básica', 'Complementaria')


def normalizar_isbn(texto):
    """Devuelve el ISBN sin guiones ni espacios (10 o 13 caracteres) o None si está vacío.
    Verifica el dígito de control; lanza ValueError si el ISBN no es válido."""
    isbn = ''.join(ch for ch in str(texto or '') if ch not in ' -').upper()
    if not isbn:
        return None
    if len(isbn) == 13 and isbn.isdigit():
        suma = sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(isbn[:12]))
        if (10 - suma % 10) % 10 == int(isbn[12]):
            return isbn
    elif len(isbn) == 10 and isbn[:9].isdigit() and (isbn[9].isdigit() or isbn[9] == 'X'):
        suma = sum(int(d) * (10 - i) for i, d in enumerate(isbn[:9]))
        suma += 10 if isbn[9] == 'X' else int(isbn[9])
        if suma % 11 == 0:
            return isbn
    raise ValueError('El ISBN no es válido. Debe tener 10 o 13 dígitos (con o sin guiones) '
                     'y un dígito de control correcto. Ejemplo: 978-84-376-0494-7.')


_NORMA_ISO = re.compile(r'(ISO(?:/[A-Z]{2,5}){0,2}(?: (?:TS|TR))?)? ?([1-9]\d{0,4}(?:-\d{1,3})?)(?::((?:19|20)\d{2}))?')


def normalizar_norma_iso(texto):
    """Devuelve el número de norma ISO como «ISO 9001:2015» o None si está vacío.
    El prefijo ISO y el año son opcionales; lanza ValueError si el formato no es válido."""
    norma = ' '.join(str(texto or '').upper().split())
    if not norma:
        return None
    for signo in '/:-':  # «ISO / IEC 27001 : 2022» → «ISO/IEC 27001:2022»
        norma = norma.replace(f' {signo}', signo).replace(f'{signo} ', signo)
    partes = _NORMA_ISO.fullmatch(norma)
    if not partes:
        raise ValueError('El número de norma ISO no es válido. Ejemplos: ISO 690, ISO 9001:2015, '
                         'ISO/IEC 27001:2022, ISO 8601-1:2019.')
    prefijo, numero, anio = partes.groups()
    return f'{prefijo or "ISO"} {numero}' + (f':{anio}' if anio else '')


def leer_config(path=None):
    """Lee config.ini (sección [postgresql]); el archivo es opcional.
    modo = integrado (por defecto): la app usa su propio PostgreSQL embebido.
    modo = servidor: se conecta a un PostgreSQL ya instalado con host/port/user/password.
    Los valores vacíos se omiten para que libpq use sus variables de entorno (PGHOST, ...)."""
    params = {'modo': 'integrado', 'host': 'localhost', 'port': '5432', 'dbname': 'bibliografia',
              'user': 'postgres', 'connect_timeout': '5'}
    parser = configparser.ConfigParser()
    parser.read(path or APP_DIR / 'config.ini', encoding='utf-8')
    if parser.has_section('postgresql'):
        params.update(parser['postgresql'])
    return {k: v.strip() for k, v in params.items() if v.strip()}


def preparar_conexion(config):
    """Devuelve (parámetros de conexión, servidor embebido o None) según el modo."""
    config = dict(config)
    modo = config.pop('modo', 'integrado').lower()
    if modo == 'servidor':
        return config, None
    if modo != 'integrado':
        raise ValueError(f'modo desconocido en config.ini: {modo!r} (usar "integrado" o "servidor")')
    bin_dir = buscar_binarios(RES_DIR, desarrollo=not getattr(sys, 'frozen', False))
    if bin_dir is None:
        raise ErrorEmbebido('No se encontraron los programas de PostgreSQL integrados.\n'
                            'Ejecutá build.bat (o instalá PostgreSQL para desarrollar).')
    servidor = PostgresEmbebido(bin_dir, dbname=config.get('dbname', 'bibliografia'))
    return servidor.iniciar(), servidor


def conectar(params):
    """Conecta a la base; si no existe, la crea desde la base de mantenimiento 'postgres'."""
    try:
        return psycopg.connect(**params, autocommit=True)
    except psycopg.OperationalError as original:
        if isinstance(original, psycopg.errors.ConnectionTimeout):
            raise  # el servidor no responde: no tiene sentido intentar crear la base
        admin = {**params, 'dbname': 'postgres'}
        try:
            with psycopg.connect(**admin, autocommit=True) as conn:
                if conn.execute('SELECT 1 FROM pg_database WHERE datname=%s', (params['dbname'],)).fetchone():
                    raise original
                conn.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(params['dbname'])))
        except psycopg.Error:
            raise original from None
        return psycopg.connect(**params, autocommit=True)


class Repository:
    def __init__(self, params, schema=None):
        self.db = conectar(params)
        if schema:  # usado por las pruebas para trabajar en un esquema aislado
            self.db.execute(sql.SQL('CREATE SCHEMA IF NOT EXISTS {}').format(sql.Identifier(schema)))
            self.db.execute(sql.SQL('SET search_path TO {}').format(sql.Identifier(schema)))
        with self.db.transaction():
            self.db.execute(ESQUEMA)
            self._codigo_materia_unico()

    def _codigo_materia_unico(self):
        """PB-05: el código de materia es único en toda la base.

        Las versiones anteriores permitían repetirlo en carreras distintas. Si quedaron repetidos,
        el índice se crea recién cuando se corrigen; mientras tanto controla guardar_materia."""
        if self.db.execute('SELECT 1 FROM materias GROUP BY upper(codigo) HAVING count(*)>1 LIMIT 1').fetchone():
            return
        self.db.execute('CREATE UNIQUE INDEX IF NOT EXISTS materias_codigo_uk ON materias (upper(codigo))')
        self.db.execute('DROP INDEX IF EXISTS materias_carrera_codigo_uk')

    def close(self):
        self.db.close()

    def facultades(self, query='', inactive=False):
        return self.db.execute(
            'SELECT id,codigo,nombre,activo FROM facultades '
            'WHERE (%s OR activo) AND (strpos(lower(nombre),lower(%s))>0 OR strpos(lower(codigo),lower(%s))>0) '
            'ORDER BY nombre', (inactive, query, query)).fetchall()

    def carreras(self, inactive=True):
        """Filas: id, código, nombre, facultad, facultad activa, carrera activa, facultad_id."""
        return self.db.execute(
            'SELECT c.id,c.codigo,c.nombre,f.nombre,f.activo,c.activo,c.facultad_id FROM carreras c '
            'LEFT JOIN facultades f ON f.id=c.facultad_id WHERE (%s OR c.activo) ORDER BY c.nombre',
            (inactive,)).fetchall()

    def guardar_carrera(self, codigo, nombre, facultad, ident=None):
        """Módulo Materia (PB-04): la facultad es obligatoria y debe estar activa."""
        codigo = self._texto(codigo, 'el código de la carrera', 20).upper()
        nombre = self._texto(nombre, 'el nombre de la carrera', 120)
        if facultad is None or not self.db.execute('SELECT 1 FROM facultades WHERE id=%s AND activo', (facultad,)).fetchone():
            raise ValueError('Elegí la facultad de la carrera (debe estar activa).')
        try:
            with self.db.transaction():
                if ident is None:
                    self.db.execute('INSERT INTO carreras(codigo,nombre,facultad_id) VALUES (%s,%s,%s)',
                                    (codigo, nombre, facultad))
                else:
                    self.db.execute('UPDATE carreras SET codigo=%s,nombre=%s,facultad_id=%s WHERE id=%s',
                                    (codigo, nombre, facultad, ident))
        except psycopg.errors.UniqueViolation:
            raise ValueError('El código de carrera ya existe.') from None

    def estado_carrera(self, ident, active):
        self._estado('carreras', ident, active)

    def eliminar_carrera(self, ident):
        self._eliminar('carreras', ident, 'No se puede eliminar: la carrera tiene materias registradas. '
                                          'Podés desactivarla.')

    def guardar(self, codigo, nombre, ident=None):
        codigo, nombre = codigo.strip().upper(), nombre.strip()
        if not codigo or not nombre:
            raise ValueError('Completá código y nombre.')
        if len(codigo) > 20 or len(nombre) > 120:
            raise ValueError('Código: máximo 20 caracteres. Nombre: máximo 120.')
        try:
            with self.db.transaction():
                if ident is None:
                    self.db.execute('INSERT INTO facultades(codigo,nombre) VALUES (%s,%s)', (codigo, nombre))
                else:
                    self.db.execute('UPDATE facultades SET codigo=%s,nombre=%s WHERE id=%s', (codigo, nombre, ident))
        except psycopg.errors.UniqueViolation:
            raise ValueError('Ese código ya existe, incluso entre las facultades inactivas.') from None

    def estado(self, ident, active):
        with self.db.transaction():
            self.db.execute('UPDATE facultades SET activo=%s WHERE id=%s', (bool(active), ident))

    def eliminar_facultad(self, ident):
        self._eliminar('facultades', ident, 'No se puede eliminar: la facultad tiene carreras asociadas. '
                                            'Podés desactivarla.')

    def carrera(self, codigo, nombre):
        codigo, nombre = codigo.strip().upper(), nombre.strip()
        if not codigo or not nombre:
            raise ValueError('Completá código y nombre de la carrera.')
        if len(codigo) > 20 or len(nombre) > 120:
            raise ValueError('Código: máximo 20 caracteres. Nombre: máximo 120.')
        try:
            with self.db.transaction():
                self.db.execute('INSERT INTO carreras(codigo,nombre) VALUES (%s,%s)', (codigo, nombre))
        except psycopg.errors.UniqueViolation:
            raise ValueError('El código de carrera ya existe.') from None

    def asociar(self, carrera, facultad):
        if facultad is not None and not self.db.execute('SELECT 1 FROM facultades WHERE id=%s AND activo', (facultad,)).fetchone():
            raise ValueError('Seleccioná una facultad activa.')
        if not self.db.execute('SELECT 1 FROM carreras WHERE id=%s', (carrera,)).fetchone():
            raise ValueError('Seleccioná una carrera existente.')
        with self.db.transaction():
            self.db.execute('UPDATE carreras SET facultad_id=%s WHERE id=%s', (facultad, carrera))

    # --- Módulo Materia ---
    def materias(self, carrera=None):
        return self.db.execute(
            'SELECT m.id,m.codigo,m.nombre,m.semestre,c.nombre,m.activo FROM materias m '
            'JOIN carreras c ON c.id=m.carrera_id '
            'WHERE (%s::integer IS NULL OR m.carrera_id=%s) '
            'ORDER BY c.nombre,m.semestre,m.nombre', (carrera, carrera)).fetchall()

    def guardar_materia(self, codigo, nombre, semestre, carrera, ident=None):
        codigo, nombre = codigo.strip().upper(), nombre.strip()
        if not codigo or not nombre or not carrera:
            raise ValueError('Completá código, nombre y carrera.')
        try:
            semestre = int(str(semestre).strip())
        except ValueError:
            raise ValueError('El semestre debe ser un número entre 1 y 12.') from None
        if not 1 <= semestre <= 12:
            raise ValueError('El semestre debe estar entre 1 y 12.')
        if len(codigo) > 20 or len(nombre) > 120:
            raise ValueError('Código: máximo 20 caracteres. Nombre: máximo 120.')
        if not self.db.execute('SELECT 1 FROM carreras WHERE id=%s', (carrera,)).fetchone():
            raise ValueError('Seleccioná una carrera existente.')
        otra = self.db.execute(
            'SELECT m.nombre,c.nombre FROM materias m JOIN carreras c ON c.id=m.carrera_id '
            'WHERE upper(m.codigo)=upper(%s) AND m.id IS DISTINCT FROM %s LIMIT 1', (codigo, ident)).fetchone()
        if otra:
            raise ValueError(f'El código {codigo} ya lo usa la materia {otra[0]} ({otra[1]}).')
        try:
            with self.db.transaction():
                if ident is None:
                    self.db.execute('INSERT INTO materias(codigo,nombre,semestre,carrera_id) VALUES (%s,%s,%s,%s)',
                                    (codigo, nombre, semestre, carrera))
                else:
                    self.db.execute('UPDATE materias SET codigo=%s,nombre=%s,semestre=%s,carrera_id=%s WHERE id=%s',
                                    (codigo, nombre, semestre, carrera, ident))
        except psycopg.errors.UniqueViolation:
            raise ValueError('Ese código de materia ya existe.') from None

    def estado_materia(self, ident, active):
        with self.db.transaction():
            self.db.execute('UPDATE materias SET activo=%s WHERE id=%s', (bool(active), ident))

    def eliminar_materia(self, ident):
        try:
            with self.db.transaction():
                borradas = self.db.execute('DELETE FROM materias WHERE id=%s', (ident,)).rowcount
        except psycopg.errors.ForeignKeyViolation:
            # Cuando exista el módulo Bibliografía, una materia con material asociado no se borra.
            raise ValueError('No se puede eliminar: la materia tiene bibliografía asociada.') from None
        if not borradas:
            raise ValueError('La materia ya no existe.')

    # --- Operaciones comunes (baja lógica y eliminación) ---
    def _estado(self, tabla, ident, active):
        with self.db.transaction():
            self.db.execute(sql.SQL('UPDATE {} SET activo=%s WHERE id=%s').format(sql.Identifier(tabla)),
                            (bool(active), ident))

    def _eliminar(self, tabla, ident, en_uso):
        try:
            with self.db.transaction():
                borradas = self.db.execute(sql.SQL('DELETE FROM {} WHERE id=%s').format(sql.Identifier(tabla)),
                                           (ident,)).rowcount
        except psycopg.errors.ForeignKeyViolation:
            raise ValueError(en_uso) from None
        if not borradas:
            raise ValueError('El registro ya no existe.')

    @staticmethod
    def _texto(valor, campo, maximo, obligatorio=True):
        valor = (valor or '').strip()
        if obligatorio and not valor:
            raise ValueError(f'Completá {campo}.')
        if len(valor) > maximo:
            raise ValueError(f'{campo.capitalize()}: máximo {maximo} caracteres.')
        return valor

    # --- Módulo Material: autores ---
    def autores(self, query='', inactive=True):
        return self.db.execute(
            'SELECT id,nombre,apellido,activo FROM autores '
            'WHERE (%s OR activo) AND strpos(lower(nombre||\' \'||apellido),lower(%s))>0 '
            'ORDER BY apellido,nombre', (inactive, query)).fetchall()

    def guardar_autor(self, nombre, apellido, ident=None):
        nombre = self._texto(nombre, 'el nombre del autor', 80)
        apellido = self._texto(apellido, 'el apellido del autor', 80, obligatorio=False)
        try:
            with self.db.transaction():
                if ident is None:
                    self.db.execute('INSERT INTO autores(nombre,apellido) VALUES (%s,%s)', (nombre, apellido))
                else:
                    self.db.execute('UPDATE autores SET nombre=%s,apellido=%s WHERE id=%s', (nombre, apellido, ident))
        except psycopg.errors.UniqueViolation:
            raise ValueError('Ese autor ya está registrado.') from None

    def estado_autor(self, ident, active):
        self._estado('autores', ident, active)

    def eliminar_autor(self, ident):
        self._eliminar('autores', ident, 'No se puede eliminar: el autor tiene material registrado. '
                                         'Podés desactivarlo.')

    # --- Módulo Material: editoriales ---
    def editoriales(self, query='', inactive=True):
        return self.db.execute(
            'SELECT id,nombre,activo FROM editoriales WHERE (%s OR activo) AND strpos(lower(nombre),lower(%s))>0 '
            'ORDER BY nombre', (inactive, query)).fetchall()

    def guardar_editorial(self, nombre, ident=None):
        nombre = self._texto(nombre, 'el nombre de la editorial', 120)
        try:
            with self.db.transaction():
                if ident is None:
                    self.db.execute('INSERT INTO editoriales(nombre) VALUES (%s)', (nombre,))
                else:
                    self.db.execute('UPDATE editoriales SET nombre=%s WHERE id=%s', (nombre, ident))
        except psycopg.errors.UniqueViolation:
            raise ValueError('Ya existe una editorial con ese nombre.') from None

    def estado_editorial(self, ident, active):
        self._estado('editoriales', ident, active)

    def eliminar_editorial(self, ident):
        self._eliminar('editoriales', ident, 'No se puede eliminar: la editorial tiene material registrado. '
                                             'Podés desactivarla.')

    # --- Módulo Material: material bibliográfico ---
    def materiales(self, query='', inactive=True):
        """Filas: id, código, título, tipo, ISBN, año, autor, editorial, activo, autor_id, editorial_id,
        norma ISO."""
        return self.db.execute(
            "SELECT m.id,m.codigo,m.titulo,m.tipo,COALESCE(m.isbn,''),m.anio,"
            "COALESCE(trim(a.nombre||' '||a.apellido),''),COALESCE(e.nombre,''),m.activo,m.autor_id,m.editorial_id,"
            "COALESCE(m.norma_iso,'') "
            'FROM materiales m LEFT JOIN autores a ON a.id=m.autor_id LEFT JOIN editoriales e ON e.id=m.editorial_id '
            'WHERE (%s OR m.activo) AND (strpos(lower(m.titulo),lower(%s))>0 OR strpos(lower(m.codigo),lower(%s))>0 '
            "OR strpos(lower(COALESCE(m.norma_iso,'')),lower(%s))>0 "
            "OR strpos(COALESCE(m.isbn,''),%s)>0 OR strpos(lower(COALESCE(a.nombre||' '||a.apellido,'')),lower(%s))>0) "
            'ORDER BY m.titulo', (inactive, query, query, query, query.replace('-', '').replace(' ', ''), query)).fetchall()

    def guardar_material(self, codigo, titulo, tipo, isbn, anio, autor=None, editorial=None, ident=None,
                         norma_iso=''):
        codigo = self._texto(codigo, 'el código del material', 20).upper()
        titulo = self._texto(titulo, 'el título del material', 200)
        if tipo not in TIPOS_MATERIAL:
            raise ValueError('Elegí un tipo de material de la lista.')
        isbn = normalizar_isbn(isbn)
        norma_iso = normalizar_norma_iso(norma_iso)
        anio = str(anio or '').strip()
        if not anio.isdigit() or not 1450 <= int(anio) <= 2100:
            raise ValueError('Completá el año de publicación: un número entre 1450 y 2100.')
        anio = int(anio)
        # PB-09: autor y editorial son obligatorios y deben existir.
        if autor is None or not self.db.execute('SELECT 1 FROM autores WHERE id=%s', (autor,)).fetchone():
            raise ValueError('Elegí el autor del material (registralo antes en la pestaña Autores).')
        if editorial is None or not self.db.execute('SELECT 1 FROM editoriales WHERE id=%s', (editorial,)).fetchone():
            raise ValueError('Elegí la editorial del material (registrala antes en la pestaña Editoriales).')
        datos = (codigo, titulo, tipo, isbn, anio, autor, editorial, norma_iso)
        try:
            with self.db.transaction():
                if ident is None:
                    self.db.execute('INSERT INTO materiales(codigo,titulo,tipo,isbn,anio,autor_id,editorial_id,norma_iso) '
                                    'VALUES (%s,%s,%s,%s,%s,%s,%s,%s)', datos)
                else:
                    self.db.execute('UPDATE materiales SET codigo=%s,titulo=%s,tipo=%s,isbn=%s,anio=%s,'
                                    'autor_id=%s,editorial_id=%s,norma_iso=%s WHERE id=%s', datos + (ident,))
        except psycopg.errors.UniqueViolation as exc:
            indice = exc.diag.constraint_name or ''
            if 'duplicado' in indice:
                raise ValueError('Ese material ya está registrado (mismo título, autor, editorial y año).') from None
            campo = 'ISBN' if 'isbn' in indice else 'código'
            raise ValueError(f'Ya existe un material con ese {campo}.') from None

    def estado_material(self, ident, active):
        self._estado('materiales', ident, active)

    def eliminar_material(self, ident):
        self._eliminar('materiales', ident, 'No se puede eliminar: el material forma parte de la bibliografía '
                                            'de una materia. Quitalo primero en el módulo Bibliografía.')

    # --- Módulo Bibliografía: asociación Material–Materia ---
    def bibliografia(self, carrera=None, materia=None, query=''):
        """Filas: id, carrera, código materia, materia, semestre, tipo, código material, título,
        autor, editorial, año, ISBN, materia_id, material_id, norma ISO."""
        return self.db.execute(
            "SELECT b.id,c.nombre,ma.codigo,ma.nombre,ma.semestre,b.tipo,m.codigo,m.titulo,"
            "COALESCE(trim(a.nombre||' '||a.apellido),''),COALESCE(e.nombre,''),m.anio,COALESCE(m.isbn,''),"
            "b.materia_id,b.material_id,COALESCE(m.norma_iso,'') "
            'FROM bibliografia b JOIN materias ma ON ma.id=b.materia_id JOIN carreras c ON c.id=ma.carrera_id '
            'JOIN materiales m ON m.id=b.material_id LEFT JOIN autores a ON a.id=m.autor_id '
            'LEFT JOIN editoriales e ON e.id=m.editorial_id '
            'WHERE (%s::integer IS NULL OR c.id=%s) AND (%s::integer IS NULL OR ma.id=%s) '
            'AND (strpos(lower(m.titulo),lower(%s))>0 OR strpos(lower(ma.nombre),lower(%s))>0 '
            'OR strpos(lower(ma.codigo),lower(%s))>0 '
            "OR strpos(lower(COALESCE(a.nombre||' '||a.apellido,'')),lower(%s))>0) "
            "ORDER BY c.nombre,ma.semestre,ma.nombre,b.tipo,m.titulo",
            (carrera, carrera, materia, materia, query, query, query, query)).fetchall()

    def asociar_bibliografia(self, materia, material, tipo='Básica', ident=None):
        if tipo not in TIPOS_BIBLIOGRAFIA:
            raise ValueError('El tipo de bibliografía debe ser Básica o Complementaria.')
        if not materia or not self.db.execute('SELECT 1 FROM materias WHERE id=%s AND activo', (materia,)).fetchone():
            raise ValueError('Seleccioná una materia activa.')
        if not material or not self.db.execute('SELECT 1 FROM materiales WHERE id=%s AND activo', (material,)).fetchone():
            raise ValueError('Seleccioná un material activo.')
        try:
            with self.db.transaction():
                if ident is None:
                    self.db.execute('INSERT INTO bibliografia(materia_id,material_id,tipo) VALUES (%s,%s,%s)',
                                    (materia, material, tipo))
                else:
                    self.db.execute('UPDATE bibliografia SET materia_id=%s,material_id=%s,tipo=%s WHERE id=%s',
                                    (materia, material, tipo, ident))
        except psycopg.errors.UniqueViolation:
            raise ValueError('Ese material ya está en la bibliografía de la materia.') from None

    def quitar_bibliografia(self, ident):
        self._eliminar('bibliografia', ident, '')


# Módulos del Acta de Constitución (EDT 1.1 a 1.4). Si alguno se marca como no listo,
# el menú muestra el aviso "en desarrollo".
MODULOS = [
    ('facultad', 'Facultad', 'Facultades y asociación Facultad–Carrera', True),
    ('materia', 'Materia', 'Carreras, materias y asociación Carrera–Materia', True),
    ('material', 'Material', 'Autores, editoriales y material bibliográfico', True),
    ('bibliografia', 'Bibliografía', 'Asociación Material–Materia, consulta y reporte', True),
]


FOTOS_DIR = RES_DIR / 'imagenes'
SLIDE_MS = 4000  # cada cuánto cambia la foto (milisegundos)

# Paleta de colores de la app. El amarillo es solo para acentos puntuales
# (franja bajo el encabezado y contador del slideshow).
OSCURO = '#2a2a2a'
BLANCO = '#ffffff'
ACENTO = '#ffd502'
ROJO = '#d93235'
PALETA = (OSCURO, BLANCO, ACENTO, ROJO)


def aplicar_tema(root):
    """Configura los estilos ttk de toda la app con la paleta."""
    style = ttk.Style(root)
    style.theme_use('clam')
    plano = {'bordercolor': OSCURO, 'lightcolor': BLANCO, 'darkcolor': BLANCO}
    style.configure('.', background=BLANCO, foreground=OSCURO, fieldbackground=BLANCO,
                    troughcolor=BLANCO, focuscolor=OSCURO, insertcolor=OSCURO,
                    selectbackground=ROJO, selectforeground=BLANCO, **plano)

    def boton(nombre, fondo, texto, hover, texto_hover=BLANCO, **extra):
        style.configure(nombre, background=fondo, foreground=texto, bordercolor=fondo,
                        lightcolor=fondo, darkcolor=fondo, focuscolor=texto, **extra)
        style.map(nombre, background=[('pressed', hover), ('active', hover)],
                  foreground=[('pressed', texto_hover), ('active', texto_hover)],
                  bordercolor=[('active', hover)], lightcolor=[('active', hover)], darkcolor=[('active', hover)])

    boton('TButton', OSCURO, BLANCO, ROJO, padding=7)                  # botones comunes
    boton('Modulo.TButton', ROJO, BLANCO, OSCURO, font=('Arial', 13, 'bold'), padding=(10, 12))
    boton('Peligro.TButton', ROJO, BLANCO, OSCURO, padding=7)          # desactivar / quitar vínculo
    boton('Header.TButton', BLANCO, OSCURO, ROJO, padding=7)           # botón sobre el encabezado oscuro

    style.configure('Header.TFrame', background=OSCURO)
    style.configure('Header.TLabel', background=OSCURO, foreground=BLANCO)
    style.configure('Titulo.TLabel', background=OSCURO, foreground=BLANCO, font=('Arial', 20, 'bold'))
    style.configure('Status.TLabel', background=OSCURO, foreground=BLANCO)

    style.configure('Treeview', background=BLANCO, fieldbackground=BLANCO, foreground=OSCURO, rowheight=28, **plano)
    style.map('Treeview', background=[('selected', ROJO)], foreground=[('selected', BLANCO)])
    style.configure('Treeview.Heading', background=OSCURO, foreground=BLANCO, relief='flat',
                    bordercolor=OSCURO, lightcolor=OSCURO, darkcolor=OSCURO)
    style.map('Treeview.Heading', background=[('active', ROJO)])

    style.configure('TNotebook', background=BLANCO, **plano)
    style.configure('TNotebook.Tab', background=BLANCO, foreground=OSCURO, padding=(14, 6), **plano)
    style.map('TNotebook.Tab', background=[('selected', OSCURO), ('active', ROJO)],
              foreground=[('selected', BLANCO), ('active', BLANCO)],
              padding=[('selected', (14, 6))], expand=[('selected', (0, 0, 0, 0))])

    style.configure('TEntry', fieldbackground=BLANCO, foreground=OSCURO, **plano)
    style.map('TEntry', bordercolor=[('focus', ROJO)], lightcolor=[('focus', ROJO)])
    style.configure('TCombobox', fieldbackground=BLANCO, background=BLANCO, foreground=OSCURO,
                    arrowcolor=OSCURO, **plano)
    style.map('TCombobox', fieldbackground=[('readonly', BLANCO)], selectbackground=[('readonly', BLANCO)],
              selectforeground=[('readonly', OSCURO)], bordercolor=[('focus', ROJO)])
    root.option_add('*TCombobox*Listbox.background', BLANCO)
    root.option_add('*TCombobox*Listbox.foreground', OSCURO)
    root.option_add('*TCombobox*Listbox.selectBackground', ROJO)
    root.option_add('*TCombobox*Listbox.selectForeground', BLANCO)

    style.configure('TCheckbutton', background=BLANCO, foreground=OSCURO,
                    indicatorbackground=BLANCO, indicatorforeground=BLANCO)
    style.map('TCheckbutton', indicatorbackground=[('selected', ROJO)], background=[('active', BLANCO)])
    style.configure('TScrollbar', background=OSCURO, troughcolor=BLANCO, arrowcolor=BLANCO,
                    bordercolor=OSCURO, lightcolor=OSCURO, darkcolor=OSCURO)
    style.map('TScrollbar', background=[('active', ROJO)])
    style.configure('TLabelframe', background=BLANCO, **plano)
    style.configure('TLabelframe.Label', background=BLANCO, foreground=OSCURO, font=('Arial', 10, 'bold'))
    root.configure(background=BLANCO)
    return style

try:
    from PIL import Image, ImageOps, ImageTk
except ImportError:  # sin Pillow el menú funciona igual, pero sin fotos
    Image = None


def cargar_fotos(carpeta=None, max_size=(1920, 1080)):
    """Devuelve las fotos .jpg/.png de la carpeta (ordenadas por nombre) como imágenes
    de Pillow, ya giradas según su EXIF. Sin Pillow o sin fotos devuelve []."""
    if Image is None:
        return []
    carpeta = Path(carpeta or FOTOS_DIR)
    archivos = sorted(p for p in carpeta.glob('*') if p.suffix.lower() in ('.jpg', '.jpeg', '.png'))
    fotos = []
    for archivo in archivos:
        try:
            with Image.open(archivo) as im:
                fotos.append(ImageOps.contain(ImageOps.exif_transpose(im).convert('RGB'), max_size))
        except OSError:
            continue  # archivo dañado: se omite
    return fotos


class App(tk.Tk):
    def __init__(self, repo, servidor=None, info_base=''):
        super().__init__()
        self.servidor = servidor
        self.title('Bibliografía universitaria')
        self.geometry('1000x760')
        self.minsize(820,760)
        self.repo = repo
        self.selected = None
        aplicar_tema(self)
        menu=tk.Menu(self)
        modules=tk.Menu(menu,tearoff=False)
        modules.add_command(label='Inicio (menú principal)',accelerator='Esc',command=self.show_home)
        modules.add_separator()
        modules.add_command(label='Facultad · Facultades',command=lambda:self.show_facultad(0))
        modules.add_command(label='Facultad · Asociación Facultad–Carrera',command=lambda:self.show_facultad(1))
        modules.add_command(label='Materia · Materias',command=lambda:self.show_materia(0))
        modules.add_command(label='Materia · Carreras',command=lambda:self.show_materia(1))
        modules.add_command(label='Material · Materiales',command=lambda:self.show_material(0))
        modules.add_command(label='Material · Autores',command=lambda:self.show_material(1))
        modules.add_command(label='Material · Editoriales',command=lambda:self.show_material(2))
        modules.add_command(label='Bibliografía · Por materia',command=lambda:self.show_bibliografia(0))
        modules.add_command(label='Bibliografía · Consulta y reporte',command=lambda:self.show_bibliografia(1))
        for key,name,_,ready in MODULOS:
            if not ready:
                modules.add_command(label=f'{name} (en desarrollo)',command=lambda n=name:self.en_desarrollo(n))
        modules.add_separator()
        modules.add_command(label='Salir',command=self.close)
        menu.add_cascade(label='Menú principal',menu=modules)
        menu.add_command(label='Manual de usuario (F1)',command=self.help)
        self.config(menu=menu)
        self.bind('<F1>',lambda e:self.help())
        self.bind('<Escape>',lambda e:self.show_home())
        hdr=ttk.Frame(self,style='Header.TFrame',padding=(22,16,22,12)); hdr.pack(fill='x')
        ttk.Label(hdr,text='Gestión de bibliografía de las materias',style='Titulo.TLabel').pack(anchor='w')
        header=ttk.Frame(hdr,style='Header.TFrame'); header.pack(fill='x',pady=(4,0))
        self.subtitle=tk.StringVar()
        ttk.Label(header,textvariable=self.subtitle,style='Header.TLabel').pack(side='left')
        self.back=ttk.Button(header,text='← Menú principal (Esc)',style='Header.TButton',command=self.show_home)
        tk.Frame(self,height=4,bg=ACENTO).pack(fill='x')  # acento amarillo bajo el encabezado
        self.status=tk.StringVar(value='Listo. F1 abre la ayuda de la pantalla actual.'+(f'  ·  {info_base}' if info_base else ''))
        ttk.Label(self,textvariable=self.status,padding=12,style='Status.TLabel').pack(side='bottom',fill='x')
        self.build_home()
        # Módulo Facultad
        self.module=ttk.Frame(self)
        self.tabs=ttk.Notebook(self.module)
        self.tabs.pack(fill='both',expand=True,padx=20,pady=8)
        self.fac=ttk.Frame(self.tabs,padding=16)
        self.links=ttk.Frame(self.tabs,padding=16)
        self.tabs.add(self.fac,text='Facultades')
        self.tabs.add(self.links,text='Facultad y carreras')
        self.build_fac()
        self.build_links()
        # Módulo Materia
        self.materia_selected=None
        self.module_mat=ttk.Frame(self)
        self.tabs_mat=ttk.Notebook(self.module_mat)
        self.tabs_mat.pack(fill='both',expand=True,padx=20,pady=8)
        self.mat=ttk.Frame(self.tabs_mat,padding=16)
        self.car=ttk.Frame(self.tabs_mat,padding=16)
        self.tabs_mat.add(self.mat,text='Materias')
        self.tabs_mat.add(self.car,text='Carreras')
        self.carrera_selected=None
        self.build_mat()
        self.build_carreras()
        # Módulos Material y Bibliografía (material.py y bibliografia.py)
        self.module_material=MaterialModule(self,self,TIPOS_MATERIAL)
        self.module_biblio=BibliografiaModule(self,self,TIPOS_BIBLIOGRAFIA)
        self.refresh()
        self.show_home()
        self.protocol('WM_DELETE_WINDOW',self.close)

    def build_home(self):
        self.home=ttk.Frame(self,padding=(20,14,20,8))
        # Botones de los módulos en una fila, de izquierda a derecha.
        bar=ttk.Frame(self.home); bar.pack(fill='x')
        abrir={'facultad':lambda:self.show_facultad(0),'materia':lambda:self.show_materia(0),
               'material':lambda:self.show_material(0),'bibliografia':lambda:self.show_bibliografia(0)}
        for i,(key,name,desc,ready) in enumerate(MODULOS):
            cell=ttk.Frame(bar); cell.grid(row=0,column=i,sticky='nsew',padx=6)
            command=abrir[key] if ready else (lambda n=name:self.en_desarrollo(n))
            ttk.Button(cell,text=f'{i+1}. {name}',style='Modulo.TButton',command=command).pack(fill='x')
            ttk.Label(cell,text='Disponible' if ready else 'En desarrollo').pack(pady=(4,0))
            bar.columnconfigure(i,weight=1,uniform='mod')
        self.build_slideshow()

    def build_slideshow(self):
        """Slideshow con las fotos del equipo (carpeta imagenes/). Ocupa todo el espacio
        libre del menú, se adapta al tamaño de la ventana y cambia cada SLIDE_MS ms.
        Clic en la foto o flechas ← → del teclado para pasar de foto a mano."""
        self.slides=cargar_fotos()
        self.slide=0
        self.slide_job=self.resize_job=None
        self.slide_photo=None
        if not self.slides:
            return
        self.stage=tk.Frame(self.home,bg=OSCURO)
        self.stage.pack(fill='both',expand=True,pady=(12,0))
        self.slide_label=tk.Label(self.stage,bg=OSCURO,cursor='hand2')
        self.slide_label.place(relx=.5,rely=.5,anchor='center')
        self.slide_caption=tk.Label(self.stage,bg=OSCURO,fg=ACENTO,font=('Arial',10,'bold'),padx=10,pady=4)
        self.slide_caption.place(relx=1,rely=1,anchor='se')
        for widget in (self.stage,self.slide_label):
            widget.bind('<Button-1>',lambda e:self.show_slide(1))
        self.stage.bind('<Configure>',self.on_stage_resize)
        self.bind('<Left>',lambda e:self.screen=='home' and self.show_slide(-1))
        self.bind('<Right>',lambda e:self.screen=='home' and self.show_slide(1))
        self.show_slide(0)

    def on_stage_resize(self,event=None):
        if self.resize_job:
            self.after_cancel(self.resize_job)
        self.resize_job=self.after(60,self.render_slide)  # espera a que termine de cambiar el tamaño

    def render_slide(self,width=None,height=None):
        """Dibuja la foto actual lo más grande posible dentro del área, sin deformarla."""
        self.resize_job=None
        width=width or self.stage.winfo_width()
        height=height or self.stage.winfo_height()
        if width<20 or height<20:
            return
        foto=ImageOps.contain(self.slides[self.slide],(width,height))
        self.slide_photo=ImageTk.PhotoImage(foto)  # guardar la referencia: si no, Tk la borra
        self.slide_label.configure(image=self.slide_photo)

    def show_slide(self,step=1):
        if not self.slides:
            return
        if self.slide_job:
            self.after_cancel(self.slide_job)
        self.slide=(self.slide+step)%len(self.slides)
        self.render_slide()
        self.slide_caption.configure(text=f'Equipo del proyecto · {self.slide+1} / {len(self.slides)}')
        self.slide_job=self.after(SLIDE_MS,self.show_slide)

    def destroy(self):
        for job in ('slide_job','resize_job'):
            if getattr(self,job,None):
                self.after_cancel(getattr(self,job))
                setattr(self,job,None)
        super().destroy()

    def _pantallas(self):
        return {'home':self.home,'facultad':self.module,'materia':self.module_mat,
                'material':self.module_material,'bibliografia':self.module_biblio}

    def _mostrar(self,screen,titulo):
        for frame in self._pantallas().values():
            frame.pack_forget()
        self._pantallas()[screen].pack(fill='both',expand=True,pady=8)
        if screen=='home':
            self.back.pack_forget()
        else:
            self.back.pack(side='right')
        self.screen=screen
        self.subtitle.set(titulo)
        self.title(f'Bibliografía universitaria · {titulo}')

    def show_home(self):
        self._mostrar('home','Menú principal')

    def show_facultad(self,tab=0):
        self._mostrar('facultad','Facultad')
        self.tabs.select(tab)

    def show_materia(self,tab=0):
        self._mostrar('materia','Materia')
        self.tabs_mat.select(tab)

    def show_material(self,tab=0):
        self._mostrar('material','Material')
        self.module_material.tabs.select(tab)

    def show_bibliografia(self,tab=0):
        self._mostrar('bibliografia','Bibliografía')
        self.module_biblio.tabs.select(tab)

    def en_desarrollo(self,name):
        messagebox.showinfo('En desarrollo',f'El módulo {name} está en desarrollo.\nEstará disponible en un próximo incremento.',parent=self)

    def close(self):
        self.repo.close()
        if self.servidor:
            self.servidor.detener()
        self.destroy()

    def run(self, action):
        try:
            action()
            self.refresh()
            self.status.set('Operación realizada. Los cambios están guardados.')
        except (ValueError,psycopg.Error) as exc:
            messagebox.showerror('Revisá los datos',str(exc),parent=self)

    def build_fac(self):
        bar=ttk.Frame(self.fac); bar.pack(fill='x')
        self.search=tk.StringVar()
        ttk.Label(bar,text='Buscar por nombre o código:').pack(side='left')
        entry=ttk.Entry(bar,textvariable=self.search,width=30); entry.pack(side='left',padx=8)
        self.search.trace_add('write',lambda *args:self.refresh())
        self.inactive=tk.BooleanVar()
        ttk.Checkbutton(bar,text='Mostrar inactivas',variable=self.inactive,command=self.refresh).pack(side='left')
        self.tree=self.table(self.fac,('Código','Nombre','Estado'))
        self.tree.bind('<<TreeviewSelect>>',self.choose)
        form=ttk.Frame(self.fac); form.pack(fill='x',pady=12)
        self.code=tk.StringVar(); self.name=tk.StringVar()
        ttk.Label(form,text='Código *').grid(row=0,column=0,sticky='w')
        ttk.Label(form,text='Nombre *').grid(row=0,column=1,sticky='w',padx=10)
        ttk.Entry(form,textvariable=self.code,width=20).grid(row=1,column=0)
        ttk.Entry(form,textvariable=self.name,width=60).grid(row=1,column=1,padx=10)
        buttons=ttk.Frame(self.fac); buttons.pack(fill='x')
        ttk.Button(buttons,text='Nuevo / limpiar',command=self.clear).pack(side='left')
        ttk.Button(buttons,text='Guardar',command=lambda:self.run(self.save)).pack(side='left',padx=6)
        ttk.Button(buttons,text='Desactivar',style='Peligro.TButton',command=lambda:self.change_state(False)).pack(side='left')
        ttk.Button(buttons,text='Reactivar',command=lambda:self.change_state(True)).pack(side='left',padx=6)
        ttk.Button(buttons,text='Eliminar',style='Peligro.TButton',command=self.delete_facultad).pack(side='left')
        ttk.Label(self.fac,text='La baja lógica conserva la facultad y sus vínculos. '
                                'Una facultad con carreras no se elimina: se desactiva.').pack(anchor='w',pady=10)

    def table(self,parent,columns):
        frame=ttk.Frame(parent); frame.pack(fill='both',expand=True,pady=12)
        tree=ttk.Treeview(frame,columns=columns,show='headings',selectmode='browse')
        for c in columns:
            tree.heading(c,text=c); tree.column(c,width=150,stretch=True)
        scroll=ttk.Scrollbar(frame,orient='vertical',command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(side='left',fill='both',expand=True); scroll.pack(side='right',fill='y')
        return tree

    def choose(self,event=None):
        ids=self.tree.selection()
        if ids:
            self.selected=int(ids[0])
            values=self.tree.item(ids[0],'values')
            self.code.set(values[0]); self.name.set(values[1])

    def clear(self):
        self.selected=None; self.code.set(''); self.name.set('')
        self.tree.selection_remove(self.tree.selection())

    def save(self):
        self.repo.guardar(self.code.get(),self.name.get(),self.selected)
        self.clear()

    def change_state(self,active):
        if self.selected is None:
            messagebox.showinfo('Seleccioná una facultad','Primero seleccioná una fila.'); return
        if messagebox.askyesno('Confirmación',('¿Reactivar' if active else '¿Desactivar')+' la facultad seleccionada?'):
            self.run(lambda:self.repo.estado(self.selected,active))
            self.clear()

    def delete_facultad(self):
        # si el buscador ocultó la fila elegida, hay que volver a seleccionarla
        if self.selected is None or not self.tree.exists(str(self.selected)):
            messagebox.showinfo('Seleccioná una facultad','Primero seleccioná una fila de la tabla.',parent=self)
            return
        ident=self.selected
        codigo,nombre=self.tree.item(str(ident),'values')[:2]
        if messagebox.askyesno('Confirmación',f'¿Eliminar la facultad {codigo} · {nombre}?\n'
                               'Esta acción no se puede deshacer.',icon='warning',parent=self):
            self.clear()
            self.run(lambda:self.repo.eliminar_facultad(ident))

    def build_links(self):
        ttk.Label(self.links,text='Cada carrera puede pertenecer a una sola facultad.').pack(anchor='w')
        self.career_tree=self.table(self.links,('Código','Carrera','Facultad','Estado facultad'))
        row=ttk.Frame(self.links); row.pack(fill='x')
        self.faculty_box=ttk.Combobox(row,state='readonly',width=55)
        self.faculty_box.pack(side='left')
        ttk.Button(row,text='Asociar / cambiar',command=lambda:self.run(lambda:self.link(False))).pack(side='left',padx=8)
        ttk.Button(row,text='Quitar vínculo',style='Peligro.TButton',command=lambda:self.run(lambda:self.link(True))).pack(side='left')
        aviso=ttk.Frame(self.links); aviso.pack(fill='x',pady=15)
        ttk.Label(aviso,text='Las carreras se registran, modifican y dan de baja en Materia > Carreras.').pack(side='left')
        ttk.Button(aviso,text='Ir a Carreras',command=lambda:self.show_materia(1)).pack(side='left',padx=8)

    def link(self,remove):
        ids=self.career_tree.selection()
        if not ids: raise ValueError('Seleccioná una carrera en la tabla.')
        idx=self.faculty_box.current()
        if not remove and idx<0: raise ValueError('Elegí una facultad activa.')
        self.repo.asociar(int(ids[0]),None if remove else self.faculty_ids[idx])

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for ident,code,name,active in self.repo.facultades(self.search.get(),self.inactive.get()):
            self.tree.insert('', 'end',iid=str(ident),values=(code,name,'Activa' if active else 'Inactiva'))
        self.selected=None
        self.code.set(''); self.name.set('')
        faculties=self.repo.facultades()
        self.faculty_ids=[f[0] for f in faculties]
        self.faculty_box['values']=[f'{f[1]} · {f[2]}' for f in faculties]
        self.faculty_box.set('')
        self.career_tree.delete(*self.career_tree.get_children())
        for ident,code,name,faculty,active,*_ in self.repo.carreras():
            self.career_tree.insert('','end',iid=str(ident),values=(code,name,faculty or 'Sin vínculo',('Activa' if active else 'Inactiva') if faculty else '—'))
        self.refresh_materias()
        if hasattr(self,'module_biblio'):
            self.module_material.refresh()
            self.module_biblio.refresh()

    # --- Módulo Materia ---
    def build_mat(self):
        bar=ttk.Frame(self.mat); bar.pack(fill='x')
        ttk.Label(bar,text='Ver materias de la carrera:').pack(side='left')
        self.materia_filtro=ttk.Combobox(bar,state='readonly',width=45)
        self.materia_filtro.pack(side='left',padx=8)
        self.materia_filtro.bind('<<ComboboxSelected>>',lambda e:self.refresh_materias())
        self.materia_tree=self.table(self.mat,('Código','Semestre','Materia','Carrera','Estado'))
        self.materia_tree.bind('<<TreeviewSelect>>',self.select_materia)
        form=ttk.Frame(self.mat); form.pack(fill='x',pady=12)
        self.mc=tk.StringVar(); self.mn=tk.StringVar(); self.ms=tk.StringVar()
        for col,texto in enumerate(('Código *','Semestre *','Materia *','Carrera *')):
            ttk.Label(form,text=texto).grid(row=0,column=col,sticky='w',padx=(0 if col==0 else 10,0))
        ttk.Entry(form,textvariable=self.mc,width=15).grid(row=1,column=0)
        ttk.Entry(form,textvariable=self.ms,width=8).grid(row=1,column=1,padx=(10,0))
        ttk.Entry(form,textvariable=self.mn,width=40).grid(row=1,column=2,padx=(10,0))
        self.materia_box=ttk.Combobox(form,state='readonly',width=40)
        self.materia_box.grid(row=1,column=3,padx=(10,0))
        buttons=ttk.Frame(self.mat); buttons.pack(fill='x')
        ttk.Button(buttons,text='Nuevo / limpiar',command=self.clear_materia).pack(side='left')
        ttk.Button(buttons,text='Guardar materia',command=lambda:self.run(self.save_materia)).pack(side='left',padx=6)
        ttk.Button(buttons,text='Desactivar',style='Peligro.TButton',command=lambda:self.change_state_materia(False)).pack(side='left')
        ttk.Button(buttons,text='Reactivar',command=lambda:self.change_state_materia(True)).pack(side='left',padx=6)
        ttk.Button(buttons,text='Eliminar',style='Peligro.TButton',command=self.delete_materia).pack(side='left')
        ttk.Label(self.mat,text='El semestre va de 1 a 12. El código no se puede repetir, tampoco en otra carrera.').pack(anchor='w',pady=10)

    def select_materia(self,event=None):
        selected=self.materia_tree.selection()
        if not selected:
            return
        values=self.materia_tree.item(selected[0],'values')
        self.materia_selected=int(selected[0])
        self.mc.set(values[0]); self.ms.set(values[1]); self.mn.set(values[2])
        for i,carrera in enumerate(self.materia_box['values']):
            if carrera.endswith(f'· {values[3]}'):
                self.materia_box.current(i)
                break

    def clear_materia(self):
        self.materia_selected=None
        self.mc.set(''); self.mn.set(''); self.ms.set('')
        self.materia_box.set('')
        self.materia_tree.selection_remove(self.materia_tree.selection())

    def save_materia(self):
        idx=self.materia_box.current()
        if idx<0:
            raise ValueError('Seleccioná una carrera.')
        self.repo.guardar_materia(self.mc.get(),self.mn.get(),self.ms.get(),
                                  self.materia_carrera_ids[idx],self.materia_selected)
        self.clear_materia()

    def change_state_materia(self,active):
        if self.materia_selected is None:
            messagebox.showinfo('Seleccioná una materia','Primero seleccioná una fila de la tabla.',parent=self)
            return
        ident=self.materia_selected
        if messagebox.askyesno('Confirmación',('¿Reactivar' if active else '¿Desactivar')+' la materia seleccionada?',parent=self):
            self.run(lambda:self.repo.estado_materia(ident,active))
            self.clear_materia()

    def delete_materia(self):
        if self.materia_selected is None:
            messagebox.showinfo('Seleccioná una materia','Primero seleccioná una fila de la tabla.',parent=self)
            return
        ident=self.materia_selected
        codigo,_,nombre,carrera=self.materia_tree.item(str(ident),'values')[:4]
        if messagebox.askyesno('Confirmación',f'¿Eliminar la materia {codigo} · {nombre} ({carrera})?\n'
                               'Esta acción no se puede deshacer.',icon='warning',parent=self):
            self.run(lambda:self.repo.eliminar_materia(ident))
            self.clear_materia()

    def refresh_materias(self):
        self.materia_tree.delete(*self.materia_tree.get_children())
        carreras=self.repo.carreras()
        self.materia_carrera_ids=[c[0] for c in carreras]
        self.materia_box['values']=[f'{c[1]} · {c[2]}' for c in carreras]
        # PB-06: filtro para consultar las materias de una carrera.
        idx=self.materia_filtro.current()
        filtro=self.filtro_carrera_ids[idx] if idx>0 and getattr(self,'filtro_carrera_ids',None) else None
        self.filtro_carrera_ids=[None]+[c[0] for c in carreras]
        self.materia_filtro['values']=['(todas las carreras)']+[f'{c[1]} · {c[2]}' for c in carreras]
        self.materia_filtro.current(self.filtro_carrera_ids.index(filtro) if filtro in self.filtro_carrera_ids else 0)
        self.refresh_carreras(carreras)
        for ident,codigo,nombre,semestre,carrera,*resto in self.repo.materias(filtro):
            activa=resto[0] if resto else True
            self.materia_tree.insert('','end',iid=str(ident),values=(codigo,semestre,nombre,carrera,'Activa' if activa else 'Inactiva'))

    # --- Módulo Materia: carreras (PB-04) ---
    def build_carreras(self):
        ttk.Label(self.car,text='Cada carrera tiene código, nombre y facultad (obligatoria).').pack(anchor='w')
        self.carrera_tree=self.table(self.car,('Código','Carrera','Facultad','Estado'))
        self.carrera_tree.bind('<<TreeviewSelect>>',self.select_carrera)
        form=ttk.Frame(self.car); form.pack(fill='x',pady=12)
        self.kc=tk.StringVar(); self.kn=tk.StringVar()
        for col,texto in enumerate(('Código *','Nombre *','Facultad *')):
            ttk.Label(form,text=texto).grid(row=0,column=col,sticky='w',padx=(0 if col==0 else 10,0))
        ttk.Entry(form,textvariable=self.kc,width=15).grid(row=1,column=0)
        ttk.Entry(form,textvariable=self.kn,width=40).grid(row=1,column=1,padx=(10,0))
        self.carrera_fac_box=ttk.Combobox(form,state='readonly',width=40)
        self.carrera_fac_box.grid(row=1,column=2,padx=(10,0))
        buttons=ttk.Frame(self.car); buttons.pack(fill='x')
        ttk.Button(buttons,text='Nuevo / limpiar',command=self.clear_carrera).pack(side='left')
        ttk.Button(buttons,text='Guardar carrera',command=lambda:self.run(self.save_carrera)).pack(side='left',padx=6)
        ttk.Button(buttons,text='Desactivar',style='Peligro.TButton',command=lambda:self.change_state_carrera(False)).pack(side='left')
        ttk.Button(buttons,text='Reactivar',command=lambda:self.change_state_carrera(True)).pack(side='left',padx=6)
        ttk.Button(buttons,text='Eliminar',style='Peligro.TButton',command=self.delete_carrera).pack(side='left')
        ttk.Label(self.car,text='Una carrera con materias no se elimina: se desactiva.').pack(anchor='w',pady=10)

    def refresh_carreras(self,carreras):
        self.carrera_tree.delete(*self.carrera_tree.get_children())
        self.carreras_por_id={c[0]:c for c in carreras}
        for ident,codigo,nombre,facultad,_,activa,*_ in carreras:
            self.carrera_tree.insert('','end',iid=str(ident),values=(codigo,nombre,facultad or 'Sin facultad','Activa' if activa else 'Inactiva'))
        facultades=self.repo.facultades()
        self.carrera_fac_ids=[f[0] for f in facultades]
        self.carrera_fac_box['values']=[f'{f[1]} · {f[2]}' for f in facultades]

    def select_carrera(self,event=None):
        sel=self.carrera_tree.selection()
        if not sel:
            return
        fila=self.carreras_por_id.get(int(sel[0]))
        if not fila:
            return
        self.carrera_selected=fila[0]
        self.kc.set(fila[1]); self.kn.set(fila[2])
        facultad=fila[6] if len(fila)>6 else None
        if facultad in self.carrera_fac_ids:
            self.carrera_fac_box.current(self.carrera_fac_ids.index(facultad))
        else:
            self.carrera_fac_box.set('')

    def clear_carrera(self):
        self.carrera_selected=None
        self.kc.set(''); self.kn.set(''); self.carrera_fac_box.set('')
        self.carrera_tree.selection_remove(self.carrera_tree.selection())

    def save_carrera(self):
        idx=self.carrera_fac_box.current()
        self.repo.guardar_carrera(self.kc.get(),self.kn.get(),self.carrera_fac_ids[idx] if idx>=0 else None,self.carrera_selected)
        self.clear_carrera()

    def change_state_carrera(self,active):
        if self.carrera_selected is None:
            messagebox.showinfo('Seleccioná una carrera','Primero seleccioná una fila de la tabla.',parent=self)
            return
        ident=self.carrera_selected
        if messagebox.askyesno('Confirmación',('¿Reactivar' if active else '¿Desactivar')+' la carrera seleccionada?',parent=self):
            self.clear_carrera()
            self.run(lambda:self.repo.estado_carrera(ident,active))

    def delete_carrera(self):
        if self.carrera_selected is None:
            messagebox.showinfo('Seleccioná una carrera','Primero seleccioná una fila de la tabla.',parent=self)
            return
        ident=self.carrera_selected
        if messagebox.askyesno('Confirmación',f'¿Eliminar la carrera {self.kc.get()} · {self.kn.get()}?\n'
                               'Esta acción no se puede deshacer.',icon='warning',parent=self):
            self.clear_carrera()
            self.run(lambda:self.repo.eliminar_carrera(ident))

    def help(self):
        win=tk.Toplevel(self,bg=BLANCO); win.title('Manual de usuario · F1'); win.geometry('720x520')
        text=tk.Text(win,wrap='word',padx=20,pady=20,font=('Arial',12),bg=BLANCO,fg=OSCURO,relief='flat')
        text.pack(fill='both',expand=True)
        if self.screen=='home':
            section='MENÚ PRINCIPAL'
        elif self.screen=='materia':
            section=('MATERIAS','CARRERAS')[self.tabs_mat.index(self.tabs_mat.select())]
        elif self.screen=='material':
            section=('MATERIALES','AUTORES','EDITORIALES')[self.module_material.tabs.index(self.module_material.tabs.select())]
        elif self.screen=='bibliografia':
            section=('BIBLIOGRAFÍA POR MATERIA','CONSULTA Y REPORTE')[self.module_biblio.tabs.index(self.module_biblio.tabs.select())]
        else:
            section='FACULTADES' if self.tabs.index(self.tabs.select())==0 else 'ASOCIACIONES'
        text.insert('1.0',f'AYUDA DE {section}\n\n'+(RES_DIR/'MANUAL.txt').read_text(encoding='utf-8'))
        self.section_help=section
        # Lleva el manual a la sección de la pantalla actual y la resalta.
        inicio=text.search(rf'^\d+\. {section}$','3.0',regexp=True)
        if inicio:
            text.tag_configure('seccion',background=ACENTO,foreground=OSCURO)
            text.tag_add('seccion',inicio,f'{inicio} lineend')
            text.yview(inicio)
        text.config(state='disabled')
        win.bind('<Escape>',lambda e:win.destroy())


def _pantalla_inicio():
    """Ventanita que se muestra mientras arranca la base (la primera vez tarda unos segundos)."""
    root = tk.Tk(); root.overrideredirect(True); root.configure(bg=OSCURO)
    w, h = 420, 120
    root.geometry(f'{w}x{h}+{(root.winfo_screenwidth()-w)//2}+{(root.winfo_screenheight()-h)//2}')
    tk.Label(root, text='Gestión de bibliografía de las materias', bg=OSCURO, fg=BLANCO,
             font=('Arial', 13, 'bold')).pack(pady=(28, 6))
    tk.Label(root, text='Iniciando la base de datos…', bg=OSCURO, fg=ACENTO, font=('Arial', 10)).pack()
    root.update()
    return root


def main():
    config = leer_config()
    splash = _pantalla_inicio()
    servidor = None
    try:
        params, servidor = preparar_conexion(config)
        repo = Repository(params)
    except (psycopg.Error, ErrorEmbebido, ValueError, OSError, subprocess.SubprocessError) as exc:
        if servidor:
            servidor.detener()
        splash.withdraw()
        if config.get('modo', 'integrado') == 'servidor':
            detalle = (f'Servidor: {config.get("host")}:{config.get("port")} · Base: {config.get("dbname")} · '
                       f'Usuario: {config.get("user")}\n\n{exc}\n\nVerificá que PostgreSQL esté en ejecución '
                       f'y revisá config.ini, o quitá "modo = servidor" para usar la base integrada.')
        else:
            detalle = f'{exc}'
        messagebox.showerror('No se pudo abrir la base de datos', detalle, parent=splash)
        splash.destroy()
        return 1
    splash.destroy()
    info = (f'Base de datos integrada · puerto {servidor.puerto}' if servidor
            else f'Servidor PostgreSQL {params.get("host")}:{params.get("port")}')
    App(repo, servidor, info).mainloop()
    return 0


if __name__=='__main__':
    sys.exit(main())
