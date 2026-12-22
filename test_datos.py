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
        # mismo código en otra carrera: permitido; en la misma carrera: no
        r.guardar_materia('ALG1', 'Álgebra', 2, adm)
        with self.assertRaises(ValueError): r.guardar_materia('Alg1', 'Otra', 3, inf)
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
        with self.assertRaises(ValueError): r.guardar_material('LIB01', 'Otro', 'Libro', '', '')
        with self.assertRaises(ValueError): r.guardar_material('LIB02', 'Otro', 'Libro', '9788437604947', '')
        with self.assertRaises(ValueError): r.guardar_material('LIB02', 'Otro', 'Libro', '978-84-376-0494-0', '')
        with self.assertRaises(ValueError): r.guardar_material('LIB02', 'Otro', 'Libro', '', '1200')
        with self.assertRaises(ValueError): r.guardar_material('LIB02', 'Otro', 'Libro', '', 'dos mil')
        with self.assertRaises(ValueError): r.guardar_material('LIB02', 'Otro', 'Disco', '', '')
        with self.assertRaises(ValueError): r.guardar_material('', 'Otro', 'Libro', '', '')
        with self.assertRaises(ValueError): r.guardar_material('LIB02', 'Otro', 'Libro', '', '', 9999)
        # material sin datos opcionales
        r.guardar_material('rev01', 'Revista de Informática', 'Revista', '', '')
        self.assertEqual(len(r.materiales()), 2)
        # modificación: quitar autor y editorial
        r.guardar_material('LIB01', 'Cien años de soledad (ed. 2007)', 'Libro', '', '2007', None, None, ident)
        fila = [m for m in r.materiales() if m[0] == ident][0]
        self.assertEqual(fila[2:8], ('Cien años de soledad (ed. 2007)', 'Libro', '', 2007, '', ''))
        # baja lógica
        r.estado_material(ident, False)
        self.assertEqual(len(r.materiales(inactive=False)), 1)
        r.estado_material(ident, True)

    def test_autores_y_editoriales(self):
        r = self.repo
        autor, editorial, material = self._material()
        with self.assertRaises(ValueError): r.guardar_autor('', 'Sin nombre')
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
        r.guardar_material('LIB02', 'Ingeniería de Software', 'Libro', '', '')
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
