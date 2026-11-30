"""Megatone (plataforma propia).

Su buscador es un servicio externo, pero las páginas de categoría (/listado/...) vienen armadas desde el
servidor con 20 productos cada una (nombre, marca, precio y precio tachado). Como no deja paginar sin
JavaScript, se recorren muchas subcategorías: en config/tiendas.json, "listados" dice cuáles por categoría.
"""
import re

from bs4 import BeautifulSoup

from ..http import get

RE_SKU = re.compile(r"_([A-Z0-9]+)/?$")


def _pesos(txt):
    n = re.sub(r"[^\d]", "", txt or "")
    return float(n) if n else None


def _parsear(html, base, ruta):
    sopa = BeautifulSoup(html, "html.parser")
    for a in sopa.select("a.CajaProductoGrilla"):
        href = (a.get("href") or "").split("?")[0]
        sku = RE_SKU.search(href)
        el_precio = a.select_one(".Precio")          # con descuento viene dentro de .preciosContainer, sin descuento suelto
        precio = _pesos(el_precio.get_text()) if el_precio else None
        if not sku or not precio:
            continue
        tachado = a.select_one(".PrecioTachado")   # existe vacío cuando no hay descuento
        lista = _pesos(tachado.get_text()) if tachado else None
        h3 = a.select_one("h3.TituloListado")
        marca_el = h3.select_one(".LeyendaMarca") if h3 else None
        marca = marca_el.get_text(strip=True) if marca_el else ""
        if marca_el:
            marca_el.extract()
        nombre = " ".join(h3.get_text(" ", strip=True).split()) if h3 else ""
        if not nombre or nombre.endswith("..."):
            # el listado corta los nombres largos: se arma desde el link (heladera-inverter-no-frost-bgh-312l_MKT0241BGH)
            slug = href.rstrip("/").split("/")[-1].rsplit("_", 1)[0]
            nombre = slug.replace("-", " ").capitalize()
        img = a.select_one("img.imagenListado")
        yield {
            "sku": sku.group(1),
            "nombre": nombre,
            "marca": marca.title(),
            "url": base + href,
            "imagen": img.get("src", "") if img else "",
            "precio": precio,
            "precio_lista": max(precio, lista or precio),
            "disponible": True,
            "stock": None,
            "categorias": ruta.replace("-", " ").replace("/", " "),
            "variantes": [],
        }


def scrapear(tienda, cat):
    base = tienda["url"].rstrip("/")
    rutas = tienda.get("listados", {}).get(cat["id"], [])
    vistos, ok = set(), False
    for ruta in rutas:
        r = get(f"{base}/listado/{ruta.strip('/')}/")
        if r is None or r.status_code != 200:
            continue
        ok = True
        for p in _parsear(r.text, base, ruta):
            if p["sku"] not in vistos:
                vistos.add(p["sku"])
                yield p
    if rutas and not ok:
        raise RuntimeError("no respondió ninguna página de categoría")
