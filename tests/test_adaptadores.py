"""Prueba los adaptadores Salesforce y Magento con HTML real guardado de Dexter y Open Sports."""
import sys
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from scraper.adapters import magento, sfcc  # noqa: E402
from scraper.adapters.marcas import adivinar_marca  # noqa: E402
from scraper.normalizar import pasa_filtro, subcategoria  # noqa: E402
import json  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures"
CAT = {c["id"]: c for c in json.loads((RAIZ / "config" / "categorias.json").read_text(encoding="utf-8"))["categorias"]}


class Resp:
    def __init__(self, t): self.status_code, self.text = 200, t


def test_sfcc():
    html = (FIX / "sfcc_dexter.html").read_text(encoding="utf-8")
    prods = list(sfcc._parsear(html, "https://www.dexter.com.ar"))
    assert len(prods) == 2, prods
    a, b = prods
    assert a["sku"] == "PU410189-01" and a["precio"] == 84999 and a["precio_lista"] == 139999 and a["marca"] == "Puma", a
    assert a["url"] == "https://www.dexter.com.ar/zapatillas-puma-rebound-retro-sd/PU410189-01.html"
    assert a["imagen"].startswith("https://www.dexter.com.ar/dw/image/")
    assert b["precio"] == b["precio_lista"] == 29999 and b["marca"] == "Topper", b
    f = CAT["ropa"]
    assert all(pasa_filtro(p, f["filtro"]) for p in prods)
    assert [subcategoria(p, f["subcategorias"]) for p in prods] == ["zapatillas", "remeras"]
    # paginación: una página corta corta el bucle y no repite productos
    with mock.patch.object(sfcc, "get", return_value=Resp(html)) as g:
        out = list(sfcc.scrapear({"url": "https://www.dexter.com.ar", "site": "Sites-Dexter-Site"}, {"terminos": ["a", "b"]}))
    assert len(out) == 2 and g.call_count == 2
    assert "Sites-Dexter-Site/default/Search-UpdateGrid" in g.call_args[0][0]


def test_magento():
    html = (FIX / "magento_opensports.html").read_text(encoding="utf-8")
    prods = list(magento._parsear(html))
    assert len(prods) == 2, prods
    a, b = prods
    assert a["nombre"] == "Zapatillas Topper Fasket" and a["precio"] == 75999 and a["precio_lista"] == 94999, a
    assert a["marca"] == "Topper" and a["sku"] == "202029"
    assert b["precio"] == b["precio_lista"] == 199999 and b["marca"] == "Adidas", b
    # Magento repite la última página: tiene que cortar al no encontrar nada nuevo
    with mock.patch.object(magento, "get", return_value=Resp(html)) as g:
        out = list(magento.scrapear({"url": "https://www.opensports.com.ar", "max_paginas": 10}, {"terminos": ["zapatillas"]}))
    assert len(out) == 2 and g.call_count == 2


def test_marcas():
    assert adivinar_marca("Zapatillas adidas Originals Samba") == "Adidas Originals"
    assert adivinar_marca("Remera New Balance Essentials") == "New Balance"
    assert adivinar_marca("Buzo genérico") == ""


if __name__ == "__main__":
    test_sfcc(); test_magento(); test_marcas()
    print("Adaptadores Salesforce y Magento OK")
