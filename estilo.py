"""Estética de IisaRAW: colores, letras y piezas con el estilo del portfolio iisacasstro.

Todo se dibuja con Pillow al doble de tamaño y se reduce, para que los bordes salgan suaves.
"""
import tkinter as tk
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageTk

CREMA, BLANCO, TINTA = "#fdf6e5", "#ffffff", "#17131f"
GRIS, SOMBRA, APAGADO = "#5d586a", "#d6d0c8", "#e9e4d8"
ROSA, AMARILLO, MENTA = "#ff8fb4", "#ffd93b", "#85ebba"
CIELO, REAL, BARRA, VIOLETA = "#a9ddf6", "#2b54c9", "#fff0a6", "#aa8cf5"

FUENTES = Path(__file__).parent / "fuentes"
escala = 1.0  # pantallas al 125 %, 150 %…


def px(n):
    return round(n * escala)


@lru_cache(maxsize=None)
def fuente(tipo, tam, peso=600):
    if tipo == "titulo":
        return ImageFont.truetype(str(FUENTES / "BagelFatOne.woff2"), tam)
    letra = ImageFont.truetype(str(FUENTES / "BricolageGrotesque.woff2"), tam)
    letra.set_variation_by_axes([peso])
    return letra


def ancho_texto(texto, tam, peso=600, tipo="texto"):
    return fuente(tipo, tam * 4, peso).getlength(texto) / 4


def recortar(texto, ancho, tam, peso=600):
    if ancho_texto(texto, tam, peso) <= ancho:
        return texto
    while texto and ancho_texto(texto + "…", tam, peso) > ancho:
        texto = texto[:-1]
    return texto + "…"


class Dibujo:
    """Lienzo en medidas lógicas; final() lo devuelve listo para Tkinter."""

    def __init__(self, ancho, alto, fondo=(0, 0, 0, 0)):
        self.ancho, self.alto, self.k = ancho, alto, escala * 2
        self.imagen = Image.new("RGBA", (self._n(ancho), self._n(alto)), fondo)
        self.lapiz = ImageDraw.Draw(self.imagen)

    def _n(self, v):
        return max(1, round(v * self.k))

    def _p(self, *valores):
        return [round(v * self.k) for v in valores]

    def caja(self, x, y, ancho, alto, radio=12, relleno=None, borde=None, grosor=2):
        self.lapiz.rounded_rectangle(self._p(x, y, x + ancho, y + alto), radius=self._n(radio),
                                     fill=relleno, outline=borde, width=self._n(grosor) if borde else 1)

    def circulo(self, x, y, r, relleno=None, borde=None, grosor=2):
        self.lapiz.ellipse(self._p(x - r, y - r, x + r, y + r), fill=relleno, outline=borde,
                           width=self._n(grosor) if borde else 1)

    def linea(self, puntos, color=TINTA, grosor=2):
        self.lapiz.line([tuple(self._p(*p)) for p in puntos], fill=color, width=self._n(grosor), joint="curve")

    def forma(self, puntos, relleno):
        self.lapiz.polygon([tuple(self._p(*p)) for p in puntos], fill=relleno)

    def texto(self, x, y, texto, tam=14, color=TINTA, peso=600, ancla="lm", tipo="texto",
              borde=None, grosor=0):
        self.lapiz.text(self._p(x, y), texto, font=fuente(tipo, self._n(tam), peso), fill=color,
                        anchor=ancla, stroke_fill=borde, stroke_width=self._n(grosor) if borde else 0)

    def foto(self, imagen, x, y, ancho, alto, radio=8):
        tam = (self._n(ancho), self._n(alto))
        recorte = ImageOps.fit(imagen.convert("RGB"), tam, Image.LANCZOS)
        mascara = Image.new("L", tam, 0)
        ImageDraw.Draw(mascara).rounded_rectangle((0, 0, *tam), radius=self._n(radio), fill=255)
        self.imagen.paste(recorte, tuple(self._p(x, y)), mascara)

    def icono(self, nombre, x, y, color=TINTA):
        """Iconos de 20x20 con la esquina superior izquierda en (x, y)."""
        def l(*puntos):
            self.linea([(x + a, y + b) for a, b in puntos], color, 2.2)
        if nombre == "carpeta":
            l((2, 16), (2, 4), (8, 4), (10, 7), (18, 7), (18, 16), (2, 16))
        elif nombre == "guardar":
            l((10, 2), (10, 12))
            l((5.5, 8), (10, 12.5), (14.5, 8))
            l((3, 13), (3, 17), (17, 17), (17, 13))
        elif nombre == "varias":
            l((6, 6), (6, 2), (18, 2), (18, 14), (14, 14))
            self.caja(x + 2, y + 6, 12, 12, 2, borde=color, grosor=2.2)
        elif nombre == "ojo":
            l((1, 10), (6, 5), (10, 4), (14, 5), (19, 10), (14, 15), (10, 16), (6, 15), (1, 10))
            self.circulo(x + 10, y + 10, 3, relleno=color)
        elif nombre == "anterior":
            l((12.5, 3.5), (6, 10), (12.5, 16.5))
        elif nombre == "siguiente":
            l((7.5, 3.5), (14, 10), (7.5, 16.5))
        elif nombre == "deshacer":
            l((7, 3), (3, 7), (7, 11))
            l((3, 7), (12, 7), (15.5, 8.5), (17, 12), (15.5, 15.5), (12, 17), (7, 17))

    def final(self):
        tam = (max(1, px(self.ancho)), max(1, px(self.alto)))
        return ImageTk.PhotoImage(self.imagen.resize(tam, Image.LANCZOS))


