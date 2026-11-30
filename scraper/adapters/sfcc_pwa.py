"""Tiendas Salesforce "PWA Kit" (sitio moderno en React), como Puma.

La página de búsqueda viene renderizada desde el servidor con un JSON adentro
(<script id="mobify-data">) que trae cada producto con c_salePrice (precio actual),
c_listPrice (precio de lista) y los talles. La página no deja paginar (ignora offset),
pero acepta limit=48, varios órdenes (sort) y filtros (refine). Combinando órdenes y
el filtro de % de descuento se cubren casi todas las ofertas sin necesitar login ni tokens.
"""
import json
import re
from urllib.parse import quote

from ..http import get
from .marcas import adivinar_marca

LIMITE = 48
RE_DATOS = re.compile(r'<script id="mobify-data"[^>]*>(.*?)</script>', re.S)
ORDENES = ["Popular", "Price-Low-High", "Price-High-Low", "NewArrivals"]
DESCUENTOS = ["20 - 30%", "30 - 40%", "40 - 50%", "50 - 60%", "60 - 70%"]


def _resultado(html):
    m = RE_DATOS.search(html)
    if not m:
        return None
    pila = [json.loads(m.group(1))]
    while pila:  # buscar el primer objeto con "hits" de productos, esté donde esté
        o = pila.pop()
        if isinstance(o, dict):
            if isinstance(o.get("hits"), list) and o["hits"] and "productId" in o["hits"][0]:
                return o
            pila.extend(o.values())
        elif isinstance(o, list):
            pila.extend(o)
    return {"hits": [], "total": 0}


def _producto(h, base, marca):
    venta = float(h.get("c_salePrice") or h.get("price") or 0)
    lista = float(h.get("c_listPrice") or venta)
    imgs = ((h.get("imageGroups") or [{}])[0].get("images") or [{}])
    talles = next((a["values"] for a in h.get("c_variationAttributes") or [] if a.get("id") == "size"), [])
    nombre = h.get("productName", "")
    return {
        "sku": h["productId"],
        "nombre": nombre,
        "marca": marca or adivinar_marca(nombre),
        "url": base + (h.get("c_canonicalUrl") or f"/search?q={quote(nombre)}"),
        "imagen": (imgs[0] or {}).get("link", ""),
        "precio": venta,
        "precio_lista": max(venta, lista),
        "disponible": True,
        "stock": None,
        "categorias": nombre,
        "variantes": [t.get("name", "") for t in talles][:15],
    }


def scrapear(tienda, cat):
    base = tienda["url"].rstrip("/")
    marca = tienda.get("marca", "")
    vistos = set()
    for termino in cat["terminos"]:
        for refine in [None] + DESCUENTOS:
            for i, orden in enumerate(ORDENES if refine is None else ORDENES[1:3]):
                url = f"{base}/search?q={quote(termino)}&limit={LIMITE}&sort={orden}"
                if refine:
                    url += "&refine=" + quote(f"c_discountPercentage={refine}")
                r = get(url)
                if r is None or r.status_code != 200:
                    if not vistos:
                        raise RuntimeError(f"HTTP {getattr(r, 'status_code', 'sin respuesta')} en la búsqueda")
                    break
                res = _resultado(r.text)
                if res is None:
                    raise RuntimeError("la página no trae los datos de productos (¿cambió el sitio?)")
                for h in res["hits"]:
                    if h.get("productId") in vistos:
                        continue
                    vistos.add(h["productId"])
                    yield _producto(h, base, marca)
                # si todo entra en una página, no hace falta pedir otros órdenes
                if res.get("total", 0) <= LIMITE * (i + 1):
                    break
