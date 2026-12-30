import json
import sqlite3

from scraper import vigilar

V = [{"nombre": "Dell Pro Plus", "tienda": "oncity", "contiene": ["dell", "pro plus", "u5-238v", "32gb", "ssd1tb"], "rafaga": 3}]


def _p(nombre="Notebook Dell 14 Pro Plus U5-238V 32GB SSD1TB NPU Win11Pro", precio=100.0):
    return {"id": "tecnologia:oncity:1", "tienda": "oncity", "tienda_nombre": "OnCity", "nombre": nombre, "precio": precio,
            "precio_lista": 200.0, "url": "https://x/p", "categoria": "tecnologia", "clave": "dell|x"}


def test_coincide():
    v = V[0]
    assert vigilar.coincide(_p(), v)
    assert vigilar.coincide(_p("NOTEBOOK DELL 14 PRO PLUS U5 238V 32 GB SSD 1TB"), v)
    assert not vigilar.coincide(_p("Notebook Dell 14 Pro U5-235U 16GB SSD512GB"), v)
    assert not vigilar.coincide({**_p(), "tienda": "fravega"}, v)


def test_avisa_una_vez_por_aparicion(tmp_path, monkeypatch):
    f = tmp_path / "v.json"
    f.write_text(json.dumps(V))
    enviados = []
    monkeypatch.setattr(vigilar, "_rafaga", lambda p, v, t, c, n: enviados.append(n))
    monkeypatch.setattr(vigilar, "link", lambda p: "l")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("ALARMA_CHAT_ID", "1")
    monkeypatch.delenv("NTFY_TOPIC", raising=False)
    con = sqlite3.connect(":memory:")
    otro = {**_p("Heladera x"), "id": "electro:oncity:9"}
    assert vigilar.avisar(con, [otro], f) == 0        # todavía no está
    assert vigilar.avisar(con, [_p(), otro], f) == 1  # aparece
    assert vigilar.avisar(con, [_p(precio=1.0), otro], f) == 0  # sigue publicado, no repite aunque cambie el precio
    assert vigilar.avisar(con, [otro], f) == 0        # desaparece
    assert vigilar.avisar(con, [_p(), otro], f) == 1  # vuelve a publicarse
    assert enviados == [3, 3]
