"""Dibuja los íconos de la app (radar naranja sobre negro) en web/ en cada vuelta. Necesita Pillow."""
from pathlib import Path


def escribir(destino):
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        print("✗ Íconos: falta Pillow")
        return
    for n in (192, 512):
        S = n * 4
        im = Image.new("RGB", (S, S), "#1b1b1b")
        d = ImageDraw.Draw(im)
        c, acc, gris = S / 2, (194, 65, 12), (70, 70, 70)
        R = S * 0.34
        d.pieslice([c - R, c - R, c + R, c + R], start=-90, end=-30, fill=acc)   # el barrido del radar
        for r in (0.34, 0.24, 0.14):
            R = S * r
            d.ellipse([c - R, c - R, c + R, c + R], outline=gris, width=int(S * 0.035))
        k = S * 0.045
        x, y = c + S * 0.17, c - S * 0.12
        d.ellipse([x - k, y - k, x + k, y + k], fill=(255, 255, 255))           # la "oferta" detectada
        k = S * 0.04
        d.ellipse([c - k, c - k, c + k, c + k], fill=acc)
        im.resize((n, n), Image.LANCZOS).quantize(colors=48).save(Path(destino) / f"icon-{n}.png", optimize=True)
