"""Gezatek: buscador /buscar/?q= armado desde el servidor (todos los resultados en una página).
Precio = "Precio Geza" (data-precio); el tachado de la web es el de lista y casi siempre es el mismo 12%."""
from bs4 import BeautifulSoup

from ..http import get
from .marcas import adivinar_marca
from .util import lista_real, pesos


def _parsear(html, tienda):
    for card in BeautifulSoup(html, "html.parser").select(".card"):
        fav = card.select_one("[id^=favorito-]")
        final = card.select_one("[data-precio]")
        link = card.select_one("a[href$='.html']")
        img = card.select_one("img[alt]")
        if not fav or not final or not link:
            continue
        precio = pesos(final["data-precio"])
        if not precio:
            continue
        tachado = card.select_one(".solo_web") or card.select_one("[class*=tachado]")
        nombre = (img.get("title") or img.get("alt") or "").strip() if img else ""
        nombre = nombre or link["href"].rsplit("/", 1)[-1].rsplit("-", 1)[0].replace("-", " ").capitalize()
        partes = link["href"].split("/")
        stock = card.find(string=lambda s: s and "sin stock" in s.lower())
        yield {
            "sku": fav["id"].split("-", 1)[1],
            "nombre": nombre,
            "marca": adivinar_marca(nombre),
            "url": link["href"],
            "imagen": img.get("src", "") if img else "",
            "precio": precio,
            "precio_lista": lista_real(precio, pesos(tachado.get_text()) if tachado else None, tienda),
            "disponible": not stock,
            "stock": 0 if stock else None,
            "categorias": " ".join(partes[3:-1]).replace("-", " "),
            "variantes": [],
        }


def scrapear(tienda, cat):
    base = tienda["url"].rstrip("/")
    vistos, ok = set(), False
    for termino in cat["terminos"]:
        r = get(f"{base}/buscar/", params={"q": termino})
        if r is None or r.status_code != 200:
            continue
        ok = True
        for p in _parsear(r.text, tienda):
            if p["sku"] not in vistos:
                vistos.add(p["sku"])
                yield p
    if not ok:
        raise RuntimeError("el buscador no respondió")