def estrella(dibujo, x, y, r, color=ROSA):
    puntos = [(50, 4), (61, 36), (96, 38), (68, 59), (78, 94), (50, 74), (22, 94), (32, 59), (4, 38), (39, 36)]
    dibujo.forma([(x + (a - 50) * r / 46, y + (b - 50) * r / 46) for a, b in puntos], color)


class Imagen(tk.Label):
    """Etiqueta que solo muestra un dibujo."""

    def __init__(self, padre, fondo, **kw):
        super().__init__(padre, bg=fondo, bd=0, highlightthickness=0, padx=0, pady=0, **kw)

    def poner(self, dibujo):
        self._foto = dibujo.final()  # hay que guardar la referencia
        self.config(image=self._foto)


class Pieza(Imagen):
    """Base de todo lo que se pulsa: ratón y teclado (Tab, Intro, espacio)."""

    def __init__(self, padre, fondo, accion=None, al_soltar=None):
        super().__init__(padre, fondo, cursor="hand2", takefocus=1)
        self.fondo, self.accion, self.al_soltar = fondo, accion, al_soltar
        self.encima = self.pulsado = self.foco = False
        self.activo = True
        for evento, funcion in (("<Enter>", lambda e: self._estado(encima=True)),
                                ("<Leave>", lambda e: self._estado(encima=False)),
                                ("<FocusIn>", lambda e: self._estado(foco=True)),
                                ("<FocusOut>", lambda e: self._estado(foco=False)),
                                ("<ButtonPress-1>", self._pulsar),
                                ("<ButtonRelease-1>", self._soltar),
                                ("<KeyPress-space>", self._pulsar),
                                ("<KeyRelease-space>", self._soltar),
                                ("<Return>", lambda e: (self._pulsar(e), self._soltar(e)))):
            self.bind(evento, funcion)

    def _estado(self, **cambios):
        self.__dict__.update(cambios)
        self.pintar()

    def _pulsar(self, _e):
        if not self.activo:
            return
        self._estado(pulsado=True)
        if self.al_soltar and self.accion:
            self.accion()

    def _soltar(self, e):
        if not self.pulsado:
            return
        self._estado(pulsado=False)
        if self.al_soltar:
            self.al_soltar()
            return
        fuera = str(e.type) == "ButtonRelease" and not (0 <= e.x < self.winfo_width() and 0 <= e.y < self.winfo_height())
        if self.accion and not fuera:
            self.accion()

    def activar(self, si):
        if si == self.activo:
            return
        self.activo = si
        self.config(cursor="hand2" if si else "arrow")
        self.pintar()

    def pintar(self):
        raise NotImplementedError


class Boton(Pieza):
    def __init__(self, padre, texto, accion, color=BLANCO, fondo=CREMA, ancho=None, alto=40,
                 icono=None, tam=14, al_soltar=None):
        super().__init__(padre, fondo, accion, al_soltar)
        self.texto, self.color, self.icono, self.tam, self.alto = texto, color, icono, tam, alto
        self.ancho = ancho or ancho_texto(texto, tam, 800) + 32 + (28 if icono else 0)
        self.pintar()

    def pintar(self):
        d = Dibujo(self.ancho + 6, self.alto + 6, self.fondo)
        baja = 3 if self.pulsado else (0 if self.encima and self.activo else 1)
        if self.activo:
            d.caja(5, 5, self.ancho - 1, self.alto - 1, self.alto / 2, relleno=SOMBRA)
        d.caja(1 + baja, 1 + baja, self.ancho - 1, self.alto - 1, self.alto / 2,
               relleno=self.color if self.activo else APAGADO,
               borde=REAL if self.foco else (TINTA if self.activo else SOMBRA), grosor=3 if self.foco else 2)
        color = TINTA if self.activo else GRIS
        ancho = ancho_texto(self.texto, self.tam, 800) + (28 if self.icono else 0)
        if not self.texto:
            ancho = 20  # botón de solo icono
        x = 1 + baja + (self.ancho - ancho) / 2
        medio = 1 + baja + self.alto / 2
        if self.icono:
            d.icono(self.icono, x, medio - 10, color)
            x += 28
        d.texto(x, medio, self.texto, self.tam, color, 800)
        self.poner(d)


