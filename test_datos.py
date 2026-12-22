"""Pruebas de la capa de datos contra PostgreSQL.

Usa la misma conexión que el programa (config.ini o variables PG*), pero trabaja
en un esquema temporal que se elimina al terminar: no toca los datos reales.
"""
import unittest
import uuid

import psycopg
from psycopg import sql

from app import ErrorEmbebido, Repository, conectar, leer_config, preparar_conexion


class DatosTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servidor = None
        try:
            cls.params, cls.servidor = preparar_conexion(leer_config())
            conectar(cls.params).close()
        except (psycopg.OperationalError, ErrorEmbebido) as exc:
            raise unittest.SkipTest(f'PostgreSQL no disponible: {exc}')

    @classmethod
    def tearDownClass(cls):
        if cls.servidor:
            cls.servidor.detener()

    def setUp(self):
        self.schema = 'test_' + uuid.uuid4().hex[:8]
        self.repo = Repository(self.params, schema=self.schema)

    def tearDown(self):
        if hasattr(self, 'repo'):
            self.repo.db.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(self.schema)))
            self.repo.close()

    def test_ciclo_y_persistencia(self):
        r = self.repo
        r.guardar('fac01', 'Ciencias')
        ident = r.facultades()[0][0]
        with self.assertRaises(ValueError): r.guardar('FAC01', 'Otro')
        with self.assertRaises(ValueError): r.guardar('', 'Nombre')
        r.guardar('FAC01', 'Tecnología', ident)
        self.assertEqual(len(r.facultades('tecno')), 1)
        self.assertEqual(len(r.facultades('fac0')), 1)
        r.carrera('CAR01', 'Informática')
        career = r.carreras()[0][0]
        r.asociar(career, ident)
        r.estado(ident, False)
        self.assertEqual(r.facultades(), [])
        self.assertEqual(len(r.facultades(inactive=True)), 1)
        self.assertEqual(r.carreras()[0][3], 'Tecnología')
        with self.assertRaises(ValueError): r.asociar(career, ident)
        with self.assertRaises(ValueError): r.asociar(999, None)
        r.estado(ident, True)
        r.asociar(career, None)
        self.assertIsNone(r.carreras()[0][3])
        r.close()
        # Persistencia: una conexión nueva ve los datos guardados.
        self.repo = r = Repository(self.params, schema=self.schema)
        self.assertEqual(r.facultades()[0][2], 'Tecnología')

    def test_carreras_pb04(self):
        r = self.repo
        r.guardar('FAC01', 'Tecnología'); r.guardar('FAC02', 'Ciencias')
        fac = {f[1]: f[0] for f in r.facultades()}
        with self.assertRaises(ValueError): r.guardar_carrera('INF', 'Informática', None)  # facultad obligatoria
        r.guardar_carrera('inf', 'Informática', fac['FAC01'])
        with self.assertRaises(ValueError): r.guardar_carrera('INF', 'Otra', fac['FAC01'])  # código duplicado
        ident = r.carreras()[0][0]
        self.assertEqual(r.carreras()[0][1:7], ('INF', 'Informática', 'Tecnología', True, True, fac['FAC01']))
        r.guardar_carrera('INF', 'Ingeniería Informática', fac['FAC02'], ident)
        self.assertEqual(r.carreras()[0][2:4], ('Ingeniería Informática', 'Ciencias'))
        r.estado(fac['FAC02'], False)
        with self.assertRaises(ValueError): r.guardar_carrera('ADM', 'Administración', fac['FAC02'])  # facultad inactiva
        r.estado_carrera(ident, False)
        self.assertEqual(r.carreras(inactive=False), [])
        r.estado_carrera(ident, True)
        r.guardar_materia('ALG', 'Algoritmos', 1, ident)
        with self.assertRaises(ValueError): r.eliminar_carrera(ident)  # tiene materias
        r.eliminar_materia(r.materias()[0][0])
        r.eliminar_carrera(ident)
        self.assertEqual(r.carreras(), [])

    def test_duplicados_sin_distinguir_mayusculas(self):
        self.repo.guardar('FAC01', 'Ciencias')
        self.repo.estado(self.repo.facultades()[0][0], False)
        with self.assertRaises(ValueError): self.repo.guardar('fac01', 'Otra')
        self.repo.carrera('car01', 'Informática')
        with self.assertRaises(ValueError): self.repo.carrera('CAR01', 'Otra')

    def test_limites_de_longitud(self):
        with self.assertRaises(ValueError): self.repo.guardar('X' * 21, 'Nombre')
        with self.assertRaises(ValueError): self.repo.carrera('C', 'N' * 121)

    def test_materias(self):
        r = self.repo
        r.carrera('INF', 'Informática'); r.carrera('ADM', 'Administración')
        ids = {c[1]: c[0] for c in r.carreras()}  # código -> id
        inf, adm = ids['INF'], ids['ADM']
        r.guardar_materia('alg1', 'Algoritmos I', '1', inf)
        self.assertEqual(r.materias()[0][1:5], ('ALG1', 'Algoritmos I', 1, 'Informática'))
        # PB-05: código único, en la misma carrera y en cualquier otra
        with self.assertRaises(ValueError): r.guardar_materia('Alg1', 'Otra', 3, inf)
        with self.assertRaises(ValueError) as error: r.guardar_materia('alg1', 'Álgebra', 2, adm)
        self.assertIn('Algoritmos I (Informática)', str(error.exception))
        r.guardar_materia('ALGE', 'Álgebra', 2, adm)
        otra = r.materias(adm)[0][0]
        with self.assertRaises(ValueError): r.guardar_materia('ALG1', 'Álgebra', 2, adm, otra)
        # validaciones
        with self.assertRaises(ValueError): r.guardar_materia('X', 'Y', 'dos', inf)
        with self.assertRaises(ValueError): r.guardar_materia('X', 'Y', 13, inf)
        with self.assertRaises(ValueError): r.guardar_materia('', 'Y', 1, inf)
        with self.assertRaises(ValueError): r.guardar_materia('X', 'Y', 1, 9999)
        # modificación y filtro por carrera
        ident = r.materias(inf)[0][0]
        r.guardar_materia('ALG1', 'Algoritmos y Estructuras', 2, inf, ident)
        self.assertEqual(r.materias(inf)[0][2:4], ('Algoritmos y Estructuras', 2))
        self.assertEqual(len(r.materias()), 2)

    def test_base_anterior_con_codigos_de_materia_repetidos(self):
        r = self.repo
        r.carrera('INF', 'Informática'); r.carrera('ADM', 'Administración')
        ids = {c[1]: c[0] for c in r.carreras()}
        indices = lambda: {f[0] for f in self.repo.db.execute(
            "SELECT indexname FROM pg_indexes WHERE schemaname=%s AND tablename='materias'", (self.schema,))}
        # base como la dejaba la versión anterior: único solo dentro de la carrera
        r.db.execute('DROP INDEX materias_codigo_uk')
        r.db.execute('CREATE UNIQUE INDEX materias_carrera_codigo_uk ON materias (carrera_id, upper(codigo))')
        for carrera in ids.values():
            r.db.execute("INSERT INTO materias(codigo,nombre,semestre,carrera_id) VALUES ('MAT1','Matemática',1,%s)", (carrera,))
        r.close()
        self.repo = r = Repository(self.params, schema=self.schema)  # abre igual y conserva los datos
        self.assertEqual(len(r.materias()), 2)
        self.assertNotIn('materias_codigo_uk', indices())
        with self.assertRaises(ValueError): r.guardar_materia('MAT1', 'Otra', 1, ids['INF'])
        # al corregir el repetido, la siguiente apertura deja el código único
        repetida = r.materias(ids['ADM'])[0][0]
        r.guardar_materia('MAT2', 'Matemática', 1, ids['ADM'], repetida)
        r.close()
        self.repo = Repository(self.params, schema=self.schema)
        self.assertIn('materias_codigo_uk', indices())
        self.assertNotIn('materias_carrera_codigo_uk', indices())

    def test_eliminar_materia(self):
        r = self.repo
        r.carrera('INF', 'Informática')
        inf = r.carreras()[0][0]
        r.guardar_materia('ALG1', 'Algoritmos I', 1, inf)
        r.guardar_materia('PRO1', 'Programación I', 1, inf)
        ident = [m[0] for m in r.materias() if m[1] == 'ALG1'][0]
        r.eliminar_materia(ident)
        self.assertEqual([m[1] for m in r.materias()], ['PRO1'])
        with self.assertRaises(ValueError): r.eliminar_materia(ident)  # ya no existe
        # después de eliminarla, el código vuelve a estar disponible
        r.guardar_materia('ALG1', 'Algoritmos I', 1, inf)
        self.assertEqual(len(r.materias()), 2)

    def _material(self):
        """Crea un autor, una editorial y un material; devuelve sus ids."""
        r = self.repo
        r.guardar_autor('Gabriel', 'García Márquez')
        r.guardar_editorial('Cátedra')
        autor, editorial = r.autores()[0][0], r.editoriales()[0][0]
        r.guardar_material('lib01', 'Cien años de soledad', 'Libro', '978-84-376-0494-7', '1967', autor, editorial)
        return autor, editorial, r.materiales()[0][0]

    def test_material_alta_consulta_modificacion(self):
        r = self.repo
        autor, editorial, ident = self._material()
        fila = r.materiales()[0]
        self.assertEqual(fila[1:9], ('LIB01', 'Cien años de soledad', 'Libro', '9788437604947', 1967,
                                     'Gabriel García Márquez', 'Cátedra', True))
        # búsqueda por título, código, ISBN con guiones y autor
        for texto in ('soledad', 'lib0', '978-84', 'márquez'):
            self.assertEqual(len(r.materiales(texto)), 1, texto)
        self.assertEqual(r.materiales('inexistente'), [])
        # duplicados y validaciones
        with self.assertRaises(ValueError): r.guardar_material('LIB01', 'Otro', 'Libro', '', '2000', autor, editorial)
        with self.assertRaises(ValueError): r.guardar_material('LIB02', 'Otro', 'Libro', '9788437604947', '2000', autor, editorial)
        with self.assertRaises(ValueError): r.guardar_material('LIB02', 'Otro', 'Libro', '978-84-376-0494-0', '')
        with self.assertRaises(ValueError): r.guardar_material('LIB02', 'Otro', 'Libro', '', '1200')
        with self.assertRaises(ValueError): r.guardar_material('LIB02', 'Otro', 'Libro', '', 'dos mil')
        with self.assertRaises(ValueError): r.guardar_material('LIB02', 'Otro', 'Disco', '', '')
        with self.assertRaises(ValueError): r.guardar_material('', 'Otro', 'Libro', '', '')
        with self.assertRaises(ValueError): r.guardar_material('LIB02', 'Otro', 'Libro', '', '2000', 9999, editorial)
        # PB-09: autor, editorial y año obligatorios; no se repite título+autor+editorial+año
        with self.assertRaises(ValueError): r.guardar_material('LIB02', 'Otro', 'Libro', '', '2000', None, editorial)
        with self.assertRaises(ValueError): r.guardar_material('LIB02', 'Otro', 'Libro', '', '2000', autor, None)
        with self.assertRaises(ValueError): r.guardar_material('LIB02', 'Otro', 'Libro', '', '', autor, editorial)
        with self.assertRaises(ValueError) as error:
            r.guardar_material('LIB02', 'CIEN AÑOS DE SOLEDAD', 'Libro', '', '1967', autor, editorial)
        self.assertIn('ya está registrado', str(error.exception))
        # misma obra, otra edición (otro año): permitido; ISBN opcional
        r.guardar_material('lib02', 'Cien años de soledad', 'Libro', '', '2007', autor, editorial)
        self.assertEqual(len(r.materiales()), 2)
        # modificación
        r.guardar_material('LIB01', 'Cien años de soledad (ed. 1982)', 'Libro', '', '1982', autor, editorial, ident)
        fila = [m for m in r.materiales() if m[0] == ident][0]
        self.assertEqual(fila[2:8], ('Cien años de soledad (ed. 1982)', 'Libro', '', 1982,
                                     'Gabriel García Márquez', 'Cátedra'))
        # baja lógica
        r.estado_material(ident, False)
        self.assertEqual(len(r.materiales(inactive=False)), 1)
        r.estado_material(ident, True)

    def test_material_norma_iso(self):
        r = self.repo
        autor, editorial, ident = self._material()
        self.assertEqual(r.materiales()[0][11], '')  # es opcional
        r.guardar_material('NOR1', 'Sistemas de calidad', 'Otro', '', '2015', autor, editorial, norma_iso='iso 9001:2015')
        norma = r.materiales('iso 9001')
        self.assertEqual([(m[1], m[11]) for m in norma], [('NOR1', 'ISO 9001:2015')])
        with self.assertRaises(ValueError):
            r.guardar_material('NOR2', 'Otra', 'Otro', '', '2015', autor, editorial, norma_iso='calidad')
        # dos materiales pueden tratar sobre la misma norma
        r.guardar_material('NOR2', 'Guía de calidad', 'Libro', '', '2016', autor, editorial, norma_iso='9001:2015')
        self.assertEqual(len(r.materiales('9001')), 2)
        r.guardar_material('NOR1', 'Sistemas de calidad', 'Otro', '', '2015', autor, editorial, norma[0][0], 'ISO 9000')
        self.assertEqual(r.materiales('sistemas')[0][11], 'ISO 9000')
        r.carrera('INF', 'Informática')
        r.guardar_materia('GPI', 'Gestión de Proyectos', 8, r.carreras()[0][0])
        r.asociar_bibliografia(r.materias()[0][0], norma[0][0])
        self.assertEqual(r.bibliografia()[0][14], 'ISO 9000')

    def test_agrega_norma_iso_a_una_base_anterior(self):
        r = self.repo
        self._material()
        r.db.execute('ALTER TABLE materiales DROP COLUMN norma_iso')
        r.close()
        self.repo = r = Repository(self.params, schema=self.schema)
        self.assertEqual((r.materiales()[0][1], r.materiales()[0][11]), ('LIB01', ''))

    def test_eliminar_facultad(self):
        r = self.repo
        r.guardar('FAC01', 'Ciencias'); r.guardar('FAC02', 'Derecho')
        ids = {f[1]: f[0] for f in r.facultades()}
        r.guardar_carrera('INF', 'Informática', ids['FAC01'])
        with self.assertRaises(ValueError) as error:
            r.eliminar_facultad(ids['FAC01'])
        self.assertIn('carreras asociadas', str(error.exception))
        r.eliminar_facultad(ids['FAC02'])
        self.assertEqual([f[1] for f in r.facultades(inactive=True)], ['FAC01'])
        with self.assertRaises(ValueError): r.eliminar_facultad(ids['FAC02'])  # ya no existe
        # sin el vínculo se puede eliminar, y la carrera se conserva
        r.asociar(r.carreras()[0][0], None)
        r.eliminar_facultad(ids['FAC01'])
        self.assertEqual((r.facultades(inactive=True), r.carreras()[0][1]), ([], 'INF'))

    def test_autores_y_editoriales(self):
        r = self.repo
        autor, editorial, material = self._material()
        with self.assertRaises(ValueError): r.guardar_autor('', 'Sin nombre')
        with self.assertRaises(ValueError): r.guardar_autor('GABRIEL', 'garcía márquez')  # PB-07 duplicado
        with self.assertRaises(ValueError): r.guardar_editorial('cátedra')
        r.guardar_autor('Gabo', 'García Márquez', autor)
        self.assertEqual(r.autores('gabo')[0][1], 'Gabo')
        r.estado_editorial(editorial, False)
        self.assertEqual(r.editoriales(inactive=False), [])
        # en uso: no se eliminan
        with self.assertRaises(ValueError): r.eliminar_autor(autor)
        with self.assertRaises(ValueError): r.eliminar_editorial(editorial)
        r.eliminar_material(material)
        r.eliminar_autor(autor)
        r.eliminar_editorial(editorial)
        self.assertEqual((r.autores(), r.editoriales(), r.materiales()), ([], [], []))
        with self.assertRaises(ValueError): r.eliminar_autor(autor)  # ya no existe

    def test_bibliografia(self):
        r = self.repo
        _, _, material = self._material()
        r.guardar_autor('Roger', 'Pressman'); r.guardar_editorial('McGraw-Hill')
        pressman = [a[0] for a in r.autores() if a[2] == 'Pressman'][0]
        mcgraw = [e[0] for e in r.editoriales() if e[1] == 'McGraw-Hill'][0]
        r.guardar_material('LIB02', 'Ingeniería de Software', 'Libro', '', '2002', pressman, mcgraw)
        otro = [m[0] for m in r.materiales() if m[1] == 'LIB02'][0]
        r.carrera('INF', 'Informática'); r.carrera('ADM', 'Administración')
        ids = {c[1]: c[0] for c in r.carreras()}
        r.guardar_materia('GPI', 'Gestión de Proyectos', 8, ids['INF'])
        r.guardar_materia('ECO', 'Economía', 1, ids['ADM'])
        materias = {m[1]: m[0] for m in r.materias()}
        gpi, eco = materias['GPI'], materias['ECO']
        r.asociar_bibliografia(gpi, material, 'Básica')
        r.asociar_bibliografia(gpi, otro, 'Complementaria')
        r.asociar_bibliografia(eco, material)
        self.assertEqual(len(r.bibliografia()), 3)
        self.assertEqual(len(r.bibliografia(materia=gpi)), 2)
        self.assertEqual(len(r.bibliografia(carrera=ids['ADM'])), 1)
        self.assertEqual(len(r.bibliografia(query='ingeniería')), 1)
        self.assertEqual(len(r.bibliografia(query='márquez')), 2)
        self.assertEqual(len(r.bibliografia(query='gpi')), 2)  # PB-12: por código de materia
        self.assertEqual(len(r.bibliografia(query='economía')), 1)  # por nombre de materia
        fila = r.bibliografia(materia=gpi)[0]
        self.assertEqual(fila[1:8], ('Informática', 'GPI', 'Gestión de Proyectos', 8, 'Básica', 'LIB01',
                                     'Cien años de soledad'))
        # duplicado, tipo inválido, materia o material inactivos
        with self.assertRaises(ValueError): r.asociar_bibliografia(gpi, material, 'Complementaria')
        with self.assertRaises(ValueError): r.asociar_bibliografia(eco, otro, 'Obligatoria')
        r.estado_materia(eco, False)
        with self.assertRaises(ValueError): r.asociar_bibliografia(eco, otro)
        r.estado_materia(eco, True)
        r.estado_material(otro, False)
        with self.assertRaises(ValueError): r.asociar_bibliografia(eco, otro)
        r.estado_material(otro, True)
        # modificación del tipo
        ident = fila[0]
        r.asociar_bibliografia(gpi, material, 'Complementaria', ident)
        self.assertEqual(r.bibliografia(materia=gpi)[0][5], 'Complementaria')
        # con bibliografía no se borran la materia ni el material
        with self.assertRaises(ValueError): r.eliminar_materia(gpi)
        with self.assertRaises(ValueError): r.eliminar_material(material)
        # quitar de la bibliografía no borra el material
        for b in r.bibliografia(materia=gpi):
            r.quitar_bibliografia(b[0])
        self.assertEqual(len(r.bibliografia()), 1)
        self.assertEqual(len(r.materiales()), 2)
        r.eliminar_materia(gpi)
        with self.assertRaises(ValueError): r.quitar_bibliografia(ident)  # ya no existe


if __name__ == '__main__':
    unittest.main()
