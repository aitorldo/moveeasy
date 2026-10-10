#!/usr/bin/env python3
"""Variantes de una foto para la calibración de resolución (spec 10 §13 bis, D8). Solo desarrollo.

    python scripts/photo_variants.py foto1.jpg foto2.jpg [--sizes 1280 1600 2048] [--quality 0.8]
                                     [--out calibracion-fotos]

Por cada original genera `<nombre>_<lado>.jpg` con la misma lógica que el navegador (orientación
EXIF aplicada, lado largo ≤ objetivo, sin ampliar, fondo blanco si hay transparencia, JPEG sin
metadatos) y muestra el peso de cada variante. El reescalado de Pillow (Lanczos) no es idéntico al
del canvas del navegador: para la prueba FIEL por la interfaz usa PHOTO_TARGET_LONG_SIDE_PX (ver
docs/calibracion-fotos.md). Las fotos son personales: la carpeta de salida está en .gitignore y este
script no sube nada a ningún sitio.
"""

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageOps

DEFAULT_SIZES = (1280, 1600, 2048)
DEFAULT_QUALITY = 0.8


def target_size(width: int, height: int, target: int) -> tuple[int, int]:
    """Igual que `computeTargetSize` del frontend: sin ampliar, proporción, enteros ≥ 1."""
    if width <= 0 or height <= 0:
        raise ValueError("dimensiones inválidas")
    long_side = max(width, height)
    if long_side <= target:
        return width, height
    ratio = target / long_side
    return max(1, round(width * ratio)), max(1, round(height * ratio))


def make_variant(
    source: Path, target: int, quality: float, out_dir: Path
) -> tuple[Path, int, tuple[int, int]]:
    with Image.open(source) as opened:
        image = ImageOps.exif_transpose(opened)  # orientación aplicada; el EXIF no se copia
        if image.mode in ("RGBA", "LA", "P"):
            rgba = image.convert("RGBA")
            background = Image.new("RGB", rgba.size, "white")
            background.paste(rgba, mask=rgba.getchannel("A"))
            image = background
        else:
            image = image.convert("RGB")
        size = target_size(*image.size, target)
        if size != image.size:
            image = image.resize(size, Image.Resampling.LANCZOS)
        out_dir.mkdir(parents=True, exist_ok=True)
        destination = out_dir / f"{source.stem}_{target}.jpg"
        image.save(destination, "JPEG", quality=round(quality * 100))  # sin exif= : sin metadatos
    return destination, destination.stat().st_size, size


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Variantes de una foto para calibrar la resolución."
    )
    parser.add_argument("photos", nargs="+", type=Path)
    parser.add_argument("--sizes", nargs="+", type=int, default=list(DEFAULT_SIZES))
    parser.add_argument("--quality", type=float, default=DEFAULT_QUALITY)
    parser.add_argument("--out", type=Path, default=Path("calibracion-fotos"))
    args = parser.parse_args(argv)
    if not 0.3 <= args.quality <= 1 or any(s < 320 for s in args.sizes):
        parser.error("calidad entre 0,3 y 1 y lados ≥ 320")
    print(f"{'archivo':32} {'lado':>6} {'píxeles':>12} {'peso':>10}")
    for photo in args.photos:
        if not photo.is_file():
            print(f"No existe: {photo.name}", file=sys.stderr)
            return 1
        for size in args.sizes:
            destination, weight, (w, h) = make_variant(photo, size, args.quality, args.out)
            print(f"{destination.name:32} {size:>6} {f'{w}x{h}':>12} {weight / 1024:>7.0f} KB")
    print(f"\nVariantes en {args.out}/ (no se versionan: son fotos personales).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
