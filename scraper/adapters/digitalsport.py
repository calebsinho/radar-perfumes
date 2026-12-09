"""Digital Sport: buscador /sport78/prods/?search=...&page=N armado desde el servidor (40 por página).
Cada producto trae data-price (precio actual) y, si está en oferta, .precio_antes (tachado).
Otras tiendas que venden sobre esta misma plataforma (ej: Dionysos = /dionysos/) usan la clave "ruta" de tiendas.json."""
from bs4 import BeautifulSoup

from ..http import get
from .util import pesos


def _parsear(html, base):
    for a in BeautifulSoup(html, "html.parser").select("a.product[productid]"):
        precio = pesos(a.get("data-price", "").split(".")[0]) if a.get("data-price") else None
        if not precio:
            continue
        antes = a.select_one(".precio_antes span") or a.select_one(".precio_antes")
        lista = pesos(antes.get_text()) if antes else None
        titulo = (a.get("data-title") or (a.select_one("h3").get_text() if a.select_one("h3") else "")).strip()
        marca = (a.get("data-brand") or "").strip()
        img = a.select_one("img.img")
        src = img.get("data-src") or img.get("src", "") if img else ""
        yield {
            "sku": a["productid"],
            "nombre": f"{titulo.capitalize()} {marca.title()}".strip(),
            "marca": marca.title(),
            "url": base + a["href"],
            "imagen": base + src if src.startswith("/") else src,
            "precio": precio,
            "precio_lista": max(precio, lista or precio),
            "disponible": True,
            "stock": None,
            "categorias": "",
            "variantes": [],
        }


def scrapear(tienda, cat):
    base = tienda["url"].rstrip("/")
    ruta = tienda.get("ruta", "sport78")
    vistos, ok = set(), False
    for termino in cat["terminos"]:
        for pagina in range(1, tienda.get("max_paginas", 15) + 1):
            r = get(f"{base}/{ruta}/prods/", params={"search": termino, "page": pagina})
            if r is None or r.status_code != 200:
                break
            ok = True
            nuevos = 0
            for p in _parsear(r.text, base):
                if p["sku"] not in vistos:
                    vistos.add(p["sku"])
                    nuevos += 1
                    yield p
            if not nuevos:
                break
    if not ok:
        raise RuntimeError("el buscador no respondió")
