"""Tiendas VTEX: usan una API pública de catálogo que devuelve precio actual y precio de lista."""
from ..http import get

TERMINOS = ["perfume", "eau de parfum", "eau de toilette", "fragancia"]
PAGINA = 50          # VTEX devuelve como máximo 50 por pedido
MAX_OFFSET = 2500    # y no deja paginar más allá de 2500


def _oferta(item):
    for seller in item.get("sellers", []):
        of = seller.get("commertialOffer") or {}
        if of.get("Price"):
            return of
    return None


def scrapear(tienda):
    base = tienda["url"].rstrip("/")
    terminos = tienda.get("terminos", TERMINOS)
    vistos = set()

    for termino in terminos:
        desde = 0
        while desde < MAX_OFFSET:
            r = get(f"{base}/api/catalog_system/pub/products/search",
                    params={"ft": termino, "_from": desde, "_to": desde + PAGINA - 1})
            if r is None or r.status_code not in (200, 206):
                break
            try:
                productos = r.json()
            except ValueError:
                break
            if not productos:
                break

            for p in productos:
                categorias = " ".join(p.get("categories", []))
                for item in p.get("items", []):
                    sku = item.get("itemId")
                    if not sku or sku in vistos:
                        continue
                    vistos.add(sku)
                    of = _oferta(item)
                    if not of:
                        continue
                    nombre = p.get("productName", "")
                    variante = item.get("name") or ""
                    if variante and variante.lower() not in nombre.lower():
                        nombre = f"{nombre} {variante}"
                    imgs = item.get("images") or []
                    yield {
                        "id": f"{tienda['id']}:{sku}",
                        "nombre": nombre.strip(),
                        "marca": p.get("brand", ""),
                        "url": p.get("link", ""),
                        "imagen": imgs[0].get("imageUrl", "") if imgs else "",
                        "precio": float(of["Price"]),
                        "precio_lista": float(of.get("ListPrice") or of["Price"]),
                        "disponible": bool(of.get("IsAvailable", of.get("AvailableQuantity", 0) > 0)),
                        "categorias": categorias,
                    }
            if len(productos) < PAGINA:
                break
            desde += PAGINA
