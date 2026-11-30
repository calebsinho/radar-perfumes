"""Mercado Libre: usa la API oficial. Requiere un token (variable de entorno ML_TOKEN).

Ojo: en ML hay muchísimas réplicas y "símil". Por eso por defecto solo se toman
tiendas oficiales (official_store_id) y se descartan títulos con palabras sospechosas.
"""
import os

from ..http import get

PALABRAS_REPLICA = ["simil", "símil", "replica", "réplica", "inspirado", "alternativo", "contratipo", "1.1", "aaa"]


def scrapear(tienda, cat):
    token = os.environ.get("ML_TOKEN")
    if not token:
        print("  [mercadolibre] falta ML_TOKEN, salteo")
        return
    headers = {"Authorization": f"Bearer {token}"}
    solo_oficiales = tienda.get("solo_tiendas_oficiales", True)
    for termino in cat["terminos"][:6]:
      for offset in range(0, 500, 50):
        r = get("https://api.mercadolibre.com/sites/MLA/search", headers=headers,
                params={"q": termino, "offset": offset, "limit": 50})
        if r is None or r.status_code != 200:
            print(f"  [mercadolibre] respuesta {getattr(r, 'status_code', 'sin conexión')}")
            break
        resultados = r.json().get("results", [])
        if not resultados:
            break
        for it in resultados:
            titulo = it.get("title", "")
            if any(p in titulo.lower() for p in PALABRAS_REPLICA):
                continue
            if solo_oficiales and not it.get("official_store_id"):
                continue
            marca = next((a.get("value_name", "") for a in it.get("attributes", []) if a.get("id") == "BRAND"), "")
            precio = float(it.get("price") or 0)
            yield {
                "sku": it["id"],
                "nombre": titulo,
                "marca": marca or "",
                "url": it.get("permalink", ""),
                "imagen": (it.get("thumbnail") or "").replace("-I.jpg", "-O.jpg"),
                "precio": precio,
                "precio_lista": max(float(it.get("original_price") or 0), precio),
                "disponible": True,
                "stock": it.get("available_quantity"),
                "categorias": cat["id"],
            }
