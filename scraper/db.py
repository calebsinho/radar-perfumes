"""Base SQLite con historial de precios. El historial es lo que permite detectar descuentos falsos."""
import json
import sqlite3
from datetime import datetime, timedelta, timezone

ESQUEMA = """
CREATE TABLE IF NOT EXISTS productos (
    id TEXT PRIMARY KEY, tienda TEXT, nombre TEXT, marca TEXT, url TEXT, imagen TEXT,
    clave TEXT, ml INTEGER, visto_por_ultima_vez TEXT, disponible INTEGER,
    categoria TEXT, subcategoria TEXT, variantes TEXT, stock INTEGER, cuotas INTEGER, envio_gratis INTEGER
);
CREATE TABLE IF NOT EXISTS precios (
    producto_id TEXT, fecha TEXT, precio REAL, precio_lista REAL
);
CREATE INDEX IF NOT EXISTS idx_precios ON precios(producto_id, fecha);
CREATE INDEX IF NOT EXISTS idx_clave ON productos(clave);
-- cuánto tardó cada tienda+categoría la última vez (para arrancar primero las más lentas)
CREATE TABLE IF NOT EXISTS tiempos (tienda TEXT, categoria TEXT, segundos REAL, PRIMARY KEY (tienda, categoria));
"""


def ahora():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def conectar(ruta):
    con = sqlite3.connect(ruta)
    con.row_factory = sqlite3.Row
    con.executescript(ESQUEMA)
    # Bases viejas (solo perfumes) no tienen estas columnas: se agregan sin perder el historial
    for col, tipo in (("categoria", "TEXT"), ("subcategoria", "TEXT"), ("variantes", "TEXT"), ("stock", "INTEGER"),
                      ("cuotas", "INTEGER"), ("envio_gratis", "INTEGER")):
        try:
            con.execute(f"ALTER TABLE productos ADD COLUMN {col} {tipo}")
        except sqlite3.OperationalError:
            pass
    con.execute("UPDATE productos SET categoria='perfumes' WHERE categoria IS NULL")
    return con


def podar(con, dias=60):
    """Borra precios de más de 60 días y productos que no aparecen hace 30, para que la base no crezca sin fin."""
    limite = (datetime.now(timezone.utc) - timedelta(days=dias)).isoformat()
    con.execute("DELETE FROM precios WHERE fecha < ?", (limite,))
    viejo = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
    con.execute("DELETE FROM productos WHERE visto_por_ultima_vez < ?", (viejo,))
    con.commit()
    con.execute("VACUUM")


def guardar(con, p, fecha):
    con.execute(
        """INSERT INTO productos (id, tienda, nombre, marca, url, imagen, clave, ml, visto_por_ultima_vez, disponible,
                                categoria, subcategoria, variantes, stock, cuotas, envio_gratis)
           VALUES (:id,:tienda,:nombre,:marca,:url,:imagen,:clave,:ml,:fecha,:disponible,:categoria,:subcategoria,:variantes,:stock,:cuotas,:envio_gratis)
           ON CONFLICT(id) DO UPDATE SET nombre=excluded.nombre, marca=excluded.marca, url=excluded.url,
             imagen=excluded.imagen, clave=excluded.clave, ml=excluded.ml,
             visto_por_ultima_vez=excluded.visto_por_ultima_vez, disponible=excluded.disponible,
             categoria=excluded.categoria, subcategoria=excluded.subcategoria, variantes=excluded.variantes,
             stock=excluded.stock, cuotas=excluded.cuotas, envio_gratis=excluded.envio_gratis""",
        {**p, "fecha": fecha, "disponible": int(p["disponible"]), "stock": p.get("stock"),
         "cuotas": p.get("cuotas"), "envio_gratis": p.get("envio_gratis"),
         "variantes": json.dumps(p.get("variantes") or [], ensure_ascii=False)},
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
