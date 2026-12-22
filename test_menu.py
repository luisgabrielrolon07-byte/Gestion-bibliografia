"""Pruebas del Menú Principal (no necesitan PostgreSQL: usan un repositorio falso)."""
import unittest
from unittest import mock

import tkinter as tk

import app


class RepoFalso:
    def facultades(self, query='', inactive=False): return []
    def carreras(self, inactive=True): return []
    def materias(self, carrera=None): return []
    def autores(self, query='', inactive=True): return []
    def editoriales(self, query='', inactive=True): return []
    def materiales(self, query='', inactive=True): return []
    def bibliografia(self, carrera=None, materia=None, query=''): return []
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

    def test_los_cuatro_modulos_estan_listos(self):
        listos = [m[1] for m in app.MODULOS if m[3]]
        self.assertEqual(listos, ['Facultad', 'Materia', 'Material', 'Bibliografía'])

    def test_material_abre_sus_pestanas_y_vuelve(self):
        for tab in (0, 1, 2):
            self.app.show_material(tab)
            self.assertEqual(self.app.screen, 'material')
            modulo = self.app.module_material
            self.assertEqual(modulo.tabs.index(modulo.tabs.select()), tab)
        self.app.show_home()
        self.assertEqual(self.app.screen, 'home')

    def test_bibliografia_abre_sus_pestanas_y_vuelve(self):
        for tab in (0, 1):
            self.app.show_bibliografia(tab)
            self.assertEqual(self.app.screen, 'bibliografia')
            self.assertEqual(self.app.subtitle.get(), 'Bibliografía')
            modulo = self.app.module_biblio
            self.assertEqual(modulo.tabs.index(modulo.tabs.select()), tab)
        self.app.show_home()
        self.assertEqual(self.app.screen, 'home')

    def test_f1_abre_la_seccion_de_cada_pantalla(self):
        manual = (app.RES_DIR / 'MANUAL.txt').read_text(encoding='utf-8')
        casos = [(self.app.show_home, 'MENÚ PRINCIPAL'), (lambda: self.app.show_facultad(0), 'FACULTADES'),
                 (lambda: self.app.show_facultad(1), 'ASOCIACIONES'), (self.app.show_materia, 'MATERIAS'),
                 (lambda: self.app.show_materia(1), 'CARRERAS'),
                 (lambda: self.app.show_material(0), 'MATERIALES'), (lambda: self.app.show_material(1), 'AUTORES'),
                 (lambda: self.app.show_material(2), 'EDITORIALES'),
                 (lambda: self.app.show_bibliografia(0), 'BIBLIOGRAFÍA POR MATERIA'),
                 (lambda: self.app.show_bibliografia(1), 'CONSULTA Y REPORTE')]
        for mostrar, seccion in casos:
            mostrar()
            self.app.help()
            self.assertEqual(self.app.section_help, seccion)
            self.assertRegex(manual, rf'(?m)^\d+\. {seccion}$')  # el manual tiene esa sección

    def test_eliminar_material_pide_seleccion_y_confirmacion(self):
        repo = self.app.repo
        repo.eliminar_material = mock.Mock()
        modulo = self.app.module_material
        with mock.patch('material.messagebox.showinfo') as aviso:
            modulo.eliminar_material()
        aviso.assert_called_once()
        modulo.material_id = 3
        modulo.m_titulo.set('Cien años de soledad')
        with mock.patch('material.messagebox.askyesno', return_value=False):
            modulo.eliminar_material()
        repo.eliminar_material.assert_not_called()
        with mock.patch('material.messagebox.askyesno', return_value=True) as pregunta:
            modulo.eliminar_material()
        self.assertIn('Cien años de soledad', pregunta.call_args.args[1])
        repo.eliminar_material.assert_called_once_with(3)
        self.assertIsNone(modulo.material_id)

    def test_quitar_bibliografia_pide_confirmacion(self):
        repo = self.app.repo
        repo.quitar_bibliografia = mock.Mock()
        modulo = self.app.module_biblio
        with mock.patch('bibliografia.messagebox.showinfo') as aviso:
            modulo.quitar()
        aviso.assert_called_once()
        modulo.seleccion = 5
        with mock.patch('bibliografia.messagebox.askyesno', return_value=True):
            modulo.quitar()
        repo.quitar_bibliografia.assert_called_once_with(5)

    def test_opciones_sin_la_palabra_incremento(self):
        textos = [str(m) for m in app.MODULOS]
        for pantalla in (self.app.show_home, self.app.show_facultad, self.app.show_materia,
                         self.app.show_material, self.app.show_bibliografia):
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



class RepoConDatos(RepoFalso):
    """Devuelve filas con la misma forma que las consultas de Repository."""
    def carreras(self, inactive=True): return [(1, 'INF', 'Informática', 'Tecnología', True, True, 7)]
    def facultades(self, query='', inactive=False): return [(7, 'FAC01', 'Tecnología', True)]
    def materias(self, carrera=None): return [(10, 'GPI', 'Gestión de Proyectos', 8, 'Informática', True)]
    def autores(self, query='', inactive=True): return [(4, 'Gabriel', 'García Márquez', True)]
    def editoriales(self, query='', inactive=True): return [(5, 'Cátedra', True), (6, 'Vieja', False)]
    def materiales(self, query='', inactive=True):
        return [(20, 'LIB01', 'Cien años de soledad', 'Libro', '9788437604947', 1967,
                 'Gabriel García Márquez', 'Cátedra', True, 4, 5, 'ISO 690:2021')]
    def bibliografia(self, carrera=None, materia=None, query=''):
        return [(30, 'Informática', 'GPI', 'Gestión de Proyectos', 8, 'Básica', 'LIB01', 'Cien años de soledad',
                 'Gabriel García Márquez', 'Cátedra', 1967, '9788437604947', 10, 20, 'ISO 690:2021')]


