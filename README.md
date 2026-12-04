<p align="center">
  <img src="recursos/logo_128.png" width="96" alt="Clipeador">
</p>

<h1 align="center">Clipeador</h1>
<p align="center"><b>by QuttaDev</b> · Clips automáticos de tus directos con IA</p>

---

Pega el link de tu directo de **YouTube, Twitch o Kick** (o abre tu grabación de OBS) y Clipeador:

1. Descarga el video (y el chat, si es de YouTube).
2. Transcribe lo que dices con **Whisper** (IA de voz a texto, corre en tu PC, gratis).
3. Le pone un puntaje a cada segundo según **tus palabras, tu volumen y el chat**.
4. Detecta tu **webcam** y arma el clip vertical con la cámara arriba y el juego abajo.
5. Corta los mejores momentos en **9:16 con subtítulos palabra por palabra**, listos para Shorts y TikTok.
6. Te los muestra en una galería con reproductor, y un **editor** para cambiar subtítulos,
   fuente, colores y el recuadro de la cámara.
7. Se **actualiza sola**: al abrir te avisa si hay una versión nueva.

## Descargar

Ve a **[Releases](../../releases)** y elige una opción:

| Archivo | Para qué |
|---|---|
| `Clipeador-QuttaDev-Instalador-vX.exe` | Se instala como cualquier programa, con acceso directo en el escritorio |
| `Clipeador-QuttaDev-Portable-vX.zip` | Descomprimes y usas. No instala nada, sirve en una USB |

> La primera vez que generes clips se descarga el modelo de IA (~500 MB con `small`). Después ya no.

## Música y calidad de exportación

- **Música de fondo** (Editar clip → Música): busca canciones libres en Openverse (solo CC0, dominio
  público y CC BY; el crédito se pone solo al publicar), o usa la Biblioteca de audio de YouTube
  (solo válida en YouTube: para TikTok la app sube la versión sin música).
- **Exportación**: H.264 High 1080×1920, 30/60 fps, 8-12 Mbps, AAC 48 kHz estéreo a -14 LUFS y
  *faststart*, lo que recomiendan YouTube y TikTok. Con NVIDIA usa NVENC.

## Publicar en YouTube y TikTok

El botón **Publicar** prepara título, descripción y hashtags, y te guía en 4 pasos: abrir la
página oficial, arrastrar el video, pegar los textos y marcarlo como publicado.

¿Por qué no sube los videos sola? YouTube y TikTok exigen **auditar** las apps que suben
videos por su API; sin auditoría, los videos quedan **privados** (y en YouTube no se pueden
volver públicos). Subiendo desde la página oficial, tus videos salen públicos y monetizables.

Los hashtags sugeridos están en `recursos/hashtags.json` (viajan en las actualizaciones
pequeñas). Regla de oro: **pocos y relevantes**; los de moda que no tienen que ver con tu
video bajan el alcance.

## Separar tu voz del audio del juego (OBS)

Si el audio del juego y tu voz van mezclados, Whisper transcribe también al juego. La solución
definitiva es grabar tu micrófono en una **pista aparte**:

1. OBS → **Ajustes → Salida** → modo **Avanzado** → pestaña **Grabación** → marca las pistas **1 y 2**.
2. En el mezclador: ⚙️ → **Propiedades de audio avanzadas**:
   - **Micrófono**: pistas 1 y 2 ✅
   - **Audio del escritorio / juego**: solo pista 1 ✅ (pista 2 ❌)
3. Graba como siempre. La pista 1 tiene todo y la pista 2 solo tu voz.
4. En Clipeador abre la grabación y en **Pista de tu voz** elige la pista 2.

El directo no cambia (OBS transmite la pista 1). La app analiza la pista 2 y los clips salen con la 1.

Para VODs descargados (una sola pista), deja activado **Ignorar audio del juego / ruido**.

## Música e intros

La app detecta los tramos con **música** (una canción suena continua; la voz tiene micro-pausas
entre sílabas) y no hace clips ahí. Además puedes ignorar los **primeros y últimos minutos**
del directo. Si un juego con música muy fuerte confunde al detector, desactiva
"Música (intros, canciones)" en *Qué ignorar*.

## Groserías

Cuentan como momentos fuertes (lista `GROSERIAS` en `motor.py`, peso en `PESO_GROSERIAS`).
Según YouTube, decirlas al inicio del video ya no quita monetización, pero **en el título o la
miniatura sí la limita**, y usarlas en casi todas las frases también. Si un clip lo necesita,
activa *Censurar groserías en el texto* en el editor.

## Usar tu tarjeta NVIDIA (GPU)

Si tienes tarjeta NVIDIA, en el panel izquierdo aparece **⚡ Activar GPU**. Descarga una vez
las librerías oficiales de NVIDIA (~1.3 GB) y Whisper transcribe varias veces más rápido.

- Requisito: driver de NVIDIA **570 o más nuevo** (para RTX 50 es obligatorio).
- Con GPU usa el modelo **large-v3-turbo**: mucho más preciso que `small` y aún rápido.

¿Por qué no vienen incluidas? Pesan más que la app completa y la mayoría de usuarios no
tienen NVIDIA. Descargarlas solo cuando se necesitan mantiene la app ligera para todos.

