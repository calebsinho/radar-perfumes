"""Tiendas Tiendanube (EXPERIMENTAL).

No tienen API pública, así que se lee el sitemap para encontrar productos y después
cada página de producto, que trae un atributo data-variants con precio y precio tachado.
Es más lento (un pedido por producto), por eso hay un límite configurable.
"""
import html
import json
import re

from ..http import get

RE_LOC = re.compile(r"<loc>\s*([^<]+?)\s*</loc>")
RE_VARIANTS = re.compile(r'data-variants="([^"]+)"')
RE_META = lambda prop: re.compile(rf'<meta[^>]+property="{prop}"[^>]+content="([^"]*)"', re.I)


def _urls_productos(base):
    r = get(f"{base}/sitemap.xml")
    if r is None or r.status_code != 200:
        return []
    urls = RE_LOC.findall(r.text)
    productos = [u for u in urls if "/productos/" in u]
    # Algunos sitemaps son índices que apuntan a otros sitemaps
    for sub in [u for u in urls if u.endswith(".xml")]:
        rs = get(sub)
        if rs is not None and rs.status_code == 200:
            productos += [u for u in RE_LOC.findall(rs.text) if "/productos/" in u]
    return list(dict.fromkeys(productos))


def scrapear(tienda, cat):
    base = tienda["url"].rstrip("/")
    limite = tienda.get("limite_productos", 300)
    for url in _urls_productos(base)[:limite]:
        r = get(url, pausa=1.5)
        if r is None or r.status_code != 200:
            continue
        m = RE_VARIANTS.search(r.text)
        if not m:
            continue
        try:
            variantes = json.loads(html.unescape(m.group(1)))
        except ValueError:
            continue
        titulo = (RE_META("og:title").search(r.text) or [None, ""])[1]
        imagen = (RE_META("og:image").search(r.text) or [None, ""])[1]
        for v in variantes:
            precio = float(v.get("price_number") or 0)
            if not precio:
                continue
            lista = float(v.get("compare_at_price_number") or 0) or precio
            opciones = " ".join(str(v.get(k)) for k in ("option0", "option1") if v.get(k))
            yield {
                "sku": str(v.get("id")),
                "nombre": html.unescape(f"{titulo} {opciones}".strip()),
                "marca": "",
                "url": url,
                "imagen": imagen,
                "precio": precio,
                "precio_lista": max(lista, precio),
                "disponible": bool(v.get("available", True)),
                "stock": None,
                "categorias": url,
            }
