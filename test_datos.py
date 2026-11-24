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


if __name__ == '__main__':
    unittest.main()
