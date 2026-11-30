"""Compra Gamer: la web es una app que baja el catálogo ENTERO de un archivo público
(static.compragamer.com/productos, ~1.600 productos con stock). Se lee una vez por vuelta.

Precio = "precio especial" (transferencia/depósito, el que la web muestra grande);
tachado = el precio especial anterior, cuando la tienda lo marca como oferta.
"""
import re

from ..http import get

STATIC = "https://static.compragamer.com"
IMG = "https://imagenes.compragamer.com/productos/compragamer_Imganen_general_{}-grn.jpg"


def _json(nombre):
    r = get(f"{STATIC}/{nombre}")
    if r is None or r.status_code != 200:
        raise RuntimeError(f"HTTP {getattr(r, 'status_code', 'sin respuesta')} en {nombre}")
    return r.json()


def scrapear(tienda, cat):
    productos = _json("productos")
    marcas = {m["id"]: (m.get("nombre") or "").strip() for m in _json("marcas")}
    subs = {s["id"]: (s.get("nombre") or "").strip() for s in _json("categorias_sub")}
    base = tienda.get("url", "https://compragamer.com").rstrip("/")
    for p in productos:
        precio = p.get("precioEspecial") or p.get("precioLista")
        if not precio or not p.get("vendible") or p.get("visible_solo_en_combo") or p.get("visible_solo_en_ATPC"):
            continue
        anterior = p.get("precioEspecialAnterior") or 0
        nombre = p.get("nombre", "").strip()
        imgs = sorted(p.get("imagenes") or [], key=lambda i: i.get("orden", 99))
        yield {
            "sku": str(p["id_producto"]),
            "nombre": nombre,
            "marca": marcas.get(p.get("id_marca"), ""),
            "url": f"{base}/producto/{re.sub(r'[^A-Za-z0-9]+', '_', nombre).strip('_')}_{p['id_producto']}",
            "imagen": IMG.format(imgs[0]["nombre"]) if imgs else "",
            "precio": float(precio),
            "precio_lista": float(max(precio, anterior)),
            "disponible": (p.get("stock") or 0) > 0,
            "stock": p.get("stock"),
            "categorias": subs.get(p.get("id_subcategoria"), ""),
            "variantes": [],
        }
