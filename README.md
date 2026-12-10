# IisaRAW

**IisaRAW by iisacasstro: tus fotos CR2, sin que se apaguen.**

Aplicación de escritorio para Windows que revela y convierte fotos CR2 de Canon. Parte del color y el brillo del JPG que la propia cámara guarda dentro de cada CR2.

> **En desarrollo.** Probada con fotos de una Canon EOS 750D. Todavía no hay instalador ni licencia.

## Qué hace

- Abre una carpeta de fotos CR2.
- Ajuste automático o "Como la cámara".
- Controles de brillo, luces, sombras, contraste, color, calidez y nitidez.
- Comparación sin retoques.
- Exporta una foto o todas en JPG o TIFF, a tamaño original o a 2048 px.
- No modifica los CR2 ni sobrescribe exportaciones anteriores.

## Cómo abrirla

Necesitas Python (probada con 3.15). En PowerShell, dentro de la carpeta del proyecto:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install rawpy numpy pillow
```

Después, haz doble clic en `Abrir IisaRAW.bat`.

## Pendiente

- Que "Automático" no aclare de más los fondos luminosos.
- Vista previa más fluida al mover los controles.
- Conservar los datos de la foto (EXIF) al exportar.
- Recordar los ajustes al cerrar.
- Recorte, reducción de grano y corrección del objetivo.
- Instalador y licencia.
