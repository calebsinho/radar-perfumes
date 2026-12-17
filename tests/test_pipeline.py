"""Prueba de punta a punta sin internet: simula tiendas VTEX en 4 corridas distintas."""
import json
import shutil
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scraper import db, main  # noqa: E402
from scraper.adapters import vtex  # noqa: E402
from scraper.normalizar import clave, pasa_filtro, subcategoria  # noqa: E402

CATS = json.loads((Path(__file__).resolve().parent.parent / "config" / "categorias.json").read_text(encoding="utf-8"))["categorias"]
CAT = {c["id"]: c for c in CATS}


def producto_vtex(pid, nombre, marca, items, cat="/Fragancias/Perfumes Hombre/"):
    """items: lista de (sku, nombre_variante, precio, lista)"""
    return {"productId": pid, "productName": nombre, "brand": marca, "link": f"https://x/{pid}/p", "categories": [cat],
            "items": [{"itemId": sku, "name": var, "images": [{"imageUrl": "https://x/i.jpg"}],
                       "sellers": [{"commertialOffer": {"Price": pr, "ListPrice": li, "IsAvailable": True, "AvailableQuantity": 5}}]}
                      for sku, var, pr, li in items]}


class Resp:
    def __init__(self, data): self.status_code, self._d = 200, data
    def json(self): return self._d


def fake_get_factory(catalogos):
    def fake_get(url, params=None, **k):
        tienda = url.split("//")[1].split("/")[0]
        # cada tienda devuelve su catálogo solo para el primer término de búsqueda, página 1
        desde = params["_from"] if params else int(url.split("_from=")[1].split("&")[0])
        return Resp(catalogos.get(tienda, []) if desde == 0 else [])
    return fake_get


def test_normalizacion():
    a = clave("Perfume Hombre Sauvage Eau de Toilette x 100 ml", "Dior")
    assert a == clave("SAUVAGE EDT 100ML", "DIOR"), a
    assert clave("Sauvage EDP 100 ml", "Dior") != a
    f = CAT["perfumes"]["filtro"]
    assert not pasa_filtro({"nombre": "Perfume Capilar Herbal 90 ml", "categorias": ""}, f)
    assert pasa_filtro({"nombre": "Sauvage", "categorias": "/Fragancias/"}, f)
    sub = lambda n, c="ropa": subcategoria({"nombre": n, "categorias": ""}, CAT[c].get("subcategorias"))
    assert sub("Zapatillas Nike Air Max") == "zapatillas"
    assert sub("Pantalón Jogging Topper") == "pantalones", sub("Pantalón Jogging Topper")
    assert sub("Remera Adidas Essentials") == "remeras"
    assert sub("Buzo Canguro Puma") == "buzos"
    assert sub("Gorra New Era") == "accesorios"
    assert sub("Good Girl Eau de Parfum Mujer", "perfumes") == "mujer"
    assert sub("Invictus EDT for men", "perfumes") == "hombre"
    assert sub("Eros pour Femme", "perfumes") == "mujer"
    assert sub("CK One EDT", "perfumes") == "unisex"
    assert sub("Protector Solar FPS 50 Facial", "maquillaje") == "solar"
    assert sub("Labial Matte Maybelline", "maquillaje") == "labios"
    assert sub("Serum Ácido Hialurónico", "maquillaje") == "skincare"
    assert pasa_filtro({"nombre": "Celular Samsung Galaxy A15", "categorias": ""}, CAT["tecnologia"]["filtro"])
    assert not pasa_filtro({"nombre": "Funda Celular Samsung", "categorias": ""}, CAT["tecnologia"]["filtro"])


