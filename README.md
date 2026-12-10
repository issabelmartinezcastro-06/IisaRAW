# IisaRAW

**IisaRAW by iisacasstro: tus fotos RAW, sin que se apaguen.**

Aplicación de escritorio para Windows que revela y convierte fotos RAW de Canon (CR2 y CR3), Nikon (NEF) y Sony (ARW). Parte del color y el brillo del JPG que la propia cámara guarda dentro de cada foto.

> **En desarrollo.** La compatibilidad con CR3, NEF y ARW es nueva y está en pruebas.

## Cámaras probadas

| Marca | Formato | Probada con | Cuánto se ha probado |
|---|---|---|---|
| Canon | CR2 | EOS 750D | Uso real |
| Canon | CR3 | EOS 90D, 250D, M50, R5, R6, R10, R50 | Fotos de muestra |
| Nikon | NEF | D750, D850, D3500, D5600, D7500, Z 6 | Fotos de muestra |
| Sony | ARW | A6000, A7 III, A7 IV, ZV-E10, RX100 III | Fotos de muestra |

Otras cámaras de estas marcas pueden funcionar, pero no están comprobadas.

- Los NEF "High Efficiency" (por ejemplo, de la Nikon Z 8) no se pueden abrir. Hay que disparar con compresión sin pérdida.
- La app no corrige la curvatura del objetivo, así que el encuadre puede diferir un poco del JPG de la cámara.
- En las copias de algunas cámaras puede faltar el nombre del objetivo.

## Qué hace

- Abre una carpeta de fotos RAW y las enseña en miniatura.
- Flechas a los lados de la foto para pasar de una a otra.
- Seis estilos con vista previa: Como la cámara, Arreglar sola, Más luz, Más color, Cálida y Blanco y negro.
- Ajuste a mano de brillo, sombras, luces, contraste, color, temperatura y nitidez.
- Botón para ver el antes.
- Aplicar los ajustes de una foto a todas, y deshacer paso a paso.
- Recuerda tus ajustes al cerrar (en `%APPDATA%\IisaRAW`, no en tu carpeta de fotos).
- Las copias conservan cámara, objetivo, fecha y exposición, sin ubicación ni números de serie.
- Guarda una foto o todas: para guardar (JPG completo), para redes (JPG 2048 px) o para imprimir (TIFF).
- No modifica tus originales ni sobrescribe exportaciones anteriores.

## Instalarla

Descarga `Instalar.IisaRAW.exe` de la [última versión](https://github.com/issabelmartinezcastro-06/IisaRAW/releases/latest) y haz doble clic. No hace falta tener Python ni permisos de administrador. Como el instalador no está firmado, Windows puede avisar de "editor desconocido": pulsa "Más información" y "Ejecutar de todas formas".

## Abrirla desde el código

Necesitas Python (probada con 3.15). En PowerShell, dentro de la carpeta del proyecto:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

Después, haz doble clic en `Abrir IisaRAW.bat`.

## Pendiente

- Recorte, reducción de grano y corrección del objetivo.

## Crear el instalador

Necesitas [Inno Setup 6](https://jrsoftware.org/isinfo.php) y PyInstaller:

```powershell
.venv\Scripts\python -m pip install pyinstaller
```

```powershell
powershell -ExecutionPolicy Bypass -File crear_instalador.ps1
```

El resultado queda en `instalador\Instalar IisaRAW.exe`.

## Licencia

[MIT](LICENSE). Las fuentes tienen su propia licencia ([OFL](fuentes/OFL.txt)).
