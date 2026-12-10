"""IisaRAW: ventana para revelar y convertir fotos RAW."""
import ctypes
import ctypes.wintypes
import io
import queue
import threading
import tkinter as tk
from dataclasses import asdict, replace
from pathlib import Path
from tkinter import filedialog, messagebox

import rawpy
from PIL import Image, ImageTk

import estilo as e
import memoria
import motor

# clave, nombre, qué hace cada extremo, mínimo
CONTROLES = [
    ("brillo", "Brillo", "oscura / clara", -100),
    ("sombras", "Sombras", "las partes oscuras", -100),
    ("luces", "Luces", "las partes claras", -100),
    ("contraste", "Contraste", "suave / marcada", -100),
    ("saturacion", "Color", "apagado / vivo", -100),
    ("calidez", "Temperatura", "azul / naranja", -100),
    ("nitidez", "Nitidez", "bordes definidos", 0),
]

# clave, nombre, cambios sobre la foto de la cámara (None = automático), color de la cinta
ESTILOS = [
    ("camara", "Como la cámara", {}, e.CIELO),
    ("auto", "Arreglar sola", None, e.ROSA),
    ("luz", "Más luz", {"brillo": 18, "sombras": 20}, e.AMARILLO),
    ("color", "Más color", {"saturacion": 25, "contraste": 10}, e.MENTA),
    ("calida", "Cálida", {"calidez": 35}, "#ffc48a"),
    ("bn", "Blanco y negro", {"saturacion": -100, "contraste": 15}, e.VIOLETA),
]

# clave, nombre, explicación, formato, lado máximo
SALIDAS = [
    ("grande", "Para guardar", "JPG a tamaño completo, la mejor calidad.", "JPG", None),
    ("redes", "Para redes", "JPG más ligero (2048 px) para web y WhatsApp.", "JPG", 2048),
    ("imprenta", "Para imprimir", "TIFF a tamaño completo. Ocupa mucho.", "TIFF", None),
]


def miniatura(ruta):
    """El JPG pequeño que la cámara guarda dentro del RAW, ya derecho."""
    with rawpy.imread(str(ruta)) as raw:
        datos = raw.extract_thumb()
        giro = raw.sizes.flip
    if datos.format != rawpy.ThumbFormat.JPEG:
        return None
    imagen = Image.open(io.BytesIO(datos.data))
    imagen.draft("RGB", (320, 320))
    imagen = imagen.convert("RGB")
    imagen.thumbnail((320, 320))
    giros = {3: Image.ROTATE_180, 5: Image.ROTATE_90, 6: Image.ROTATE_270}
    if giro in (5, 6) and imagen.height > imagen.width:
        return imagen  # la cámara ya la guardó de pie
    return imagen.transpose(giros[giro]) if giro in giros else imagen


def fotos_de(carpeta):
    """Las fotos RAW que hay en una carpeta, ordenadas por nombre."""
    return sorted(p for p in Path(carpeta).iterdir()
                  if p.suffix.lower() in motor.EXTENSIONES and p.is_file() and not p.name.startswith("._"))


def pantalla_libre(ventana):
    """Ancho y alto de la pantalla sin contar la barra de tareas."""
    try:
        zona = ctypes.wintypes.RECT()
        ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(zona), 0)
        return zona.right - zona.left, zona.bottom - zona.top
    except Exception:
        return ventana.winfo_screenwidth(), ventana.winfo_screenheight() - e.px(80)