class ModulosConDatosTest(unittest.TestCase):
    def setUp(self):
        try:
            self.app = app.App(RepoConDatos())
        except tk.TclError as exc:
            self.skipTest(f'Sin entorno gráfico: {exc}')
        self.app.withdraw()

    def tearDown(self):
        self.app.destroy()

    def test_material_carga_tablas_y_formulario(self):
        m = self.app.module_material
        self.assertEqual(m.tree_mat.item('20', 'values')[3], '9788437604947')
        self.assertEqual(m.tree_mat.item('20', 'values')[4], 'ISO 690:2021')
        self.assertEqual(len(m.tree_edi.get_children()), 2)
        self.assertIn('Vieja (inactiva)', m.cb_editorial['values'])
        m.tree_mat.selection_set('20'); m.seleccionar_material()
        self.assertEqual((m.material_id, m.m_codigo.get(), m.m_anio.get()), (20, 'LIB01', '1967'))
        self.assertEqual(m.m_iso.get(), 'ISO 690:2021')
        self.assertEqual(m.cb_autor.get(), 'García Márquez, Gabriel')
        self.assertEqual(m.cb_editorial.get(), 'Cátedra')
        # guardar envía los ids elegidos en las listas
        self.app.repo.guardar_material = mock.Mock()
        m.guardar_material()
        self.app.repo.guardar_material.assert_called_once_with(
            'LIB01', 'Cien años de soledad', 'Libro', '9788437604947', '1967', 4, 5, 20, 'ISO 690:2021')
        self.assertEqual(m.m_iso.get(), '')
        self.assertIsNone(m.material_id)

    def test_bibliografia_carga_y_guarda(self):
        b = self.app.module_biblio
        self.assertEqual(b.tree.item('30', 'values')[1], 'Básica')
        self.assertEqual(b.trees_rep['Básica'].item('30', 'values')[7], '9788437604947')
        self.assertEqual(b.trees_rep['Básica'].item('30', 'values')[8], 'ISO 690:2021')
        self.assertEqual(b.trees_rep['Complementaria'].get_children(), ())  # por separado
        self.assertEqual(b.titulos_rep['Básica'].get(), 'Bibliografía básica (1)')
        self.assertEqual(b.total.get(), '1 referencias')
        b.tree.selection_set('30'); b.seleccionar()
        self.assertEqual(b.seleccion, 30)
        self.assertEqual(b._materia_elegida(), 10)
        b.tipo.set('Complementaria')
        self.app.repo.asociar_bibliografia = mock.Mock()
        b.guardar()
        self.app.repo.asociar_bibliografia.assert_called_once_with(10, 20, 'Complementaria', 30)
        # sin material elegido avisa
        b.limpiar()
        with self.assertRaises(ValueError):
            b.guardar()

    def test_eliminar_facultad_pide_seleccion_y_confirmacion(self):
        repo = self.app.repo
        repo.eliminar_facultad = mock.Mock()
        with mock.patch.object(app.messagebox, 'showinfo') as aviso:
            self.app.delete_facultad()
        aviso.assert_called_once()
        self.app.tree.selection_set('7'); self.app.choose()
        with mock.patch.object(app.messagebox, 'askyesno', return_value=False):
            self.app.delete_facultad()  # cancela
        repo.eliminar_facultad.assert_not_called()
        self.assertEqual(self.app.selected, 7)
        with mock.patch.object(app.messagebox, 'askyesno', return_value=True) as pregunta:
            self.app.delete_facultad()
        self.assertIn('FAC01 · Tecnología', pregunta.call_args.args[1])
        repo.eliminar_facultad.assert_called_once_with(7)
        self.assertIsNone(self.app.selected)
        # la fila elegida quedó oculta por el buscador: avisa y no borra
        self.app.tree.selection_set('7'); self.app.choose()
        repo.facultades = lambda query='', inactive=False: []
        self.app.search.set('otra')
        with mock.patch.object(app.messagebox, 'showinfo') as aviso:
            self.app.delete_facultad()
        aviso.assert_called_once()
        repo.eliminar_facultad.assert_called_once()

    def test_carreras_y_filtro_de_materias(self):
        self.app.show_materia(1)
        self.assertEqual(self.app.tabs_mat.index(self.app.tabs_mat.select()), 1)
        self.assertEqual(self.app.carrera_tree.item('1', 'values'), ('INF', 'Informática', 'Tecnología', 'Activa'))
        self.app.carrera_tree.selection_set('1'); self.app.select_carrera()
        self.assertEqual(self.app.carrera_fac_box.get(), 'FAC01 · Tecnología')
        self.app.repo.guardar_carrera = mock.Mock()
        self.app.save_carrera()
        self.app.repo.guardar_carrera.assert_called_once_with('INF', 'Informática', 7, 1)
        # filtro de materias por carrera (PB-06)
        self.app.repo.materias = mock.Mock(return_value=[])
        self.app.materia_filtro.current(1)
        self.app.refresh_materias()
        self.app.repo.materias.assert_called_with(1)

    def test_reporte_con_filtro(self):
        b = self.app.module_biblio
        b.f_carrera.current(1)
        self.assertEqual(b._filtro()[0], 1)
        self.assertIn('Informática', b._filtro()[2])


if __name__ == '__main__':
    unittest.main()
