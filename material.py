import tkinter as tk
from tkinter import ttk, messagebox
import psycopg


ESQUEMA_MATERIAL = """
CREATE TABLE IF NOT EXISTS autores (
    id BIGSERIAL PRIMARY KEY,
    nombre TEXT NOT NULL,
    apellido TEXT NOT NULL DEFAULT '',
    activo BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE TABLE IF NOT EXISTS editoriales (
    id BIGSERIAL PRIMARY KEY,
    nombre TEXT NOT NULL UNIQUE,
    activo BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE TABLE IF NOT EXISTS materiales (
    id BIGSERIAL PRIMARY KEY,
    codigo TEXT NOT NULL UNIQUE,
    titulo TEXT NOT NULL,
    tipo TEXT NOT NULL DEFAULT 'Libro',
    anio INTEGER,
    autor_id BIGINT REFERENCES autores(id),
    editorial_id BIGINT REFERENCES editoriales(id),
    activo BOOLEAN NOT NULL DEFAULT TRUE
);
"""


class MaterialModule(ttk.Frame):
    """Pantalla de administración de materiales, autores y editoriales."""

    def __init__(self, parent, repo):
        super().__init__(parent)
        self.repo = repo
        self.db = repo.db
        self.material_id = None
        self.autor_id = None
        self.editorial_id = None

        # Ejecutar cada sentencia por separado para evitar problemas
        # con ejecuciones de múltiples sentencias en algunas configuraciones.
        for sentencia in ESQUEMA_MATERIAL.split(";"):
            if sentencia.strip():
                self.db.execute(sentencia)

        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True, padx=20, pady=8)

        self.tab_materiales = ttk.Frame(self.tabs, padding=14)
        self.tab_autores = ttk.Frame(self.tabs, padding=14)
        self.tab_editoriales = ttk.Frame(self.tabs, padding=14)

        self.tabs.add(self.tab_materiales, text="Materiales")
        self.tabs.add(self.tab_autores, text="Autores")
        self.tabs.add(self.tab_editoriales, text="Editoriales")

        self._build_materiales()
        self._build_autores()
        self._build_editoriales()
        self.actualizar_todo()

    def _tree(self, parent, columns, headings):
        tree = ttk.Treeview(parent, columns=columns, show="headings", height=12)
        for col, heading in zip(columns, headings):
            tree.heading(col, text=heading)
            tree.column(col, width=125, anchor="w")
        tree.pack(fill="both", expand=True, pady=(8, 10))
        return tree

    def _build_materiales(self):
        form = ttk.LabelFrame(self.tab_materiales, text="Datos del material", padding=10)
        form.pack(fill="x")
        self.m_codigo = tk.StringVar()
        self.m_titulo = tk.StringVar()
        self.m_tipo = tk.StringVar(value="Libro")
        self.m_anio = tk.StringVar()
        self.m_autor = tk.StringVar()
        self.m_editorial = tk.StringVar()

        campos = [
            ("Código", self.m_codigo),
            ("Título", self.m_titulo),
            ("Tipo", self.m_tipo),
            ("Año", self.m_anio),
        ]
        for i, (label, variable) in enumerate(campos):
            ttk.Label(form, text=label).grid(row=0, column=i, sticky="w", padx=4)
            if label == "Tipo":
                widget = ttk.Combobox(form, textvariable=variable,
                                      values=("Libro", "Revista", "Artículo", "Tesis", "Otro"),
                                      state="readonly", width=16)
            else:
                widget = ttk.Entry(form, textvariable=variable, width=20)
            widget.grid(row=1, column=i, sticky="ew", padx=4, pady=4)

        ttk.Label(form, text="Autor").grid(row=2, column=0, sticky="w", padx=4)
        self.cb_autor = ttk.Combobox(form, textvariable=self.m_autor, state="readonly", width=20)
        self.cb_autor.grid(row=3, column=0, sticky="ew", padx=4, pady=4)
        ttk.Label(form, text="Editorial").grid(row=2, column=1, sticky="w", padx=4)
        self.cb_editorial = ttk.Combobox(form, textvariable=self.m_editorial,
                                         state="readonly", width=20)
        self.cb_editorial.grid(row=3, column=1, sticky="ew", padx=4, pady=4)

        botones = ttk.Frame(self.tab_materiales)
        botones.pack(fill="x", pady=5)
        ttk.Button(botones, text="Guardar", command=self.guardar_material).pack(side="left", padx=3)
        ttk.Button(botones, text="Nuevo / Limpiar", command=self.limpiar_material).pack(side="left", padx=3)
        ttk.Button(botones, text="Activar / Desactivar", command=self.cambiar_estado_material).pack(side="left", padx=3)
        self.tree_materiales = self._tree(
            self.tab_materiales,
            ("id", "codigo", "titulo", "tipo", "anio", "autor", "editorial", "estado"),
            ("ID", "Código", "Título", "Tipo", "Año", "Autor", "Editorial", "Estado")
        )
        self.tree_materiales.bind("<<TreeviewSelect>>", self.seleccionar_material)

    def _build_autores(self):
        form = ttk.LabelFrame(self.tab_autores, text="Datos del autor", padding=10)
        form.pack(fill="x")
        self.a_nombre = tk.StringVar()
        self.a_apellido = tk.StringVar()
        ttk.Label(form, text="Nombre").grid(row=0, column=0, sticky="w", padx=4)
        ttk.Entry(form, textvariable=self.a_nombre, width=25).grid(row=1, column=0, padx=4, pady=4)
        ttk.Label(form, text="Apellido").grid(row=0, column=1, sticky="w", padx=4)
        ttk.Entry(form, textvariable=self.a_apellido, width=25).grid(row=1, column=1, padx=4, pady=4)
        botones = ttk.Frame(self.tab_autores)
        botones.pack(fill="x", pady=5)
        ttk.Button(botones, text="Guardar", command=self.guardar_autor).pack(side="left", padx=3)
        ttk.Button(botones, text="Nuevo / Limpiar", command=self.limpiar_autor).pack(side="left", padx=3)
        ttk.Button(botones, text="Activar / Desactivar", command=self.cambiar_estado_autor).pack(side="left", padx=3)
        self.tree_autores = self._tree(self.tab_autores, ("id", "nombre", "apellido", "estado"),
                                       ("ID", "Nombre", "Apellido", "Estado"))
        self.tree_autores.bind("<<TreeviewSelect>>", self.seleccionar_autor)

    def _build_editoriales(self):
        form = ttk.LabelFrame(self.tab_editoriales, text="Datos de la editorial", padding=10)
        form.pack(fill="x")
        self.e_nombre = tk.StringVar()
        ttk.Label(form, text="Nombre").grid(row=0, column=0, sticky="w", padx=4)
        ttk.Entry(form, textvariable=self.e_nombre, width=35).grid(row=1, column=0, padx=4, pady=4)
        botones = ttk.Frame(self.tab_editoriales)
        botones.pack(fill="x", pady=5)
        ttk.Button(botones, text="Guardar", command=self.guardar_editorial).pack(side="left", padx=3)
        ttk.Button(botones, text="Nuevo / Limpiar", command=self.limpiar_editorial).pack(side="left", padx=3)
        ttk.Button(botones, text="Activar / Desactivar", command=self.cambiar_estado_editorial).pack(side="left", padx=3)
        self.tree_editoriales = self._tree(self.tab_editoriales, ("id", "nombre", "estado"),
                                           ("ID", "Nombre", "Estado"))
        self.tree_editoriales.bind("<<TreeviewSelect>>", self.seleccionar_editorial)

    def actualizar_todo(self):
        self.actualizar_autores()
        self.actualizar_editoriales()
        self.actualizar_materiales()

    def actualizar_autores(self):
        self.tree_autores.delete(*self.tree_autores.get_children())
        rows = self.db.execute(
            "SELECT id, nombre, apellido, activo FROM autores ORDER BY apellido, nombre"
        ).fetchall()
        for row in rows:
            self.tree_autores.insert("", "end", values=(*row[:3], "Activo" if row[3] else "Inactivo"))
        self._cargar_combos()

    def actualizar_editoriales(self):
        self.tree_editoriales.delete(*self.tree_editoriales.get_children())
        rows = self.db.execute(
            "SELECT id, nombre, activo FROM editoriales ORDER BY nombre"
        ).fetchall()
        for row in rows:
            self.tree_editoriales.insert("", "end", values=(row[0], row[1], "Activo" if row[2] else "Inactivo"))
        self._cargar_combos()

    def actualizar_materiales(self):
        self.tree_materiales.delete(*self.tree_materiales.get_children())
        rows = self.db.execute("""
            SELECT m.id, m.codigo, m.titulo, m.tipo, m.anio,
                   COALESCE(a.nombre || ' ' || a.apellido, ''),
                   COALESCE(e.nombre, ''), m.activo
            FROM materiales m
            LEFT JOIN autores a ON a.id=m.autor_id
            LEFT JOIN editoriales e ON e.id=m.editorial_id
            ORDER BY m.titulo
        """).fetchall()
        for row in rows:
            self.tree_materiales.insert(
                "", "end",
                values=(*row[:7], "Activo" if row[7] else "Inactivo")
            )

    def _cargar_combos(self):
        if not hasattr(self, "cb_autor"):
            return
        autores = self.db.execute(
            "SELECT id, nombre || ' ' || apellido FROM autores WHERE activo=TRUE ORDER BY apellido, nombre"
        ).fetchall()
        editoriales = self.db.execute(
            "SELECT id, nombre FROM editoriales WHERE activo=TRUE ORDER BY nombre"
        ).fetchall()
        self.autores_combo = {"": None}
        self.editoriales_combo = {"": None}
        for ident, nombre in autores:
            self.autores_combo[nombre] = ident
        for ident, nombre in editoriales:
            self.editoriales_combo[nombre] = ident
        self.cb_autor["values"] = list(self.autores_combo)
        self.cb_editorial["values"] = list(self.editoriales_combo)

    def limpiar_material(self):
        self.material_id = None
        for var in (self.m_codigo, self.m_titulo, self.m_anio, self.m_autor, self.m_editorial):
            var.set("")
        self.m_tipo.set("Libro")
        self.tree_materiales.selection_remove(self.tree_materiales.selection())

    def seleccionar_material(self, _event=None):
        sel = self.tree_materiales.selection()
        if not sel:
            return
        ident = int(self.tree_materiales.item(sel[0], "values")[0])
        row = self.db.execute("""
            SELECT id, codigo, titulo, tipo, anio,
                   COALESCE(autor_id, 0), COALESCE(editorial_id, 0)
            FROM materiales WHERE id=%s
        """, (ident,)).fetchone()
        if not row:
            return
        self.material_id = row[0]
        self.m_codigo.set(row[1])
        self.m_titulo.set(row[2])
        self.m_tipo.set(row[3])
        self.m_anio.set("" if row[4] is None else str(row[4]))
        self.m_autor.set(next((k for k, v in self.autores_combo.items() if v == row[5]), ""))
        self.m_editorial.set(next((k for k, v in self.editoriales_combo.items() if v == row[6]), ""))

    def guardar_material(self):
        codigo, titulo = self.m_codigo.get().strip(), self.m_titulo.get().strip()
        if not codigo or not titulo:
            messagebox.showwarning("Datos incompletos", "Ingresá el código y el título del material.")
            return
        try:
            anio = int(self.m_anio.get()) if self.m_anio.get().strip() else None
            autor_id = self.autores_combo.get(self.m_autor.get())
            editorial_id = self.editoriales_combo.get(self.m_editorial.get())
            if self.material_id is None:
                self.db.execute("""
                    INSERT INTO materiales (codigo, titulo, tipo, anio, autor_id, editorial_id)
                    VALUES (%s, %s, %s, %s, %s, %s)
                """, (codigo, titulo, self.m_tipo.get(), anio, autor_id, editorial_id))
            else:
                self.db.execute("""
                    UPDATE materiales SET codigo=%s, titulo=%s, tipo=%s, anio=%s,
                    autor_id=%s, editorial_id=%s WHERE id=%s
                """, (codigo, titulo, self.m_tipo.get(), anio, autor_id, editorial_id, self.material_id))
            self.actualizar_todo()
            self.limpiar_material()
        except (ValueError, psycopg.Error) as exc:
            messagebox.showerror("Error al guardar", str(exc))

    def cambiar_estado_material(self):
        if self.material_id is None:
            messagebox.showwarning("Seleccioná un material", "Elegí un material de la lista.")
            return
        self._cambiar_estado("materiales", self.material_id)
        self.limpiar_material()
        self.actualizar_materiales()

    def limpiar_autor(self):
        self.autor_id = None
        self.a_nombre.set("")
        self.a_apellido.set("")
        self.tree_autores.selection_remove(self.tree_autores.selection())

    def seleccionar_autor(self, _event=None):
        sel = self.tree_autores.selection()
        if not sel:
            return
        vals = self.tree_autores.item(sel[0], "values")
        self.autor_id = int(vals[0])
        self.a_nombre.set(vals[1])
        self.a_apellido.set(vals[2])

    def guardar_autor(self):
        nombre = self.a_nombre.get().strip()
        apellido = self.a_apellido.get().strip()
        if not nombre:
            messagebox.showwarning("Dato incompleto", "Ingresá el nombre del autor.")
            return
        try:
            if self.autor_id is None:
                self.db.execute("INSERT INTO autores (nombre, apellido) VALUES (%s, %s)", (nombre, apellido))
            else:
                self.db.execute("UPDATE autores SET nombre=%s, apellido=%s WHERE id=%s",
                                (nombre, apellido, self.autor_id))
            self.actualizar_autores()
            self.limpiar_autor()
        except psycopg.Error as exc:
            messagebox.showerror("Error al guardar", str(exc))

    def cambiar_estado_autor(self):
        if self.autor_id is None:
            messagebox.showwarning("Seleccioná un autor", "Elegí un autor de la lista.")
            return
        self._cambiar_estado("autores", self.autor_id)
        self.actualizar_autores()

    def limpiar_editorial(self):
        self.editorial_id = None
        self.e_nombre.set("")
        self.tree_editoriales.selection_remove(self.tree_editoriales.selection())

    def seleccionar_editorial(self, _event=None):
        sel = self.tree_editoriales.selection()
        if not sel:
            return
        vals = self.tree_editoriales.item(sel[0], "values")
        self.editorial_id = int(vals[0])
        self.e_nombre.set(vals[1])

    def guardar_editorial(self):
        nombre = self.e_nombre.get().strip()
        if not nombre:
            messagebox.showwarning("Dato incompleto", "Ingresá el nombre de la editorial.")
            return
        try:
            if self.editorial_id is None:
                self.db.execute("INSERT INTO editoriales (nombre) VALUES (%s)", (nombre,))
            else:
                self.db.execute("UPDATE editoriales SET nombre=%s WHERE id=%s",
                                (nombre, self.editorial_id))
            self.actualizar_editoriales()
            self.limpiar_editorial()
        except psycopg.Error as exc:
            messagebox.showerror("Error al guardar", str(exc))

    def cambiar_estado_editorial(self):
        if self.editorial_id is None:
            messagebox.showwarning("Seleccioná una editorial", "Elegí una editorial de la lista.")
            return
        self._cambiar_estado("editoriales", self.editorial_id)
        self.actualizar_editoriales()

    def _cambiar_estado(self, tabla, ident):
        fila = self.db.execute(f"SELECT activo FROM {tabla} WHERE id=%s", (ident,)).fetchone()
        if not fila:
            return
        self.db.execute(f"UPDATE {tabla} SET activo=%s WHERE id=%s", (not fila[0], ident))
