"""
AYUDA - by QuttaDev

TODOS los textos de ayuda de la app viven aqui. Las burbujas (?), las
descripciones bajo cada opcion, la guia y la bienvenida leen de este archivo.
Si cambias una explicacion, se actualiza en todos lados a la vez.

Formato: cada opcion tiene
    titulo  -> nombre corto
    corto   -> una linea (tooltip al pasar el mouse)
    largo   -> explicacion completa (burbuja al hacer clic en ?). Admite <b>, <br>, <i>.
"""

OPCIONES = {
    "entrada": {
        "titulo": "Link o archivo del directo",
        "corto": "Pega el link de tu directo o abre un video de tu computadora.",
        "largo": "Puedes usar:<br>"
                 "• Un link de <b>YouTube</b>, <b>Twitch</b> o <b>Kick</b> de un directo ya terminado.<br>"
                 "• Un video de tu computadora, como tu <b>grabación de OBS</b>.<br><br>"
                 "<b>Recomendado:</b> la grabación de OBS. Tiene la mejor calidad, no hay que "
                 "descargarla y, si separas tu micrófono en otra pista, la app solo escucha tu voz.",
    },
    "cantidad": {
        "titulo": "Cantidad de clips",
        "corto": "Cuántos clips quieres sacar del directo.",
        "largo": "La app busca los <b>mejores momentos</b> y te da esta cantidad, del más "
                 "interesante al menos interesante.<br><br>"
                 "<b>Consejo:</b> pide unos cuantos de más (por ejemplo 8) y luego borra los que "
                 "no te gusten. Es más rápido que volver a generar.",
    },
    "duracion": {
        "titulo": "Duración de cada clip",
        "corto": "Cuántos segundos dura cada clip.",
        "largo": "La app ajusta un poco el inicio y el final para <b>no cortar a media frase</b>, "
                 "así que puede variar unos segundos.<br><br>"
                 "• <b>20-35 s</b>: ideal para TikTok y Shorts (la gente los ve completos).<br>"
                 "• <b>45-60 s</b>: para momentos que necesitan contexto.<br>"
                 "• Más de 60 s: YouTube ya no lo cuenta como Short.",
    },
    "formato": {
        "titulo": "Formato del clip",
        "corto": "Cómo se acomoda el video: vertical para Shorts/TikTok u horizontal.",
        "largo": "• <b>Cámara arriba + juego</b>: busca tu webcam en el directo, la pone arriba "
                 "y el juego abajo. Es el formato más popular en TikTok.<br>"
                 "• <b>Juego completo</b>: todo el video centrado con un fondo difuminado.<br>"
                 "• <b>Horizontal</b>: tal cual, para YouTube normal o recopilaciones.<br><br>"
                 "Si la cámara no queda bien, la corriges en <b>Editar → Cámara</b>.",
    },
    "subtitulos": {
        "titulo": "Subtítulos automáticos",
        "corto": "Pone lo que dices como texto en el video.",
        "largo": "Los subtítulos aumentan mucho la retención: <b>la mayoría ve los Shorts sin "
                 "sonido</b>.<br><br>Salen en frases cortas, sincronizadas palabra por palabra. "
                 "Puedes editar el texto, la fuente y los colores en <b>Editar</b>.",
    },
    "modelo": {
        "titulo": "Modelo de IA (Whisper)",
        "corto": "La IA que escucha y escribe lo que dices. Más grande = más preciso pero más lento.",
        "largo": "Whisper es la inteligencia artificial que convierte tu voz en texto. De lo que "
                 "entiende depende <b>qué momentos elige</b> y qué dicen los subtítulos.<br><br>"
                 "La primera vez que usas un modelo se descarga (de 75 MB a 3 GB) y se queda "
                 "guardado.",
    },
    "idioma": {
        "titulo": "Idioma del directo",
        "corto": "En qué idioma hablas en el directo.",
        "largo": "Decirle el idioma a Whisper lo hace más preciso y rápido. Las palabras clave "
                 "y groserías están pensadas para <b>español de México</b>.",
    },
    "gpu": {
        "titulo": "Aceleración por GPU",
        "corto": "Usa tu tarjeta NVIDIA para transcribir mucho más rápido.",
        "largo": "Sin GPU, Whisper usa el procesador: funciona, pero un directo largo puede "
                 "tardar bastante.<br><br>Con una tarjeta <b>NVIDIA</b> es varias veces más "
                 "rápido. La primera vez hay que darle a <b>Activar GPU</b>: descarga ~1.3 GB de "
                 "librerías oficiales de NVIDIA, solo una vez.<br><br>Desmarca <b>Usar</b> si "
                 "quieres dejar la tarjeta libre (por ejemplo, mientras juegas).",
    },
    "subs_precisos": {
        "titulo": "Subtítulos precisos",
        "corto": "Vuelve a escuchar solo los clips elegidos con un modelo más grande.",
        "largo": "El modelo que elegiste arriba escucha <b>todo el directo</b> para encontrar los "
                 "momentos. Después, un modelo más grande (large-v3-turbo) vuelve a escuchar "
                 "<b>solo los clips</b>, escribe mejor lo que dices y ajusta cada palabra a tu "
                 "voz.<br><br>La primera vez descarga ~1.6 GB. Tarda más si no usas GPU.",
    },
    "filtrar": {
        "titulo": "Ignorar audio del juego y ruido",
        "corto": "Descarta frases que probablemente no dijiste tú.",
        "largo": "Whisper a veces escribe cosas que oye del juego, de la música o hasta inventa "
                 "frases cuando hay ruido (por ejemplo <i>\"Subtítulos realizados por la "
                 "comunidad de Amara.org\"</i>).<br><br>Esta opción descarta las frases en las que "
                 "Whisper no está seguro. <b>Déjala activada.</b><br><br>Si un personaje del juego "
                 "habla muy claro, puede colarse: para eso la solución es separar tu micrófono "
                 "en OBS (ve la guía).",
    },
    "musica": {
        "titulo": "Ignorar música",
        "corto": "No hace clips donde suena una canción (intros, outros, espera).",
        "largo": "La app reconoce cuándo suena música: una canción es un sonido continuo, "
                 "mientras que la voz tiene pequeñas pausas entre sílabas.<br><br>Así evita los "
                 "clips de tu intro o de la canción de despedida.<br><br>Si juegas algo con "
                 "música muy fuerte y la app ignora partes donde sí hablas, desactívala.",
    },
    "saltar": {
        "titulo": "Ignorar primeros / últimos minutos",
        "corto": "Partes del inicio o final del directo que no quieres revisar.",
        "largo": "Útil para la pantalla de <b>\"empezamos pronto\"</b>, el saludo inicial o "
                 "la despedida.<br><br>Ejemplo: si tu directo siempre empieza con 5 minutos de "
                 "espera, pon <b>5</b> en <i>Primeros minutos</i>.",
    },
    "pista": {
        "titulo": "Pista de tu voz",
        "corto": "Qué pista de audio tiene SOLO tu micrófono.",
        "largo": "Aparece cuando el video tiene <b>varias pistas de audio</b> (OBS puede grabar "
                 "hasta 6).<br><br>Si grabas tu micrófono aparte, elige esa pista: la app "
                 "analizará <b>solo tu voz</b>, sin el juego. El clip final conserva el audio "
                 "completo de la pista 1.<br><br>Cómo configurarlo: <b>Ayuda → Separar tu voz (OBS)</b>.",
    },
    "salida": {
        "titulo": "Carpeta de clips",
        "corto": "Dónde se guardan tus clips.",
        "largo": "Cada vez que generas clips se crea una carpeta nueva aquí, con la fecha y el "
                 "título del directo. Adentro están los videos, sus miniaturas y un "
                 "<b>reporte.json</b> con el porqué de cada clip.",
    },
    "puntaje": {
        "titulo": "Puntaje",
        "corto": "Qué tan buen momento es, según la app.",
        "largo": "La app califica cada segundo del directo sumando:<br>"
                 "• <b>Lo que dices</b>: palabras de emoción, risas, groserías...<br>"
                 "• <b>Tu volumen</b>: cuando gritas o te ríes fuerte.<br>"
                 "• <b>El chat</b>: cuando la gente escribe mucho (solo YouTube).<br><br>"
                 "Los clips con más puntaje suelen ser los mejores, pero tú decides.",
    },
    "editar": {
        "titulo": "Editar clip",
        "corto": "Cambia subtítulos, estilo, cámara, recorte, música y la marca de tu canal.",
        "largo": "Abre el editor del clip seleccionado. Ahí puedes:<br>"
                 "• Corregir el texto o los tiempos de los subtítulos.<br>"
                 "• Cambiar la fuente, el tamaño, los colores y la posición.<br>"
                 "• Marcar dónde está tu webcam si no se detectó bien.<br>"
                 "• Recortar el clip, ponerle música y tu canal arriba.<br><br>"
                 "Abajo eliges si el estilo se aplica <b>solo a este clip</b>, a los "
                 "<b>marcados</b> o a <b>todos</b>.",
    },
    "generar_mas": {
        "titulo": "Sacar más clips / Cambiar por otros",
        "corto": "Saca clips nuevos del mismo directo, sin repetir momentos.",
        "largo": "La app recuerda qué partes del directo ya se usaron en clips, <b>incluidos los "
                 "que borraste</b>, y nunca las vuelve a usar.<br><br>"
                 "• <b>Sacar más clips</b>: conserva tus clips y agrega otros nuevos.<br>"
                 "• <b>Cambiar por otros clips</b> (menú ···): borra los clips actuales y saca otros distintos. "
                 "Los clips <b>marcados</b> (el marcador de la tarjeta) <b>se conservan</b>.<br><br>"
                 "Usa las opciones de la izquierda (cantidad, duración...). Es rápido porque "
                 "reutiliza la descarga y la transcripción.",
    },
    "notificaciones": {
        "titulo": "Notificaciones",
        "corto": "Te avisa cuando tus clips estén listos.",
        "largo": "Mientras la app trabaja puedes hacer otra cosa: cuando terminen tus clips (o "
                 "si algo falla) te llega un aviso de Windows. Haz clic en él para volver a "
                 "Clipeador.<br><br>Solo avisa si estás en <b>otra ventana</b>; si estás viendo "
                 "la app no hace falta.<br><br>¿No te llegan? Revisa en Windows: <b>Configuración → "
                 "Sistema → Notificaciones</b>, que estén activadas y que el modo "
                 "<b>No molestar</b> esté apagado.",
    },
    "publicar": {
        "titulo": "Publicar en YouTube y TikTok",
        "corto": "Prepara título, texto y hashtags, y te guía para subir el clip.",
        "largo": "La app no sube los videos sola porque YouTube y TikTok exigen auditar las "
                 "apps que suben videos; sin eso, los videos quedan <b>privados</b>. Así, "
                 "en cambio, tus videos salen <b>públicos y monetizables</b>:<br><br>"
                 "1. <b>Abrir</b> la página oficial de subida.<br>"
                 "2. <b>Arrastrar</b> el video desde aquí hasta la página.<br>"
                 "3. <b>Copiar</b> el título y el texto (ya con hashtags) y pegarlos.<br>"
                 "4. <b>Marcar como publicado</b> para llevar el control.",
    },
    "pub_titulo": {
        "titulo": "Título",
        "corto": "Lo primero que ve la gente: que enganche.",
        "largo": "Sale de la frase con más emoción de tu clip. Usa <b>Otra idea</b> para ver "
                 "otras opciones.<br><br>• Corto y directo: se lee en el feed en 1 segundo.<br>"
                 "• En YouTube el límite es de 100 caracteres.<br>"
                 "• Las groserías en el título <b>limitan los anuncios</b> en YouTube: por eso "
                 "la censura viene activada ahí.",
    },
    "pub_descripcion": {
        "titulo": "Descripción",
        "corto": "Texto debajo del video en YouTube.",
        "largo": "Una o dos frases de lo que pasa, tu <b>pie</b> (tus redes) y los hashtags al "
                 "final. El pie se guarda y se pone en todos tus videos.",
    },
    "pub_hashtags": {
        "titulo": "Hashtags",
        "corto": "Pocos y relevantes: ayudan a que el video llegue a quien le interesa.",
        "largo": "La app mezcla: el <b>juego</b> (#minecraft), el <b>tipo de momento</b> "
                 "(#humor, #tutorial), uno de <b>alcance</b> (#parati), uno <b>regional</b> "
                 "(#mexico) y <b>tu hashtag</b>.<br><br>"
                 "• <b>YouTube:</b> solo muestra 3 junto al título; más de 60 hace que ignore todos.<br>"
                 "• <b>TikTok:</b> con 3 a 5 basta.<br>"
                 "• <b>No uses tendencias que no tengan que ver</b> con tu video: el algoritmo lo "
                 "nota y te muestra a menos gente.<br><br>"
                 "Clic en un hashtag para ponerlo o quitarlo. Para ver lo que está en tendencia "
                 "hoy, usa <b>Ver tendencias de hoy en TikTok</b>.",
    },
    "pub_propio": {
        "titulo": "Tu hashtag",
        "corto": "Un hashtag tuyo (de tu canal) que va en todos tus videos.",
        "largo": "Por ejemplo <b>#saulplay</b>. Con el tiempo, la gente que lo toque verá todos "
                 "tus clips juntos. Se guarda para la próxima vez.",
    },
    # --- editor ---
    "ed_subtitulos": {
        "titulo": "Subtítulos",
        "corto": "Corrige lo que dice cada subtítulo y cuándo aparece.",
        "largo": "Cada fila es un subtítulo, y también es un bloque en la línea de tiempo.<br>"
                 "• <b>Clic</b>: escuchas esa frase. <b>Doble clic</b>: la corriges y se repite "
                 "mientras escribes.<br>"
                 "• <b>Arrastra un bloque</b> para moverlo, o sus orillas para que dure más o "
                 "menos.<br>"
                 "• <b>Arrastra el texto en el video</b> para subirlo o bajarlo.<br>"
                 "• <b>Volver a dividir</b>: rehace todos los subtítulos con N palabras cada uno "
                 "(borra tus cambios de texto; puedes deshacerlo).<br><br>"
                 "<b>Teclas</b>: Espacio = reproducir · S = dividir · T = texto nuevo · "
                 "Supr = eliminar · Ctrl+Z / Ctrl+Y = deshacer / rehacer · Ctrl+R = repetir frase · "
                 "Ctrl + rueda = acercar.",
    },
    "ed_estilo": {
        "titulo": "Estilo",
        "corto": "Cómo se ven los subtítulos.",
        "largo": "• Las fuentes con <b>estrella</b> vienen con la app y siempre funcionan.<br>"
                 "• Un <b>borde grueso</b> hace que el texto se lea sobre cualquier fondo.<br>"
                 "• <b>Posición vertical</b>: en formato cámara + juego, ponlo un poco abajo "
                 "de la cámara para no taparte la cara.<br>"
                 "• <b>Censurar</b>: cambia \"puta\" por \"p**a\" solo en el texto; el audio no se toca.",
    },
    "ed_camara": {
        "titulo": "Cámara",
        "corto": "Dónde está tu webcam en el directo.",
        "largo": "Dibuja un recuadro sobre tu webcam arrastrando el mouse. Arrastra <b>dentro</b> "
                 "del recuadro para moverlo y usa la <b>esquina inferior derecha</b> para cambiar "
                 "su tamaño.<br><br>Incluye toda tu cámara pero nada del juego, así no se "
                 "repite el juego arriba y abajo.",
    },
    "palabras_clave": {
        "titulo": "Palabras clave",
        "corto": "Agrega las palabras que TÚ dices cuando pasa algo bueno.",
        "largo": "La IA da más puntos a los momentos donde dices ciertas palabras. La app trae "
                 "las del español de México (\"no manches\", \"lo logré\", groserías...), pero "
                 "cada quien habla distinto.<br><br>"
                 "• <b>Agrega tus frases</b>: tus muletillas, el nombre de tu comunidad, la "
                 "jerga de tu juego.<br>"
                 "• <b>Importancia</b>: Baja, Media, Alta, Muy alta. <b>Restar</b> sirve para lo "
                 "que NO quieres en clips (anuncios, saludos).<br>"
                 "• <b>Paquetes</b>: inglés, España, Argentina, Minecraft, shooters...<br>"
                 "• Usa <b>*</b> para cualquier final (<i>hostia*</i>) y <b>|</b> para "
                 "alternativas (<i>omg|oh my god</i>).<br><br>"
                 "Bonus: las palabras también le enseñan a la IA cómo se escriben (nombres, "
                 "términos del juego) en las transcripciones nuevas.",
    },
    "ed_aplicar": {
        "titulo": "¿A qué clips se aplican los cambios?",
        "corto": "Elige si el estilo va solo a este clip, a los marcados o a todos.",
        "largo": "Lo que <b>se puede copiar</b> a otros clips: estilo de letra, cámara y marca "
                 "del canal.<br>Lo que es <b>siempre solo de este clip</b>: subtítulos, recorte "
                 "y música.<br><br>"
                 "• <b>Solo este clip</b>: los demás quedan igual.<br>"
                 "• <b>Este y los marcados</b>: marca tus mejores clips con el marcador "
                 "<b>(clic en la tarjeta, botón junto a Publicar o tecla M)</b> y el estilo se "
                 "aplica solo a ellos. Así no gastas tiempo renderizando clips que no vas a "
                 "subir.<br>"
                 "• <b>Todos</b>: también será el estilo de los clips que generes después en "
                 "este proyecto.<br><br>Al guardar, el clip que editaste queda marcado.",
    },
    "ed_marca": {
        "titulo": "Marca del canal",
        "corto": "Pon tu nombre (y logo) arriba del clip para que te encuentren en vivo.",
        "largo": "Es lo que hacen muchos streamers: quien ve el clip en TikTok o Shorts sabe "
                 "<b>dónde verte en directo</b>.<br><br>"
                 "• <b>Plataforma</b>: da el color y escribe la dirección (kick.com/…, "
                 "twitch.tv/…, @…).<br>"
                 "• <b>Logo</b>: sin logo se usa un ícono genérico de “en vivo”. Si quieres el "
                 "<b>logo oficial</b>, descárgalo de la página de marca de la plataforma y "
                 "elígelo aquí (cada plataforma tiene sus reglas: no lo deformes ni le cambies "
                 "los colores). También puedes poner <b>tu propio logo</b>.<br>"
                 "• <b>Posición</b>: <i>Arriba</i> o <i>entre la cámara y el juego</i>.<br><br>"
                 "Tu marca se guarda una sola vez y sirve para todos los clips. Para que salga "
                 "en los proyectos nuevos, usa <b>Usar este estilo para los próximos proyectos</b> (pestaña Estilo).",
    },
    "ed_recorte": {
        "titulo": "Recortar el clip",
        "corto": "Mueve dónde empieza y dónde termina el clip.",
        "largo": "• Lo más fácil: arrastra las <b>orillas moradas</b> de la línea de tiempo, o usa "
                 "<b>Empezar aquí</b> / <b>Terminar aquí</b>.<br>"
                 "• <b>Empieza</b> / <b>Termina</b>: segundos del directo original. Puedes "
                 "<b>acortar</b> el clip o <b>alargarlo</b> (por ejemplo, para incluir el remate "
                 "de un chiste).<br>"
                 "• Los subtítulos se recalculan solos con lo que ya transcribió la IA.<br>"
                 "• Mínimo 3 s. Para Shorts y TikTok lo ideal son <b>20-35 s</b>; YouTube Shorts "
                 "acepta hasta 3 minutos.<br>"
                 "• El tramo nuevo se marca como usado, así \"Sacar más clips\" no lo repite.",
    },
    "ed_musica": {
        "titulo": "Música de fondo",
        "corto": "Agrega una canción libre de derechos debajo de tu voz.",
        "largo": "• <b>Buscar música libre</b>: canciones con licencia Creative Commons que se "
                 "pueden usar gratis (la app agrega el crédito al publicar).<br>"
                 "• <b>Biblioteca de YouTube</b>: descarga ahí la canción y luego elígela con "
                 "<b>Desde mi PC</b>. Solo vale para <b>YouTube</b>.<br>"
                 "• <b>Volumen</b>: 10-20 % es lo normal; la música no debe tapar tu voz.<br>"
                 "• <b>Bajar cuando hablas</b> (ducking): la música baja sola mientras hablas.<br>"
                 "• <b>Escuchar prueba</b>: oye 10 s de la mezcla antes de guardar.",
    },
    "musica_licencias": {
        "titulo": "¿Puedo usar esta música?",
        "corto": "Solo se muestran canciones que puedes usar en YouTube y TikTok.",
        "largo": "La búsqueda usa <b>Openverse</b> y solo muestra 3 licencias seguras:<br>"
                 "• <b>CC0</b> y <b>Dominio público</b>: úsala como quieras.<br>"
                 "• <b>CC BY</b>: gratis, pero <b>debes dar crédito</b> al autor. La app lo "
                 "agrega solo en la descripción al publicar.<br><br>"
                 "Se ocultan las licencias <b>NC</b> (no comercial: tu canal monetizado lo es), "
                 "<b>ND</b> y <b>SA</b>.<br><br>Aun así, revisa la página de la canción: si "
                 "algo no cuadra, elige otra. En TikTok, lo mejor para el alcance es usar "
                 "un <b>sonido de TikTok</b> desde la app.",
    },
}

