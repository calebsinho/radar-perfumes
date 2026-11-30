"""Maximus: páginas de categoría (/Productos/<Nombre>/maximus.aspx?/CAT=n/.../PAGE=p/) armadas desde el servidor.
El buscador no viene en el HTML, así que se recorren las categorías de "categorias_maximus" (id: nombre)."""
from bs4 import BeautifulSoup

from ..http import get
from .marcas import adivinar_marca
from .util import lista_real, pesos


def _parsear(html, tienda, categoria):
    for card in BeautifulSoup(html, "html.parser").select("article.mxCardProduct"):
        a = card.select_one("a.mxCardProduct__link")
        titulo = card.select_one(".mxCardProduct__title")
        actual = card.select_one(".mxCardProduct__price")
        if not a or not titulo or not actual or not pesos(actual.get_text()):
            continue
        href = a["href"]
        precio = pesos(actual.get_text())
        viejo = card.select_one(".mxCardProduct__oldPrice")
        nombre = " ".join(titulo.get_text().split())
        img = card.select_one("img.mxCardProduct__image")
        sku = href.split("ITEM=")[1].split("/")[0] if "ITEM=" in href else href
        yield {
            "sku": sku,
            "nombre": nombre,
            "marca": adivinar_marca(nombre),
            "url": href,
            "imagen": img.get("src", "") if img else "",
            "precio": precio,
            "precio_lista": lista_real(precio, pesos(viejo.get_text()) if viejo else None, tienda),
            "disponible": True,
            "stock": None,
            "categorias": categoria,
            "variantes": [],
        }


def scrapear(tienda, cat):
    base = tienda["url"].rstrip("/")
    vistos, ok = set(), False
    for cid, nombre in tienda.get("categorias_maximus", {}).items():
        for pagina in range(1, tienda.get("max_paginas", 15) + 1):
            r = get(f"{base}/Productos/{nombre}/maximus.aspx?/CAT={cid}/SCAT=-1/M=-1/OR=1/PAGE={pagina}/")
            if r is None or r.status_code != 200:
                break
            ok = True
            nuevos = 0
            for p in _parsear(r.text, tienda, nombre.replace("-", " ")):
                if p["sku"] not in vistos:
                    vistos.add(p["sku"])
                    nuevos += 1
                    yield p
            if not nuevos:
                break
    if not ok:
        raise RuntimeError("no respondió ninguna categoría")
