#!/usr/bin/env python3
"""
Clipeador (version de terminal) - by QuttaDev

    python clipeador.py "https://www.youtube.com/watch?v=XXXX"
    python clipeador.py "https://kick.com/canal/videos/UUID" --clips 8 --duracion 40
    python clipeador.py "grabacion_obs.mp4" --formato horizontal

Para la version con ventanas usa:  python app.py
"""

import argparse
import sys
from pathlib import Path

from motor import (MODELOS_WHISPER, Cancelado, ErrorClipeador, Motor, Opciones,
                   carpeta_salida_default)


def main():
    p = argparse.ArgumentParser(description="Genera clips automaticos de un directo.")
    p.add_argument("fuente", help="Link de YouTube/Twitch/Kick o ruta de un video local")
    p.add_argument("--clips", type=int, default=5)
    p.add_argument("--duracion", type=int, default=45, help="Segundos por clip")
    p.add_argument("--modelo", default="small", choices=MODELOS_WHISPER)
    p.add_argument("--idioma", default="es")
    p.add_argument("--formato", default="camara", choices=["camara", "completo", "horizontal"],
                   help="camara = webcam arriba + juego (si detecta webcam)")
    p.add_argument("--sin-subtitulos", action="store_true")
    p.add_argument("--subs-rapidos", action="store_true",
                   help="No volver a transcribir los clips con el modelo grande")
    p.add_argument("--cpu", action="store_true", help="No usar la GPU aunque este activada")
    p.add_argument("--salida", default=str(carpeta_salida_default()))
    a = p.parse_args()

    opciones = Opciones(fuente=a.fuente, clips=a.clips, duracion=a.duracion,
                        modelo=a.modelo, idioma=a.idioma, formato=a.formato,
                        subtitulos=not a.sin_subtitulos,
                        subs_precisos=not a.subs_rapidos, usar_gpu=not a.cpu, carpeta_salida=Path(a.salida))
    try:
        carpeta = Motor(opciones).ejecutar()
    except ErrorClipeador as e:
        sys.exit(f"\nERROR: {e}")
    except (Cancelado, KeyboardInterrupt):
        sys.exit("\nCancelado.")
    print(f"\nClips en: {carpeta}")


if __name__ == "__main__":
    main()
