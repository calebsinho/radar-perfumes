import tempfile
from pathlib import Path

from scraper import seo


def _p(i, marca="Dior", cat="perfumes", precio=1000):
    return {"id": str(i), "marca": marca, "categoria": cat, "nombre": f"Sauvage <{i}>", "tienda_nombre": "Tienda",
            "precio": precio + i, "url": f"https://t/{i}?a=1&b=2", "alertas": []}


def test_paginas_de_marca():
    tmp = Path(tempfile.mkdtemp())
    todas = [_p(i) for i in range(4)] + [_p(9, marca="Poca")] + [dict(_p(10), alertas=["descuento_muy_alto"])]
    assert seo.generar(todas, tmp, "2026-12-04T10:00:00+00:00") == 1
    pag = (tmp / "marcas" / "perfumes-dior.html").read_text(encoding="utf-8")
    assert "<title>Dior:" in pag and "&lt;0&gt;" in pag and "a=1&amp;b=2" in pag and "sponsored" in pag
    assert "<10>" not in pag and not (tmp / "marcas" / "perfumes-poca.html").exists()
    assert "perfumes-dior.html" in (tmp / "marcas" / "index.html").read_text(encoding="utf-8")
    assert "<loc>" in (tmp / "sitemap.xml").read_text() and "Sitemap:" in (tmp / "robots.txt").read_text()