# Descripcion que aparece DEBAJO del combo segun lo que este elegido
MODELOS = {
    "tiny": "El más rápido, pero se equivoca seguido. Solo para pruebas.",
    "base": "Rápido y poco preciso. Para PCs lentas sin GPU.",
    "small": "Equilibrado. Recomendado si no tienes GPU NVIDIA.",
    "medium": "Preciso pero lento sin GPU.",
    "large-v3-turbo": "Muy preciso y rápido con GPU. El mejor si activaste tu NVIDIA.",
    "large-v3": "El más preciso y el más lento. Solo con una GPU potente.",
}
FORMATOS = {
    "camara": "Tu webcam arriba y el juego abajo. Si no encuentra tu cámara, usa el juego completo.",
    "completo": "Todo el video centrado, con el mismo video difuminado de fondo.",
    "horizontal": "Sin cambios: 16:9 como el directo original.",
}

# Pasos que se ven mientras se generan los clips (porcentaje donde empieza cada uno)
PASOS = [
    (0, "Descargar", "download"),
    (15, "Audio", "volume-2"),
    (21, "Transcribir", "mic"),
    (76, "Buscar momentos", "wand"),
    (78, "Crear clips", "scissors"),
]

# Bienvenida: (icono, titulo, texto)
BIENVENIDA = [
    ("sparkles", "Bienvenido a Clipeador",
     "Clipeador ve tus directos por ti y encuentra los <b>mejores momentos</b>: cuando te "
     "ríes, gritas, explotas o el chat se vuelve loco.<br><br>Después los convierte en clips "
     "<b>verticales con subtítulos</b>, listos para TikTok y YouTube Shorts."),
    ("link", "1. Pega tu directo",
     "Copia el link de tu directo de <b>YouTube, Twitch o Kick</b> y pégalo en la "
     "pantalla <b>Crear</b>. También puedes abrir tu <b>grabación de OBS</b>.<br><br>"
     "Las opciones que ves ya vienen listas: puedes dejarlas así. Si quieres ajustar más, "
     "abre <b>Más opciones</b>."),
    ("sparkles", "2. Genera los clips",
     "Presiona <b>Crear clips</b> y deja que trabaje. Verás cada paso: descargar, escuchar "
     "tu voz, buscar momentos y crear los clips.<br><br>La primera vez tarda más porque "
     "descarga la IA. Si tienes tarjeta <b>NVIDIA</b>, actívala para que sea mucho más rápido."),
    ("pencil", "3. Revisa y edita",
     "Tus clips aparecen en <b>Mis clips</b>. Haz clic en uno para verlo.<br><br>"
     "Con <b>Editar</b> cambias los subtítulos, la fuente, los colores o el recuadro de tu "
     "cámara. En el menú <b>···</b> puedes guardarlo donde quieras.<br><br>"
     "La guía completa está siempre en el botón <b>?</b> de arriba."),
]

