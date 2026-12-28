"""Prueba la alarma (ntfy + ráfaga de Telegram) sin conectarse a nada."""
import sqlite3
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scraper import alarma  # noqa: E402


def oferta(id_, desc, precio, nombre="Placa de video GTX", alertas=()):
    return {"id": id_, "categoria": "tecnologia", "clave": f"gtx|{nombre.lower()}||", "nombre": nombre, "marca": "Nvidia",
            "tienda_nombre": "Tienda", "url": "https://t.com/x", "imagen": "", "precio": precio, "precio_lista": precio * 10,
            "descuento_real": desc, "alertas": list(alertas)}


def test_alarma(monkeypatch):
    monkeypatch.setenv("NTFY_TOPIC", "secreto123")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "T")
    monkeypatch.delenv("ALARMA_CHAT_ID", raising=False)
    monkeypatch.setattr(alarma.time, "sleep", lambda s: None)
    llamadas = []
    monkeypatch.setattr(alarma.requests, "post", lambda url, **kw: llamadas.append((url, kw)) or mock.Mock(raise_for_status=lambda: None))
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE tg_alarma (chat_id INTEGER PRIMARY KEY)"); con.execute("INSERT INTO tg_alarma VALUES (42)")
    ofertas = [oferta("a", 0.90, 30000), oferta("b", 0.80, 5000, "Raro", alertas=["descuento_muy_alto"]), oferta("c", 0.60, 100, "Medias")]
    assert alarma.avisar(con, ofertas) == 2                      # la de 60% no suena; la rara sí
    ntfy = [kw["json"] for u, kw in llamadas if u == "https://ntfy.sh/"]
    assert len(ntfy) == 2 and ntfy[0]["priority"] == 5 and ntfy[0]["topic"] == "secreto123" and "-90%" in ntfy[0]["title"]
    assert "verificá" in ntfy[1]["message"]
    tg = [kw["json"] for u, kw in llamadas if "api.telegram.org" in u]
    assert len(tg) == 40 and all(str(t["chat_id"]) == "42" for t in tg)   # 20 mensajes por oferta
    llamadas.clear()
    assert alarma.avisar(con, ofertas) == 0 and not llamadas      # no repite lo ya avisado


def test_sin_config(monkeypatch):
    for v in ("NTFY_TOPIC", "ALARMA_CHAT_ID"):
        monkeypatch.delenv(v, raising=False)
    assert alarma.avisar(sqlite3.connect(":memory:"), [oferta("a", 0.9, 1)]) == 0
