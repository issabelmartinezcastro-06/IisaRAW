"""Lo que IisaRAW recuerda al cerrarse. Se guarda aparte: tus carpetas de fotos no se tocan."""
import json
import os
from pathlib import Path

ARCHIVO = Path(os.environ.get("APPDATA") or Path.home()) / "IisaRAW" / "ajustes.json"


def leer():
    try:
        datos = json.loads(ARCHIVO.read_text(encoding="utf-8"))
        return datos if isinstance(datos, dict) else {}
    except (OSError, ValueError):
        return {}


def escribir(datos):
    try:
        ARCHIVO.parent.mkdir(parents=True, exist_ok=True)
        temporal = ARCHIVO.with_suffix(".tmp")
        temporal.write_text(json.dumps(datos), encoding="utf-8")
        os.replace(temporal, ARCHIVO)  # nunca deja el archivo a medias
    except OSError:
        pass