# Guia completa: (icono, titulo, contenido en HTML sencillo)
GUIA = [
    ("lightbulb", "Cómo funciona", """
<p>Clipeador hace en minutos lo que a ti te tomaría horas de ver el directo:</p>
<ol>
<li><b>Descarga</b> el video (o usa tu archivo de OBS).</li>
<li><b>Escucha</b> el audio con Whisper, una IA que escribe todo lo que dices.</li>
<li><b>Califica</b> cada segundo: tus palabras (emoción, risas, groserías), tu volumen y la actividad del chat.</li>
<li><b>Elige</b> los momentos con más puntaje, sin cortar frases a la mitad.</li>
<li><b>Crea</b> los clips: vertical, cámara arriba, subtítulos.</li>
</ol>
<p>Siempre revisa los clips antes de subirlos: la app propone, <b>tú decides</b>.</p>
"""),
    ("mic", "Separar tu voz (OBS)", """
<p>Si tu voz y el juego van mezclados, la app puede confundir lo que dice el juego con lo que
dices tú. La solución definitiva es grabar tu micrófono en <b>otra pista</b>:</p>
<ol>
<li>OBS → <b>Ajustes → Salida</b> → modo <b>Avanzado</b> → pestaña <b>Grabación</b> → marca las pistas <b>1 y 2</b>.</li>
<li>En el mezclador: engrane → <b>Propiedades de audio avanzadas</b>:<br>
&nbsp;&nbsp;• <b>Micrófono</b>: pistas 1 y 2<br>
&nbsp;&nbsp;• <b>Audio del escritorio / juego</b>: solo pista 1</li>
<li>Graba como siempre. En Clipeador, abre la grabación y en <b>Pista de tu voz</b> elige la 2.</li>
</ol>
<p>Tu directo no cambia (OBS transmite la pista 1).</p>
"""),
    ("zap", "Usar tu tarjeta NVIDIA", """
<p>Con una tarjeta NVIDIA la transcripción es <b>varias veces más rápida</b>.</p>
<ol>
<li>Actualiza tu driver de NVIDIA (versión <b>570 o más nueva</b>; las RTX 50 lo necesitan).</li>
<li>En <b>Inteligencia artificial</b>, presiona <b>Activar GPU</b>. Descarga ~1.3 GB una sola vez.</li>
<li>Cambia el modelo a <b>large-v3-turbo</b>: mucho más preciso y sigue siendo rápido.</li>
</ol>
<p>Si algo falla, la app usa el procesador automáticamente y el registro dice por qué.</p>
"""),
    ("volume-2", "Música, intros y groserías", """
<p><b>Música:</b> la app detecta cuándo suena una canción y no hace clips ahí. Para tu pantalla de
espera usa también <b>Ignorar primeros minutos</b>.</p>
<p><b>Groserías:</b> cuentan como momentos fuertes. Según las reglas de YouTube, decirlas en el
video ya no quita monetización, pero:</p>
<ul>
<li>En el <b>título o la miniatura</b> sí la limitan.</li>
<li>Un clip donde <b>casi todas las frases</b> tienen groserías tampoco es buena idea.</li>
</ul>
<p>Si lo necesitas, en el editor puedes <b>censurar</b> el texto (el audio no cambia).</p>
"""),
    ("star", "Consejos para tus Shorts", """
<ul>
<li><b>Los primeros 2 segundos</b> deciden si la gente se queda: elige clips que empiecen con acción.</li>
<li><b>20-35 segundos</b> es la duración que más se ve completa.</li>
<li>Usa el texto de <b>"Lo que dices en el clip"</b> como base para el título.</li>
<li>Mejor <b>3 clips buenos</b> por directo que 15 regulares.</li>
<li>Agrega algo tuyo (un título en pantalla, un comentario) para que no sea solo un recorte.</li>
</ul>
"""),
    ("musica", "Música y derechos de autor", """
<p>Una canción con derechos puede quitarte la <b>monetización</b> o bloquear el video. Reglas simples:</p>
<ul>
<li><b>Buscar música libre</b> (en el editor, pestaña Música) solo muestra CC0, dominio público y CC BY.
Con CC BY la app pone el crédito en la descripción: <b>no lo borres</b>.</li>
<li><b>Biblioteca de audio de YouTube</b>: gratis, pero <b>solo para YouTube</b>. Por eso en TikTok la app
sube la versión <b>sin música</b>.</li>
<li><b>En TikTok</b> agrega un sonido desde la propia app: además de ser legal, ayuda al alcance.</li>
<li>Nunca uses canciones comerciales (Spotify, radio): Content ID las detecta.</li>
</ul>
"""),
    ("film", "Calidad de exportación", """
<p>Los clips se exportan con lo que <b>YouTube y TikTok recomiendan</b>, para que no los recompriman de más:</p>
<ul>
<li>1080×1920, H.264 High, 30 o 60 fps (según tu directo), 8-12 Mbps.</li>
<li>Audio AAC 48 kHz estéreo, nivelado a <b>-14 LUFS</b> (el volumen que usan las plataformas).</li>
<li>Archivo listo para empezar a reproducirse mientras sube (<i>faststart</i>).</li>
</ul>
<p>Con tarjeta NVIDIA activada, el video se codifica con la GPU (NVENC) y tarda mucho menos.</p>
"""),
]
