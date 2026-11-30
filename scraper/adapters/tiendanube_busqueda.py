"""Tiendas Tiendanube leídas desde su buscador (/search/?q=...&page=N), que viene armado desde el servidor.
Mucho más rápido que el adaptador por sitemap (un pedido por página de ~50 productos en vez de uno por producto).
Con "precio_transferencia": true se toma el precio con descuento por transferencia que muestra la tarjeta."""
from bs4 import BeautifulSoup

from ..http import get
from .marcas import adivinar_marca
from .util import lista_real, pesos


def _parsear(html, tienda):
    for card in BeautifulSoup(html, "html.parser").select(".js-item-product[data-product-id]"):
        link = card.select_one("a[href*='/productos/']")
        nombre_el = card.select_one(".js-item-name") or card.select_one("[class*=item-name]")
        precio_el = card.select_one(".js-price-display")
        if not link or not precio_el:
            continue
        precio = pesos(precio_el.get_text())
        if tienda.get("precio_transferencia"):
            transf = card.select_one(".js-payment-discount-price-product")
            precio = (pesos(transf.get_text()) if transf else None) or precio
        if not precio:
            continue
        tachado = card.select_one(".js-compare-price-display")
        lista = pesos(tachado.get_text()) if tachado else None
        if tienda.get("precio_transferencia"):
            lista = pesos(precio_el.get_text())   # contra el precio normal: el descuento por transferencia es fijo
            lista = lista_real(precio, lista, tienda)
        img = card.select_one("img[data-srcset]") or card.select_one("img")
        src = ""
        if img:
            srcset = img.get("data-srcset") or ""
            src = srcset.split(",")[-1].strip().split(" ")[0] if srcset else img.get("src", "")
            src = "https:" + src if src.startswith("//") else src
        nombre = " ".join((nombre_el.get_text() if nombre_el else link.get("title", "")).split())
        yield {
            "sku": card["data-product-id"],
            "nombre": nombre,
            "marca": adivinar_marca(nombre),
            "url": link["href"],
            "imagen": src if src.startswith("http") else "",
            "precio": precio,
            "precio_lista": max(precio, lista or precio),
            "disponible": True,
            "stock": None,
            "categorias": link["href"].split("/productos/")[-1].replace("-", " "),
            "variantes": [],
        }


def scrapear(tienda, cat):
    base = tienda["url"].rstrip("/")
    vistos, ok = set(), False
    for termino in cat["terminos"]:
        for pagina in range(1, tienda.get("max_paginas", 8) + 1):
            r = get(f"{base}/search/", params={"q": termino, "page": pagina})
            if r is None or r.status_code != 200:
                break
            ok = True
            nuevos = 0
            for p in _parsear(r.text, tienda):
                if p["sku"] not in vistos:
                    vistos.add(p["sku"])
                    nuevos += 1
                    yield p
            if not nuevos:
                break
    if not ok:
        raise RuntimeError("el buscador no respondió")
