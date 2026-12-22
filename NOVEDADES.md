## Clipeador v1.14.0

### ✨ Diseño nuevo: más simple, compacto y moderno
- Dos pantallas: **Crear** y **Mis clips**. Solo ves lo que necesitas en cada momento.
- Para empezar basta con **pegar el link y presionar Crear clips**. Lo avanzado está en *Más opciones*.
- El avance aparece abajo solo mientras trabaja, y al terminar te lleva a tus clips.
- Lista de clips más compacta: ahora lees **lo que dices** en cada uno.
- Interruptores, botones − / + y colores nuevos en tema claro y oscuro.
- Editor más limpio: herramientas con nombre bajo el icono y botón **Guardar** arriba.

### 📍 Pon tu marca donde quieras
- **Arrastra la marca de tu canal sobre el video.** Se pega al centro y no se sale del cuadro.

> Actualización **pequeña** (solo código).

## Clipeador v1.13.0

### 🎬 Nuevo editor con línea de tiempo
- El editor ahora **reproduce el clip** en grande y muestra tus cambios al instante, sin renderizar.
- **Línea de tiempo** con pistas de subtítulos, video, audio y música. Haz zoom con Ctrl + rueda.
- **Arrastra los subtítulos** para moverlos o cambiar su duración; se pegan solos a la línea roja y a sus vecinos.
- **Recorta con el mouse** desde las orillas moradas. Si alargas el clip, los subtítulos nuevos aparecen solos.
- **Dividir, eliminar y agregar texto** donde está la línea roja.
- **Deshacer y rehacer** (Ctrl+Z / Ctrl+Y) para subtítulos y recorte.
- **Arrastra el texto en el video** para subirlo o bajarlo.

### 👂 Corrige escuchando
- Clic en una frase para escucharla. Doble clic para corregirla: **se repite sola** mientras escribes.
- Velocidad 0.75x y 0.5x para entender mejor.

> Actualización **pequeña** (solo código).

## Clipeador v1.12.0

### 🎯 Subtítulos sincronizados y mejor escritos
- **Ya no se desfasan** cuando al directo le faltan pedacitos de audio (pasa en algunos VOD de Kick y Twitch).
- Nueva opción **Subtítulos precisos**: un modelo más grande vuelve a escuchar solo los clips elegidos y ajusta cada palabra a tu voz. La primera vez descarga ~1.6 GB.
- Tus **palabras clave** ahora ayudan a la IA en todo el directo; antes solo en los primeros 30 segundos.
- Una palabra ya no aparece antes de una pausa, y dos subtítulos ya no se enciman.
- Los directos que ya habías procesado se transcriben de nuevo una vez para corregir sus tiempos.

> Actualización **pequeña** (solo código).

## Clipeador v1.11.0

### 🗣️ Tus propias palabras clave
- Nuevo botón **Palabras clave** en *Inteligencia artificial*: agrega lo que tú dices cuando pasa algo bueno y elige su importancia (Baja, Media, Alta, Muy alta).
- **Restar**: para que no salgan clips de anuncios o saludos ("suscríbete", "código de descuento"…).
- **Paquetes listos**: gaming en inglés, España, Argentina, Minecraft, shooters/Fortnite y anuncios.
- Fácil de escribir: `*` = cualquier final (`hostia*`) y `|` = una u otra (`omg|oh my god`). Acentos y mayúsculas no importan.
- Opción para **no contar las groserías** (para contenido familiar).
- Tus palabras también ayudan a la IA a **escribir bien** nombres y términos del juego en las transcripciones nuevas.

## Clipeador v1.10.1

### 🐞 Correcciones
- **Volumen del reproductor**: ya no se dispara al máximo al cargar clips nuevos. Se vuelve a aplicar cada vez que cambia el video y **se recuerda** entre sesiones.
- El control de volumen ahora usa una **escala como la del oído** (logarítmica): a la mitad se escucha a la mitad.
- Al **eliminar un clip o un proyecto** se limpia la información de la última carga (registro, barra y estado).

## Clipeador v1.10.0

