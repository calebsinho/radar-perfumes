"""Tiendas Magento (Solo Deportes, Open Sports, Rapsodia, Casa del Audio, Rodo).

Su API (GraphQL) está cerrada, así que se lee la página de resultados de búsqueda
(/catalogsearch/result/?q=...&p=N). Cada producto trae data-price-type="finalPrice"
(precio actual) y, si está en oferta, data-price-type="oldPrice" (precio tachado).
"""
from bs4 import BeautifulSoup

from ..http import get
from .marcas import adivinar_marca
from .util import lista_real


def _parsear(html):
    sopa = BeautifulSoup(html, "html.parser")
    for li in sopa.select("li.product-item"):
        link = li.select_one("a.product-item-link")
        final = li.select_one('[data-price-type="finalPrice"][data-price-amount]')
        if not link or not final:
            continue
        viejo = li.select_one('[data-price-type="oldPrice"][data-price-amount]')
        img = li.select_one("img.product-image-photo")
        marca = li.select_one("img.brand")
        caja = li.select_one("[data-product-id]")
        nombre = link.get_text(strip=True)
        precio = float(final["data-price-amount"])
        lista = float(viejo["data-price-amount"]) if viejo else precio
        yield {
            "sku": caja["data-product-id"] if caja else link["href"],
            "nombre": nombre,
            "marca": (marca.get("alt") if marca else "") or adivinar_marca(nombre),
            "url": link["href"],
            "imagen": img.get("src", "") if img else "",
            "precio": precio,
            "precio_lista": max(precio, lista),
            "disponible": True,
            "stock": None,
            "categorias": "",
            "variantes": [],
        }


def scrapear(tienda, cat):
    base = tienda["url"].rstrip("/")
    max_pag = tienda.get("max_paginas", cat.get("max_paginas", 20))
    vistos = set()
    for termino in cat["terminos"]:
        for pagina in range(1, max_pag + 1):
            r = get(f"{base}/catalogsearch/result/", params={"q": termino, "p": pagina})
            if r is None or r.status_code != 200:
                raise RuntimeError(f"HTTP {getattr(r, 'status_code', 'sin respuesta')} en la búsqueda")
            nuevos = 0
            for p in _parsear(r.text):
                if p["sku"] in vistos:
                    continue
                vistos.add(p["sku"])
                nuevos += 1
                p["precio_lista"] = lista_real(p["precio"], p["precio_lista"], tienda)
                if tienda.get("marca"):  # tienda de una sola marca (ej. Rapsodia)
                    p["marca"] = tienda["marca"]
                    p["nombre"] = p["nombre"][:1].upper() + p["nombre"][1:]
                yield p
            # Magento repite la última página cuando te pasás: si no hay nada nuevo, cortar
            if nuevos == 0:
                break
