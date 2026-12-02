"""Tiendas VTEX: API pública de catálogo con precio actual y precio de lista."""
from urllib.parse import quote

from ..http import get

PAGINA = 50          # VTEX devuelve como máximo 50 por pedido
MAX_OFFSET = 2500    # y no deja paginar más allá de 2500


def _oferta(item):
    """Primera oferta con precio y stock (en marketplaces puede haber varios vendedores)."""
    mejor = None
    for seller in item.get("sellers", []):
        of = seller.get("commertialOffer") or {}
        if not of.get("Price"):
            continue
        if of.get("AvailableQuantity", 1) > 0 and (mejor is None or of["Price"] < mejor["Price"]):
            mejor = of
    return mejor


def _cuotas(of):
    """Máxima cantidad de cuotas SIN interés (0 si no informa o todas llevan interés)."""
    mejor = 0
    for c in of.get("Installments") or []:
        if not c.get("InterestRate") and (c.get("NumberOfInstallments") or 0) > mejor:
            mejor = c["NumberOfInstallments"]
    return mejor if mejor >= 2 else 0


def _imagen(item):
    imgs = item.get("images") or []
    return imgs[0].get("imageUrl", "") if imgs else ""


def _producto(tienda, p, item, of, nombre, variantes=None):
    return {
        "sku": item.get("itemId"),
        "nombre": nombre.strip(),
        "marca": p.get("brand", ""),
        "url": p.get("link", ""),
        "imagen": _imagen(item),
        "precio": float(of["Price"]),
        # "sin_tachado": tiendas cuyo ListPrice no tiene sentido (Jumbo/Disco/Vea: $3.000 "antes" $247.934)
        "precio_lista": float(of["Price"]) if tienda.get("sin_tachado") else max(float(of.get("ListPrice") or of["Price"]), float(of["Price"])),
        "disponible": bool(of.get("IsAvailable", of.get("AvailableQuantity", 0) > 0)),
        "categorias": " ".join(p.get("categories", [])),
        "variantes": variantes or [],
        "cuotas": _cuotas(of),
        # VTEX informa unidades disponibles (algunas tiendas lo topean en 99999 = "mucho stock")
        "stock": int(of["AvailableQuantity"]) if of.get("AvailableQuantity") is not None else None,
    }


def scrapear(tienda, cat):
    base = tienda["url"].rstrip("/")
    agrupar = cat.get("agrupar_variantes", False)
    max_offset = min(MAX_OFFSET, cat.get("max_paginas", 20) * PAGINA)
    vistos = set()
    funciono, fallas = False, []

    for termino in cat["terminos"]:
        desde = 0
        while desde < max_offset:
            # Los espacios van como %20: el firewall de VTEX rechaza "+" con
            # "400 Bad Request! Scripts are not allowed!" (requests usa "+" si se pasa params=)
            r = get(f"{base}/api/catalog_system/pub/products/search"
                    f"?ft={quote(termino)}&_from={desde}&_to={desde + PAGINA - 1}")
            error = None
            if r is None or r.status_code not in (200, 206):
                error = f"HTTP {getattr(r, 'status_code', 'sin respuesta')} en la API de VTEX"
            else:
                try:
                    productos = r.json()
                except ValueError:
                    error = "no devolvió JSON (otra plataforma o protección anti-bots)"
            if error:
                if not funciono and not fallas and desde == 0:
                    raise RuntimeError(error)  # la tienda no anda: no insistir con el resto
                fallas.append(f"'{termino}': {error}")
                break  # falla un término: se sigue con el siguiente
            funciono = True
            if not isinstance(productos, list) or not productos:
                break

            for p in productos:
                if agrupar:
                    # Ropa/zapatillas: un producto = una tarjeta, con el talle más barato y la lista de talles
                    pid = p.get("productId")
                    if not pid or pid in vistos:
                        continue
                    vistos.add(pid)
                    ofertas = [(it, _oferta(it)) for it in p.get("items", [])]
                    ofertas = [(it, of) for it, of in ofertas if of]
                    if not ofertas:
                        continue
                    it, of = min(ofertas, key=lambda x: x[1]["Price"])
                    talles = [x.get("name", "").split(" - ")[-1] for x, _ in ofertas][:15]
                    prod = _producto(tienda, p, it, of, p.get("productName", ""), talles)
                    prod["sku"] = f"p{pid}"
                    prod["stock"] = sum(int(o.get("AvailableQuantity") or 0) for _, o in ofertas)
                    yield prod
                else:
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
                        yield _producto(tienda, p, item, of, nombre)
            if len(productos) < PAGINA:
                break
            desde += PAGINA
    if fallas:
        print(f"  ⚠ {tienda.get('nombre', base)}: " + "; ".join(fallas[:3]))
