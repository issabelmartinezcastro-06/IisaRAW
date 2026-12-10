"""Motor de revelado: abre un RAW, aplica los ajustes y guarda JPG o TIFF.

El RAW original nunca se modifica.
"""
import io
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import rawpy
from PIL import Image, ImageCms, ImageFilter, ImageOps

EXTENSIONES = (".cr2", ".cr3", ".nef", ".arw")  # Canon, Canon, Nikon, Sony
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


def _fin_cr3(archivo):
    """Donde deberia acabar un CR3, segun el tamano que declara cada caja."""
    total = os.fstat(archivo.fileno()).st_size
    fin = 0
    while fin < total:
        archivo.seek(fin)
        cabecera = archivo.read(16)
        largo = int.from_bytes(cabecera[:4], "big")
        if largo == 1:  # tamano largo, en 8 bytes
            largo = int.from_bytes(cabecera[8:16], "big")
        if largo < 8:
            break
        fin += largo
    return fin


def _fin_arw(archivo):
    """Donde acaban los datos de imagen que anuncia un ARW (es un TIFF por dentro)."""
    orden = "little" if archivo.read(4)[:2] == b"II" else "big"

    def numero(n):
        return int.from_bytes(archivo.read(n), orden)

    pendientes, vistos, fin = [numero(4)], set(), 0
    while pendientes:
        posicion = pendientes.pop()
        if not posicion or posicion in vistos:
            continue
        vistos.add(posicion)
        archivo.seek(posicion)
        entradas = [archivo.read(12) for _ in range(numero(2))]
        pendientes.append(numero(4))
        valores = {}
        for entrada in entradas:
            clave, tipo, cuantos = (int.from_bytes(entrada[a:b], orden) for a, b in ((0, 2), (2, 4), (4, 8)))
            if clave not in (273, 279, 324, 325, 330):  # posiciones, tamanos y apartados
                continue
            ancho = 2 if tipo == 3 else 4
            crudo = entrada[8:12]
            if ancho * cuantos > 4:
                archivo.seek(int.from_bytes(crudo, orden))
                crudo = archivo.read(ancho * cuantos)
            valores[clave] = [int.from_bytes(crudo[i * ancho:(i + 1) * ancho], orden) for i in range(cuantos)]
        pendientes += valores.get(330, [])
        for donde, cuanto in ((273, 279), (324, 325)):
            fin = max([fin] + [a + b for a, b in zip(valores.get(donde, []), valores.get(cuanto, []))])
    return fin


def _comprobar_entero(ruta):
    """Un CR3 o ARW a medio copiar puede abrirse sin dar error y salir destrozado."""
    medir = {".cr3": _fin_cr3, ".arw": _fin_arw}.get(Path(ruta).suffix.lower())
    if medir:
        with open(ruta, "rb") as archivo:
            if medir(archivo) > os.fstat(archivo.fileno()).st_size:
                raise rawpy.LibRawIOError("archivo incompleto")


