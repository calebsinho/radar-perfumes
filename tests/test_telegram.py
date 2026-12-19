"""Prueba los avisos de Telegram sin conectarse a Telegram (API simulada)."""
import sqlite3
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scraper import telegram  # noqa: E402


def oferta(id_, desc_real, precio, nombre="Zapatillas Puma Court", alertas=()):
    return {"id": id_, "categoria": "ropa", "clave": f"puma|{nombre.lower()}||", "nombre": nombre, "marca": "Puma",
            "tienda_nombre": "Puma", "url": "https://ar.puma.com/x", "imagen": "", "precio": precio, "precio_lista": precio * 2,
            "descuento_real": desc_real, "alertas": list(alertas), "subcategoria": "zapatillas", "minimo_historico": True}


class Falso:
    def __init__(self, updates):
        self.updates, self.enviados = updates, []

    def __call__(self, url, json=None, timeout=None):
        metodo = url.rsplit("/", 1)[1]
        res = self.updates if metodo == "getUpdates" else True
        if metodo == "getUpdates":
            self.updates = []
        else:
            self.enviados.append((json["chat_id"], json.get("text") or json.get("caption")))
        return mock.Mock(status_code=200, json=lambda: {"ok": True, "result": res})


def test_telegram():
    con = sqlite3.connect(":memory:")
    ups = [{"update_id": 5, "message": {"chat": {"id": 111}, "text": "/start"}},
           {"update_id": 6, "message": {"chat": {"id": 222}, "text": "/minimo 50"}},
           {"update_id": 7, "message": {"chat": {"id": 333}, "text": "/buscar perfume"}}]
    f = Falso(ups)
    ofertas = [oferta("a", 0.45, 1000), oferta("b", 0.40, 900),  # mismo modelo: va la más barata (b)
               oferta("c", 0.35, 500, "Remera Puma Ess"), oferta("d", 0.9, 10, "Raro", alertas=["descuento_muy_alto"]),
               oferta("e", 0.10, 100, "Medias Puma")]
    with mock.patch.object(telegram.requests, "post", side_effect=f):
        telegram.avisar(con, ofertas, token="T")
    ofertas_111 = [t for c, t in f.enviados if c == 111 and t.startswith("🔥")]
    assert len(ofertas_111) == 2 and "-40% real" in ofertas_111[0] and "Remera" in ofertas_111[1], ofertas_111
    assert "#ropa/ropa%7Cpuma%7C" in ofertas_111[0], ofertas_111[0]   # link a la tarjeta en la web
    assert not [t for c, t in f.enviados if c == 222 and t.startswith("🔥")]   # pidió 50% o más
    assert not [t for c, t in f.enviados if c == 333 and t.startswith("🔥")]   # solo perfumes
    assert any(c == 222 and "ahora: 50%" in t for c, t in f.enviados)  # respuesta al comando
    # segunda vuelta: una baja chica (900 -> 850, ~6%) no alcanza para repetir
    f.enviados = []
    ofertas[1]["precio"] = 850
    with mock.patch.object(telegram.requests, "post", side_effect=f):
        telegram.avisar(con, ofertas, token="T")
    assert not f.enviados, f.enviados
    # tercera vuelta: bajó 10% o más desde que se mandó (900 -> 800): se vuelve a avisar
    ofertas[1]["precio"] = 800
    with mock.patch.object(telegram.requests, "post", side_effect=f):
        telegram.avisar(con, ofertas, token="T")
    assert [c for c, t in f.enviados] == [111], f.enviados
    assert con.execute("SELECT valor FROM tg_estado").fetchone()[0] == "8"
    # sin token no hace nada
    assert telegram.avisar(con, ofertas, token="") == 0


HID_JS = "8c82c8f12efa854a"  # salida de hid() de index.html (node) para esa clave


