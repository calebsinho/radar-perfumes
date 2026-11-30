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


def test_tiendas_tecno():
    from scraper.adapters import compragamer, fullh4rd, gezatek, maximus
    html = (FIX / "tecno_tiendas.html").read_text(encoding="utf-8")
    t = CAT["tecnologia"]
    fh = list(fullh4rd._parsear(html, "https://fullh4rd.com.ar", {"descuento_fijo": 0.10}))
    assert len(fh) == 2, fh
    assert fh[0]["sku"] == "30118" and fh[0]["precio"] == 2761290 and fh[0]["precio_lista"] == 2761290, fh[0]  # 9% fijo: no es oferta
    assert fh[0]["url"] == "https://fullh4rd.com.ar/prod/30118/placa-de-video-geforce-rtx-5070-ti-16gb-asus-tuf-gaming-oc-edition"
    assert fh[0]["imagen"].startswith("https://fullh4rd.com.ar/img/") and fh[0]["marca"] == "Asus"
    assert fh[1]["precio_lista"] == 138831 and fh[1]["marca"] == "LG", fh[1]   # 28% OFF: oferta de verdad
    assert subcategoria(fh[0], t["subcategorias"]) == "componentes" and pasa_filtro(fh[0], t["filtro"])
    mx = list(maximus._parsear(html, {}, "Notebooks"))
    assert len(mx) == 1 and mx[0]["sku"] == "20993" and mx[0]["precio"] == 1973041 and mx[0]["precio_lista"] == 2466301, mx
    assert mx[0]["marca"] == "Lenovo" and subcategoria(mx[0], t["subcategorias"]) == "notebooks"
    gz = list(gezatek._parsear(html, {"descuento_fijo": 0.12}))
    assert len(gz) == 1 and gz[0]["sku"] == "8262" and gz[0]["precio"] == 159990 and gz[0]["precio_lista"] == 159990, gz
    assert gz[0]["nombre"].startswith("Monitor Gamer Cooler Master") and gz[0]["marca"] == "Cooler Master"
    assert subcategoria(gz[0], t["subcategorias"]) == "monitores"

    datos = {"productos": [{"id_producto": 21648, "nombre": 'Notebook ASUS Vivobook 15 15.6" FHD IPS Intel Core 7 150U 8GB DDR5 SSD 512GB Free DOS X1504VA-BQ5745',
                             "id_marca": 8, "id_subcategoria": 58, "precioEspecial": 1476720, "precioEspecialAnterior": 1845900,
                             "precioLista": 1640800, "stock": 10, "vendible": 1, "visible_solo_en_combo": False, "visible_solo_en_ATPC": False,
                             "imagenes": [{"nombre": "57138_Notebook_ASUS_aa9dae64", "orden": 1}]},
                            {"id_producto": 1, "nombre": "Combo oculto", "vendible": 1, "precioEspecial": 5, "visible_solo_en_combo": True}],
             "marcas": [{"id": 8, "nombre": "Asus"}], "categorias_sub": [{"id": 58, "nombre": "Notebooks"}]}

    class J:
        def __init__(self, d): self.status_code, self._d = 200, d
        def json(self): return self._d

    with mock.patch.object(compragamer, "get", side_effect=lambda u, **k: J(datos[u.rsplit("/", 1)[1]])):
        cg = list(compragamer.scrapear({"url": "https://compragamer.com"}, t))
    assert len(cg) == 1, cg
    p = cg[0]
    assert p["precio"] == 1476720 and p["precio_lista"] == 1845900 and p["stock"] == 10 and p["marca"] == "Asus", p
    assert p["url"] == "https://compragamer.com/producto/Notebook_ASUS_Vivobook_15_15_6_FHD_IPS_Intel_Core_7_150U_8GB_DDR5_SSD_512GB_Free_DOS_X1504VA_BQ5745_21648"
    assert p["imagen"] == "https://imagenes.compragamer.com/productos/compragamer_Imganen_general_57138_Notebook_ASUS_aa9dae64-grn.jpg"
    assert subcategoria(p, t["subcategorias"]) == "notebooks"


def test_tiendas_ropa():
    from scraper.adapters import digitalsport, vaypol
    r = CAT["ropa"]
    ds = list(digitalsport._parsear((FIX / "ropa_tiendas.html").read_text(encoding="utf-8"), "https://www.digitalsport.com.ar"))
    assert len(ds) == 2, ds
    assert ds[0]["sku"] == "695690" and ds[0]["precio"] == 54999 and ds[0]["precio_lista"] == 100000, ds[0]
    assert ds[0]["nombre"] == "Remera boston celtics Nike" and ds[0]["marca"] == "Nike"
    assert ds[0]["imagen"] == "https://www.digitalsport.com.ar/files/products/69cb0d6fceef6-695690-280x280.jpg"
    assert ds[1]["precio"] == ds[1]["precio_lista"] == 169999 and subcategoria(ds[1], r["subcategorias"]) == "remeras"
    item = {"id": 35729, "sizes_on_stock": 202, "name": "Ojotas adidas Adilette Shower", "brand_name": "adidas",
            "all_prices": {"original": 59999, "sale_price": 41999}, "url": "ojotas-adidas-adilette-shower-35729-40000391",
            "dummy_images": [{"url": "https://production.cdn.vaypol.com/variants/x/y"}]}
    html = '<script id="__NEXT_DATA__" type="application/json">' + json.dumps(
        {"props": {"pageProps": {"initialReduxState": {"products": {"items": [item]}}}}}) + "</script>"
    with mock.patch.object(vaypol, "get", side_effect=[Resp(html), Resp(html)]) as g:
        vp = list(vaypol.scrapear({"url": "https://www.vaypol.com.ar"}, r))
    assert len(vp) == 1 and g.call_count == 2, vp        # la 2da página no trae nada nuevo: corta
    p = vp[0]
    assert p["precio"] == 41999 and p["precio_lista"] == 59999 and p["marca"] == "Adidas" and p["stock"] == 202, p
    assert p["url"] == "https://www.vaypol.com.ar/ojotas-adidas-adilette-shower-35729-40000391"
    assert pasa_filtro(p, r["filtro"]) and subcategoria(p, r["subcategorias"]) == "zapatillas"


if __name__ == "__main__":
    test_sfcc(); test_magento(); test_marcas(); test_vtex_espacios_y_fallas(); test_sfcc_pwa_puma(); test_megatone(); test_magento_marca_tienda(); test_tiendas_tecno(); test_tiendas_ropa()
    print("Adaptadores VTEX, Salesforce, Salesforce PWA (Puma), Magento, Megatone, Compra Gamer, Fullh4rd, Maximus, Gezatek, Digital Sport y Vaypol OK")
