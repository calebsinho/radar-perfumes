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



def test_vtex_espacios_y_fallas():
    from scraper.adapters import vtex

    class R:
        def __init__(self, code, data): self.status_code, self._d = code, data
        def json(self): return self._d

    urls = []
    prod = {"productId": "1", "productName": "Perfume X Eau de Parfum", "brand": "X", "link": "l", "categories": ["/Fragancias/"],
            "items": [{"itemId": "9", "name": "100 ml", "images": [], "sellers": [{"commertialOffer": {"Price": 10, "ListPrice": 20, "AvailableQuantity": 1}}]}]}

    def falso(url, **k):
        urls.append(url)
        if "malo" in url:
            return R(400, None)
        return R(206, [prod] if "_from=0" in url else [])

    with mock.patch.object(vtex, "get", side_effect=falso):
        out = list(vtex.scrapear({"url": "https://t", "nombre": "T"}, {"terminos": ["eau de parfum", "malo", "perfume"]}))
    assert "ft=eau%20de%20parfum" in urls[0] and "+" not in urls[0], urls[0]
    assert any("ft=perfume" in u for u in urls), "un término que falla no debe cortar los siguientes"
    assert len(out) == 1
    # si el primer pedido de todos falla, la tienda se reporta como caída
    with mock.patch.object(vtex, "get", return_value=R(403, None)):
        try:
            list(vtex.scrapear({"url": "https://t"}, {"terminos": ["a", "b"]}))
            raise AssertionError("debía fallar")
        except RuntimeError as e:
            assert "403" in str(e)


def test_sfcc_pwa_puma():
    from scraper.adapters import sfcc_pwa
    datos = (FIX / "puma_pwa.json").read_text(encoding="utf-8")
    html = f'<html><script id="mobify-data" type="application/json">{datos}</script></html>'
    urls = []

    def falso(url, **k):
        urls.append(url)
        return Resp(html)

    with mock.patch.object(sfcc_pwa, "get", side_effect=falso):
        out = list(sfcc_pwa.scrapear({"url": "https://ar.puma.com", "marca": "Puma"}, {"terminos": ["zapatillas"]}))
    assert len(out) == 2, out
    a, b = out
    assert a["precio"] == 66499 and a["precio_lista"] == 94999 and a["marca"] == "Puma", a
    assert a["url"] == "https://ar.puma.com/pd/botines-de-futbol-ultra-5-play-fg-ag-juvenil/108679.html?color=01"
    assert a["variantes"] == ["28", "29", "30", "31"] and a["imagen"].startswith("https://images.puma.com/")
    assert b["nombre"] == "Zapatillas Court Classic" and b["precio"] == 69999
    # total=64 > 48: pide un segundo orden; además recorre los filtros de descuento
    assert any("sort=Price-Low-High" in u for u in urls) and any("refine=c_discountPercentage" in u for u in urls)
    assert "q=zapatillas" in urls[0] and "limit=48" in urls[0]
    assert subcategoria(a, CAT["ropa"]["subcategorias"]) == "zapatillas"


def test_megatone():
    from scraper.adapters import megatone
    html = (FIX / "megatone_listado.html").read_text(encoding="utf-8")
    prods = list(megatone._parsear(html, "https://www.megatone.net", "electrodomesticos/heladeras-freezers"))
    assert len(prods) == 3, prods
    a, b, c = prods
    assert a["sku"] == "MKT0241BGH" and a["precio"] == 1429999 and a["precio_lista"] == 1914999 and a["marca"] == "Bgh", a
    assert a["nombre"] == "Heladera inverter no frost bgh 312l brc330i1a", a["nombre"]   # nombre cortado -> desde el link
    assert a["url"] == "https://www.megatone.net/producto/heladera-inverter-no-frost-bgh-312l-brc330i1a_MKT0241BGH/"
    assert b["precio"] == b["precio_lista"] == 279999 and b["sku"] == "KIT0604MOT", b   # sin descuento: tachado vacío
    assert c["nombre"] == "Pava Eléctrica Atma 1.7L" and c["marca"] == "Atma", c
    assert pasa_filtro(a, CAT["electro"]["filtro"]) and pasa_filtro(c, CAT["electro"]["filtro"])
    tienda = {"url": "https://www.megatone.net", "listados": {"electro": ["a/b", "c/d"]}}
    with mock.patch.object(megatone, "get", return_value=Resp(html)) as g:
        out = list(megatone.scrapear(tienda, {"id": "electro"}))
    assert len(out) == 3 and g.call_count == 2 and g.call_args[0][0] == "https://www.megatone.net/listado/c/d/"


def test_magento_marca_tienda():
    html = (FIX / "magento_opensports.html").read_text(encoding="utf-8")
    with mock.patch.object(magento, "get", return_value=Resp(html)):
        out = list(magento.scrapear({"url": "https://www.rapsodia.com.ar", "marca": "Rapsodia", "max_paginas": 2}, {"terminos": ["remera"]}))
    assert out and all(p["marca"] == "Rapsodia" for p in out)


if __name__ == "__main__":
    test_sfcc(); test_magento(); test_marcas(); test_vtex_espacios_y_fallas(); test_sfcc_pwa_puma(); test_megatone(); test_magento_marca_tienda()
    print("Adaptadores VTEX, Salesforce, Salesforce PWA (Puma), Magento y Megatone OK")
