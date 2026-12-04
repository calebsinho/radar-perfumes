from scraper.exterior import procesar

CAB = ["sku", "title", "description", "price", "currency", "url", "image"]


def _f(i, titulo, precio="12.5", moneda="USD"):
    return [str(i), titulo, "desc", precio, moneda, f"https://t.example/{i}", f"http://img.example/{i}.jpg"]


def test_filtra_marcas_y_clasifica():
    filas = [_f(1, "Men Running Sneakers Breathable"), _f(2, "Nike Air Max Sneakers"),
             _f(3, "Original Huawei Watch GT"), _f(4, "Bluetooth Earbuds TWS Wireless"),
             _f(5, "Smart Watch Sport", moneda="EUR"), _f(6, "Women Hoodie Winter", precio="0")]
    r = procesar(iter(filas), CAB)
    nombres = {p["nombre"]: p["categoria"] for p in r}
    assert nombres == {"Men Running Sneakers Breathable": "calzado", "Bluetooth Earbuds TWS Wireless": "tecnologia"}
    assert all(p["imagen"].startswith("https://") for p in r)


def test_sin_duplicados_y_columnas():
    r = procesar(iter([_f(1, "Leather Wallet Men"), _f(2, "Leather Wallet Men")]), CAB)
    assert len(r) == 1 and r[0]["categoria"] == "bolsos"
    import pytest
    with pytest.raises(RuntimeError):
        procesar(iter([]), ["a", "b"])
