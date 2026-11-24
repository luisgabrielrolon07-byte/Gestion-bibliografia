"""Prueba del PostgreSQL embebido: crea un clúster en una carpeta temporal, lo inicia,
guarda datos, lo detiene y lo vuelve a iniciar para comprobar que los datos persisten."""
import shutil
import tempfile
import unittest
from pathlib import Path

import psycopg

import app
from pg_embebido import PostgresEmbebido, buscar_binarios


class EmbebidoTest(unittest.TestCase):
    """Las pruebas comparten un clúster temporal (initdb tarda unos segundos)."""

    @classmethod
    def setUpClass(cls):
        cls.bin_dir = buscar_binarios(app.RES_DIR)
        if cls.bin_dir is None:
            raise unittest.SkipTest('No hay binarios de PostgreSQL (ejecutar build.bat o instalar PostgreSQL)')
        cls.tmp = Path(tempfile.mkdtemp(prefix='pgemb_'))
        cls.servidor = PostgresEmbebido(cls.bin_dir, cls.tmp / 'pgdata', puerto_preferido=54399)

    @classmethod
    def tearDownClass(cls):
        cls.servidor.detener()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.servidor = type(self).servidor

    def test_crea_inicia_persiste_y_detiene(self):
        params = self.servidor.iniciar()
        self.assertTrue(self.servidor.inicializado)
        self.assertTrue(self.servidor.propio)
        self.assertEqual(params['host'], '127.0.0.1')
        repo = app.Repository(params, schema='persistencia')  # crea la base y las tablas
        repo.guardar('FCYT', 'Ciencias y Tecnología')
        repo.close()

        self.servidor.detener()
        self.assertFalse(self.servidor.en_ejecucion())
        with self.assertRaises(psycopg.OperationalError):
            psycopg.connect(**params).close()

        repo = app.Repository(self.servidor.iniciar(), schema='persistencia')
        self.assertEqual(repo.facultades()[0][1:3], ('FCYT', 'Ciencias y Tecnología'))
        repo.close()

    def test_reutiliza_un_servidor_ya_iniciado(self):
        self.servidor.iniciar()
        otro = PostgresEmbebido(self.bin_dir, self.servidor.data_dir)
        self.assertEqual(otro.iniciar()['port'], str(self.servidor.puerto))
        self.assertFalse(otro.propio)  # no lo inició: al cerrar no lo detiene
        otro.detener()
        self.assertTrue(self.servidor.en_ejecucion())
        self.assertTrue(self.servidor.propio)  # el que lo inició lo sigue controlando

    def test_al_cerrar_no_quedan_procesos(self):
        self.servidor.iniciar()
        self.servidor.detener()
        self.assertFalse(self.servidor.en_ejecucion())

    def test_orden_alfabetico_en_espanol(self):
        repo = app.Repository(self.servidor.iniciar(), schema='orden')
        for codigo, nombre in (('Z', 'Zoología'), ('A', 'Árbol'), ('B', 'Biología')):
            repo.guardar(codigo, nombre)
        self.assertEqual([f[2] for f in repo.facultades()], ['Árbol', 'Biología', 'Zoología'])
        repo.close()


if __name__ == '__main__':
    unittest.main()
