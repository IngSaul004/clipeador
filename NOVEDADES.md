## Clipeador v1.7.0

### ⚡ Actualizaciones mucho más ligeras
- A partir de esta versión, las actualizaciones normales **solo descargan los cambios: unos 3 MB** en lugar de toda la app (~160-240 MB).
- La app quedó dividida en dos partes:
  - **Motor** (Python, Qt, Whisper, OpenCV…): pesado y casi nunca cambia.
  - **Código** (la app en sí + el descargador yt-dlp): ligero y se actualiza seguido.
- Solo cuando cambie el motor se descargará el paquete completo, y la app te dirá el tamaño antes de bajarlo.
- **El descargador de YouTube/Twitch/Kick (yt-dlp) ahora se actualiza con la app**: los arreglos cuando esos sitios cambian llegan en una descarga pequeña.
- **Red de seguridad:** si una actualización fallara al abrir, la app vuelve sola a la versión anterior.

> Esta actualización todavía es completa (es la que trae el sistema nuevo). Las siguientes ya serán pequeñas.
