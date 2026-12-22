"""Módulo Material: material bibliográfico (con ISBN y norma ISO), autores y editoriales.

La pantalla usa las operaciones de datos de Repository (app.py) y las ayudas de la
ventana principal (app.run, app.table), igual que los módulos Facultad y Materia.
"""
import tkinter as tk
from tkinter import ttk, messagebox

SIN_AUTOR = '(elegí un autor)'
SIN_EDITORIAL = '(elegí una editorial)'


def estado(activo):
    return 'Activo' if activo else 'Inactivo'


class MaterialModule(ttk.Frame):
    """Pestañas Materiales, Autores y Editoriales con alta, consulta, modificación,
    baja lógica (desactivar / reactivar) y eliminación."""

    def __init__(self, parent, app, tipos):
        super().__init__(parent)
        self.app = app
        self.tipos = tipos
        self.material_id = self.autor_id = self.editorial_id = None
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill='both', expand=True, padx=20, pady=8)
        self.tab_mat = ttk.Frame(self.tabs, padding=16)
        self.tab_aut = ttk.Frame(self.tabs, padding=16)
        self.tab_edi = ttk.Frame(self.tabs, padding=16)
        self.tabs.add(self.tab_mat, text='Materiales')
        self.tabs.add(self.tab_aut, text='Autores')
        self.tabs.add(self.tab_edi, text='Editoriales')
        self._build_materiales()
        self._build_autores()
        self._build_editoriales()

    @property
    def repo(self):
        return self.app.repo

    # --- Ayudas de construcción ---
    def _buscador(self, parent, texto):
        bar = ttk.Frame(parent); bar.pack(fill='x')
        busqueda = tk.StringVar(); inactivos = tk.BooleanVar(value=True)
        ttk.Label(bar, text=texto).pack(side='left')
        ttk.Entry(bar, textvariable=busqueda, width=30).pack(side='left', padx=8)
        busqueda.trace_add('write', lambda *a: self.refresh())
        ttk.Checkbutton(bar, text='Mostrar inactivos', variable=inactivos, command=self.refresh).pack(side='left')
        return busqueda, inactivos

    def _botones(self, parent, limpiar, guardar, estado_cb, eliminar):
        buttons = ttk.Frame(parent); buttons.pack(fill='x')
        ttk.Button(buttons, text='Nuevo / limpiar', command=limpiar).pack(side='left')
        ttk.Button(buttons, text='Guardar', command=lambda: self.app.run(guardar)).pack(side='left', padx=6)
        ttk.Button(buttons, text='Desactivar', style='Peligro.TButton',
                   command=lambda: estado_cb(False)).pack(side='left')
        ttk.Button(buttons, text='Reactivar', command=lambda: estado_cb(True)).pack(side='left', padx=6)
        ttk.Button(buttons, text='Eliminar', style='Peligro.TButton', command=eliminar).pack(side='left')

    def _confirmar(self, ident, pregunta, accion, despues):
        """Pide confirmación y ejecuta la acción sobre el registro seleccionado."""
        if ident is None:
            messagebox.showinfo('Seleccioná un registro', 'Primero seleccioná una fila de la tabla.', parent=self.app)
            return
        if messagebox.askyesno('Confirmación', pregunta, icon='warning', parent=self.app):
            despues()
            self.app.run(lambda: accion(ident))

    # --- Materiales ---
    def _build_materiales(self):
        self.m_buscar, self.m_inactivos = self._buscador(self.tab_mat, 'Buscar por título, código, ISBN, norma ISO o autor:')
        self.tree_mat = self.app.table(self.tab_mat, ('Código', 'Título', 'Tipo', 'ISBN', 'Norma ISO', 'Año', 'Autor',
                                                      'Editorial', 'Estado'))
        for col, ancho in (('Código', 70), ('Título', 200), ('Tipo', 75), ('ISBN', 100), ('Norma ISO', 105),
                           ('Año', 45), ('Autor', 145), ('Editorial', 110), ('Estado', 65)):
            self.tree_mat.column(col, width=ancho)
        self.tree_mat.configure(height=8)
        self.tree_mat.bind('<<TreeviewSelect>>', self.seleccionar_material)
        form = ttk.Frame(self.tab_mat); form.pack(fill='x', pady=12)
        self.m_codigo, self.m_titulo, self.m_isbn, self.m_anio, self.m_iso = (tk.StringVar() for _ in range(5))
        self.m_tipo = tk.StringVar(value=self.tipos[0])
        etiquetas = ('Código *', 'Título *', 'Tipo *', 'ISBN', 'Año *')
        for col, texto in enumerate(etiquetas):
            ttk.Label(form, text=texto).grid(row=0, column=col, sticky='w', padx=(0 if col == 0 else 10, 0))
        ttk.Entry(form, textvariable=self.m_codigo, width=12).grid(row=1, column=0, sticky='ew')
        ttk.Entry(form, textvariable=self.m_titulo, width=40).grid(row=1, column=1, sticky='ew', padx=(10, 0))
        ttk.Combobox(form, textvariable=self.m_tipo, values=self.tipos, state='readonly',
                     width=12).grid(row=1, column=2, padx=(10, 0))
        ttk.Entry(form, textvariable=self.m_isbn, width=18).grid(row=1, column=3, padx=(10, 0))
        ttk.Entry(form, textvariable=self.m_anio, width=6).grid(row=1, column=4, padx=(10, 0))
        ttk.Label(form, text='Autor *').grid(row=2, column=0, sticky='w', pady=(8, 0))
        ttk.Label(form, text='Editorial *').grid(row=2, column=1, sticky='w', padx=(10, 0), pady=(8, 0))
        self.cb_autor = ttk.Combobox(form, state='readonly', width=30)
        self.cb_autor.grid(row=3, column=0, sticky='ew')
        self.cb_editorial = ttk.Combobox(form, state='readonly', width=40)
        self.cb_editorial.grid(row=3, column=1, sticky='ew', padx=(10, 0))
        ttk.Label(form, text='Norma ISO (ej.: ISO 9001:2015)').grid(row=2, column=2, columnspan=3, sticky='w',
                                                                    padx=(10, 0), pady=(8, 0))
        ttk.Entry(form, textvariable=self.m_iso).grid(row=3, column=2, columnspan=3, sticky='ew', padx=(10, 0))
        form.columnconfigure(1, weight=1)
        self._botones(self.tab_mat, self.limpiar_material, self.guardar_material,
                      self.estado_material, self.eliminar_material)
        ttk.Label(self.tab_mat, text='Los autores y las editoriales se registran en sus pestañas. '
                                     'No se repiten código, ISBN ni el mismo título con igual autor, editorial y año.').pack(anchor='w', pady=10)

    def seleccionar_material(self, _event=None):
        sel = self.tree_mat.selection()
        if not sel:
            return
        fila = self.filas_mat.get(int(sel[0]))
        if not fila:
            return
        ident, codigo, titulo, tipo, isbn, anio, _, _, _, autor_id, editorial_id, norma_iso = fila
        self.material_id = ident
        self.m_codigo.set(codigo); self.m_titulo.set(titulo); self.m_tipo.set(tipo)
        self.m_isbn.set(isbn); self.m_iso.set(norma_iso); self.m_anio.set('' if anio is None else str(anio))
        self.cb_autor.current(self.autor_ids.index(autor_id) if autor_id in self.autor_ids else 0)
        self.cb_editorial.current(self.editorial_ids.index(editorial_id) if editorial_id in self.editorial_ids else 0)

    def limpiar_material(self):
        self.material_id = None
        for var in (self.m_codigo, self.m_titulo, self.m_isbn, self.m_anio, self.m_iso):
            var.set('')
        self.m_tipo.set(self.tipos[0])
        self.cb_autor.current(0); self.cb_editorial.current(0)
        self.tree_mat.selection_remove(self.tree_mat.selection())

    def guardar_material(self):
        autor = self.autor_ids[max(self.cb_autor.current(), 0)]
        editorial = self.editorial_ids[max(self.cb_editorial.current(), 0)]
        self.repo.guardar_material(self.m_codigo.get(), self.m_titulo.get(), self.m_tipo.get(), self.m_isbn.get(),
                                   self.m_anio.get(), autor, editorial, self.material_id, self.m_iso.get())
        self.limpiar_material()

    def estado_material(self, activo):
        if self.material_id is None:
            messagebox.showinfo('Seleccioná un material', 'Primero seleccioná una fila de la tabla.', parent=self.app)
            return
        ident = self.material_id
        if messagebox.askyesno('Confirmación', ('¿Reactivar' if activo else '¿Desactivar') + ' el material seleccionado?',
                               parent=self.app):
            self.limpiar_material()
            self.app.run(lambda: self.repo.estado_material(ident, activo))

    def eliminar_material(self):
        titulo = self.m_titulo.get()
        self._confirmar(self.material_id, f'¿Eliminar el material «{titulo}»?\nEsta acción no se puede deshacer.',
                        self.repo.eliminar_material, self.limpiar_material)

    # --- Autores ---
    def _build_autores(self):
        self.a_buscar, self.a_inactivos = self._buscador(self.tab_aut, 'Buscar por nombre o apellido:')
        self.tree_aut = self.app.table(self.tab_aut, ('Nombre', 'Apellido', 'Estado'))
        self.tree_aut.bind('<<TreeviewSelect>>', self.seleccionar_autor)
        form = ttk.Frame(self.tab_aut); form.pack(fill='x', pady=12)
        self.a_nombre = tk.StringVar(); self.a_apellido = tk.StringVar()
        ttk.Label(form, text='Nombre *').grid(row=0, column=0, sticky='w')
        ttk.Label(form, text='Apellido').grid(row=0, column=1, sticky='w', padx=10)
        ttk.Entry(form, textvariable=self.a_nombre, width=35).grid(row=1, column=0)
        ttk.Entry(form, textvariable=self.a_apellido, width=35).grid(row=1, column=1, padx=10)
        self._botones(self.tab_aut, self.limpiar_autor, self.guardar_autor, self.estado_autor, self.eliminar_autor)
        ttk.Label(self.tab_aut, text='Un autor con material registrado no se elimina: se desactiva.').pack(anchor='w', pady=10)

    def seleccionar_autor(self, _event=None):
        sel = self.tree_aut.selection()
        if sel:
            self.autor_id = int(sel[0])
            valores = self.tree_aut.item(sel[0], 'values')
            self.a_nombre.set(valores[0]); self.a_apellido.set(valores[1])

    def limpiar_autor(self):
        self.autor_id = None
        self.a_nombre.set(''); self.a_apellido.set('')
        self.tree_aut.selection_remove(self.tree_aut.selection())

    def guardar_autor(self):
        self.repo.guardar_autor(self.a_nombre.get(), self.a_apellido.get(), self.autor_id)
        self.limpiar_autor()

    def estado_autor(self, activo):
        if self.autor_id is None:
            messagebox.showinfo('Seleccioná un autor', 'Primero seleccioná una fila de la tabla.', parent=self.app)
            return
        ident = self.autor_id
        self.limpiar_autor()
        self.app.run(lambda: self.repo.estado_autor(ident, activo))

    def eliminar_autor(self):
        nombre = f'{self.a_nombre.get()} {self.a_apellido.get()}'.strip()
        self._confirmar(self.autor_id, f'¿Eliminar el autor «{nombre}»?\nEsta acción no se puede deshacer.',
                        self.repo.eliminar_autor, self.limpiar_autor)

    # --- Editoriales ---
    def _build_editoriales(self):
        self.e_buscar, self.e_inactivos = self._buscador(self.tab_edi, 'Buscar por nombre:')
        self.tree_edi = self.app.table(self.tab_edi, ('Editorial', 'Estado'))
        self.tree_edi.bind('<<TreeviewSelect>>', self.seleccionar_editorial)
        form = ttk.Frame(self.tab_edi); form.pack(fill='x', pady=12)
        self.e_nombre = tk.StringVar()
        ttk.Label(form, text='Nombre *').grid(row=0, column=0, sticky='w')
        ttk.Entry(form, textvariable=self.e_nombre, width=60).grid(row=1, column=0)
        self._botones(self.tab_edi, self.limpiar_editorial, self.guardar_editorial,
                      self.estado_editorial, self.eliminar_editorial)
        ttk.Label(self.tab_edi, text='El nombre de la editorial no se repite.').pack(anchor='w', pady=10)

    def seleccionar_editorial(self, _event=None):
        sel = self.tree_edi.selection()
        if sel:
            self.editorial_id = int(sel[0])
            self.e_nombre.set(self.tree_edi.item(sel[0], 'values')[0])

    def limpiar_editorial(self):
        self.editorial_id = None
        self.e_nombre.set('')
        self.tree_edi.selection_remove(self.tree_edi.selection())

    def guardar_editorial(self):
        self.repo.guardar_editorial(self.e_nombre.get(), self.editorial_id)
        self.limpiar_editorial()

    def estado_editorial(self, activo):
        if self.editorial_id is None:
            messagebox.showinfo('Seleccioná una editorial', 'Primero seleccioná una fila de la tabla.', parent=self.app)
            return
        ident = self.editorial_id
        self.limpiar_editorial()
        self.app.run(lambda: self.repo.estado_editorial(ident, activo))

    def eliminar_editorial(self):
        self._confirmar(self.editorial_id, f'¿Eliminar la editorial «{self.e_nombre.get()}»?\n'
                                           'Esta acción no se puede deshacer.',
                        self.repo.eliminar_editorial, self.limpiar_editorial)

    # --- Actualización de tablas y listas ---
    def refresh(self):
        autores = self.repo.autores(self.a_buscar.get(), self.a_inactivos.get())
        self.tree_aut.delete(*self.tree_aut.get_children())
        for ident, nombre, apellido, activo in autores:
            self.tree_aut.insert('', 'end', iid=str(ident), values=(nombre, apellido, estado(activo)))
        editoriales = self.repo.editoriales(self.e_buscar.get(), self.e_inactivos.get())
        self.tree_edi.delete(*self.tree_edi.get_children())
        for ident, nombre, activo in editoriales:
            self.tree_edi.insert('', 'end', iid=str(ident), values=(nombre, estado(activo)))
        # Listas de autor y editorial del formulario (todas, marcando las inactivas).
        autor_sel = self.autor_ids[self.cb_autor.current()] if getattr(self, 'autor_ids', None) and self.cb_autor.current() >= 0 else None
        edit_sel = self.editorial_ids[self.cb_editorial.current()] if getattr(self, 'editorial_ids', None) and self.cb_editorial.current() >= 0 else None
        todos = self.repo.autores()
        self.autor_ids = [None] + [a[0] for a in todos]
        self.cb_autor['values'] = [SIN_AUTOR] + [f'{a[2]}, {a[1]}'.strip(', ') + ('' if a[3] else ' (inactivo)') for a in todos]
        todas = self.repo.editoriales()
        self.editorial_ids = [None] + [e[0] for e in todas]
        self.cb_editorial['values'] = [SIN_EDITORIAL] + [e[1] + ('' if e[2] else ' (inactiva)') for e in todas]
        self.cb_autor.current(self.autor_ids.index(autor_sel) if autor_sel in self.autor_ids else 0)
        self.cb_editorial.current(self.editorial_ids.index(edit_sel) if edit_sel in self.editorial_ids else 0)
        materiales = self.repo.materiales(self.m_buscar.get(), self.m_inactivos.get())
        self.filas_mat = {m[0]: m for m in materiales}
        self.tree_mat.delete(*self.tree_mat.get_children())
        for m in materiales:
            self.tree_mat.insert('', 'end', iid=str(m[0]),
                                 values=(m[1], m[2], m[3], m[4], m[11], '' if m[5] is None else m[5], m[6], m[7], estado(m[8])))
