# IisaRAW

**IisaRAW by iisacasstro: tus fotos CR2, sin que se apaguen.**

Aplicación de escritorio para Windows que revela y convierte fotos CR2 de Canon. Parte del color y el brillo del JPG que la propia cámara guarda dentro de cada CR2.

> **En desarrollo.** Probada con fotos de una Canon EOS 750D.
## Qué hace

- Abre una carpeta de fotos CR2 y las enseña en miniatura.
- Flechas a los lados de la foto para pasar de una a otra.
- Seis estilos con vista previa: Como la cámara, Arreglar sola, Más luz, Más color, Cálida y Blanco y negro.
- Ajuste a mano de brillo, sombras, luces, contraste, color, temperatura y nitidez.
- Botón para ver el antes.
- Aplicar los ajustes de una foto a todas, y deshacer paso a paso.
- Recuerda tus ajustes al cerrar (en `%APPDATA%\IisaRAW`, no en tu carpeta de fotos).
- Las copias conservan cámara, objetivo, fecha y exposición, sin ubicación ni números de serie.
- Guarda una foto o todas: para guardar (JPG completo), para redes (JPG 2048 px) o para imprimir (TIFF).
- No modifica los CR2 ni sobrescribe exportaciones anteriores.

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
