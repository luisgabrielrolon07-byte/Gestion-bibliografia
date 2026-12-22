"""Módulo Bibliografía: asociación Material–Materia, consulta y reporte.

Cada materia tiene una lista de material bibliográfico marcado como Básica o
Complementaria. La pestaña de consulta filtra por carrera, materia o texto y genera
un reporte que se puede ver, guardar como texto o exportar a Excel (CSV).
"""
import csv
import datetime
import os
import tempfile
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

TODAS = '(todas)'


def texto_reporte(filas, filtro=''):
    """Arma el reporte de bibliografía agrupado por carrera y materia."""
    hoy = datetime.date.today().strftime('%d/%m/%Y')
    lineas = ['REPORTE DE BIBLIOGRAFÍA DE LAS MATERIAS', f'Fecha: {hoy}']
    if filtro:
        lineas.append(f'Filtro: {filtro}')
    lineas.append('')
    if not filas:
        lineas.append('No hay bibliografía registrada para el filtro elegido.')
        return '\n'.join(lineas)
    # Agrupa por carrera y materia, y dentro de cada materia separa básica y complementaria (PB-13).
    grupos = {}
    for fila in filas:
        grupos.setdefault((fila[1], fila[12], fila[2], fila[3], fila[4]), []).append(fila)
    carrera = None
    for (car, _, cod_mat, mat, sem), refs in grupos.items():
        if car != carrera:
            carrera = car
            lineas += ['=' * 70, f'CARRERA: {car}', '=' * 70]
        lineas += ['', f'MATERIA: {cod_mat} · {mat} (semestre {sem})']
        for tipo in ('Básica', 'Complementaria'):
            lineas.append(f'  Bibliografía {tipo.lower()}:')
            items = [r for r in refs if r[5] == tipo]
            for n, (*_, titulo, autor, editorial, anio, isbn, _a, _b, norma_iso) in enumerate(items, 1):
                datos = '. '.join(x for x in (autor, editorial, str(anio or '')) if x)
                lineas.append(f'    {n}. {titulo}' + (f'. {datos}' if datos else '') + (f'. ISBN {isbn}' if isbn else '')
                              + (f'. {norma_iso}' if norma_iso else ''))
            if not items:
                lineas.append('    (sin registros)')
    materias = len({f[12] for f in filas})
    lineas += ['', f'Total: {len(filas)} referencias en {materias} materias.']
    return '\n'.join(lineas)


def exportar_csv(filas, ruta):
    """Guarda el reporte en CSV (separador ; y UTF-8 con BOM para que Excel lo abra bien)."""
    with open(ruta, 'w', newline='', encoding='utf-8-sig') as archivo:
        writer = csv.writer(archivo, delimiter=';')
        writer.writerow(('Carrera', 'Código materia', 'Materia', 'Semestre', 'Tipo', 'Código material',
                         'Título', 'Autor', 'Editorial', 'Año', 'ISBN', 'Norma ISO'))
        for fila in filas:
            writer.writerow(['' if v is None else v for v in fila[1:12] + fila[14:15]])