def abrir(ruta, previa=False):
    _comprobar_entero(ruta)
    with rawpy.imread(str(ruta)) as raw:
        pixeles = raw.postprocess(
            use_camera_wb=True,
            no_auto_bright=True,
            output_bps=16,
            gamma=(2.4, 12.92),
            half_size=previa,
        )
        try:
            miniatura = raw.extract_thumb()
        except (rawpy.LibRawNoThumbnailError, rawpy.LibRawUnsupportedThumbnailError):
            miniatura = None
    if previa:
        paso = max(1, max(pixeles.shape[:2]) // 1400)
        pixeles = pixeles[::paso, ::paso].copy()
    return Foto(pixeles, _curva_camara(pixeles, miniatura))


def _curva_camara(pixeles, miniatura):
    """Compara el RAW con el JPG que lleva dentro y calcula como acercarlos."""
    x = np.linspace(0, 1, 4096, dtype=np.float32)
    if miniatura is None or miniatura.format != rawpy.ThumbFormat.JPEG:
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
    """Propone brillo, luces y sombras sin lavar las zonas claras."""
    a = Ajustes(nitidez=base.nitidez if base else 20)
    muestra = Foto(foto.pixeles[::4, ::4], foto.curva)
    luz = _luz(muestra, Ajustes(nitidez=0))
    mediana = max(float(np.median(luz)), 0.03)
    pasos = np.log2(_a_lineal(np.float32(0.46)) / _a_lineal(np.float32(mediana)))
    deseado = a.brillo = int(np.clip(pasos * 20, -25, 25))
    a.sombras = int(np.clip((luz < 0.22).mean() * 110, 0, 45))
    a.luces = -int(np.clip((luz > 0.9).mean() * 250, 0, 50))
    a.contraste = 5
    a.saturacion = 4
    # Si al aclarar crecen las zonas muy claras (fondos), se baja el brillo
    # y se compensa abriendo las sombras, que no tocan el fondo
    limite = (luz > 0.85).mean() + 0.02
    while a.brillo > 0 and (_luz(muestra, a) > 0.85).mean() > limite:
        a.brillo = max(0, a.brillo - 3)
    a.sombras = min(45, a.sombras + max(0, deseado - a.brillo) // 2)
    return a


def _luz(foto, a):
    return np.asarray(revelar(foto, a), dtype=np.float32) / 255 @ LUMA


def _bloque_exif(datos):
    exif = Image.Exif()
    exif.load(b"Exif\x00\x00" + datos)
    return exif


def _leer_exif(origen):
    """Devuelve los datos generales y los de la toma que guarda el RAW."""
    tipo = Path(origen).suffix.lower()
    if tipo == ".cr3":
        # Pillow no abre CR3: los datos van en dos cajas al principio, CMT1 y CMT2
        with open(origen, "rb") as archivo:
            inicio = archivo.read(1024 * 1024)
        cajas = []
        for nombre in (b"CMT1", b"CMT2"):
            i = inicio.index(nombre)
            largo = int.from_bytes(inicio[i - 4:i], "big")
            cajas.append(_bloque_exif(inicio[i + 4:i - 4 + largo]))
        return cajas[0], dict(cajas[1])
    if tipo == ".arw":
        # Pillow no abre el ARW como imagen, pero si lee sus datos
        todo = _bloque_exif(Path(origen).read_bytes())
        return todo, todo.get_ifd(0x8769)
    with Image.open(origen) as raw:
        todo = raw.getexif()
        return todo, todo.get_ifd(0x8769)


def datos_camara(origen, ancho, alto):
    """EXIF del RAW para la copia: camara, objetivo, fecha y exposicion.

    Se dejan fuera la ubicacion y los numeros de serie.
    """
    try:
        todo, toma = _leer_exif(origen)
        datos = Image.Exif()
        for clave in (271, 272, 306, 315, 33432):  # marca, modelo, fecha, autor, copyright
            if todo.get(clave):
                datos[clave] = todo[clave]
        datos[274] = 1  # los pixeles ya salen derechos
        utiles = (33434, 33437, 34850, 34855, 36867, 36868, 37377, 37378, 37380, 37383, 37385,
                  37386, 37520, 37521, 37522, 41986, 41987, 41990, 42034, 42036)
        detalle = {clave: toma[clave] for clave in utiles if clave in toma}
        detalle[40962], detalle[40963] = ancho, alto
        datos[0x8769] = detalle
        return datos
    except Exception:
        return None  # sin datos, pero la foto se guarda igual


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
    opciones = {"icc_profile": PERFIL_SRGB, "dpi": (300, 300)}
    exif = datos_camara(origen, *imagen.size)
    if formato == "JPG":
        if exif:
            opciones["exif"] = exif
        imagen.save(destino, quality=97, subsampling=0, **opciones)
    else:
        # Sin comprimir: con compresion, Pillow no puede escribir los datos de la toma
        if exif:
            opciones["exif"] = Image.Exif()
            opciones["exif"].load(exif.tobytes())
        imagen.save(destino, **opciones)
    fecha = os.path.getmtime(origen)
    os.utime(destino, (fecha, fecha))  # conserva la fecha de la foto
    return destino
