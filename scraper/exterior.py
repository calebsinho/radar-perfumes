"""Productos del exterior (DHGate vía feed de Indoleads).

Baja el CSV (el link va en el secreto DHGATE_FEED_URL, nunca en el código), se queda con una muestra
chica y ordenada por categoría, saca las marcas famosas (en DHGate muchas son réplicas) y escribe
web/data/exterior_productos.json. Si algo falla, no toca nada y la web sigue como estaba.
"""
import csv
import hashlib
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "web" / "data" / "exterior_productos.json"
POR_CATEGORIA = 300

# nombre de la columna -> posibles nombres en el CSV
ALIAS = {
    "id": ["sku", "id", "product_id", "productid"],
    "nombre": ["title", "name", "product_name"],
    "precio": ["price", "sale_price", "current_price"],
    "moneda": ["currency"],
    "url": ["url", "link", "product_url", "deeplink", "tracking_url"],
    "imagen": ["image", "image_url", "picture", "image_link"],
    "categoria": ["category", "categories", "category_name"],
}

# categoría -> palabras (en inglés, como vienen los títulos). Gana la primera que aparezca.
CATEGORIAS = {
    "calzado": ["sneaker", "shoes", "boots", "sandals", "slippers", "loafers", "running shoe"],
    "ropa": ["hoodie", "jacket", "t-shirt", "tshirt", "shirt", "dress", "jeans", "pants", "shorts",
             "sweater", "coat", "leggings", "tracksuit", "swimsuit"],
    "tecnologia": ["earbuds", "headphone", "earphone", "bluetooth", "speaker", "smart watch", "smartwatch",
                   "power bank", "charger", "phone case", "keyboard", "mouse", "webcam", "tws", "led strip", "usb"],
    "relojes": ["watch", "wristwatch"],
    "belleza": ["makeup", "lipstick", "foundation", "eyeshadow", "mascara", "serum", "skin care", "skincare",
                "face mask", "brush set", "nail", "hair dryer", "straightener"],
    "bolsos": ["backpack", "handbag", "wallet", "crossbody", "luggage", "tote bag", "shoulder bag"],
}
NOMBRES = {"calzado": "Zapatillas y calzado", "ropa": "Ropa", "tecnologia": "Tecnología",
           "relojes": "Relojes", "belleza": "Belleza", "bolsos": "Bolsos y mochilas"}

# Marcas famosas y palabras típicas de réplicas: se descartan para no promocionar falsificaciones
EXCLUIR = ["nike", "adidas", "jordan", "yeezy", "gucci", "louis vuitton", "lv ", "chanel", "dior", "prada",
           "balenciaga", "supreme", "rolex", "omega", "cartier", "hermes", "burberry", "versace", "fendi",
           "apple", "iphone", "airpods", "samsung", "galaxy", "huawei", "sony", "bose", "beats", "dyson",
           "puma", "new balance", "converse", "vans", "north face", "moncler", "canada goose", "off white",
           "off-white", "ysl", "lululemon", "under armour", "fila", "reebok", "asics", "stussy", "bape",
           "original", "authentic", "genuine", "replica", "1:1", "aaa", "mirror", "high quality brand",
           "disney", "marvel", "pokemon", "hello kitty", "nfl", "nba"]


def _norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s).strip()


def _columnas(cabecera):
    idx = {_norm(c): i for i, c in enumerate(cabecera)}
    res = {}
    for campo, nombres in ALIAS.items():
        for n in nombres:
            if n in idx:
                res[campo] = idx[n]
                break
    return res


def _categoria(titulo, cat_feed):
    t = " " + _norm(titulo) + " "
    mejor, pos = None, 10**9
    for c, palabras in CATEGORIAS.items():
        for p in palabras:
            i = t.find(" " + p) if " " not in p else t.find(p)
            if i != -1 and i < pos:
                mejor, pos = c, i
    return mejor


def _limpio(titulo):
    t = _norm(titulo)
    return not any((" " + p.strip() + " ") in (" " + t + " ") if len(p.strip()) <= 3 else p in t for p in EXCLUIR)


def procesar(filas, cabecera):
    col = _columnas(cabecera)
    faltan = [c for c in ("nombre", "precio", "url", "imagen") if c not in col]
    if faltan:
        raise RuntimeError(f"El CSV no tiene las columnas {faltan}. Cabecera: {cabecera[:12]}")
    por_cat, vistos = {c: [] for c in CATEGORIAS}, set()
    for f in filas:
        try:
            nombre = f[col["nombre"]].strip()
            precio = float(f[col["precio"]].replace(",", "."))
            url, img = f[col["url"]].strip(), f[col["imagen"]].strip()
        except (IndexError, ValueError):
            continue
        if col.get("moneda") is not None and f[col["moneda"]].strip().upper() not in ("USD", ""):
            continue
        if not nombre or precio <= 0.5 or precio > 300 or not url.startswith("http") or not img.startswith("http"):
            continue
        if not _limpio(nombre):
            continue
        cat = _categoria(nombre, f[col["categoria"]] if "categoria" in col and col["categoria"] < len(f) else "")
        if not cat:
            continue
        clave = _norm(nombre)[:60]
        if clave in vistos:
            continue
        vistos.add(clave)
        pid = f[col["id"]].strip() if "id" in col and col["id"] < len(f) else clave
        por_cat[cat].append({
            "id": hashlib.md5(pid.encode()).hexdigest()[:10],
            "nombre": nombre[:120], "precio_usd": round(precio, 2),
            "imagen": img.replace("http://", "https://", 1), "url": url, "categoria": cat,
        })
    salida = []
    for cat, lista in por_cat.items():
        # muestra estable: ordenada por un hash del id (no siempre los más baratos)
        lista.sort(key=lambda p: p["id"])
        salida += lista[:POR_CATEGORIA]
    return salida


def main():
    url = os.environ.get("DHGATE_FEED_URL", "").strip()
    if not url:
        print("Exterior: sin DHGATE_FEED_URL, se omite")
        return 0
    try:
        with requests.get(url, stream=True, timeout=120) as r:
            r.raise_for_status()
            lineas = (l.decode("utf-8", "ignore") for l in r.iter_lines())
            csv.field_size_limit(10**8)
            lector = csv.reader(lineas)
            cabecera = next(lector)
            productos = procesar(lector, cabecera)
    except Exception as e:
        print(f"✗ Exterior: {e}")
        return 0   # nunca frena la actualización del resto
    if len(productos) < 20:
        print(f"✗ Exterior: muy pocos productos ({len(productos)}), no se publica")
        return 0
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    SALIDA.write_text(json.dumps({"categorias": [{"id": c, "nombre": n} for c, n in NOMBRES.items()],
                                  "productos": productos}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"✓ Exterior: {len(productos)} productos")
    return 0


if __name__ == "__main__":
    sys.exit(main())
