"""Motor de revelado: abre un CR2, aplica los ajustes y guarda JPG o TIFF.

El CR2 original nunca se modifica.
"""
import io
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import rawpy
from PIL import Image, ImageCms, ImageFilter, ImageOps

PERFIL_SRGB = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
LUMA = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)


@dataclass
class Ajustes:
    brillo: int = 0      # -100..100 (equivale a -2..+2 pasos de luz)
    luces: int = 0       # -100..100
    sombras: int = 0     # -100..100
    contraste: int = 0   # -100..100
    saturacion: int = 0  # -100..100
    calidez: int = 0     # -100..100
    nitidez: int = 20    # 0..100


@dataclass
class Foto:
    pixeles: np.ndarray  # RAW revelado, 16 bits
    curva: np.ndarray    # (3, 4096): iguala el RAW al color y brillo de la camara


def abrir(ruta, previa=False):
    with rawpy.imread(str(ruta)) as raw:
        pixeles = raw.postprocess(
            use_camera_wb=True,
            no_auto_bright=True,
            output_bps=16,
            gamma=(2.4, 12.92),
            half_size=previa,
        )
        miniatura = raw.extract_thumb()
    if previa:
        paso = max(1, max(pixeles.shape[:2]) // 1400)
        pixeles = pixeles[::paso, ::paso].copy()
    return Foto(pixeles, _curva_camara(pixeles, miniatura))


def _curva_camara(pixeles, miniatura):
    """Compara el RAW con el JPG que lleva dentro y calcula como acercarlos."""
    x = np.linspace(0, 1, 4096, dtype=np.float32)
    if miniatura.format != rawpy.ThumbFormat.JPEG:
        return np.stack([x, x, x])
    jpg = Image.open(io.BytesIO(miniatura.data)).convert("RGB")
    jpg.thumbnail((600, 600))
    jpg = np.asarray(jpg, dtype=np.float32) / 255
    paso = max(1, max(pixeles.shape[:2]) // 600)
    raw = pixeles[::paso, ::paso].astype(np.float32) / 65535
    q = np.linspace(0.002, 0.995, 200)
    curvas = []
    for c in range(3):
        origen = np.concatenate([[0], np.quantile(raw[..., c], q), [1]])
        destino = np.concatenate([[0], np.quantile(jpg[..., c], q), [1]])
        curvas.append(np.interp(x, np.maximum.accumulate(origen), destino))
    return np.stack(curvas).astype(np.float32)


def _a_lineal(v):
    return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)


def _a_srgb(v):
    return np.where(v <= 0.0031308, v * 12.92, 1.055 * np.power(v, 1 / 2.4) - 0.055)


def _tablas(curva, a):
    """Una tabla de 65536 valores por canal con todos los ajustes de luz."""
    x = np.linspace(0, 1, 65536, dtype=np.float32)
    # Bajar luces actua antes de la curva de camara, para recuperar detalle del RAW
    if a.luces < 0:
        x = x * (1 + (a.luces / 100) * 0.35 * x * x)
    base = np.linspace(0, 1, curva.shape[1])
    calidez = (1 + a.calidez / 600, 1.0, 1 - a.calidez / 600)
    tablas = []
    for c in range(3):
        y = np.interp(x, base, curva[c])
        lineal = _a_lineal(y) * calidez[c] * 2 ** (a.brillo / 50)
        if a.brillo > 0:
            # Rodilla suave para que al aclarar no se quemen las zonas claras
            exceso = np.maximum(lineal - 0.8, 0)
            lineal = np.where(lineal > 0.8, 0.8 + 0.2 * (1 - np.exp(-exceso / 0.2)), lineal)
        y = _a_srgb(np.clip(lineal, 0, 1))
        y = y + (a.sombras / 100) * 0.9 * y * (1 - y) ** 2
        y = y + (a.luces / 100) * 0.9 * y ** 2 * (1 - y)
        y = y + (a.contraste / 100) * 0.8 * (y * y * (3 - 2 * y) - y)
        tablas.append((np.clip(y, 0, 1) * 255).astype(np.float32))
    return tablas


def revelar(foto, a):
    """Devuelve una imagen de 8 bits con los ajustes aplicados."""
    tablas = _tablas(foto.curva, a)
    alto, ancho = foto.pixeles.shape[:2]
    salida = np.empty((alto, ancho, 3), dtype=np.uint8)
    sat = 1 + a.saturacion / 100
    for y in range(0, alto, 400):  # por franjas para no llenar la memoria
        franja = foto.pixeles[y:y + 400]
        rgb = np.stack([tablas[c][franja[..., c]] for c in range(3)], axis=-1)
        if a.saturacion:
            gris = (rgb @ LUMA)[..., None]
            rgb = gris + (rgb - gris) * sat
        salida[y:y + 400] = np.clip(rgb + 0.5, 0, 255).astype(np.uint8)
    imagen = Image.fromarray(salida)
    if a.nitidez:
        imagen = imagen.filter(ImageFilter.UnsharpMask(radius=1.2, percent=a.nitidez * 2, threshold=2))
    return imagen


def automatico(foto, base=None):
    """Propone brillo, luces y sombras segun como esta repartida la luz."""
    a = Ajustes(nitidez=base.nitidez if base else 20)
    muestra = Foto(foto.pixeles[::4, ::4], foto.curva)
    v = np.asarray(revelar(muestra, Ajustes(nitidez=0)), dtype=np.float32) / 255
    luz = v @ LUMA
    mediana = max(float(np.median(luz)), 0.03)
    pasos = np.log2(_a_lineal(np.float32(0.48)) / _a_lineal(np.float32(mediana)))
    a.brillo = int(np.clip(pasos * 25, -25, 35))
    a.sombras = int(np.clip((luz < 0.22).mean() * 110, 0, 45))
    a.luces = -int(np.clip((luz > 0.9).mean() * 250, 0, 50))
    a.contraste = 5
    a.saturacion = 4
    return a


def guardar(imagen, origen, carpeta, formato="JPG", lado_maximo=None):
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    if lado_maximo:
        imagen = ImageOps.contain(imagen, (lado_maximo, lado_maximo), Image.LANCZOS)
    extension = ".jpg" if formato == "JPG" else ".tif"
    destino = carpeta / (Path(origen).stem + extension)
    n = 2
    while destino.exists():  # nunca se sobrescribe una exportacion anterior
        destino = carpeta / f"{Path(origen).stem} ({n}){extension}"
        n += 1
    if formato == "JPG":
        imagen.save(destino, quality=97, subsampling=0, icc_profile=PERFIL_SRGB, dpi=(300, 300))
    else:
        imagen.save(destino, compression="tiff_lzw", icc_profile=PERFIL_SRGB, dpi=(300, 300))
    fecha = os.path.getmtime(origen)
    os.utime(destino, (fecha, fecha))  # conserva la fecha de la foto
    return destino