def test_pipeline():
    tmp = Path(tempfile.mkdtemp())
    (tmp / "data").mkdir(); (tmp / "web" / "data").mkdir(parents=True)
    tiendas = {"a": {"id": "a", "nombre": "Tienda A", "plataforma": "vtex", "url": "https://a"},
               "b": {"id": "b", "nombre": "Tienda B", "plataforma": "vtex", "url": "https://b"},
               "z": {"id": "z", "nombre": "Zapas", "plataforma": "vtex", "url": "https://z"},
               "caida": {"id": "caida", "nombre": "Caída", "plataforma": "vtex", "url": "https://caida"}}
    cats = [dict(CAT["perfumes"], tiendas=["a", "b"]), dict(CAT["ropa"], tiendas=["z", "caida"])]
    corridas = [(200000, 200000, 150000, 300000, 100000)] * 3 + [(140000, 200000, 150000, 500000, 70000)]
    base = datetime.now(timezone.utc) - timedelta(days=4)

    def caida(url, params=None, **k):
        if "caida" in url:
            return None
        return ok(url, params)

    with mock.patch.object(main, "RAIZ", tmp), mock.patch.object(vtex, "get") as g:
        for i, (ps, ls, pi, li, pz) in enumerate(corridas):
            ok = fake_get_factory({
                "a": [producto_vtex("1", "Sauvage Eau de Toilette", "Dior", [("1", "100 ml", ps, ls)]),
                      producto_vtex("2", "Invictus EDT", "Paco Rabanne", [("2", "100 ml", pi, li)]),
                      producto_vtex("9", "Perfume Capilar Herbal", "Herbal", [("9", "90 ml", 100, 200)], "/Pelo/")],
                "b": [producto_vtex("7", "SAUVAGE EDT", "DIOR", [("7", "100 ml", 190000, 190000)])],
                "z": [producto_vtex("50", "Zapatillas Nike Air Max", "Nike",
                                    [("501", "Zapatillas Nike Air Max - 40", pz, 100000),
                                     ("502", "Zapatillas Nike Air Max - 41", pz + 5000, 100000)], "/Calzado/")],
            })
            g.side_effect = caida
            fecha = (base + timedelta(days=i)).replace(microsecond=0).isoformat()
            with mock.patch.object(db, "ahora", return_value=fecha):
                con, vistos, resumen, f = main.scrapear(tiendas, cats)
                main.analizar(con, vistos, tiendas, cats, f, resumen)

    web = tmp / "web" / "data"
    perf = {p["id"]: p for p in json.loads((web / "perfumes.json").read_text())["productos"]}
    assert "a:9" not in perf, "el perfume capilar debió filtrarse"
    s, inv, sb = perf["a:1"], perf["a:2"], perf["b:7"]
    assert s["descuento"] == 0.3 and s["descuento_real"] == 0.3 and s["minimo_historico"], s
    assert s["es_el_mas_barato"] and s["otras_tiendas"][0]["tienda"] == "Tienda B"
    assert sb["otras_tiendas"][0]["precio"] == 140000
    assert inv["descuento"] == 0.7 and inv["descuento_real"] == 0.0, inv
    assert {"precio_lista_inflado", "descuento_muy_alto"} <= set(inv["alertas"])
    # stock e historial con fechas: solo los cambios de precio (3 días a 200k y después baja a 140k)
    assert s["stock"] == 5, s["stock"]
    assert [h[1] for h in s["historial"]] == [200000, 140000], s["historial"]
    assert s["historial"][0][0] == s["desde"] and s["historial"][1][0][:10] > s["desde"][:10]
    assert s["minimo_60d"] == 140000 and s["minimo_60d_fecha"] == s["historial"][-1][0]
    assert [h[1] for h in sb["historial"]] == [190000, 190000], sb["historial"]  # sin cambios: primero y último
    # "Más recientes": la oferta de s empezó con la baja a 140k; sb nunca cambió (cuenta desde que apareció)
    assert s["oferta_desde"] == s["historial"][1][0] and sb["oferta_desde"] == sb["desde"]

    ropa = json.loads((web / "ropa.json").read_text())
    assert len(ropa["productos"]) == 1, "los talles deben agruparse en una sola tarjeta"
    zap = ropa["productos"][0]
    assert zap["precio"] == 70000 and zap["variantes"] == ["40", "41"] and zap["subcategoria"] == "zapatillas", zap
    assert zap["descuento_real"] == 0.3
    assert zap["stock"] == 10, "en ropa el stock es la suma de todos los talles"
    assert ropa["resumen"]["subcategorias"][0] == {"id": "zapatillas", "nombre": "Zapatillas", "productos": 1}

    top = json.loads((web / "ofertas.json").read_text())["productos"]
    ids = [p["id"] for p in top]
    assert "a:1" in ids and "ropa:z:p50" in ids and "a:2" not in ids, ids
    baj = [p["id"] for p in json.loads((web / "bajaron.json").read_text())["productos"]]
    assert "a:1" in baj and "a:2" not in baj, baj   # a:1 bajó 30% en la última corrida; a:2 tiene alertas
    indice = json.loads((web / "indice.json").read_text())
    assert [c["id"] for c in indice["categorias"]] == ["perfumes", "ropa"]
    filas = sqlite3.connect(tmp / "data" / "precios.db").execute("select count(*) from precios").fetchone()[0]
    assert filas == 4 * 4, filas
    shutil.rmtree(tmp)
    print("Pipeline OK | top:", ids)


if __name__ == "__main__":
    test_normalizacion(); print("Normalización y subcategorías OK")
    test_pipeline()


def test_oferta_desde_ignora_subas():
    from scraper.main import _oferta_desde
    h = lambda *ps: [{"fecha": f"2026-12-{10 + i:02d}T00:00:00+00:00", "precio": x} for i, x in enumerate(ps)]
    assert _oferta_desde(h(100, 100, 80, 80)) == "2026-12-12T00:00:00+00:00"   # bajó el 12
    assert _oferta_desde(h(100, 80, 120)) == "2026-12-10T00:00:00+00:00"       # subió: no es oferta nueva
    assert _oferta_desde(h(90)) == "2026-12-10T00:00:00+00:00"
