# Pasarela Video Clásica

Aplicación de escritorio para Windows que combina una canción, una carpeta de imágenes y subtítulos. Usa Whisper en la computadora para generar un archivo SRT con tiempos y FFmpeg para producir un MP4 con la canción completa.

La interfaz recupera la distribución clásica del historial de Codex. Los archivos y controles quedan a la izquierda. El monitor, la barra de reproducción y la secuencia quedan a la derecha. Esta edición reconstruye el programa a partir de los fragmentos conservados de la versión de trabajo **32f7b07** y mantiene la selección de fuentes y el control de versión que se añadieron después.

## Descargas

| Archivo | Contenido |
| --- | --- |
| [Programa para Windows x64](https://github.com/LUANSAE/pasarela-video-clasica/releases/download/v1.0.0/Pasarela-Video-Clasica-Windows-x64.zip) | Aplicación lista para abrir con Python, Tcl/Tk, Pillow, FFmpeg, Whisper y el modelo multilingüe incluidos |
| [Proyecto editable de la versión 1.0.0](https://github.com/LUANSAE/pasarela-video-clasica/archive/refs/tags/v1.0.0.zip) | Código Python, archivos de arranque, documentación y pruebas |
| [Último código de la rama main](https://github.com/LUANSAE/pasarela-video-clasica/archive/refs/heads/main.zip) | Estado actual del repositorio para seguir trabajando |

El repositorio es privado. Abre los enlaces con una cuenta de GitHub que tenga acceso.

## Abrir el programa

1. Descarga el ZIP de Windows x64 y extrae **todo** su contenido en una carpeta local. Conserva las carpetas `Python`, `PIL` y `motor` junto con los archivos `.py`.
2. Abre `Iniciar Pasarela Video.cmd`. La ventana debe mostrar **Pasarela Video — Clásica**.
3. Para volver a abrirlo desde el escritorio, pulsa con el botón derecho sobre el archivo de inicio y crea un acceso directo. La aplicación funciona con los archivos de su carpeta y guarda sus preferencias en `%LOCALAPPDATA%\Pasarela Video Clásica`.

La edición portable está preparada para **Windows de 64 bits con arquitectura x64**. El procesamiento de audio, imágenes y subtítulos se realiza localmente. La primera descarga incluye el modelo de IA y el entorno de ejecución.

## Crear un video

1. En **Carpeta de imágenes**, elige la carpeta del proyecto. Si contiene una sola canción compatible, Pasarela la carga. Si contiene varias, selecciona la pista desde **Canción**.
2. Si ya tienes los tiempos, abre el archivo desde **Archivo de tiempos**. Se aceptan SRT, CSV y JSON. También puedes pulsar **Crear SRT**, elegir dónde guardarlo y esperar a que Whisper procese la canción. **Letra TXT** permite aportar líneas de referencia.
3. Pulsa **Cargar** para preparar la secuencia y el audio de la vista previa. Usa **Play**, **Stop** y la barra de reproducción para revisar cualquier punto. **Sin tiempos** recorre las imágenes en orden durante la canción.
4. Activa **Subtítulos en MP4** si quieres que el texto aparezca incrustado en el video. **Ver subtítulos** afecta al monitor. Son controles independientes.
5. Selecciona el formato y pulsa **Generar MP4**. Elige la ruta de salida. El proceso muestra el avance y permite cancelar.

### Qué acepta la aplicación

| Entrada o salida | Formatos |
| --- | --- |
| Imágenes | PNG, JPG, JPEG, WebP y BMP |
| Audio | AAC, FLAC, M4A, MP3, OGG, Opus, WAV y WMA |
| Tiempos | SRT, CSV o JSON |
| Letra de referencia | TXT en UTF-8, una frase por línea |
| Video | MP4 con H.264 y AAC |
| Tamaño de salida | 1920 × 1080 horizontal, 1080 × 1920 vertical o 1080 × 1080 cuadrado |

El video usa el audio hasta su final, incluido cualquier tramo posterior al último subtítulo. Las imágenes conservan su proporción y quedan centradas. Se pueden activar fundidos adaptados a la duración de las escenas.

### Cómo nombrar las imágenes

| Ejemplo | Comportamiento |
| --- | --- |
| `01 - Hoy despiertas.png` | Busca la frase en los subtítulos. El prefijo determina su posición en la secuencia. |
| `00.png` | Puede rellenar la introducción antes de la primera imagen con letra. |
| `01.5.png` | Puede rellenar un hueco entre las imágenes numeradas 01 y 02. |
| `60.png` | Puede rellenar un tramo instrumental posterior a la última imagen con letra. |
| `[00:05-00:08] Escena.png` | Coloca la imagen en un intervalo explícito. |

Cuando el SRT contiene varias frases en el mismo bloque, la aplicación puede estimar posiciones intermedias dentro de ese intervalo. Los tiempos por palabra de Whisper sirven para la alineación automática. La precisión depende de la grabación, la mezcla de la voz y la correspondencia entre letra y nombres de imagen. **Ajuste karaoke** desplaza los tiempos de vista previa y MP4 entre −2 y +2 segundos. El SRT de origen conserva sus tiempos.

### Archivos de tiempo manuales

El CSV de ejemplo se puede generar desde la aplicación. La columna `imagen` contiene el nombre del archivo en la carpeta de imágenes. Una imagen vacía representa un tramo en negro. Inicio y fin se escriben en segundos o como tiempo con dos puntos.

```csv
imagen,inicio,fin,texto
00.png,0,3,
01 - Hoy despiertas.png,3,6,Hoy despiertas
```

**Guardar timeline** exporta la secuencia actual en JSON:

```json
[
  {
    "imagen": "01 - Hoy despiertas.png",
    "inicio": 3,
    "fin": 6,
    "texto": "Hoy despiertas"
  }
]
```

### Vista previa y preferencias

- **Ampliar vista** o **F11** muestran el monitor con los controles de reproducción. **Escape** vuelve a la ventana clásica.
- La vista previa puede reproducir la canción y mostrar un SRT antes de que agregues imágenes.
- Las fuentes instaladas en Windows aparecen en **Más ajustes**. Las variantes disponibles de Adobe Clean quedan al principio. Se recuerdan la fuente y el tamaño seleccionados.
- La ventana muestra un número de compilación y una huella de los archivos Python. Al abrirla después de modificar el código, la compilación cambia. [Reglas de versión](REGLAS_VERSION.md).

## Seguir modificando el proyecto

Clona el repositorio, o extrae la descarga **Proyecto editable**:

```powershell
git clone https://github.com/LUANSAE/pasarela-video-clasica.git
Set-Location pasarela-video-clasica
```

### Opción A. Usar el entorno del programa portable

1. Extrae el ZIP de Windows en una carpeta aparte.
2. Ejecuta `Preparar desarrollo.ps1` con la ruta de la carpeta extraída. El script verifica las dependencias y permite usar el motor, el modelo y Python del portable desde el clon.
3. Abre `Iniciar Pasarela Video.cmd` o ejecuta `clasica.py` con el intérprete indicado por el script.

```powershell
& '.\Preparar desarrollo.ps1' -Portable 'C:\Programas\Pasarela Video Clasica'
& '.\Iniciar Pasarela Video.cmd'
```

### Opción B. Usar tu propio Python

Con Python 3.12 x64 y Tcl/Tk disponibles en Windows, crea un entorno y agrega Pillow:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Extrae la carpeta `motor` del ZIP portable junto a `clasica.py`, o señala una carpeta equivalente con `PASARELA_MOTOR`. Debe contener:

```text
motor/
  ffmpeg/ffmpeg.exe
  whisper/whisper-cli.exe
  models/ggml-base-q5_1.bin
```

Conserva las DLL junto a sus ejecutables. Para iniciar:

```powershell
.\.venv\Scripts\python.exe -B .\clasica.py
```

### Estructura del código

| Ruta | Función |
| --- | --- |
| `clasica.py` | Punto de entrada y distribución visual de la edición Clásica |
| `app.py` | Estado de la aplicación, selección de archivos, reproducción, progreso y acciones para crear SRT y MP4 |
| `motor_video.py` | Lectura y escritura de tiempos, alineación de imágenes, llamada a Whisper y render con FFmpeg |
| `original.py` | Funciones de tiempos, normalización y alineación recuperadas de Codex, con las correcciones incorporadas |
| `tests/test_motor.py` | Pruebas de formato e identificación de imágenes para introducción, intermedios y cierre |
| `motor/ORIGEN.md` | Procedencia del motor y del modelo |

El programa portable agrupa dependencias que GitHub entrega como un archivo de la versión. El repositorio conserva los archivos editables. Las preferencias se guardan fuera del proyecto. El flujo de verificación emplea recursos de prueba independientes de tus canciones e imágenes.

### Cómo comprobar un cambio

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

1. Ejecuta `clasica.py` y comprueba el nombre de la edición y la huella en la ventana.
2. Prueba la vista previa con una canción corta y varias imágenes.
3. Crea un SRT, vuelve a cargarlo y exporta un MP4 con y sin subtítulos incrustados.
4. Si modificas la alineación, revisa una entrada de voz, una pausa instrumental y el cierre de la canción.
5. Comprueba que **Cancelar** permite volver a la ventana y que una siguiente exportación funciona.

### Diagnóstico

| Si observas… | Comprueba… |
| --- | --- |
| El lanzador avisa que falta Python | La extracción completa del ZIP o la configuración del entorno de desarrollo |
| La ventana abre, pero no puede crear el SRT | La carpeta `motor` y la presencia del modelo y las DLL |
| Un nombre con letra queda sin imagen | La ortografía del nombre, la frase reconocida y el orden numérico |
| El video presenta negro en un instrumental | Imágenes numeradas disponibles para ese tramo o un intervalo explícito |
| El subtítulo aparece muy pronto o muy tarde | La sincronía al reproducir la canción, los tiempos del SRT y el ajuste karaoke |
| Cambiaste el código y sigues viendo la compilación anterior | Cierra la ventana, abre la ruta del clon que editaste y compara la huella |

## Dependencias y procedencia

El portable conserva los avisos de Python, Pillow, FFmpeg y Whisper incluidos con sus archivos. La procedencia y las revisiones de FFmpeg, whisper.cpp y el modelo están en [motor/ORIGEN.md](motor/ORIGEN.md).

El código de la aplicación y sus ediciones futuras quedan en este repositorio privado del propietario. No se incluyen canciones, imágenes personales, proyectos de trabajo ni credenciales.