def test_alertas():
    """Botón "Avisame" de la web: /start a<id>_<precio> crea la alerta y avisa UNA vez al llegar al precio."""
    con = sqlite3.connect(":memory:")
    ofertas = [oferta("a", 0.2, 1000), oferta("b", 0.1, 900, "Remera Puma Ess")]
    h = telegram.hid(telegram.modelo_de(ofertas[0]))
    assert len(h) == 16
    # mismo resultado que hid() de la web (index.html): vector calculado con node
    assert telegram.hid("ropa|puma|zapatillas puma court|") == HID_JS, telegram.hid("ropa|puma|zapatillas puma court|")
    ups = [{"update_id": 1, "message": {"chat": {"id": 9}, "text": f"/start a{h}_800"}},
           {"update_id": 2, "message": {"chat": {"id": 8}, "text": "/start a0000000000000000_800"}}]
    f = Falso(ups)
    with mock.patch.object(telegram.requests, "post", side_effect=f):
        telegram.avisar(con, ofertas, token="T")
    assert any(c == 9 and "Te aviso una vez" in t and "$800" in t for c, t in f.enviados), f.enviados
    assert any(c == 8 and "No encontré" in t for c, t in f.enviados), f.enviados
    assert con.execute("SELECT activo FROM tg_chats WHERE chat_id=9").fetchone()[0] == 0   # no quedó suscripto a las promos
    assert not [1 for c, t in f.enviados if c == 9 and t.startswith("🔥")]                  # todavía está a $1000
    # baja a $750: llega el aviso, una sola vez
    f.enviados = []
    ofertas[0]["precio"] = 750
    with mock.patch.object(telegram.requests, "post", side_effect=f):
        telegram.avisar(con, ofertas, token="T")
        telegram.avisar(con, ofertas, token="T")
    assert len([1 for c, t in f.enviados if c == 9 and t.startswith("🔥")]) == 1, f.enviados
    assert any(c == 9 and "Bajó al precio que pediste" in t for c, t in f.enviados)


if __name__ == "__main__":
    test_telegram()
    test_alertas()
    print("Telegram OK")


def test_canal_no_repite(monkeypatch):
    """El canal público no vuelve a publicar la misma oferta en corridas siguientes."""
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "@canal")
    con = sqlite3.connect(":memory:")
    ofertas = [oferta("a", 0.45, 1000), oferta("c", 0.40, 500, "Remera Puma Ess")]
    f = Falso([])
    for _ in range(3):   # tres corridas con las mismas ofertas
        with mock.patch.object(telegram.requests, "post", side_effect=f), mock.patch("time.sleep"):
            telegram.avisar(con, ofertas, token="T")
    canal = [t for c, t in f.enviados if c == "@canal"]
    assert len(canal) == 2, canal
    # el mismo producto con otro nombre (otra clave de modelo) tampoco se repite: se reconoce por su id
    f.enviados = []
    ofertas[0]["nombre"], ofertas[0]["clave"] = "Puma Court Classic", "puma|court classic||"
    with mock.patch.object(telegram.requests, "post", side_effect=f), mock.patch("time.sleep"):
        telegram.avisar(con, ofertas, token="T")
    assert not [t for c, t in f.enviados if c == "@canal"], f.enviados


def _maq(id_, marca, desc_real, categoria="maquillaje"):
    p = oferta(id_, desc_real, 1000, f"Base {marca} {id_}")
    p.update({"marca": marca, "categoria": categoria, "clave": f"{marca.lower()}|base {id_}||"})
    return p


def test_canal_maquillaje_2_por_marca_en_el_dia(monkeypatch):
    """En maquillaje, una misma marca sale como mucho 2 veces por día; las otras categorías no tienen tope."""
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "@canal")
    con = sqlite3.connect(":memory:")
    ofertas = ([_maq(f"m{i}", "Maybelline", 0.60 - i / 100) for i in range(6)]
               + [_maq(f"r{i}", "Puma", 0.50 - i / 100, "ropa") for i in range(6)])
    f = Falso([])
    for _ in range(3):   # tres corridas en el mismo día
        with mock.patch.object(telegram.requests, "post", side_effect=f), mock.patch("time.sleep"):
            telegram.avisar(con, ofertas, token="T")
    canal = [t for c, t in f.enviados if c == "@canal"]
    assert sum("Base Maybelline" in t for t in canal) == 2, canal
    assert sum("Base Puma" in t for t in canal) == 6, canal


def test_canal_pigmento_2_por_dia(monkeypatch):
    """Pigmento sale como mucho 2 veces por día en el canal, sea cual sea la marca o la categoría."""
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "@canal")
    con = sqlite3.connect(":memory:")
    ofertas = []
    for i, marca in enumerate(["Risque", "Shiseido", "Mine", "Dior"]):
        p = _maq(f"maquillaje:pigmento:{i}", marca, 0.60 - i / 100, "maquillaje" if i < 3 else "perfumes")
        p.update({"tienda": "pigmento", "tienda_nombre": "Pigmento"})
        ofertas.append(p)
    ofertas += [_maq(f"o{i}", f"Otra{i}", 0.40 - i / 100) for i in range(4)]
    f = Falso([])
    for _ in range(2):
        with mock.patch.object(telegram.requests, "post", side_effect=f), mock.patch("time.sleep"):
            telegram.avisar(con, ofertas, token="T")
    canal = [t for c, t in f.enviados if c == "@canal"]
    assert sum("Pigmento" in t for t in canal) == 2, canal
    assert len(canal) == 6, canal
