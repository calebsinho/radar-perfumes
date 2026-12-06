"""Tiendas Salesforce Commerce Cloud (Dexter, Moov, Stock Center).

Usan el endpoint Search-UpdateGrid, el mismo que llama el botón "Ver más" de la tienda:
devuelve HTML con las tarjetas de producto, el precio actual (.sales .value[content])
y el tachado (.strike-through .value[content]). Acepta hasta 120 productos por pedido.
"""
import json

from bs4 import BeautifulSoup

from ..http import get
from .marcas import adivinar_marca

POR_PEDIDO = 120


def _parsear(html, base):
    sopa = BeautifulSoup(html, "html.parser")
    for t in sopa.select(".product[data-pid]"):
        link = t.select_one(".pdp-link a")
        venta = t.select_one(".sales .value[content]")
        if not link or not venta:
            continue
        lista = t.select_one(".strike-through .value[content]")
        img = t.select_one("img.tile-image")
        try:
            gtm = json.loads(t.select_one(".productGtmData")["value"])[0]
        except (TypeError, KeyError, ValueError, IndexError):
            gtm = {}
        nombre = link.get_text(strip=True)
        try:
            precio = float(venta["content"])
        except (TypeError, ValueError):
            continue  # sin precio (agotado / sin stock): se saltea solo este producto
        if precio <= 0:
            continue
        try:
            precio_lista = float(lista["content"]) if lista else precio
        except (TypeError, ValueError):
            precio_lista = precio
        href = link.get("href", "")
        yield {
            "sku": t["data-pid"],
            "nombre": nombre,
            "marca": gtm.get("item_brand") or adivinar_marca(nombre),
            "url": href if href.startswith("http") else base + href,
            "imagen": img.get("src", "") if img else "",
            "precio": precio,
            "precio_lista": max(precio, precio_lista),
            "disponible": True,
            "stock": None,
            "categorias": " ".join(str(gtm.get(k, "")) for k in ("item_category", "item_list_name")),
            "variantes": [],
        }


def scrapear(tienda, cat):
    base = tienda["url"].rstrip("/")
    site = tienda["site"]  # ej: Sites-Dexter-Site
    tope = cat.get("max_paginas", 20) * 50
    vistos = set()
    for termino in cat["terminos"]:
        desde = 0
        while desde < tope:
            r = get(f"{base}/on/demandware.store/{site}/default/Search-UpdateGrid",
                    params={"q": termino, "start": desde, "sz": POR_PEDIDO})
            if r is None or r.status_code != 200:
                raise RuntimeError(f"HTTP {getattr(r, 'status_code', 'sin respuesta')} en Search-UpdateGrid")
            nuevos = 0
            for p in _parsear(r.text, base):
                if p["sku"] in vistos:
                    continue
                vistos.add(p["sku"])
                nuevos += 1
                yield p
            if nuevos == 0 or r.text.count("data-pid=") < POR_PEDIDO:
                break
            desde += POR_PEDIDO