def explicar(error):
    """Los fallos al leer el RAW, dichos para que se entiendan."""
    if isinstance(error, rawpy.LibRawError):
        return "el archivo está dañado o es de un tipo que todavía no sé leer."
    return str(error)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        e.escala = self.winfo_fpixels("1i") / 96
        self.title("IisaRAW")
        self.iconbitmap(default=str(Path(__file__).with_name("icono.ico")))
        libre_ancho, libre_alto = pantalla_libre(self)
        barra_titulo = e.px(40)
        ancho = min(e.px(1280), libre_ancho)
        alto = min(e.px(720), libre_alto - barra_titulo)
        x, y = (libre_ancho - ancho) // 2, max(0, (libre_alto - alto - barra_titulo) // 2)
        self.geometry(f"{ancho}x{alto}+{x}+{y}")
        self.minsize(min(e.px(1040), ancho), min(e.px(660), alto))
        self.configure(bg=e.CREMA)

        self.fotos = []
        self.ajustes = {}  # ruta -> Ajustes propios de cada foto
        self.historial = []  # cada paso: {ruta: cómo estaba antes}
        self.gesto = None    # deslizador que se está arrastrando: cuenta como un solo paso
        self.actual = None
        self.foto = None
        self.chica = None      # versión diminuta para las muestras de estilo
        self.auto = None       # ajustes automáticos de la foto actual
        self.miniaturas = {}   # ruta -> imagen
        self.fichas = []       # dibujos de la tira de fotos
        self.tanda = 0         # cambia al elegir otra carpeta
        self.mostrando_original = False
        self.pendiente = None
        self.exportando = False
        self.avance = None     # 0..1 mientras se exporta
        self.mensaje = "Elige la carpeta donde están tus fotos RAW."
        recuerdo = memoria.leer()
        self.guardado = recuerdo.get("ajustes") or {}  # texto de la ruta -> ajustes
        self.carpeta = recuerdo.get("carpeta") or ""
        self.salida = recuerdo.get("salida")
        if self.salida not in [s[0] for s in SALIDAS]:
            self.salida = "grande"
        self.memoria_pendiente = None
        self.cola = queue.Queue()
        self.pedido = None                      # última vista previa solicitada
        self.hay_pedido = threading.Event()
        threading.Thread(target=self._dibujante, daemon=True).start()

        self.editor = tk.Frame(self, bg=e.CREMA)  # no se enseña hasta que haya fotos
        self._crear_cabecera()
        self._crear_tira()
        self._crear_panel()
        self._crear_centro()
        self._crear_inicio()
        self.bind("<Up>", lambda ev: self._vecina(-1))
        self.bind("<Down>", lambda ev: self._vecina(1))
        self._poner_controles(motor.Ajustes())
        self._elegir_salida(self.salida)
        self._pestana("estilos")
        self._activar_controles()
        self.protocol("WM_DELETE_WINDOW", self._cerrar)
        self.after(20, self._leer_cola)

    # ---------- construcción ----------
    def _crear_cabecera(self):
        barra = tk.Frame(self.editor, bg=e.CIELO, padx=e.px(18), pady=e.px(8))
        barra.pack(side="top", fill="x")
        d = e.Dibujo(520, 50, e.CIELO)
        d.texto(4, 26, "IisaRAW", 34, e.BLANCO, tipo="titulo", borde=e.REAL, grosor=2.5)
        e.estrella(d, 176, 17, 11)
        d.caja(196, 12, 122, 26, 13, relleno=e.ROSA)
        d.texto(257, 25, "by iisacasstro", 12.5, e.TINTA, 800, "mm")
        d.texto(332, 26, "tus fotos, sin que se apaguen", 12.5, e.TINTA, 500)
        titulo = e.Imagen(barra, e.CIELO)
        titulo.poner(d)
        titulo.pack(side="left")
        e.Boton(barra, "Elegir mis fotos", self.elegir_carpeta, e.AMARILLO, e.CIELO,
                icono="carpeta").pack(side="right")
        tk.Frame(self.editor, bg=e.TINTA, height=e.px(2)).pack(side="top", fill="x")

    def _crear_tira(self):
        self.tira = tk.Canvas(self.editor, bg=e.BARRA, width=e.px(150), highlightthickness=0, yscrollincrement=e.px(20))
        self.tira.pack(side="left", fill="y")
        self.tira.bind("<Button-1>", self._clic_tira)
        self.tira.bind("<MouseWheel>", lambda ev: self.tira.yview_scroll(-ev.delta // 40, "units"))

    def _crear_panel(self):
        panel = tk.Frame(self.editor, bg=e.CREMA, padx=e.px(12), pady=e.px(8), width=e.px(330))
        panel.pack(side="right", fill="y")
        panel.pack_propagate(False)

        # Guardar se coloca primero abajo para que nunca quede cortado
        guardar = tk.Frame(panel, bg=e.CREMA)
        guardar.pack(side="bottom", fill="x")
        self._titulo(guardar, "Guardar", "¿para qué la quieres?")
        fila = tk.Frame(guardar, bg=e.CREMA)
        fila.pack()
        self.opciones_salida = {}
        for clave, nombre, *_ in SALIDAS:
            opcion = e.Opcion(fila, nombre, lambda c=clave: self._elegir_salida(c), 101)
            opcion.pack(side="left")
            self.opciones_salida[clave] = opcion
        self.pista_salida = e.Imagen(guardar, e.CREMA)
        self.pista_salida.pack(pady=e.px(2))
        self.boton_una = e.Boton(guardar, "Guardar esta foto", self.exportar_una, e.ROSA, ancho=294, icono="guardar")
        self.boton_una.pack()
        self.boton_todas = e.Boton(guardar, "Guardar todas", self.exportar_todas, e.AMARILLO, ancho=294,
                                   icono="varias")
        self.boton_todas.pack()

        pestanas = tk.Frame(panel, bg=e.CREMA)
        pestanas.pack(side="top", pady=(0, e.px(6)))
        self.pestanas = {}
        for clave, nombre in (("estilos", "Elige un estilo"), ("mano", "Ajustar a mano")):
            opcion = e.Opcion(pestanas, nombre, lambda c=clave: self._pestana(c), 148, 36, color=e.MENTA)
            opcion.pack(side="left", padx=e.px(1))
            self.pestanas[clave] = opcion

        estilos = tk.Frame(panel, bg=e.CREMA)
        self.muestras = {}
        for i, (clave, nombre, _, cinta) in enumerate(ESTILOS):
            muestra = e.Muestra(estilos, nombre, lambda c=clave: self.aplicar_estilo(c), cinta)
            muestra.grid(row=i // 2, column=i % 2, padx=e.px(2), pady=e.px(1))
            self.muestras[clave] = muestra

        mano = tk.Frame(panel, bg=e.CREMA)
        self.deslizadores = {}
        for clave, nombre, pista, minimo in CONTROLES:
            control = e.Deslizador(mano, nombre, pista, minimo, lambda c=clave: self._al_mover(c),
                                   self._soltar_deslizador)
            control.pack()
            self.deslizadores[clave] = control
        self.boton_reiniciar = e.Boton(mano, "Deshacer cambios", self.deshacer_cambios, ancho=294, alto=34,
                                       icono="deshacer", tam=13)
        self.boton_reiniciar.pack(pady=(e.px(2), 0))
        self.paginas = {"estilos": estilos, "mano": mano}

    def _titulo(self, padre, texto, pista):
        d = e.Dibujo(300, 30, e.CREMA)
        d.texto(2, 16, texto, 19, e.TINTA, tipo="titulo")
        d.texto(12 + e.ancho_texto(texto, 19, tipo="titulo"), 17, pista, 12, e.GRIS, 500)
        etiqueta = e.Imagen(padre, e.CREMA)
        etiqueta.poner(d)
        etiqueta.pack()

    def _crear_centro(self):
        centro = tk.Frame(self.editor, bg=e.CREMA)
        centro.pack(side="left", fill="both", expand=True)
        self.estado = e.Imagen(centro, e.CREMA)
        self.estado.pack(side="bottom", pady=(0, e.px(6)))
        acciones = tk.Frame(centro, bg=e.CREMA)
        acciones.pack(side="bottom", pady=e.px(2))
        self.boton_deshacer = e.Boton(acciones, "", self.deshacer, ancho=40, alto=36, icono="deshacer")
        self.comparar = e.Boton(acciones, "Mantén para ver el antes", lambda: self._comparar(True),
                                al_soltar=lambda: self._comparar(False), icono="ojo", alto=36, tam=13)
        self.boton_aplicar = e.Boton(acciones, "Aplicar a todas las fotos", self.aplicar_a_todas, e.MENTA,
                                     alto=36, icono="varias", tam=13)
        for boton in (self.boton_deshacer, self.comparar, self.boton_aplicar):
            boton.pack(side="left", padx=e.px(2))
        self.lienzo = tk.Canvas(centro, bg=e.CREMA, highlightthickness=0, width=1, height=1)
        self.lienzo.pack(side="top", fill="both", expand=True)
        self.lienzo.bind("<Configure>", lambda ev: (self._programar_vista(), self._pintar_estado()))
        # Fijas en los bordes: no se mueven al pasar de una foto vertical a una horizontal
        self.flechas = [e.Boton(self.lienzo, "", lambda p=paso: self._vecina(p), e.AMARILLO, ancho=42,
                                alto=42, icono=icono) for paso, icono in ((-1, "anterior"), (1, "siguiente"))]

    # ---------- inicio ----------
    def _crear_inicio(self):
        """Primera pantalla: sin opciones de edición, solo cómo empezar."""
        self.inicio = tk.Canvas(self, bg=e.CREMA, highlightthickness=0)
        self.inicio.pack(fill="both", expand=True)
        self.boton_empezar = e.Boton(self.inicio, "Elegir mis fotos", self.elegir_carpeta, e.AMARILLO,
                                     ancho=280, alto=56, icono="carpeta", tam=18)
        self.boton_seguir = None
        try:
            hay_anteriores = bool(self.carpeta) and bool(fotos_de(self.carpeta))
        except OSError:  # la carpeta ya no está (tarjeta o disco quitado)
            hay_anteriores = False
        if hay_anteriores:
            nombre = e.recortar(Path(self.carpeta).name, 220, 13, 800)
            self.boton_seguir = e.Boton(self.inicio, f"Seguir con «{nombre}»",
                                        lambda: self.abrir_carpeta(self.carpeta), alto=38, tam=13)
        self._portada = self._dibujar_portada()
        self.inicio.bind("<Configure>", lambda ev: self._colocar_inicio(ev.width, ev.height))

    def _dibujar_portada(self):
        d = e.Dibujo(840, 540, e.CREMA)
        d.texto(420, 62, "IisaRAW", 76, e.BLANCO, tipo="titulo", ancla="mm", borde=e.REAL, grosor=4)
        e.estrella(d, 618, 30, 22)
        e.estrella(d, 226, 94, 12, e.AMARILLO)
        d.caja(350, 118, 140, 28, 14, relleno=e.ROSA)
        d.texto(420, 132, "by iisacasstro", 13.5, e.TINTA, 800, "mm")
        d.texto(420, 172, "tus fotos, sin que se apaguen", 19, e.TINTA, 600, "mm")
        pasos = [("1", e.AMARILLO, "Elige tus fotos", "La carpeta donde están."),
                 ("2", e.MENTA, "Toca un estilo", "Lo ves antes de decidir."),
                 ("3", e.ROSA, "Guarda", "Tus originales no se tocan.")]
        for i, (numero, color, titulo, texto) in enumerate(pasos):
            x = 30 + i * 268
            d.caja(x + 6, 224, 244, 140, 18, relleno=e.SOMBRA)
            d.caja(x, 218, 244, 140, 18, relleno=e.BLANCO, borde=e.TINTA)
            d.caja(x + 87, 208, 70, 18, 3, relleno=color)
            d.circulo(x + 122, 260, 20, relleno=color, borde=e.TINTA)
            d.texto(x + 122, 260, numero, 19, e.TINTA, tipo="titulo", ancla="mm")
            d.texto(x + 122, 305, titulo, 17, e.TINTA, 800, "mm")
            d.texto(x + 122, 331, texto, 13, e.GRIS, 500, "mm")
        d.texto(420, 520, "Fotos RAW de Canon (CR2, CR3), Nikon (NEF) y Sony (ARW)", 12.5, e.GRIS, 500, "mm")
        return d.final()

    def _colocar_inicio(self, ancho, alto):
        self.inicio.delete("all")
        x, arriba = ancho // 2, (alto - e.px(540)) // 2
        self.inicio.create_image(x, arriba, image=self._portada, anchor="n")
        y = 418 if self.boton_seguir else 438  # sin carpeta anterior, el botón baja al centro del hueco
        self.inicio.create_window(x, arriba + e.px(y), window=self.boton_empezar)
        if self.boton_seguir:
            self.inicio.create_window(x, arriba + e.px(475), window=self.boton_seguir)

    def _mostrar_editor(self):
        if not self.editor.winfo_manager():
            self.inicio.pack_forget()
            self.editor.pack(fill="both", expand=True)
            self.update_idletasks()  # para que la foto y la tira ya sepan cuánto miden

    # ---------- dibujo ----------
    def _pintar_estado(self):
        ancho = max(self.lienzo.winfo_width() / e.escala - 20, 300)
        alto = 40 if self.avance is not None else 24
        d = e.Dibujo(ancho, alto, e.CREMA)
        d.texto(ancho / 2, 12, e.recortar(self.mensaje, ancho - 10, 12.5, 600), 12.5, e.GRIS, 600, "mm")
        if self.avance is not None:
            d.caja(20, 26, ancho - 40, 12, 6, relleno=e.BLANCO, borde=e.TINTA, grosor=1.5)
            if self.avance > 0:
                d.caja(20, 26, max(12, (ancho - 40) * self.avance), 12, 6, relleno=e.ROSA, borde=e.TINTA,
                       grosor=1.5)
        self.estado.poner(d)

    def _decir(self, texto):
        self.mensaje = texto
        self._pintar_estado()

    def _pintar_tira(self):
        self.tira.delete("all")
        self.fichas = [None] * len(self.fotos)
        for i in range(len(self.fotos)):
            self._pintar_ficha(i)
        self.tira.config(scrollregion=(0, 0, e.px(150), e.px(10 + 112 * len(self.fotos))))

    def _pintar_ficha(self, i):
        ruta = self.fotos[i]
        elegida = ruta == self.actual
        d = e.Dibujo(150, 112, e.BARRA)
        d.caja(16, 12, 126, 100, 10, relleno="#e6d98f")
        d.caja(12, 8, 126, 100, 10, relleno=e.ROSA if elegida else e.BLANCO, borde=e.TINTA,
               grosor=3 if elegida else 1.5)
        imagen = self.miniaturas.get(ruta)
        if imagen:
            d.foto(imagen, 18, 14, 114, 74, 6)
        else:
            d.caja(18, 14, 114, 74, 6, relleno=e.APAGADO)
        d.texto(75, 98, e.recortar(ruta.stem, 112, 11.5, 700), 11.5, e.TINTA, 700, "mm")
        if ruta in self.ajustes:  # marca de "ya retocada"
            d.circulo(134, 14, 7, relleno=e.MENTA, borde=e.TINTA, grosor=1.5)
        self.fichas[i] = d.final()
        self.tira.delete(f"ficha{i}")
        self.tira.create_image(0, e.px(112 * i), image=self.fichas[i], anchor="nw", tags=f"ficha{i}")

    def _repintar_actual(self):
        if self.actual in self.fotos:
            self._pintar_ficha(self.fotos.index(self.actual))

    def _pintar_muestras(self):
        actual = replace(self._leer_controles(), nitidez=0)
        for clave, muestra in self.muestras.items():
            if not self.chica:
                muestra.mostrar(None, False)
                continue
            marcada = replace(self._ajustes_de(clave), nitidez=0) == actual
            if muestra.marcada != marcada or muestra.imagen is not self.imagenes_estilo[clave]:
                muestra.mostrar(self.imagenes_estilo[clave], marcada)

    def _pestana(self, clave):
        for nombre, pagina in self.paginas.items():
            pagina.pack_forget()
            self.pestanas[nombre].marcar(nombre == clave)
        self.paginas[clave].pack(side="top")

    def _elegir_salida(self, clave):
        self.salida = clave
        for nombre, opcion in self.opciones_salida.items():
            opcion.marcar(nombre == clave)
        pista = next(s[2] for s in SALIDAS if s[0] == clave)
        d = e.Dibujo(300, 20, e.CREMA)
        d.texto(150, 10, pista, 11.5, e.GRIS, 500, "mm")
        self.pista_salida.poner(d)
        self._programar_memoria()

    def _activar_controles(self):
        libre = not self.exportando
        self.boton_una.activar(libre and self.actual is not None)
        self.boton_todas.activar(libre and bool(self.fotos))
        self.comparar.activar(self.foto is not None)
        i = self.fotos.index(self.actual) if self.actual in self.fotos else -1
        self.flechas[0].activar(i > 0)
        self.flechas[1].activar(0 <= i < len(self.fotos) - 1)
        self.boton_deshacer.activar(libre and bool(self.historial))
        self.boton_aplicar.activar(libre and self.foto is not None and len(self.fotos) > 1)
        self.boton_reiniciar.activar(self.actual is not None and self._leer_controles() != motor.Ajustes())

    # ---------- fotos ----------
    def elegir_carpeta(self):
        if self.exportando:
            return
        carpeta = filedialog.askdirectory(title="Carpeta con las fotos", initialdir=self.carpeta or None)
        if carpeta:
            self.abrir_carpeta(carpeta)

    def abrir_carpeta(self, carpeta):
        fotos = fotos_de(carpeta)
        if not fotos:
            messagebox.showinfo("IisaRAW", "En esa carpeta no hay fotos RAW de Canon (CR2, CR3), Nikon (NEF) o Sony (ARW).")
            return
        self._recordar()  # lo de la carpeta anterior
        self.carpeta = str(carpeta)
        self.fotos, self.actual, self.foto = fotos, None, None
        self.ajustes = {}
        for ruta in fotos:
            try:
                self.ajustes[ruta] = motor.Ajustes(**{k: int(v) for k, v in self.guardado[str(ruta)].items()})
            except (KeyError, TypeError, ValueError, AttributeError):
                pass
        self._programar_memoria()
        self.miniaturas = {}
        self.historial, self.gesto = [], None
        self.tanda += 1
        tanda = self.tanda
        self._mostrar_editor()
        self._pintar_tira()
        self.tira.yview_moveto(0)
        self.elegir_foto(0)

        def cargar_miniaturas():
            for i, ruta in enumerate(fotos):
                if tanda != self.tanda:
                    return
                try:
                    self.cola.put(("miniatura", tanda, i, ruta, miniatura(ruta)))
                except Exception:
                    pass

        threading.Thread(target=cargar_miniaturas, daemon=True).start()

    def _clic_tira(self, evento):
        i = int(self.tira.canvasy(evento.y) // e.px(112))
        if 0 <= i < len(self.fotos):
            self.elegir_foto(i)

    def _vecina(self, paso):
        if self.actual:
            i = self.fotos.index(self.actual) + paso
            if 0 <= i < len(self.fotos):
                self.elegir_foto(i)
                visible = self.tira.winfo_height() / e.px(112)
                self.tira.yview_moveto(max(0, i - visible / 2) / len(self.fotos))

    def elegir_foto(self, i):
        ruta = self.fotos[i]
        if ruta == self.actual:
            return
        anterior = self.actual
        self.actual, self.foto, self.chica, self.auto = ruta, None, None, None
        if anterior in self.fotos:
            self._pintar_ficha(self.fotos.index(anterior))
        self._pintar_ficha(i)
        self._poner_controles(self.ajustes.get(ruta, motor.Ajustes()))
        self._pintar_muestras()
        self._activar_controles()
        self._pintar()
        self._decir(f"Abriendo {ruta.name}…")

        def cargar():
            try:
                foto = motor.abrir(ruta, previa=True)
                paso = max(1, max(foto.pixeles.shape[:2]) // 280)
                chica = motor.Foto(foto.pixeles[::paso, ::paso].copy(), foto.curva)
                auto = motor.automatico(foto)
                imagenes = {}
                for clave, _, cambios, _ in ESTILOS:
                    a = auto if cambios is None else motor.Ajustes(**cambios)
                    imagenes[clave] = motor.revelar(chica, replace(a, nitidez=0))
                self.cola.put(("foto", ruta, foto, chica, auto, imagenes))
            except Exception as error:
                self.cola.put(("error", f"No pude abrir {ruta.name}: {explicar(error)}"))

        threading.Thread(target=cargar, daemon=True).start()

    # ---------- retoques ----------
    def _leer_controles(self):
        return motor.Ajustes(**{k: c.valor for k, c in self.deslizadores.items()})

    def _poner_controles(self, a):
        for clave, valor in asdict(a).items():
            self.deslizadores[clave].poner_valor(valor)

    def _ajustes_de(self, clave):
        cambios = next(s[2] for s in ESTILOS if s[0] == clave)
        base = self.auto if cambios is None else motor.Ajustes(**cambios)
        return replace(base, nitidez=self.deslizadores["nitidez"].valor)

    def _anotar(self, ruta, a):
        if a != motor.Ajustes():
            self.ajustes[ruta] = a
        else:
            self.ajustes.pop(ruta, None)
        self._programar_memoria()

    # ---------- memoria ----------
    def _programar_memoria(self):
        if not self.memoria_pendiente:
            self.memoria_pendiente = self.after(800, self._recordar)

    def _recordar(self):
        if self.memoria_pendiente:
            self.after_cancel(self.memoria_pendiente)
            self.memoria_pendiente = None
        for ruta in self.fotos:
            if ruta in self.ajustes:
                self.guardado[str(ruta)] = asdict(self.ajustes[ruta])
            else:
                self.guardado.pop(str(ruta), None)
        memoria.escribir({"ajustes": self.guardado, "carpeta": self.carpeta, "salida": self.salida})

    def _cerrar(self):
        self._recordar()
        self.destroy()

    def _soltar_deslizador(self):
        if self.gesto is not None:
            self.gesto = None
            self._programar_vista()  # ahora con toda la calidad

    def aplicar_estilo(self, clave):
        if self.foto:
            self._poner_controles(self._ajustes_de(clave))
            self._al_mover()

    def _al_mover(self, gesto=None):
        if not self.actual:
            return
        a = self._leer_controles()
        antes = self.ajustes.get(self.actual, motor.Ajustes())
        if a == antes:
            return
        if gesto is None or gesto != self.gesto:
            self.historial.append({self.actual: antes})
        self.gesto = gesto
        estaba = self.actual in self.ajustes
        self._anotar(self.actual, a)
        if estaba != (self.actual in self.ajustes):
            self._repintar_actual()
        self._pintar_muestras()
        self._activar_controles()
        self._programar_vista()

    def deshacer(self):
        """Un paso atrás. Si el cambio fue en otra foto, la enseña."""
        if not self.historial or self.exportando:
            return
        paso = self.historial.pop()
        self.gesto = None
        for ruta, a in paso.items():
            self._anotar(ruta, a)
            self._pintar_ficha(self.fotos.index(ruta))
        if len(paso) == 1 and self.actual not in paso:
            self.elegir_foto(self.fotos.index(next(iter(paso))))
        else:
            self._refrescar()
        self._activar_controles()

    def aplicar_a_todas(self):
        """Copia los ajustes de la foto que se ve a todas las demás."""
        if not self.foto or self.exportando:
            return
        a = self._leer_controles()
        paso = {r: self.ajustes.get(r, motor.Ajustes()) for r in self.fotos}
        paso = {r: antes for r, antes in paso.items() if antes != a}
        if not paso:
            self._decir("Todas las fotos ya tienen estos ajustes.")
            return
        self.historial.append(paso)
        self.gesto = None
        for ruta in paso:
            self._anotar(ruta, replace(a))
            self._pintar_ficha(self.fotos.index(ruta))
        self._activar_controles()
        self._decir(f"Aplicado a las {len(self.fotos)} fotos. La flecha lo deshace.")

    def deshacer_cambios(self):
        """Los controles vuelven a como venía la foto."""
        if self.actual:
            self._poner_controles(motor.Ajustes())
            self._al_mover()

    def _refrescar(self):
        self._poner_controles(self.ajustes.get(self.actual, motor.Ajustes()))
        self._pintar_muestras()
        self._programar_vista()

    def _comparar(self, activo):
        self.mostrando_original = activo
        self._pintar()

    def _programar_vista(self):
        # Sin reiniciar la espera: así la foto va cambiando mientras se arrastra
        if not self.pendiente:
            self.pendiente = self.after(15, self._pintar)

    def _pintar(self):
        self.pendiente = None
        if not self.fotos:
            return
        self.flechas[0].place(x=e.px(4), rely=0.5, anchor="w")
        self.flechas[1].place(relx=1, x=-e.px(4), rely=0.5, anchor="e")
        if not self.foto:
            self.lienzo.delete("all")
            return
        original = self.mostrando_original
        a = motor.Ajustes() if original else self._leer_controles()
        hueco = (max(self.lienzo.winfo_width() - e.px(148), 100), max(self.lienzo.winfo_height() - e.px(56), 100))
        self.pedido = (self.foto, a, hueco, original, self.gesto is not None)
        self.hay_pedido.set()

    def _dibujante(self):
        """Hilo aparte que calcula la vista previa; si hay varias en cola, solo la última."""
        while True:
            self.hay_pedido.wait()
            self.hay_pedido.clear()
            foto, a, hueco, original, borrador = self.pedido
            try:
                alto, ancho = foto.pixeles.shape[:2]
                escala = min(1, hueco[0] / ancho, hueco[1] / alto)
                tam = (max(1, round(ancho * escala)), max(1, round(alto * escala)))
                if borrador:  # mientras se arrastra: con menos píxeles, mucho más rápido
                    imagen = motor.revelar(motor.Foto(foto.pixeles[::2, ::2], foto.curva), a)
                else:
                    imagen = motor.revelar(foto, a)
                imagen = imagen.resize(tam, Image.BILINEAR if borrador else Image.LANCZOS)
                self.cola.put(("vista", foto, imagen, original))
            except Exception as error:
                self.cola.put(("error", f"No pude mostrar la foto: {error}"))

    def _dibujar_vista(self, imagen, original):
        self.lienzo.delete("all")
        self._vista = ImageTk.PhotoImage(imagen)
        ancho_lienzo, alto_lienzo = self.lienzo.winfo_width(), self.lienzo.winfo_height()
        x, y = ancho_lienzo // 2, alto_lienzo // 2
        medio_ancho, medio_alto = imagen.width // 2 + e.px(10), imagen.height // 2 + e.px(10)
        caja = (x - medio_ancho, y - medio_alto, x + medio_ancho, y + medio_alto)
        self.lienzo.create_rectangle(*(v + e.px(7) for v in caja), fill=e.SOMBRA, width=0)
        self.lienzo.create_rectangle(*caja, fill=e.BLANCO, outline=e.TINTA, width=e.px(2))
        self.lienzo.create_image(x, y, image=self._vista)
        cinta = "ANTES" if original else None
        d = e.Dibujo(110, 26)
        d.caja(5, 2, 100, 22, 3, relleno=e.ROSA if cinta else e.AMARILLO)
        if cinta:
            d.texto(55, 13, cinta, 12, e.TINTA, 800, "mm")
        self._cinta = d.final()
        self.lienzo.create_image(x, caja[1], image=self._cinta)

    # ---------- exportar ----------
    def exportar_una(self):
        if self.actual:
            self._exportar([self.actual], "propios")

    def exportar_todas(self):
        if self.fotos and not self.exportando:
            self._preguntar_modo()

    def _preguntar_modo(self):
        ventana = tk.Toplevel(self, bg=e.CREMA, padx=e.px(24), pady=e.px(16))
        ventana.title("Guardar todas")
        ventana.resizable(False, False)
        ventana.transient(self)
        self._titulo(ventana, f"Guardar {len(self.fotos)}", "¿cómo las retoco?")

        def elegir(modo):
            ventana.destroy()
            self._exportar(list(self.fotos), modo)

        for texto, modo, color in (("Cada una como la dejé", "propios", e.AMARILLO),
                                   ("Arreglar todas solas", "auto", e.ROSA),
                                   ("Todas como esta foto", "esta", e.MENTA)):
            e.Boton(ventana, texto, lambda m=modo: elegir(m), color, ancho=270, alto=44).pack(pady=e.px(3))
        ventana.bind("<Escape>", lambda ev: ventana.destroy())
        ventana.update_idletasks()
        x = self.winfo_rootx() + (self.winfo_width() - ventana.winfo_width()) // 2
        y = self.winfo_rooty() + (self.winfo_height() - ventana.winfo_height()) // 2
        ventana.geometry(f"+{x}+{y}")
        ventana.grab_set()
        ventana.focus_set()

    def _exportar(self, rutas, modo):
        if self.exportando:
            return
        carpeta = filedialog.askdirectory(title="¿Dónde guardo las fotos convertidas?",
                                          initialdir=str(rutas[0].parent.parent))
        if not carpeta:
            return
        _, _, _, formato, lado = next(s for s in SALIDAS if s[0] == self.salida)
        propios = {r: replace(a) for r, a in self.ajustes.items()}
        de_esta = self._leer_controles()

        self.exportando = True
        self.avance = 0
        self._activar_controles()

        def trabajar():
            fallos = []
            for i, ruta in enumerate(rutas, 1):
                self.cola.put(("avance", (i - 1) / len(rutas), f"Guardando {ruta.name} ({i} de {len(rutas)})…"))
                try:
                    foto = motor.abrir(ruta)
                    if modo == "auto":
                        a = motor.automatico(foto)
                    elif modo == "esta":
                        a = de_esta
                    else:
                        a = propios.get(ruta, motor.Ajustes())
                    motor.guardar(motor.revelar(foto, a), ruta, carpeta, formato, lado)
                except Exception as error:
                    fallos.append(f"{ruta.name}: {explicar(error)}")
            self.cola.put(("fin", len(rutas) - len(fallos), fallos, carpeta))

        threading.Thread(target=trabajar, daemon=True).start()

    def _leer_cola(self):
        while not self.cola.empty():
            mensaje = self.cola.get()
            if mensaje[0] == "foto" and mensaje[1] == self.actual:
                _, _, self.foto, self.chica, self.auto, self.imagenes_estilo = mensaje
                if not self.exportando:
                    self._decir(f"{self.actual.name}  ·  tu original no se modifica")
                self._pintar_muestras()
                self._activar_controles()
                self._pintar()
            elif mensaje[0] == "miniatura" and mensaje[1] == self.tanda and mensaje[4]:
                _, _, i, ruta, imagen = mensaje
                self.miniaturas[ruta] = imagen
                self._pintar_ficha(i)
            elif mensaje[0] == "vista" and mensaje[1] is self.foto:
                self._dibujar_vista(mensaje[2], mensaje[3])
            elif mensaje[0] == "error":
                self._decir(mensaje[1])
            elif mensaje[0] == "avance":
                self.avance = mensaje[1]
                self._decir(mensaje[2])
            elif mensaje[0] == "fin":
                _, hechas, fallos, carpeta = mensaje
                self.exportando = False
                self.avance = None
                self._activar_controles()
                self._decir(f"¡Listo! {hechas} foto(s) guardadas en {carpeta}")
                if fallos:
                    messagebox.showwarning("Algunas fotos fallaron", "\n".join(fallos[:10]))
        self.after(20, self._leer_cola)


if __name__ == "__main__":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # texto nítido en Windows
        # Para que la barra de tareas muestre nuestro icono y no el de Python
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("iisacasstro.IisaRAW")
    except Exception:
        pass
    App().mainloop()
