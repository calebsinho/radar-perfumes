"""Fullh4rd: /productos?page=N lista todo el catálogo (24 por página) armado desde el servidor."""
from bs4 import BeautifulSoup

from ..http import get
from .marcas import adivinar_marca
from .util import lista_real, pesos


def _parsear(html, base, tienda):
    for card in BeautifulSoup(html, "html.parser").select("article.results-card"):
        a = card.select_one("a.results-card__title-link")
        actual = card.select_one(".results-card__price-current")
        if not a or not actual:
            continue
        precio = pesos(actual.get_text())
        if not precio:
            continue
        lista = card.select_one(".results-card__price-list")
        href = a["href"]
        nombre = " ".join(a.get_text().split())
        img = card.select_one("img.results-card__image")
        meta = card.select_one(".results-card__meta")
        yield {
            "sku": href.split("/prod/")[1].split("/")[0],
            "nombre": nombre,
            "marca": adivinar_marca(nombre),
            "url": base + href if href.startswith("/") else href,
            "imagen": (base + img["src"] if img and img.get("src", "").startswith("/") else (img.get("src", "") if img else "")),
            "precio": precio,
            "precio_lista": lista_real(precio, pesos(lista.get_text()) if lista else None, tienda),
            "disponible": True,
            "stock": None,
            "categorias": meta.get_text(" ", strip=True) if meta else "",
            "variantes": [],
        }


def scrapear(tienda, cat):
    base = tienda["url"].rstrip("/")
    vistos = set()
    for pagina in range(1, tienda.get("max_paginas", 120) + 1):
        r = get(f"{base}/productos", params={"page": pagina})
        if r is None or r.status_code != 200:
            if pagina == 1:
                raise RuntimeError(f"HTTP {getattr(r, 'status_code', 'sin respuesta')} en el catálogo")
            break
        nuevos = 0
        for p in _parsear(r.text, base, tienda):
            if p["sku"] not in vistos:
                vistos.add(p["sku"])
                nuevos += 1
                yield p
        if not nuevos:
            break
