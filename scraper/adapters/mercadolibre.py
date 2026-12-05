"""Mercado Libre: usa la API oficial.

Credenciales (variables de entorno, guardadas como secretos de GitHub): ML_CLIENT_ID y ML_CLIENT_SECRET de tu app
(el token se pide solo en cada corrida, dura unas horas). Alternativa: un ML_TOKEN ya hecho.

Ojo: en ML hay muchísimas réplicas y "símil". Por eso por defecto solo se toman
tiendas oficiales (official_store_id) y se descartan títulos con palabras sospechosas.
"""
import os

import requests

from ..http import get

_TOKEN = {}
_BLOQUEADO = {}

PALABRAS_REPLICA = ["simil", "símil", "replica", "réplica", "inspirado", "alternativo", "contratipo", "1.1", "aaa"]


def obtener_token():
    """Token de la app (grant client_credentials). Se pide una sola vez por corrida."""
    if "t" in _TOKEN:
        return _TOKEN["t"]
    token = os.environ.get("ML_TOKEN", "").strip()
    cid, sec = os.environ.get("ML_CLIENT_ID", "").strip(), os.environ.get("ML_CLIENT_SECRET", "").strip()
    if not token and cid and sec:
        try:
            r = requests.post("https://api.mercadolibre.com/oauth/token", timeout=30,
                              headers={"accept": "application/json", "content-type": "application/x-www-form-urlencoded"},
                              data={"grant_type": "client_credentials", "client_id": cid, "client_secret": sec})
            if r.status_code == 200:
                token = r.json().get("access_token", "")
            else:
                print(f"  [mercadolibre] no se pudo pedir el token: {r.status_code}")
        except requests.RequestException as e:
            print(f"  [mercadolibre] no se pudo pedir el token: {type(e).__name__}")
    _TOKEN["t"] = token
    return token


def _diagnostico(headers, r):
    """Una sola vez por corrida: qué dijo ML y qué rutas alternativas responden."""
    if _BLOQUEADO:
        return
    _BLOQUEADO["x"] = True
    cuerpo = (getattr(r, "text", "") or "")[:300].replace("\n", " ")
    print(f"  [mercadolibre] DIAG búsqueda: {getattr(r, 'status_code', 'sin conexión')} {cuerpo}")
    pruebas = [
        ("catalogo", "https://api.mercadolibre.com/products/search", {"status": "active", "site_id": "MLA", "q": "perfume"}),
        ("categoria", "https://api.mercadolibre.com/sites/MLA/search", {"category": "MLA1271", "limit": 5}),
        ("yo", "https://api.mercadolibre.com/users/me", {}),
    ]
    for nombre, url, params in pruebas:
        try:
            x = requests.get(url, headers=headers, params=params, timeout=30)
            print(f"  [mercadolibre] DIAG {nombre}: {x.status_code} {x.text[:200].replace(chr(10), ' ')}")
        except requests.RequestException as e:
            print(f"  [mercadolibre] DIAG {nombre}: {type(e).__name__}")


def scrapear(tienda, cat):
    token = obtener_token()
    if not token:
        print("  [mercadolibre] faltan ML_CLIENT_ID / ML_CLIENT_SECRET, salteo")
        return
    if _BLOQUEADO:
        return   # ya sabemos que ML bloquea la búsqueda: no repetir 24 pedidos por categoría
    headers = {"Authorization": f"Bearer {token}"}
    solo_oficiales = tienda.get("solo_tiendas_oficiales", True)
    for termino in cat["terminos"][:6]:
      for offset in range(0, 500, 50):
        r = get("https://api.mercadolibre.com/sites/MLA/search", headers=headers,
                params={"q": termino, "offset": offset, "limit": 50})
        if r is None or r.status_code != 200:
            print(f"  [mercadolibre] respuesta {getattr(r, 'status_code', 'sin conexión')}")
            _diagnostico(headers, r)
            return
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
