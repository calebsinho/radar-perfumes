import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from scraper.normalizar import clave


def test_no_rompe_claves_normales():
    assert clave("Perfume Hombre 1 Million EDT x 100 ml - Paco Rabanne", "Paco Rabanne") == "paco rabanne|1 million|edt|100"
    assert clave("Good Girl EDP 80 ml", "Carolina Herrera") == "carolina herrera|good girl|edp|80"


def test_subcategoria_y_filtro_tecnologia():
    import json
    from scraper.normalizar import subcategoria, pasa_filtro
    cat = [x for x in json.load(open("config/categorias.json"))["categorias"] if x["id"] == "tecnologia"][0]
    sub = lambda n: subcategoria({"nombre": n, "categorias": ""}, cat["subcategorias"])
    assert sub("Mochila Porta Notebook 15") == "accesorios"
    assert sub("Mini Pc Intel I7 16gb Ssd 1tb Monitor Vesa") == "pc"
    assert sub("Memoria Patriot DDR5 32GB") == "componentes"
    assert sub("Parlante T6 Plus Bluetooth") == "audio"
    assert sub("Router Mesh Tp-Link Deco") == "redes"
    assert sub("Auriculares Xiaomi Redmi Buds 8") == "audio"
    assert sub("Tablet Samsung Galaxy Tab A9") == "tablets"
    assert not pasa_filtro({"nombre": "Tableta de chocolate Nestlé 90 grs", "categorias": ""}, cat["filtro"])
    assert not pasa_filtro({"nombre": "Bicicleta Fija Indoor Spinning", "categorias": "monitor"}, cat["filtro"])
    assert pasa_filtro({"nombre": "Tablet Samsung Galaxy Tab A9", "categorias": ""}, cat["filtro"])
