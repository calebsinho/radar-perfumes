"""Tiendas Shopify (ej. Reebok): exponen /products.json con precio y compare_at_price (precio tachado).
En categorías con agrupar_variantes (ropa) se arma una tarjeta por producto con la lista de talles."""
from ..http import get


def _base(p, base, v, titulo, imgs, variantes):
    precio = float(v.get("price") or 0)
    lista = float(v.get("compare_at_price") or 0) or precio
    tags = p.get("tags", [])
    return {
        "nombre": titulo,
        "marca": (p.get("vendor") or "").title(),
        "url": f"{base}/products/{p.get('handle', '')}",
        "imagen": imgs[0].get("src", "") if imgs else "",
        "precio": precio,
        "precio_lista": max(lista, precio),
        "disponible": bool(v.get("available", True)),
        "stock": None,
        "categorias": f"{p.get('product_type', '')} {' '.join(tags) if isinstance(tags, list) else tags}",
        "variantes": variantes,
    }


def scrapear(tienda, cat):
    base = tienda["url"].rstrip("/")
    agrupar = cat.get("agrupar_variantes", False)
    for pagina in range(1, 41):
        r = get(f"{base}/products.json", params={"limit": 250, "page": pagina})
        if r is None or r.status_code != 200:
            if pagina == 1:
                raise RuntimeError(f"HTTP {getattr(r, 'status_code', 'sin respuesta')} en products.json")
            break
        productos = r.json().get("products", [])
        if not productos:
            break
        for p in productos:
            imgs = p.get("images") or []
            variantes = [v for v in p.get("variants", []) if float(v.get("price") or 0)]
            if not variantes:
                continue
            if agrupar:
                disponibles = [v for v in variantes if v.get("available", True)] or variantes
                v = min(disponibles, key=lambda x: float(x["price"]))
                talles = [x.get("title", "") for x in disponibles if x.get("title") not in (None, "", "Default Title")][:15]
                prod = _base(p, base, v, p.get("title", ""), imgs, talles)
                prod["sku"] = f"p{p['id']}"
                yield prod
                continue
            for v in variantes:
                titulo = p.get("title", "")
                if v.get("title") and v["title"] != "Default Title":
                    titulo = f"{titulo} {v['title']}"
                prod = _base(p, base, v, titulo, imgs, [])
                prod["sku"] = str(v["id"])
                yield prod