### 🔖 Marca tus mejores clips
- Cada tarjeta tiene un **marcador**: haz clic en él, usa el botón junto a *Publicar* o la tecla **M**. También hay menú con clic derecho (marcar todos, quitar marcas…).
- Al editar eliges a qué clips se aplican el estilo, la cámara y la marca: **Solo este clip**, **Este y los marcados** o **Todos**. Ya no se re-renderizan clips que no vas a subir.
- Subtítulos, recorte y música siempre son solo del clip que editas.
- El clip que editas queda marcado.
- **Volver a generar conserva los clips marcados** y solo reemplaza los demás.
- **Exportar** te deja elegir: solo los marcados o todos.

### 📺 Tu canal arriba del clip (opcional)
- Nueva pestaña **Marca** en el editor: plataforma (Kick, Twitch, YouTube, TikTok u otra), tu nombre y, si quieres, tu logo.
- Se escribe como se busca en cada plataforma: `kick.com/tu_canal`, `twitch.tv/tu_canal` o `@tu_canal`.
- Posición **arriba** o **entre la cámara y el juego**, con tamaño ajustable.
- Sin logo usa un ícono genérico de "en vivo" con el color de la plataforma. Para el logo oficial, el botón *Logo oficial* abre la página de marca de Twitch o YouTube.

> Actualización **pequeña** (solo código).

## Clipeador v1.9.0

### ✂️ Recortar el clip en el editor
- Nueva pestaña **Recorte**: mueve dónde empieza y termina el clip (acortar **o alargar**), con botones de ±1 s y ±5 s.
- Los **subtítulos se recalculan solos** con la transcripción, y el tramo nuevo se marca como usado para que *Generar más* no lo repita.

### 🎵 Música de fondo libre de derechos
- Nueva pestaña **Música**: busca canciones gratis para monetizar (Openverse: Jamendo, Freesound, Wikimedia) por estado de ánimo (épica, divertida, gaming, lo-fi…), escúchalas y agrégalas.
- Solo muestra licencias seguras: **CC0, dominio público y CC BY**. El **crédito del autor se agrega solo** a la descripción al publicar.
- También puedes usar canciones de la **Biblioteca de audio de YouTube** o tuyas (*Desde mi PC*).
- **La música baja sola cuando hablas** (ducking), volumen ajustable y *Escuchar cómo queda* antes de renderizar.
- En TikTok, el asistente sube la **versión sin música** (para que pongas un sonido de TikTok; obligatorio si la canción es de la biblioteca de YouTube).

### 📐 Exportación con la calidad que piden YouTube y TikTok
- H.264 High, 1080×1920, 30/60 fps según tu directo, 8-12 Mbps, GOP cerrado, color BT.709 y *faststart*.
- Audio AAC 48 kHz estéreo nivelado a **-14 LUFS** (el volumen de las plataformas: ni muy bajo ni saturado).
- Con NVIDIA activada se codifica con la **GPU (NVENC)**, mucho más rápido; si falla, vuelve solo al modo normal.

> Actualización **pequeña** (solo código).

## Clipeador v1.8.0

### 📤 Asistente de publicación (YouTube Shorts y TikTok)
- Nuevo botón **Publicar** junto a *Editar clip*.
- **Títulos sugeridos** a partir de la frase con más emoción de tu clip. Con *Otra idea* ves más opciones.
- **Hashtags inteligentes:** detecta el juego (Minecraft, Fortnite, GTA…) y el tipo de momento (humor, tutorial, servidores) y arma una mezcla que funciona: juego + nicho + tema + alcance (#parati) + regional (#mexico) + **tu propio hashtag**.
- Respeta las reglas de cada red: en YouTube, pocos hashtags y título de máximo 100 caracteres.
- **Censura automática de groserías en el título de YouTube** (recomendado para monetizar). En TikTok es opcional.
- **Publica en 4 pasos:** abrir la página oficial → **arrastrar el video** directo al navegador → copiar título/texto → marcar como publicado.
- Lleva el control de qué clip ya subiste a cada red.
- Botón **Ver tendencias de hoy en TikTok** (TikTok Creative Center).
- Tu hashtag y tu "pie" de descripción (tus redes) se guardan para todos los videos.

> Esta actualización es **completa** (una sola vez): ajusté el motor para que los archivos nuevos de la app viajen siempre en las actualizaciones pequeñas.
