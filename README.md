<div align="center">

<img src="icon.png" width="96" alt="CONTROL PDF" />

# CONTROL PDF

**Suite de escritorio para trabajar con PDF: unir, dividir, comprimir y convertir imágenes — 100 % local, sin subir tus documentos a Internet.**

Inspirada en las herramientas de iLovePDF (unir, dividir, comprimir, imagen a PDF), pero como app nativa de Windows.

*by · **LUCAS CORBO***

</div>

---

## ✨ Funciones

- ➕ **Añadir PDFs** con un botón o **arrastrándolos y soltándolos** sobre la ventana.
- 🃏 **Tablero de tarjetas animadas**: cada PDF es una tarjeta con sombra, miniatura de su primera página, número de orden y elevación al pasar el mouse.
- ↔️ **Reordenar arrastrando**: al mover una tarjeta, las demás se reacomodan en vivo con animaciones suaves; la tarjeta cae exactamente donde la sueltas.
- 👁️ **Previsualizar** cualquier PDF completo (botón de ojo o doble clic), con render de páginas en segundo plano.
- 🔄 **Rotar** las páginas de uno o varios archivos (±90°, la miniatura gira al instante).
- 📑 **Rango de páginas por archivo** (ej. `1-3,5`) para incluir solo las páginas que quieras.
- 🖼️ **Imagen a PDF**: añade JPG/PNG/BMP/WebP/TIFF/GIF como tarjetas — se convierten
  automáticamente en páginas PDF al unir (también por arrastrar y soltar). Una sola
  imagen basta para generar un PDF.
- ✂️ **Dividir PDF** (como iLovePDF): por rangos personalizados (`1-3,4-7`), en partes
  iguales cada N páginas, o extrayendo cada página como PDF individual — con resumen
  en vivo y nombres descriptivos (`documento_paginas_1-3.pdf`).
- 🗜️ **Comprimir PDF** (como iLovePDF): 3 niveles (menos / recomendada / extrema),
  recomprime imágenes y optimiza fuentes; reporta tamaño antes/después y % ahorrado.
  Soporta varios archivos a la vez.
- 🗑️ Quitar archivos individualmente (✕ en cada tarjeta) o vaciar todo.
- 📄 **Unir** todo en un único PDF respetando orden, rotaciones y rangos.
- 🎨 Interfaz profesional en verde navy, iconos vectoriales dibujados a mano (nítidos en HiDPI) y barra de herramientas con color por tipo de acción.

## 🛠️ Tecnología

| Componente | Uso |
|---|---|
| **Python 3** + **PySide6 (Qt 6)** | Interfaz gráfica de escritorio |
| **PyMuPDF (fitz)** | Render de miniaturas y previsualización |
| **pypdf** | Fusión, rotación y extracción de rangos de páginas |
| **PyInstaller** | Empaquetado a un `.exe` único con icono |
| **Pillow** | Generación del icono de la app (`generar_icono.py`) |

## 🚀 Ejecutar desde el código

Requiere Windows con Python 3.9+.

```bash
pip install -r requirements.txt
python app.py
```

O simplemente doble clic en `ejecutar.bat`.

## 📦 Crear el ejecutable y el instalador de pendrive

Doble clic en **`empaquetar.bat`**. El script:

1. Instala las dependencias (incluido PyInstaller).
2. Genera el icono (`generar_icono.py` → `icon.ico`).
3. Compila `dist\UnirPDF.exe` (un único archivo, sin necesidad de Python en el equipo destino).
4. Arma la carpeta **`Instalador_UnirPDF\`** lista para copiar a un pendrive:

```
Instalador_UnirPDF\
   UnirPDF.exe        ← la aplicación
   Instalar.bat       ← instala sin permisos de administrador
   Desinstalar.bat    ← desinstalación limpia
   LEEME.txt          ← instrucciones
