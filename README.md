# Gestion-bibliografia
Proyecto grupal UAA - Sistema de gestión de bibliografía.

Aplicación de escritorio en **Python + Tkinter** con base de datos **PostgreSQL**,
según el Acta de Constitución del Proyecto (sección VII). PostgreSQL viene **integrado**
en la app: el usuario final no instala nada.

## Entrega final

| Qué | Dónde |
|---|---|
| Software ejecutable (Python y PostgreSQL integrados) | [`Entrega/GestionBibliografia.zip`](Entrega/GestionBibliografia.zip): descomprimir en una ruta corta (por ejemplo el Escritorio) y abrir `GestionBibliografia.exe` |
| Dossier del proyecto (estructura de los lineamientos) | Carpeta [`ProyectoGPI/`](ProyectoGPI) y comprimido [`Entrega/ProyectoGPI.zip`](Entrega/ProyectoGPI.zip) |
| Manual de usuario | [`MANUAL.txt`](MANUAL.txt) (también con F1 desde cada pantalla) |
| Código fuente | Este repositorio (rama `main`) |

## Para usar la app

1. Descargá `GestionBibliografia.zip` desde **Releases** en GitHub.
2. Extraé la carpeta completa y abrí `GestionBibliografia.exe`.

La primera vez tarda unos segundos porque crea la base de datos en
`%LOCALAPPDATA%\GestionBibliografia\pgdata`. La app inicia PostgreSQL al abrirse y lo
detiene al cerrarse.

## Para desarrollar (integrantes del grupo)

> [!IMPORTANT]
> **Instalá PostgreSQL antes de continuar.** Para desarrollar y para generar la build hace
> falta PostgreSQL en tu PC: la app usa sus programas (`postgres`, `initdb`, `pg_ctl`) para la
> base integrada, y `build.bat` los copia dentro del ejecutable.
>
> 1. Descargá el instalador desde https://www.postgresql.org/download/windows/
>    (o ejecutá `winget install PostgreSQL.PostgreSQL.17`).
> 2. En el instalador dejá marcados **PostgreSQL Server** y **pgAdmin 4**.
>
> No hace falta crear ninguna base ni configurar contraseñas: la app crea su propia base.

1. Instalá [Python 3.10+](https://www.python.org/) (marcá *Add Python to PATH*).
2. Instalá las dependencias:
   ```
   python -m pip install -r requirements-dev.txt
   ```
3. Abrí `GestionBibliografia.sln` en **Visual Studio Community** (workload *Desarrollo de Python*)
   y ejecutá con F5, o usá VS Code / `python app.py`.

### Modo de base de datos (`config.ini`, opcional)

Sin `config.ini` la app usa la base **integrada**. Si preferís trabajar contra un PostgreSQL ya
instalado (por ejemplo, para verlo siempre en pgAdmin), creá `config.ini` junto a `app.py`:

```ini
[postgresql]
modo = servidor
host = localhost
port = 5432
dbname = bibliografia
user = postgres
password = tu_contraseña
```

`config.ini` no se sube a GitHub. Con la base integrada, pgAdmin también puede conectarse
mientras la app está abierta: host `127.0.0.1`, el puerto que muestra la barra inferior y el
usuario `postgres`.

## Pruebas

```
python -m unittest -v
```

Las pruebas de datos trabajan en esquemas temporales que se borran al terminar, y las del
PostgreSQL integrado crean un clúster en una carpeta temporal. En Visual Studio aparecen en el
Explorador de pruebas.

## Build (Definición de Hecho)

```
build.bat
```

1. `preparar_pgsql.py` copia de tu PostgreSQL instalado solo lo necesario (~65 MB) a `pgsql/`.
2. PyInstaller genera la carpeta `dist\GestionBibliografia\` con el `.exe`, Python, las
   bibliotecas, las fotos y PostgreSQL.
3. Se crea `dist\GestionBibliografia.zip` para publicar como **Release** en GitHub.

**Sin instalar PostgreSQL:** descargá el paquete portátil oficial
(`postgresql-17.x-windows-x64-binaries.zip` desde
https://www.enterprisedb.com/download-postgresql-binaries), descomprimilo y ejecutá
`python preparar_pgsql.py C:\ruta\pgsql` antes de PyInstaller (o definí `PG_HOME` con esa ruta
y ejecutá `build.bat`).

> Si tenés Anaconda/Miniconda en el PATH, quitalo al generar la build: PyInstaller puede tomar
> su `tcl86t.dll` y el `.exe` no abre (error *version conflict for package "Tcl"*).
> Descomprimí el `.zip` en una ruta corta (por ejemplo el Escritorio): con rutas muy largas
> Windows no puede cargar las bibliotecas.

`dist/`, `build/` y `pgsql/` no se versionan.

## Estructura

| Archivo | Contenido |
|---|---|
| `app.py` | Interfaz (`App`), capa de datos (`Repository`) y arranque |
| `material.py` | Módulo Material: materiales (con ISBN y norma ISO), autores y editoriales |
| `bibliografia.py` | Módulo Bibliografía: asociación Material–Materia, consulta y reporte (texto y CSV) |
| `pg_embebido.py` | PostgreSQL integrado: crea, inicia y detiene el servidor local |
| `preparar_pgsql.py` | Copia los programas de PostgreSQL para la build |
| `test_datos.py`, `test_menu.py`, `test_embebido.py`, `test_material_bibliografia.py` | Pruebas unitarias |
| `MANUAL.txt` | Manual de usuario (se abre con F1) |
| `imagenes/` | Fotos del equipo para el Menú Principal |
| `bibliografia.spec`, `build.bat` | Empaquetado con PyInstaller |
| `GestionBibliografia.sln`, `.pyproj` | Solución de Visual Studio |
