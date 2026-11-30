"""Vaypol (Next.js): /productos/p/N trae TODO el catálogo, 60 por página, dentro del JSON __NEXT_DATA__
que arma el servidor (props.pageProps.initialReduxState.products.items)."""
import json
import re

from ..http import get

RE_DATOS = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)


def _items(html):
    m = RE_DATOS.search(html)
    if not m:
        return None
    estado = json.loads(m.group(1)).get("props", {}).get("pageProps", {}).get("initialReduxState", {})
    return (estado.get("products") or {}).get("items") or []


def _producto(it, base):
    precios = it.get("all_prices") or {}
    original = precios.get("original") or 0
    venta = precios.get("sale_price") or original
    if not venta:
        return None
    imgs = it.get("dummy_images") or []
    return {
        "sku": str(it["id"]),
        "nombre": it.get("name", ""),
        "marca": (it.get("brand_name") or "").title(),
        "url": f"{base}/{it.get('url', '')}",
        "imagen": imgs[0]["url"] if imgs else "",
        "precio": float(venta),
        "precio_lista": float(max(venta, original)),
        "disponible": (it.get("sizes_on_stock") or 0) > 0,
        "stock": it.get("sizes_on_stock"),
        "categorias": "",
        "variantes": [],
    }


def scrapear(tienda, cat):
    base = tienda["url"].rstrip("/")
    vistos = set()
    for pagina in range(1, tienda.get("max_paginas", 200) + 1):
        r = get(f"{base}/productos/p/{pagina}")
        if r is None or r.status_code != 200:
            if pagina == 1:
                raise RuntimeError(f"HTTP {getattr(r, 'status_code', 'sin respuesta')} en el catálogo")
            break
        items = _items(r.text)
        if items is None:
            raise RuntimeError("la página no trae los datos de productos (¿cambió el sitio?)")
        nuevos = 0
        for it in items:
            p = _producto(it, base)
            if p and p["sku"] not in vistos:
                vistos.add(p["sku"])
                nuevos += 1
                yield p
        if not nuevos:
            break
