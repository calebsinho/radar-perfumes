"""Prueba de punta a punta sin internet: simula una tienda VTEX en 4 corridas distintas."""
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
from scraper.normalizar import clave, es_perfume  # noqa: E402


def producto_vtex(sku, nombre, marca, precio, lista, cat="/Fragancias/Perfumes Hombre/"):
    return {"productName": nombre, "brand": marca, "link": f"https://x/{sku}/p", "categories": [cat],
            "items": [{"itemId": sku, "name": "100 ml", "images": [{"imageUrl": "https://x/i.jpg"}],
                       "sellers": [{"commertialOffer": {"Price": precio, "ListPrice": lista, "IsAvailable": True}}]}]}


class Resp:
    def __init__(self, data): self.status_code, self._d = 200, data
    def json(self): return self._d


def fake_get_factory(catalogos):
    def fake_get(url, params=None, **k):
        tienda = url.split("//")[1].split("/")[0]
        return Resp(catalogos.get(tienda, []) if params["_from"] == 0 else [])
    return fake_get


def test_normalizacion():
    a = clave("Perfume Hombre Sauvage Eau de Toilette x 100 ml", "Dior")
    b = clave("SAUVAGE EDT 100ML", "DIOR")
    assert a == b, (a, b)
    assert clave("Sauvage EDP 100 ml", "Dior") != a
    f = {"incluir": ["perfum", "fragan"], "excluir": ["capilar"]}
    assert not es_perfume({"nombre": "Perfume Capilar Herbal 90 ml", "categorias": ""}, f)
    assert es_perfume({"nombre": "Sauvage", "categorias": "/Fragancias/"}, f)


def test_pipeline():
    tmp = Path(tempfile.mkdtemp())
    (tmp / "data").mkdir(); (tmp / "web" / "data").mkdir(parents=True)
    config = {"filtro": {"incluir": ["fragan", "perfum"], "excluir": ["capilar"]},
              "tiendas": [{"id": "a", "nombre": "Tienda A", "plataforma": "vtex", "url": "https://a"},
                          {"id": "b", "nombre": "Tienda B", "plataforma": "vtex", "url": "https://b"}]}
    # Historial: Sauvage en A siempre 200k; Invictus en A con "lista" inflada; en la última corrida baja Sauvage.
    corridas = [
        (200000, 200000, 150000, 300000),
        (200000, 200000, 150000, 300000),
        (200000, 200000, 150000, 300000),
        (140000, 200000, 150000, 500000),  # Sauvage baja de verdad; Invictus solo infla el tachado
    ]
    base = datetime.now(timezone.utc) - timedelta(days=4)
    with mock.patch.object(main, "RAIZ", tmp), mock.patch.object(vtex, "get") as g:
        for i, (ps, ls, pi, li) in enumerate(corridas):
            g.side_effect = fake_get_factory({
                "a": [producto_vtex("1", "Sauvage Eau de Toilette", "Dior", ps, ls),
                      producto_vtex("2", "Invictus EDT", "Paco Rabanne", pi, li),
                      producto_vtex("9", "Perfume Capilar Herbal", "Herbal", 100, 200, "/Pelo/")],
                "b": [producto_vtex("7", "SAUVAGE EDT", "DIOR", 190000, 190000)],
            })
            fecha = (base + timedelta(days=i)).replace(microsecond=0).isoformat()
            with mock.patch.object(db, "ahora", return_value=fecha):
                con, vistos, resumen, f = main.scrapear(config)
                main.analizar(con, vistos, config, f, resumen)

    out = json.loads((tmp / "web" / "data" / "ofertas.json").read_text())
    prods = {p["id"]: p for p in out["productos"]}
    assert "a:9" not in prods, "el perfume capilar debió filtrarse"
    s, inv, sb = prods["a:1"], prods["a:2"], prods["b:7"]
    assert s["descuento"] == 0.3 and s["descuento_real"] == 0.3 and s["minimo_historico"], s
    assert s["es_el_mas_barato"] and s["otras_tiendas"][0]["tienda"] == "Tienda B"
    assert sb["otras_tiendas"][0]["precio"] == 140000
    assert inv["descuento"] == 0.7 and inv["descuento_real"] == 0.0, inv
    assert "precio_lista_inflado" in inv["alertas"] and "descuento_muy_alto" in inv["alertas"]
    assert out["productos"][0]["id"] == "a:1", "la promo real debe quedar primera"
    filas = sqlite3.connect(tmp / "data" / "precios.db").execute("select count(*) from precios").fetchone()[0]
    assert filas == 4 + 4 + 4, filas  # 3 productos x 4 corridas (con 24 h de diferencia)
    shutil.rmtree(tmp)
    print("Pipeline OK:", s["nombre"], "→", s["precio"], "| Invictus marcado:", inv["alertas"])


if __name__ == "__main__":
    test_normalizacion(); print("Normalización OK")
    test_pipeline()
