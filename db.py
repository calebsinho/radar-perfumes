"""Base SQLite con historial de precios. El historial es lo que permite detectar descuentos falsos."""
import sqlite3
from datetime import datetime, timedelta, timezone

ESQUEMA = """
CREATE TABLE IF NOT EXISTS productos (
    id TEXT PRIMARY KEY, tienda TEXT, nombre TEXT, marca TEXT, url TEXT, imagen TEXT,
    clave TEXT, ml INTEGER, visto_por_ultima_vez TEXT, disponible INTEGER
);
CREATE TABLE IF NOT EXISTS precios (
    producto_id TEXT, fecha TEXT, precio REAL, precio_lista REAL
);
CREATE INDEX IF NOT EXISTS idx_precios ON precios(producto_id, fecha);
CREATE INDEX IF NOT EXISTS idx_clave ON productos(clave);
"""


def ahora():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def conectar(ruta):
    con = sqlite3.connect(ruta)
    con.row_factory = sqlite3.Row
    con.executescript(ESQUEMA)
    return con


def guardar(con, p, fecha):
    con.execute(
        """INSERT INTO productos VALUES (:id,:tienda,:nombre,:marca,:url,:imagen,:clave,:ml,:fecha,:disponible)
           ON CONFLICT(id) DO UPDATE SET nombre=excluded.nombre, marca=excluded.marca, url=excluded.url,
             imagen=excluded.imagen, clave=excluded.clave, ml=excluded.ml,
             visto_por_ultima_vez=excluded.visto_por_ultima_vez, disponible=excluded.disponible""",
        {**p, "fecha": fecha, "disponible": int(p["disponible"])},
    )
    ultimo = con.execute(
        "SELECT precio, precio_lista, fecha FROM precios WHERE producto_id=? ORDER BY fecha DESC LIMIT 1", (p["id"],)
    ).fetchone()
    # Solo guarda una fila nueva si cambió el precio o pasaron 24 h (así la base no crece de más)
    if (ultimo is None or ultimo["precio"] != p["precio"] or ultimo["precio_lista"] != p["precio_lista"]
            or datetime.fromisoformat(ultimo["fecha"]) <= datetime.fromisoformat(fecha) - timedelta(hours=23)):
        con.execute("INSERT INTO precios VALUES (?,?,?,?)", (p["id"], fecha, p["precio"], p["precio_lista"]))


def historial(con, producto_id, dias=30):
    desde = (datetime.now(timezone.utc) - timedelta(days=dias)).isoformat()
    return con.execute(
        "SELECT fecha, precio, precio_lista FROM precios WHERE producto_id=? AND fecha>=? ORDER BY fecha",
        (producto_id, desde),
    ).fetchall()
