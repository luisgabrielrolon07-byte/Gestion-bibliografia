"""Pruebas del Menú Principal (no necesitan PostgreSQL: usan un repositorio falso)."""
import unittest
from unittest import mock

import tkinter as tk

import app


class RepoFalso:
    def facultades(self, query='', inactive=False): return []
    def carreras(self): return []
    def materias(self, carrera=None): return []
    def close(self): pass


class MenuTest(unittest.TestCase):
    def setUp(self):
        try:
            self.app = app.App(RepoFalso())
        except tk.TclError as exc:
            self.skipTest(f'Sin entorno gráfico: {exc}')
        self.app.withdraw()

    def tearDown(self):
        self.app.destroy()

    def test_inicia_en_menu_principal(self):
        self.assertEqual(self.app.screen, 'home')

    def test_menu_tiene_los_cuatro_modulos_del_acta(self):
        self.assertEqual([m[1] for m in app.MODULOS], ['Facultad', 'Materia', 'Material', 'Bibliografía'])

    def test_facultad_abre_el_modulo_y_vuelve(self):
        self.app.show_facultad(1)
        self.assertEqual(self.app.screen, 'facultad')
        self.assertEqual(self.app.tabs.index(self.app.tabs.select()), 1)
        self.app.show_home()
        self.assertEqual(self.app.screen, 'home')

    def test_materia_abre_el_modulo_y_vuelve(self):
        self.app.show_materia(0)
        self.assertEqual(self.app.screen, 'materia')
        self.assertEqual(self.app.subtitle.get(), 'Materia')
        self.app.show_home()
        self.assertEqual(self.app.screen, 'home')

    def test_eliminar_materia_pide_seleccion_y_confirmacion(self):
        repo = self.app.repo
        repo.eliminar_materia = mock.Mock()
        self.app.show_materia(0)
        # sin selección: avisa y no borra
        with mock.patch.object(app.messagebox, 'showinfo') as aviso:
            self.app.delete_materia()
        aviso.assert_called_once()
        repo.eliminar_materia.assert_not_called()
        # con una fila seleccionada
        self.app.materia_tree.insert('', 'end', iid='7', values=('ALG1', 1, 'Algoritmos I', 'Informática'))
        self.app.materia_tree.selection_set('7'); self.app.update()
        self.assertEqual(self.app.materia_selected, 7)
        with mock.patch.object(app.messagebox, 'askyesno', return_value=False):
            self.app.delete_materia()  # cancela
        repo.eliminar_materia.assert_not_called()
        with mock.patch.object(app.messagebox, 'askyesno', return_value=True) as pregunta:
            self.app.delete_materia()  # confirma
        self.assertIn('ALG1', pregunta.call_args.args[1])
        repo.eliminar_materia.assert_called_once_with(7)
        self.assertIsNone(self.app.materia_selected)

    def test_modulos_listos_y_pendientes(self):
        listos = [m[1] for m in app.MODULOS if m[3]]
        self.assertEqual(listos, ['Facultad', 'Materia'])
        with mock.patch.object(app.messagebox, 'showinfo') as aviso:
            for nombre in ('Material', 'Bibliografía'):
                self.app.en_desarrollo(nombre)
        self.assertEqual(aviso.call_count, 2)
        self.assertEqual(aviso.call_args.args[0], 'En desarrollo')
        self.assertEqual(self.app.screen, 'home')

    def test_opciones_sin_la_palabra_incremento(self):
        textos = [str(m) for m in app.MODULOS]
        for pantalla in (self.app.show_home, self.app.show_facultad, self.app.show_materia):
            pantalla()
            textos += [self.app.subtitle.get(), self.app.title()]

        def recorrer(widget):
            try:
                textos.append(str(widget.cget('text')))
            except tk.TclError:
                pass
            for hijo in widget.winfo_children():
                recorrer(hijo)
        recorrer(self.app)
        for texto in textos:
            self.assertNotIn('ncremento', texto)


    def test_carrusel_muestra_las_fotos_del_equipo_y_rota(self):
        total = len(self.app.slides)
        self.assertGreaterEqual(total, 1, 'No se cargaron fotos de la carpeta imagenes/')
        self.assertEqual(self.app.slide, 0)
        self.app.show_slide(1)
        self.assertEqual(self.app.slide, 1 % total)
        self.app.show_slide(-1)
        self.app.show_slide(-1)
        self.assertEqual(self.app.slide, (total - 1) % total)  # vuelve a la última
        self.assertIsNotNone(self.app.slide_job)  # el cambio automático sigue programado

    def test_foto_ocupa_el_area_sin_deformarse(self):
        for ancho, alto in ((900, 500), (400, 600)):
            self.app.render_slide(ancho, alto)
            foto = self.app.slide_photo
            self.assertLessEqual(foto.width(), ancho)
            self.assertLessEqual(foto.height(), alto)
            # llena el área en al menos una dimensión (lo más grande posible)
            self.assertTrue(foto.width() >= ancho - 1 or foto.height() >= alto - 1)

    def test_la_app_no_muestra_nombres_de_integrantes(self):
        nombres = ('Bazzano', 'Rolón', 'Rolon', 'Garcete', 'Alvarenga', 'Riquelme')
        textos = [str(m) for m in app.MODULOS] + [self.app.subtitle.get(), self.app.title()]
        self.app.show_facultad(0)
        textos += [self.app.subtitle.get(), self.app.title()]
        textos.append((app.RES_DIR / 'MANUAL.txt').read_text(encoding='utf-8'))

        def recorrer(widget):  # todos los textos visibles de la ventana
            try:
                textos.append(str(widget.cget('text')))
            except tk.TclError:
                pass
            for hijo in widget.winfo_children():
                recorrer(hijo)
        recorrer(self.app)
        for nombre in nombres:
            for texto in textos:
                self.assertNotIn(nombre, texto)

    def test_colores_de_la_paleta(self):
        self.assertEqual(app.PALETA, ('#2a2a2a', '#ffffff', '#ffd502', '#d93235'))
        style = app.ttk.Style(self.app)
        self.assertEqual(style.lookup('Modulo.TButton', 'background'), app.ROJO)
        self.assertEqual(style.lookup('TButton', 'background'), app.OSCURO)
        self.assertEqual(style.lookup('Header.TFrame', 'background'), app.OSCURO)
        self.assertEqual(style.lookup('TFrame', 'background'), app.BLANCO)
        self.assertEqual(style.lookup('Treeview', 'background', ('selected',)), app.ROJO)
        # en app.py no hay otros colores que los de la paleta
        import re
        codigo = (app.RES_DIR / 'app.py').read_text(encoding='utf-8')
        usados = {c.lower() for c in re.findall(r"#[0-9a-fA-F]{6}\b", codigo)}
        self.assertTrue(usados <= set(app.PALETA), usados - set(app.PALETA))

    def test_carpeta_sin_fotos_no_rompe(self):
        import tempfile
        with tempfile.TemporaryDirectory() as vacia:
            self.assertEqual(app.cargar_fotos(vacia), [])


if __name__ == '__main__':
    unittest.main()
