"""Tiendas Shopify: exponen /products.json con precio y compare_at_price (precio tachado)."""
from ..http import get


def scrapear(tienda, cat):
    base = tienda["url"].rstrip("/")
    pagina = 1
    while pagina <= 40:
        r = get(f"{base}/products.json", params={"limit": 250, "page": pagina})
        if r is None or r.status_code != 200:
            break
        productos = r.json().get("products", [])
        if not productos:
            break
        for p in productos:
            imgs = p.get("images") or []
            for v in p.get("variants", []):
                precio = float(v.get("price") or 0)
                if not precio:
                    continue
                lista = float(v.get("compare_at_price") or 0) or precio
                titulo = p.get("title", "")
                if v.get("title") and v["title"] != "Default Title":
                    titulo = f"{titulo} {v['title']}"
                yield {
                    "sku": str(v["id"]),
                    "nombre": titulo,
                    "marca": p.get("vendor", ""),
                    "url": f"{base}/products/{p.get('handle', '')}",
                    "imagen": imgs[0].get("src", "") if imgs else "",
                    "precio": precio,
                    "precio_lista": max(lista, precio),
                    "disponible": bool(v.get("available", True)),
                    "stock": None,
                    "categorias": f"{p.get('product_type', '')} {' '.join(p.get('tags', []) if isinstance(p.get('tags'), list) else [p.get('tags', '')])}",
                }
        pagina += 1
