## Clipeador v1.3.0

### 🤬 Las groserías ahora cuentan (y mucho)
- Nueva lista de groserías y expresiones mexicanas con peso alto en el puntaje: los momentos donde explotas ahora sí salen en los clips.
- Whisper ahora escribe el slang tal cual ("no mames", "güey", "a la verga") en vez de suavizarlo.
- Corregido: las palabras clave ahora se buscan como palabras completas ("puta" ya no coincide dentro de "computadora") y sin importar acentos.
- Opción **Censurar groserías en el texto** en *Editar clip → Estilo* (p**a). Viene apagada; el audio nunca se modifica.

### 🎮 Ya no transcribe el audio del juego
- **Pistas de OBS:** si grabas tu micrófono en una pista aparte, elige "Pista de tu voz" y la app analiza solo tu voz. El clip final conserva el audio completo (juego + voz).
- **Ignorar audio del juego / ruido** (activado por defecto): descarta frases donde Whisper no está seguro de que hablaste tú: música, efectos, voces del juego y alucinaciones como "Subtítulos realizados por la comunidad de Amara.org".
- Detección de voz más estricta y sin "bucles" de texto repetido.
