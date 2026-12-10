"""IisaRAW: ventana para revelar y convertir fotos CR2."""
import ctypes
import queue
import threading
import tkinter as tk
from dataclasses import asdict, replace
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

import motor

FONDO, PANEL, TEXTO, SUAVE = "#1d1b18", "#282520", "#f4efe4", "#a8a196"
AMARILLO, TINTA = "#f6c445", "#221d10"
FUENTE = ("Segoe UI", 10)

CONTROLES = [
    ("brillo", "Brillo", -100),
    ("luces", "Luces (zonas claras)", -100),
    ("sombras", "Sombras (zonas oscuras)", -100),
    ("contraste", "Contraste", -100),
    ("saturacion", "Intensidad del color", -100),
    ("calidez", "Calidez (azul / naranja)", -100),
    ("nitidez", "Nitidez", 0),
]


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("IisaRAW")
        self.geometry("1360x840")
        self.minsize(1100, 720)
        self.configure(bg=FONDO)

        self.fotos = []
        self.ajustes = {}  # ruta -> Ajustes propios de cada foto
        self.actual = None
        self.foto = None
        self.imagen_tk = None
        self.mostrando_original = False
        self.pendiente = None
        self.exportando = False
        self.cola = queue.Queue()

        self._crear_ventana()
        self.after(50, self._leer_cola)

    # ---------- construccion ----------
    def _boton(self, padre, texto, accion, principal=False):
        return tk.Button(
            padre, text=texto, command=accion, relief="flat", bd=0, cursor="hand2",
            font=("Segoe UI Semibold", 10), padx=14, pady=8,
            bg=AMARILLO if principal else "#3a362f", fg=TINTA if principal else TEXTO,
            activebackground="#ffd66b" if principal else "#4a453c",
            activeforeground=TINTA if principal else TEXTO,
        )

    def _titulo(self, padre, texto):
        tk.Label(padre, text=texto, bg=PANEL, fg=AMARILLO, anchor="w",
                 font=("Segoe UI Semibold", 11)).pack(fill="x", pady=(14, 4))

    def _crear_ventana(self):
        izquierda = tk.Frame(self, bg=PANEL, padx=12, pady=12)
        izquierda.pack(side="left", fill="y")
        self._boton(izquierda, "1. Elegir carpeta", self.elegir_carpeta, True).pack(fill="x")
        self.lista = tk.Listbox(
            izquierda, bg=PANEL, fg=TEXTO, bd=0, highlightthickness=0, font=FUENTE, width=22,
            selectbackground=AMARILLO, selectforeground=TINTA, activestyle="none", exportselection=False)
        self.lista.pack(fill="both", expand=True, pady=(10, 0))
        self.lista.bind("<<ListboxSelect>>", self._al_elegir)

        derecha = tk.Frame(self, bg=PANEL, padx=16, pady=6, width=310)
        derecha.pack(side="right", fill="y")

        self._titulo(derecha, "2. Retocar")
        fila = tk.Frame(derecha, bg=PANEL)
        fila.pack(fill="x", pady=(0, 4))
        self._boton(fila, "Automático", self.poner_automatico, True).pack(side="left", expand=True, fill="x")
        self._boton(fila, "Como la cámara", self.restablecer).pack(side="left", expand=True, fill="x", padx=(6, 0))

        estilo = ttk.Style(self)
        estilo.theme_use("clam")
        estilo.configure("Horizontal.TScale", background=AMARILLO, troughcolor="#45403a",
                         bordercolor=PANEL, lightcolor=AMARILLO, darkcolor=AMARILLO)
        estilo.map("Horizontal.TScale", background=[("active", "#ffd66b")])

        self.variables = {}
        for clave, nombre, minimo in CONTROLES:
            var = tk.IntVar(value=getattr(motor.Ajustes(), clave))
            rotulo = tk.Frame(derecha, bg=PANEL)
            rotulo.pack(fill="x", pady=(8, 2))
            tk.Label(rotulo, text=nombre, bg=PANEL, fg=TEXTO, font=("Segoe UI", 9)).pack(side="left")
            tk.Label(rotulo, textvariable=var, bg=PANEL, fg=SUAVE, font=("Segoe UI", 9)).pack(side="right")
            ttk.Scale(derecha, from_=minimo, to=100, variable=var, length=278,
                      command=lambda valor, v=var: self._al_mover(v, valor)).pack(fill="x")
            self.variables[clave] = var

        self._titulo(derecha, "3. Exportar")
        self.formato = tk.StringVar(value="JPG alta calidad")
        self.tamano = tk.StringVar(value="Tamaño original")
        self.modo = tk.StringVar(value="Mis ajustes de cada foto")
        for var, opciones in (
            (self.formato, ["JPG alta calidad", "TIFF (para imprimir)"]),
            (self.tamano, ["Tamaño original", "Para redes y web (2048 px)"]),
            (self.modo, ["Mis ajustes de cada foto", "Automático en todas", "Los de esta foto en todas"]),
        ):
            ttk.Combobox(derecha, textvariable=var, values=opciones, state="readonly",
                         font=FUENTE).pack(fill="x", pady=2)
        self.boton_una = self._boton(derecha, "Exportar esta foto", self.exportar_una)
        self.boton_una.pack(fill="x", pady=(8, 4))
        self.boton_todas = self._boton(derecha, "Convertir todas", self.exportar_todas, True)
        self.boton_todas.pack(fill="x")

        centro = tk.Frame(self, bg=FONDO)
        centro.pack(side="left", fill="both", expand=True)
        self.estado = tk.Label(centro, text="Elige la carpeta donde están tus fotos CR2.",
                               bg=FONDO, fg=SUAVE, font=FUENTE, pady=8)
        self.estado.pack(side="bottom", fill="x")
        self.progreso = ttk.Progressbar(centro, mode="determinate")
        comparar = self._boton(centro, "Mantén pulsado para ver sin retoques", lambda: None)
        comparar.pack(side="bottom", pady=4)
        comparar.bind("<ButtonPress-1>", lambda e: self._comparar(True))
        comparar.bind("<ButtonRelease-1>", lambda e: self._comparar(False))
        self.lienzo = tk.Label(centro, bg=FONDO)
        self.lienzo.place(relx=0, rely=0, relwidth=1, relheight=0.88)
        self.lienzo.bind("<Configure>", lambda e: self._programar_vista())

    # ---------- fotos ----------
    def elegir_carpeta(self):
        carpeta = filedialog.askdirectory(title="Carpeta con las fotos")
        if not carpeta:
            return
        fotos = sorted(p for p in Path(carpeta).iterdir() if p.suffix.lower() == ".cr2")
        if not fotos:
            messagebox.showinfo("IisaRAW", "En esa carpeta no hay fotos CR2.")
            return
        self.fotos, self.ajustes, self.actual, self.foto = fotos, {}, None, None
        self.lista.delete(0, "end")
        for p in fotos:
            self.lista.insert("end", p.name)
        self.lista.selection_set(0)
        self._al_elegir()

    def _al_elegir(self, _evento=None):
        seleccion = self.lista.curselection()
        if not seleccion:
            return
        ruta = self.fotos[seleccion[0]]
        if ruta == self.actual:
            return
        self.actual, self.foto = ruta, None
        self._poner_controles(self.ajustes.get(ruta, motor.Ajustes()))
        self.estado.config(text=f"Abriendo {ruta.name}…")

        def cargar():
            try:
                self.cola.put(("foto", ruta, motor.abrir(ruta, previa=True)))
            except Exception as error:
                self.cola.put(("error", f"No pude abrir {ruta.name}: {error}"))

        threading.Thread(target=cargar, daemon=True).start()

    def _leer_controles(self):
        return motor.Ajustes(**{k: v.get() for k, v in self.variables.items()})

    def _poner_controles(self, a):
        for clave, valor in asdict(a).items():
            self.variables[clave].set(valor)

    def _al_mover(self, var, valor):
        var.set(round(float(valor)))  # sin decimales
        if self.actual:
            a = self._leer_controles()
            if a != motor.Ajustes() or self.actual in self.ajustes:
                self.ajustes[self.actual] = a
            self._programar_vista()

    def poner_automatico(self):
        if self.foto:
            a = motor.automatico(self.foto, self._leer_controles())
            self.ajustes[self.actual] = a
            self._poner_controles(a)
            self._programar_vista()

    def restablecer(self):
        self.ajustes.pop(self.actual, None)
        self._poner_controles(motor.Ajustes())
        self._programar_vista()

    def _comparar(self, activo):
        self.mostrando_original = activo
        self._pintar()

    def _programar_vista(self):
        if self.pendiente:
            self.after_cancel(self.pendiente)
        self.pendiente = self.after(70, self._pintar)

    def _pintar(self):
        self.pendiente = None
        if not self.foto:
            self.lienzo.config(image="")
            return
        a = motor.Ajustes() if self.mostrando_original else self._leer_controles()
        ancho = max(self.lienzo.winfo_width() - 24, 100)
        alto = max(self.lienzo.winfo_height() - 24, 100)
        imagen = motor.revelar(self.foto, a)
        imagen.thumbnail((ancho, alto), Image.LANCZOS)
        self.imagen_tk = ImageTk.PhotoImage(imagen)
        self.lienzo.config(image=self.imagen_tk)

    # ---------- exportar ----------
    def exportar_una(self):
        if self.actual:
            self._exportar([self.actual])

    def exportar_todas(self):
        if self.fotos:
            self._exportar(list(self.fotos))

    def _exportar(self, rutas):
        if self.exportando:
            return
        carpeta = filedialog.askdirectory(title="¿Dónde guardo las fotos convertidas?",
                                          initialdir=str(rutas[0].parent.parent))
        if not carpeta:
            return
        formato = "JPG" if self.formato.get().startswith("JPG") else "TIFF"
        lado = None if self.tamano.get() == "Tamaño original" else 2048
        modo = self.modo.get() if len(rutas) > 1 else "Mis ajustes de cada foto"
        propios = {r: replace(a) for r, a in self.ajustes.items()}
        de_esta = self._leer_controles()

        self.exportando = True
        self.boton_una.config(state="disabled")
        self.boton_todas.config(state="disabled")
        self.progreso.config(maximum=len(rutas), value=0)
        self.progreso.pack(side="bottom", fill="x", padx=24)

        def trabajar():
            fallos = []
            for i, ruta in enumerate(rutas, 1):
                self.cola.put(("avance", i - 1, f"Convirtiendo {ruta.name} ({i} de {len(rutas)})…"))
                try:
                    foto = motor.abrir(ruta)
                    if modo == "Automático en todas":
                        a = motor.automatico(foto)
                    elif modo == "Los de esta foto en todas":
                        a = de_esta
                    else:
                        a = propios.get(ruta, motor.Ajustes())
                    motor.guardar(motor.revelar(foto, a), ruta, carpeta, formato, lado)
                except Exception as error:
                    fallos.append(f"{ruta.name}: {error}")
            self.cola.put(("fin", len(rutas) - len(fallos), fallos, carpeta))

        threading.Thread(target=trabajar, daemon=True).start()

    def _leer_cola(self):
        while not self.cola.empty():
            mensaje = self.cola.get()
            if mensaje[0] == "foto" and mensaje[1] == self.actual:
                self.foto = mensaje[2]
                self.estado.config(text=f"{self.actual.name}")
                self._pintar()
            elif mensaje[0] == "error":
                self.estado.config(text=mensaje[1])
            elif mensaje[0] == "avance":
                self.progreso.config(value=mensaje[1])
                self.estado.config(text=mensaje[2])
            elif mensaje[0] == "fin":
                _, hechas, fallos, carpeta = mensaje
                self.exportando = False
                self.boton_una.config(state="normal")
                self.boton_todas.config(state="normal")
                self.progreso.pack_forget()
                self.estado.config(text=f"Listo: {hechas} foto(s) guardadas en {carpeta}")
                if fallos:
                    messagebox.showwarning("Algunas fotos fallaron", "\n".join(fallos[:10]))
        self.after(50, self._leer_cola)


if __name__ == "__main__":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # texto nitido en Windows
    except Exception:
        pass
    App().mainloop()