```

En el equipo destino (Windows 10/11) basta con ejecutar `Instalar.bat`: copia la app a `%LOCALAPPDATA%\Programs\UnirPDF`, crea accesos directos en el Escritorio y el Menú Inicio, y la registra en *Agregar o quitar programas*. **No requiere admin ni Python.**

> Los binarios (`dist/`, `build/`, `Instalador_UnirPDF/`, `Instalador_Gouvia/`) no se versionan en git; se regeneran con los scripts `empaquetar*.bat`.

## 🏢 Ediciones corporativas (sistema de temas)

La app soporta **temas** mediante un `theme.json` empaquetado dentro del `.exe`
(colores, logo del encabezado, marca de agua del tablero, icono, título y crédito).
Sin `theme.json`, se usa el tema verde por defecto.

Incluida: la **edición Gouvia SA** (`gouvia/`), con los colores de la marca
(turquesa/azul/naranja), su logo como marca de agua, icono propio e instalador
independiente. Se genera con **`empaquetar_gouvia.bat`** → `Instalador_Gouvia\`.
Ambas ediciones pueden convivir instaladas en el mismo equipo.

## 🧠 Cómo está hecho

Todo el código vive en **`app.py`**, organizado en capas:

### Interfaz (Qt Widgets)

- **`MainWindow`** — ventana principal: encabezado con logo y marca, barra de herramientas con color por acción, pie con contador y botón *Unir PDF*.
- **`DropZone`** — estado vacío inicial que acepta arrastrar y soltar archivos.
- **`CardBoard`** — el corazón de la UI. Es un tablero *custom* (no un `QListWidget`) que posiciona cada tarjeta en una rejilla calculada a mano y la mueve con `QPropertyAnimation` (curva *OutCubic*, 220 ms). Al arrastrar una tarjeta, `_reorder_live()` recalcula en cada movimiento del mouse el hueco de destino y **las demás tarjetas se deslizan en vivo** para hacerle sitio.
- **`PdfCard`** — una tarjeta: miniatura, nombre, badge de orden, info de páginas/rotación/rango, botón ✕ y ojo de previsualización. Sombra con `QGraphicsDropShadowEffect` que se intensifica al hover y al arrastrar (efecto de "elevación").
- **`PreviewDialog`** — visor de todas las páginas de un PDF.
- Los iconos (ojo, aspa, flechas de rotación) **se dibujan por código** con `QPainter` a 2× de resolución → siempre nítidos, sin depender de fuentes de emojis.

### Trabajo en segundo plano

Nada bloquea la interfaz. Tres workers sobre `QThreadPool` + señales Qt:

- **`ThumbWorker`** — renderiza la miniatura y cuenta páginas al añadir cada archivo.
- **`PreviewWorker`** — renderiza las páginas de la previsualización una a una (cancelable al cerrar).
- **`MergeWorker`** — hace la fusión real: por cada archivo aplica su rango (`parse_ranges`, con validación y deduplicación) y su rotación, y escribe el PDF final con `pypdf`.

### Decisiones técnicas destacadas

- **¿Por qué un tablero propio y no `QListWidget`?** El modo icono de `QListWidget` tiene un comportamiento problemático al mover items con drag & drop (el item de origen puede eliminarse solo, o el layout "salta"). Primero se resolvió tomando control total del drag (mime propio en `startDrag`); después se reemplazó por `CardBoard`, que además permite las animaciones de reacomodo en vivo.
- **PDFs protegidos**: se intenta abrirlos con contraseña vacía antes de fallar.
- **Icono en el `.exe` y la barra de tareas**: `resource_path()` resuelve rutas tanto en desarrollo como dentro del bundle de PyInstaller (`sys._MEIPASS`), y `SetCurrentProcessExplicitAppUserModelID` hace que Windows agrupe la app con su propio icono.

## 📁 Estructura del proyecto

```
├── app.py               # Toda la aplicación (UI + workers + estilos QSS)
├── generar_icono.py     # Genera icon.ico / icon.png con Pillow
├── icon.ico / icon.png  # Icono de la app
├── requirements.txt     # Dependencias
├── ejecutar.bat         # Lanza la app en desarrollo
├── crear_exe.bat        # Compila solo el .exe
├── empaquetar.bat       # Compila el .exe y arma el instalador de pendrive
└── installer/           # Plantillas del instalador
    ├── Instalar.bat
    ├── Desinstalar.bat
    └── LEEME.txt
```

## 📜 Licencia y autor

Proyecto personal de **Lucas Corbo**. Código disponible para uso y aprendizaje.
