"""Pruebas sin base de datos: validación de ISBN y norma ISO, y reporte de bibliografía."""
import csv
import os
import tempfile
import unittest

from app import normalizar_isbn, normalizar_norma_iso
from bibliografia import exportar_csv, texto_reporte

# id, carrera, cód. materia, materia, semestre, tipo, cód. material, título, autor, editorial, año, ISBN, materia_id, material_id, norma ISO
FILAS = [
    (1, 'Informática', 'GPI', 'Gestión de Proyectos', 8, 'Básica', 'LIB01', 'Cien años de soledad',
     'Gabriel García Márquez', 'Cátedra', 1967, '9788437604947', 10, 20, ''),
    (2, 'Informática', 'GPI', 'Gestión de Proyectos', 8, 'Complementaria', 'LIB02', 'Otro libro', '', '', None, '', 10, 21, 'ISO 9001:2015'),
    (3, 'Informática', 'ALG', 'Algoritmos', 1, 'Básica', 'LIB01', 'Cien años de soledad',
     'Gabriel García Márquez', 'Cátedra', 1967, '9788437604947', 11, 20, ''),
]


class IsbnTest(unittest.TestCase):
    def test_isbn_validos(self):
        self.assertEqual(normalizar_isbn('978-84-376-0494-7'), '9788437604947')
        self.assertEqual(normalizar_isbn(' 84 376 0494 x '), '843760494X')
        self.assertEqual(normalizar_isbn('0-8044-2957-x'), '080442957X')
        self.assertIsNone(normalizar_isbn(''))
        self.assertIsNone(normalizar_isbn(None))

    def test_isbn_invalidos(self):
        for malo in ('978-84-376-0494-0', '12345', 'ABCDEFGHIJ', '84376049X9', '97884376049471'):
            with self.assertRaises(ValueError, msg=malo):
                normalizar_isbn(malo)


class NormaIsoTest(unittest.TestCase):
    def test_normas_validas(self):
        for texto, esperado in (('iso 9001:2015', 'ISO 9001:2015'), ('690', 'ISO 690'), ('ISO690:2021', 'ISO 690:2021'),
                                (' ISO / IEC  27001 : 2022 ', 'ISO/IEC 27001:2022'), ('ISO 8601-1:2019', 'ISO 8601-1:2019'),
                                ('iso/iec/ieee 12207:2017', 'ISO/IEC/IEEE 12207:2017'), ('ISO/TS 22163', 'ISO/TS 22163'),
                                ('ISO/IEC TR 24028:2020', 'ISO/IEC TR 24028:2020')):
            self.assertEqual(normalizar_norma_iso(texto), esperado)
        self.assertIsNone(normalizar_norma_iso(''))
        self.assertIsNone(normalizar_norma_iso(None))

    def test_normas_invalidas(self):
        for mala in ('ISO', 'calidad', 'ISO 9001:15', 'ISO 9001:2015 y otras', 'ISO 9001-2015', 'ISO 0', 'APA 7', '1234567'):
            with self.assertRaises(ValueError, msg=mala):
                normalizar_norma_iso(mala)


class ReporteTest(unittest.TestCase):
    def test_reporte_agrupa_por_carrera_y_materia(self):
        texto = texto_reporte(FILAS, 'Informática')
        self.assertIn('CARRERA: Informática', texto)
        self.assertEqual(texto.count('CARRERA:'), 1)
        self.assertIn('MATERIA: GPI · Gestión de Proyectos (semestre 8)', texto)
        gpi = texto.split('MATERIA: GPI')[1].split('MATERIA:')[0]
        self.assertLess(gpi.index('Bibliografía básica:'), gpi.index('1. Cien años de soledad'))
        self.assertLess(gpi.index('Bibliografía complementaria:'), gpi.index('1. Otro libro'))
        alg = texto.split('MATERIA: ALG')[1]
        self.assertIn('(sin registros)', alg)  # ALG no tiene complementaria
        self.assertIn('ISBN 9788437604947', texto)
        self.assertIn('1. Otro libro. ISO 9001:2015', texto)
        self.assertEqual(texto.count('ISO 9001'), 1)
        self.assertIn('Filtro: Informática', texto)
        self.assertIn('Total: 3 referencias en 2 materias.', texto)

    def test_reporte_vacio(self):
        self.assertIn('No hay bibliografía', texto_reporte([]))

    def test_exportar_csv(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = os.path.join(carpeta, 'r.csv')
            exportar_csv(FILAS, ruta)
            with open(ruta, encoding='utf-8-sig', newline='') as archivo:
                filas = list(csv.reader(archivo, delimiter=';'))
        self.assertEqual(filas[0][0], 'Carrera')
        self.assertEqual(len(filas), 4)
        self.assertEqual(filas[1][6], 'Cien años de soledad')
        self.assertEqual(filas[2][9], '')  # año vacío
        self.assertEqual([f[-1] for f in filas], ['Norma ISO', '', 'ISO 9001:2015', ''])
        self.assertEqual({len(f) for f in filas}, {12})


if __name__ == '__main__':
    unittest.main()