class BibliografiaModule(ttk.Frame):
    def __init__(self, parent, app, tipos):
        super().__init__(parent)
        self.app = app
        self.tipos = tipos
        self.seleccion = None
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill='both', expand=True, padx=20, pady=8)
        self.tab_asoc = ttk.Frame(self.tabs, padding=16)
        self.tab_rep = ttk.Frame(self.tabs, padding=16)
        self.tabs.add(self.tab_asoc, text='Bibliografía por materia')
        self.tabs.add(self.tab_rep, text='Consulta y reporte')
        self._build_asociacion()
        self._build_reporte()

    @property
    def repo(self):
        return self.app.repo

    # --- Pestaña 1: asociación Material–Materia ---
    def _build_asociacion(self):
        bar = ttk.Frame(self.tab_asoc); bar.pack(fill='x')
        ttk.Label(bar, text='Materia:').pack(side='left')
        self.cb_materia = ttk.Combobox(bar, state='readonly', width=60)
        self.cb_materia.pack(side='left', padx=8)
        self.cb_materia.bind('<<ComboboxSelected>>', lambda e: (self.limpiar(), self.refresh()))
        self.tree = self.app.table(self.tab_asoc, ('Materia', 'Tipo', 'Título', 'Autor', 'Editorial', 'Año'))
        for col, ancho in (('Tipo', 100), ('Título', 240), ('Año', 50)):
            self.tree.column(col, width=ancho)
        self.tree.bind('<<TreeviewSelect>>', self.seleccionar)
        form = ttk.Frame(self.tab_asoc); form.pack(fill='x', pady=12)
        ttk.Label(form, text='Material *').grid(row=0, column=0, sticky='w')
        ttk.Label(form, text='Tipo *').grid(row=0, column=1, sticky='w', padx=10)
        self.cb_material = ttk.Combobox(form, state='readonly', width=60)
        self.cb_material.grid(row=1, column=0, sticky='ew')
        self.tipo = tk.StringVar(value=self.tipos[0])
        ttk.Combobox(form, textvariable=self.tipo, values=self.tipos, state='readonly',
                     width=16).grid(row=1, column=1, padx=10)
        buttons = ttk.Frame(self.tab_asoc); buttons.pack(fill='x')
        ttk.Button(buttons, text='Nuevo / limpiar', command=self.limpiar).pack(side='left')
        ttk.Button(buttons, text='Guardar', command=lambda: self.app.run(self.guardar)).pack(side='left', padx=6)
        ttk.Button(buttons, text='Quitar de la bibliografía', style='Peligro.TButton',
                   command=self.quitar).pack(side='left')
        ttk.Label(self.tab_asoc, text='Elegí una materia, después el material y si es bibliografía básica o '
                                      'complementaria. Solo se listan materias y materiales activos.').pack(anchor='w', pady=10)

    def _materia_elegida(self):
        idx = self.cb_materia.current()
        return self.materia_ids[idx] if idx >= 0 else None

    def seleccionar(self, _event=None):
        sel = self.tree.selection()
        if not sel:
            return
        fila = self.filas.get(int(sel[0]))
        if not fila:
            return
        self.seleccion = fila[0]
        if fila[12] in self.materia_ids:
            self.cb_materia.current(self.materia_ids.index(fila[12]))
        if fila[13] in self.material_ids:
            self.cb_material.current(self.material_ids.index(fila[13]))
        else:
            self.cb_material.set(f'{fila[6]} · {fila[7]} (inactivo)')
        self.tipo.set(fila[5])

    def limpiar(self):
        self.seleccion = None
        self.cb_material.set('')
        self.tipo.set(self.tipos[0])
        self.tree.selection_remove(self.tree.selection())

    def guardar(self):
        materia = self._materia_elegida()
        if materia is None:
            raise ValueError('Elegí una materia arriba.')
        idx = self.cb_material.current()
        if idx < 0:
            raise ValueError('Elegí un material activo de la lista.')
        self.repo.asociar_bibliografia(materia, self.material_ids[idx], self.tipo.get(), self.seleccion)
        self.limpiar()

    def quitar(self):
        if self.seleccion is None:
            messagebox.showinfo('Seleccioná una fila', 'Primero seleccioná una fila de la tabla.', parent=self.app)
            return
        ident = self.seleccion
        if messagebox.askyesno('Confirmación', '¿Quitar el material de la bibliografía de la materia?\n'
                               'El material no se borra: sigue registrado en el módulo Material.', parent=self.app):
            self.limpiar()
            self.app.run(lambda: self.repo.quitar_bibliografia(ident))

    # --- Pestaña 2: consulta y reporte ---
    def _build_reporte(self):
        bar = ttk.Frame(self.tab_rep); bar.pack(fill='x')
        ttk.Label(bar, text='Carrera:').grid(row=0, column=0, sticky='w')
        self.f_carrera = ttk.Combobox(bar, state='readonly', width=35)
        self.f_carrera.grid(row=0, column=1, padx=(6, 16), sticky='w')
        self.f_carrera.bind('<<ComboboxSelected>>', lambda e: (self.f_materia.current(0), self.refresh()))
        ttk.Label(bar, text='Materia:').grid(row=0, column=2, sticky='w')
        self.f_materia = ttk.Combobox(bar, state='readonly', width=40)
        self.f_materia.grid(row=0, column=3, padx=6, sticky='w')
        self.f_materia.bind('<<ComboboxSelected>>', lambda e: self.refresh())
        ttk.Label(bar, text='Buscar por código o nombre de materia, título o autor:').grid(row=1, column=0, columnspan=2, sticky='w', pady=(8, 0))
        self.f_texto = tk.StringVar()
        ttk.Entry(bar, textvariable=self.f_texto, width=40).grid(row=1, column=2, columnspan=2, sticky='w', pady=(8, 0))
        self.f_texto.trace_add('write', lambda *a: self.refresh())
        # PB-12: la bibliografía básica y la complementaria se muestran por separado.
        self.trees_rep = {}
        self.titulos_rep = {}
        for tipo in self.tipos:
            self.titulos_rep[tipo] = tk.StringVar(value=f'Bibliografía {tipo.lower()}')
            ttk.Label(self.tab_rep, textvariable=self.titulos_rep[tipo], font=('Arial', 10, 'bold')).pack(anchor='w', pady=(8, 0))
            tree = self.app.table(self.tab_rep, ('Carrera', 'Materia', 'Sem.', 'Título', 'Autor', 'Editorial', 'Año', 'ISBN',
                                                  'Norma ISO'))
            tree.master.pack_configure(pady=(2, 4))
            tree.configure(height=5)
            for col, ancho in (('Carrera', 95), ('Materia', 155), ('Sem.', 35), ('Título', 165), ('Autor', 130),
                               ('Editorial', 85), ('Año', 45), ('ISBN', 100), ('Norma ISO', 105)):
                tree.column(col, width=ancho)
            self.trees_rep[tipo] = tree
        self.tree_rep = self.trees_rep[self.tipos[0]]
        buttons = ttk.Frame(self.tab_rep); buttons.pack(fill='x', pady=(6, 0))
        ttk.Button(buttons, text='Ver e imprimir listado', command=self.ver_reporte).pack(side='left')
        ttk.Button(buttons, text='Exportar a Excel (CSV)', command=self.exportar).pack(side='left', padx=6)
        self.total = tk.StringVar()
        ttk.Label(buttons, textvariable=self.total).pack(side='right')

    def _filtro(self):
        ic, im = self.f_carrera.current(), self.f_materia.current()
        carrera = self.f_carrera_ids[ic] if ic > 0 else None
        materia = self.f_materia_ids[im] if im > 0 else None
        partes = [p for p in (self.f_carrera.get() if carrera else '', self.f_materia.get() if materia else '',
                              f'«{self.f_texto.get().strip()}»' if self.f_texto.get().strip() else '') if p]
        return carrera, materia, ' · '.join(partes)

    def filas_reporte(self):
        carrera, materia, _ = self._filtro()
        return self.repo.bibliografia(carrera, materia, self.f_texto.get().strip())

    def ver_reporte(self):
        texto = texto_reporte(self.filas_reporte(), self._filtro()[2])
        win = tk.Toplevel(self.app); win.title('Reporte de bibliografía'); win.geometry('820x600')
        barra = ttk.Frame(win, padding=8); barra.pack(fill='x')
        caja = tk.Text(win, wrap='word', padx=16, pady=12, font=('Consolas', 10), relief='flat')
        caja.pack(fill='both', expand=True)
        caja.insert('1.0', texto)
        caja.config(state='disabled')
        ttk.Button(barra, text='Imprimir', command=lambda: self.imprimir(texto, win)).pack(side='left')
        ttk.Button(barra, text='Guardar como texto…', command=lambda: self._guardar_txt(texto, win)).pack(side='left', padx=6)
        ttk.Button(barra, text='Cerrar', command=win.destroy).pack(side='left', padx=6)
        win.bind('<F1>', lambda e: self.app.help())

    def imprimir(self, texto, parent):
        """Envía el listado a la impresora predeterminada de Windows (PB-13)."""
        try:
            ruta = os.path.join(tempfile.gettempdir(), 'listado_bibliografia.txt')
            with open(ruta, 'w', encoding='utf-8-sig') as archivo:
                archivo.write(texto)
            os.startfile(ruta, 'print')
        except (OSError, AttributeError) as exc:
            messagebox.showerror('No se pudo imprimir', f'{exc}\n\nPodés guardar el listado como texto e imprimirlo.',
                                 parent=parent)
            return
        self.app.status.set('Listado enviado a la impresora predeterminada.')

    def _guardar_txt(self, texto, parent):
        ruta = filedialog.asksaveasfilename(parent=parent, title='Guardar reporte', defaultextension='.txt',
                                            initialfile='reporte_bibliografia.txt', filetypes=[('Texto', '*.txt')])
        if ruta:
            with open(ruta, 'w', encoding='utf-8') as archivo:
                archivo.write(texto)
            self.app.status.set(f'Reporte guardado en {ruta}')

    def exportar(self):
        filas = self.filas_reporte()
        if not filas:
            messagebox.showinfo('Sin datos', 'No hay bibliografía para exportar con el filtro elegido.', parent=self.app)
            return
        ruta = filedialog.asksaveasfilename(parent=self.app, title='Exportar reporte', defaultextension='.csv',
                                            initialfile='reporte_bibliografia.csv', filetypes=[('CSV (Excel)', '*.csv')])
        if ruta:
            try:
                exportar_csv(filas, ruta)
            except OSError as exc:
                messagebox.showerror('No se pudo guardar', str(exc), parent=self.app)
                return
            self.app.status.set(f'Reporte exportado en {ruta}')

    # --- Actualización ---
    def refresh(self):
        materia_actual = self._materia_elegida() if getattr(self, 'materia_ids', None) else None
        materias = [m for m in self.repo.materias() if (m[5] if len(m) > 5 else True)]
        self.materia_ids = [m[0] for m in materias]
        self.cb_materia['values'] = [f'{m[4]} · {m[1]} · {m[2]}' for m in materias]
        if materia_actual in self.materia_ids:
            self.cb_materia.current(self.materia_ids.index(materia_actual))
        else:
            self.cb_materia.set('')
            materia_actual = None
        material_actual = (self.material_ids[self.cb_material.current()]
                           if getattr(self, 'material_ids', None) and self.cb_material.current() >= 0 else None)
        materiales = self.repo.materiales(inactive=False)
        self.material_ids = [m[0] for m in materiales]
        self.cb_material['values'] = [f'{m[1]} · {m[2]}' + (f' ({m[6]})' if m[6] else '') for m in materiales]
        if material_actual in self.material_ids:
            self.cb_material.current(self.material_ids.index(material_actual))
        filas = self.repo.bibliografia(materia=materia_actual)
        self.filas = {f[0]: f for f in filas}
        self.tree.delete(*self.tree.get_children())
        for f in filas:
            self.tree.insert('', 'end', iid=str(f[0]), values=(f'{f[2]} · {f[3]}', f[5], f[7], f[8], f[9], f[10] or ''))
        self._refresh_reporte()

    def _refresh_reporte(self):
        carrera_actual = self.f_carrera_ids[self.f_carrera.current()] if getattr(self, 'f_carrera_ids', None) and self.f_carrera.current() > 0 else None
        materia_actual = self.f_materia_ids[self.f_materia.current()] if getattr(self, 'f_materia_ids', None) and self.f_materia.current() > 0 else None
        carreras = self.repo.carreras()
        self.f_carrera_ids = [None] + [c[0] for c in carreras]
        self.f_carrera['values'] = [TODAS] + [c[2] for c in carreras]
        self.f_carrera.current(self.f_carrera_ids.index(carrera_actual) if carrera_actual in self.f_carrera_ids else 0)
        materias = self.repo.materias(carrera_actual)
        self.f_materia_ids = [None] + [m[0] for m in materias]
        self.f_materia['values'] = [TODAS] + [f'{m[1]} · {m[2]}' for m in materias]
        self.f_materia.current(self.f_materia_ids.index(materia_actual) if materia_actual in self.f_materia_ids else 0)
        filas = self.filas_reporte()
        for tipo, tree in self.trees_rep.items():
            tree.delete(*tree.get_children())
            del_tipo = [f for f in filas if f[5] == tipo]
            for f in del_tipo:
                tree.insert('', 'end', iid=str(f[0]), values=(f[1], f'{f[2]} · {f[3]}', f[4], f[7], f[8], f[9],
                                                              f[10] or '', f[11], f[14]))
            self.titulos_rep[tipo].set(f'Bibliografía {tipo.lower()} ({len(del_tipo)})')
        self.total.set(f'{len(filas)} referencias')