## Cómo funciona por dentro

La app está dividida en dos **capas**:

```
Clipeador.exe          ← lanzador.py compilado
├── _internal/         ← MOTOR: Python, Qt, Whisper, OpenCV, onnxruntime (~160 MB, casi nunca cambia)
├── runtime.txt        ← huella del motor
├── codigo/            ← TU CÓDIGO de fábrica + recursos + yt-dlp (~3 MB comprimido)
└── ffmpeg/

<datos>/codigo/1.7.1/  ← código actualizado (lo baja el actualizador)
```

- El **lanzador** abre la versión de código más nueva que sea compatible con la huella del motor
  instalado. Si una versión falla al arrancar, la marca como mala y abre la anterior.
- El **actualizador** busca en el Release un `Clipeador-codigo-vX-rt<huella>.zip`. Si la huella
  coincide con la de tu motor, baja solo ese zip (~3 MB). Si no, baja el paquete completo.
- Tus módulos se detectan solos (todos los `.py` del proyecto): un archivo nuevo viaja en la
  capa de código sin tocar el motor.
- La huella (`herramientas/runtime_id.py`) se calcula con `requirements-motor.txt`,
  `clipeador.spec`, `lanzador.py` y la versión de Python. **Si cambias alguno, la siguiente
  versión será una actualización completa.**

```
motor.py        → QUÉ cortar: descargar, transcribir, puntuar, elegir momentos. No sabe de ventanas.
render.py       → CÓMO se ve: detectar webcam, diseño vertical, subtítulos .ass, fuentes, ffmpeg.
app.py          → la app de escritorio (PySide6). Le pide el trabajo al motor en otro hilo.
editor.py       → la ventana "Editar clip" (subtítulos, estilo, cámara, recorte, música, marca).
palabras_ui.py  → la ventana "Palabras clave" (tus palabras, importancia y paquetes).
marca.py        → dibuja la "marca del canal" (logo + nombre) que va arriba del clip.
musica.py       → búsqueda de música libre (Openverse), licencias y créditos.
musica_ui.py    → la ventana "Música libre para monetizar" (buscar, escuchar, descargar).
actualizador.py → revisa GitHub Releases; actualización de código (pequeña) o completa.
gpu.py          → detecta tu NVIDIA y descarga/activa las librerías CUDA (cuBLAS, cuDNN).
publicar.py     → títulos, hashtags y textos para YouTube/TikTok (lógica).
publicar_ui.py  → la ventana "Publicar" (pasos, arrastrar video, copiar textos).
tema.py         → tema claro/oscuro (sigue a Windows), hoja de estilos e iconos SVG.
ayuda.py        → TODOS los textos de ayuda (burbujas "?", guía y bienvenida) en un solo lugar.
ayuda_ui.py     → las piezas visuales de la ayuda: botón "?", burbuja, pasos, bienvenida y guía.
lanzador.py     → (dentro del .exe) elige qué versión del código abrir.
clipeador.py    → la misma lógica, pero desde la terminal.
herramientas/   → runtime_id.py (huella del motor) y armar_codigo.py (capa de código).
```

Separar la **lógica** de la **interfaz**, y el **código** del **motor**, es lo que permite reusar
y actualizar cada parte por separado.

### El puntaje de cada segundo

| Señal | Cómo se mide | Peso |
|---|---|---|
| Voz | Palabras clave en la transcripción (`PALABRAS_CLAVE` en `motor.py`) | 1.0 |
| Volumen | Decibeles por segundo | 0.6 |
| Chat | Mensajes por segundo, las risas valen doble (solo YouTube) | 1.2 |

Cada señal se **normaliza** (z-score) para poder sumarlas, y el chat se adelanta 5 segundos
porque la gente reacciona después del momento.

**Personalízalo:** edita `PALABRAS_CLAVE` con las frases que tú dices cuando pasa algo bueno.

## Desarrollo

```bash
python -m pip install -r requirements.txt     # motor + código (todo junto para desarrollar)
winget install ffmpeg          # solo para desarrollo; la app empaquetada ya lo trae

python app.py                  # la app
python clipeador.py "LINK"     # la terminal
```

### Publicar una versión nueva (las apps se actualizan solas)

1. Cambia `APP_VERSION` en `motor.py` (por ejemplo `1.1.0` → `1.2.0`).
2. Escribe las novedades en `NOVEDADES.md` (es lo que ven los usuarios en el aviso).
3. Haz push a `main`.

GitHub Actions compila en Windows, corre la autoprueba y, como `v1.2.0` todavía no tiene Release,
**lo publica solo** con el instalador, el portable y el zip de código. Las apps instaladas lo ven al abrirse y
ofrecen actualizar.

> Si haces push sin cambiar la versión, solo se compila (artefactos en *Actions*) y no se publica nada.
> Así puedes subir cambios en progreso sin molestar a los usuarios.

Para compilar localmente: `pip install pyinstaller` y luego `pyinstaller clipeador.spec`.

---

Íconos: [Lucide](https://lucide.dev) (licencia ISC). Fuentes: Google Fonts (OFL / Apache 2.0).

<p align="center">Hecho por <b>QuttaDev</b></p>