class Opcion(Pieza):
    """Píldora que queda marcada (pestañas y elección de tamaño)."""

    def __init__(self, padre, texto, accion, ancho, alto=34, fondo=CREMA, color=AMARILLO):
        super().__init__(padre, fondo, accion)
        self.texto, self.ancho, self.alto, self.color, self.marcada = texto, ancho, alto, color, False
        self.pintar()

    def marcar(self, si):
        self.marcada = si
        self.pintar()

    def pintar(self):
        d = Dibujo(self.ancho, self.alto, self.fondo)
        relleno = self.color if self.marcada else (BARRA if self.encima else BLANCO)
        d.caja(1, 1, self.ancho - 2, self.alto - 2, self.alto / 2, relleno=relleno,
               borde=REAL if self.foco else (TINTA if self.marcada else SOMBRA), grosor=3 if self.foco else 2)
        d.texto(self.ancho / 2, self.alto / 2, self.texto, 13, TINTA, 800 if self.marcada else 600, "mm")
        self.poner(d)


class Muestra(Pieza):
    """Tarjeta de un estilo: enseña la foto tal como quedaría."""

    ANCHO, ALTO = 148, 100

    def __init__(self, padre, nombre, accion, cinta, fondo=CREMA):
        super().__init__(padre, fondo, accion)
        self.nombre, self.cinta, self.imagen, self.marcada = nombre, cinta, None, False
        self.pintar()

    def mostrar(self, imagen, marcada):
        self.imagen, self.marcada = imagen, marcada
        self.pintar()

    def pintar(self):
        d = Dibujo(self.ANCHO, self.ALTO, self.fondo)
        sube = 1 if self.encima else 0
        d.caja(7, 7, 136, 90, 12, relleno=SOMBRA)
        d.caja(3, 4 - sube, 138, 92, 12, relleno=AMARILLO if self.marcada else BLANCO,
               borde=REAL if self.foco else TINTA, grosor=3 if self.foco or self.marcada else 2)
        if self.imagen:
            d.foto(self.imagen, 9, 10 - sube, 126, 62, 7)
        else:
            d.caja(9, 10 - sube, 126, 62, 7, relleno=APAGADO)
        d.texto(72, 84 - sube, self.nombre, 12.5, TINTA, 800, "mm")
        d.caja(50, 0, 44, 8, 2, relleno=self.cinta)
        self.poner(d)


class Deslizador(Imagen):
    ANCHO, ALTO = 300, 44
    X0, X1 = 12, 288

    def __init__(self, padre, nombre, pista, minimo, al_cambiar, al_soltar, fondo=CREMA):
        super().__init__(padre, fondo, cursor="hand2", takefocus=1)
        self.nombre, self.pista, self.minimo, self.al_cambiar, self.fondo = nombre, pista, minimo, al_cambiar, fondo
        self.valor, self.foco = 0, False
        self.bind("<Button-1>", self._raton)
        self.bind("<B1-Motion>", self._raton)
        for evento in ("<ButtonRelease-1>", "<KeyRelease-Left>", "<KeyRelease-Right>"):
            self.bind(evento, lambda e: al_soltar())
        self.bind("<Left>", lambda e: self._cambiar(self.valor - 5))
        self.bind("<Right>", lambda e: self._cambiar(self.valor + 5))
        self.bind("<FocusIn>", lambda e: self._enfocar(True))
        self.bind("<FocusOut>", lambda e: self._enfocar(False))
        self.pintar()

    def _enfocar(self, si):
        self.foco = si
        self.pintar()

    def _raton(self, e):
        self.focus_set()
        parte = (e.x / escala - self.X0) / (self.X1 - self.X0)
        self._cambiar(self.minimo + parte * (100 - self.minimo))

    def _cambiar(self, valor):
        valor = int(min(100, max(self.minimo, round(valor))))
        if valor != self.valor:
            self.poner_valor(valor)
            self.al_cambiar()

    def poner_valor(self, valor):
        self.valor = valor
        self.pintar()

    def _x(self, valor):
        return self.X0 + (valor - self.minimo) / (100 - self.minimo) * (self.X1 - self.X0)

    def pintar(self):
        d = Dibujo(self.ANCHO, self.ALTO, self.fondo)
        d.texto(2, 10, self.nombre, 13.5, TINTA, 800)
        d.texto(8 + ancho_texto(self.nombre, 13.5, 800), 10.5, self.pista, 11.5, GRIS, 500)
        d.texto(298, 10, str(self.valor), 12, REAL, 800, "rm")
        d.caja(self.X0 - 6, 27, self.X1 - self.X0 + 12, 8, 4, relleno=SOMBRA)
        cero, x = self._x(max(0, self.minimo)), self._x(self.valor)
        if abs(x - cero) > 1:
            d.caja(min(cero, x), 27, abs(x - cero), 8, 3, relleno=ROSA)
        d.circulo(x, 31, 10, relleno=AMARILLO, borde=REAL if self.foco else TINTA, grosor=3 if self.foco else 2)
        self.poner(d)
