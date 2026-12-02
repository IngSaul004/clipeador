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
4. Corta los mejores momentos en **vertical 9:16 con subtítulos**, listos para Shorts y TikTok.
5. Te los muestra en una galería con reproductor para revisarlos, guardarlos o borrarlos.

## Descargar

Ve a **[Releases](../../releases)** y elige una opción:

| Archivo | Para qué |
|---|---|
| `Clipeador-QuttaDev-Instalador-vX.exe` | Se instala como cualquier programa, con acceso directo en el escritorio |
| `Clipeador-QuttaDev-Portable-vX.zip` | Descomprimes y usas. No instala nada, sirve en una USB |

> La primera vez que generes clips se descarga el modelo de IA (~500 MB con `small`). Después ya no.

## Cómo funciona por dentro

```
motor.py       → toda la lógica (descargar, transcribir, puntuar, cortar). No sabe de ventanas.
app.py         → la app de escritorio (PySide6). Le pide el trabajo al motor en otro hilo.
clipeador.py   → la misma lógica, pero desde la terminal.
```

Separar la **lógica** de la **interfaz** permite usar el mismo motor desde la app, la terminal
o lo que venga después (un bot, un servicio en un servidor...) sin copiar código.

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
python -m pip install -r requirements.txt
winget install ffmpeg          # solo para desarrollo; la app empaquetada ya lo trae

python app.py                  # la app
python clipeador.py "LINK"     # la terminal
```

### Crear el .exe

No necesitas hacerlo a mano: **GitHub Actions** lo construye en Windows en cada push a `main`
(se descarga desde la pestaña *Actions*). Para publicar una versión:

```bash
git tag v1.0.0
git push origin v1.0.0         # crea el Release con el instalador y el portable
```

Para compilar localmente: `pip install pyinstaller` y luego `pyinstaller clipeador.spec`.

---

<p align="center">Hecho con 💜 por <b>QuttaDev</b></p>
