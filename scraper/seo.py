"""Páginas estáticas por marca (para que Google las encuentre) + sitemap.xml + robots.txt.

Una página por (categoría, marca) con al menos MIN_PRODUCTOS productos. Son HTML simple, sin JavaScript,
con los precios más bajos hoy y un link a la web principal. Se regeneran en cada actualización.
"""
import html
import os
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

BASE = os.environ.get("SITE_URL", "https://calebsinho.github.io/radar-perfumes").rstrip("/")
MIN_PRODUCTOS = 3
MAX_PAGINAS = 400
POR_PAGINA = 30

PLURAL = {"perfumes": "perfumes", "maquillaje": "maquillaje y skincare", "tecnologia": "tecnología",
          "electro": "electrodomésticos", "super": "supermercado", "ropa": "ropa y zapatillas"}


def _slug(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def _pesos(n):
    return "$" + f"{round(n):,}".replace(",", ".")


def _pagina(titulo, desc, canonical, cuerpo):
    e = html.escape
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(titulo)}</title><meta name="description" content="{e(desc)}"><link rel="canonical" href="{e(canonical)}">
<style>body{{font-family:system-ui,sans-serif;max-width:820px;margin:0 auto;padding:18px;color:#1b1b1b;line-height:1.45}}
a{{color:#15803d}}table{{width:100%;border-collapse:collapse;margin:14px 0}}th,td{{text-align:left;padding:8px 6px;border-bottom:1px solid #e4e2dc;font-size:15px}}
.ir{{display:inline-block;background:#00b341;color:#fff!important;font-weight:700;padding:7px 12px;border-radius:9px;text-decoration:none}}
.volver{{display:inline-block;margin:6px 0 14px}}small{{color:#6b6b6b}}</style></head><body>
{cuerpo}</body></html>
"""


def generar(todas, web, fecha):
    web = Path(web)
    grupos = defaultdict(list)
    for p in todas:
        if p.get("marca") and not p.get("alertas") and p.get("precio"):
            grupos[(p["categoria"], _slug(p["marca"]))].append(p)
    elegidos = sorted((g for g in grupos.items() if len(g[1]) >= MIN_PRODUCTOS and g[0][1]),
                      key=lambda g: -len(g[1]))[:MAX_PAGINAS]
    carpeta = web / "marcas"
    carpeta.mkdir(parents=True, exist_ok=True)
    for viejo in carpeta.glob("*.html"):
        viejo.unlink()
    fecha_txt = fecha[:10]
    indice, urls = defaultdict(list), [f"{BASE}/", f"{BASE}/marcas/"]
    for (cat, slug), lista in elegidos:
        marca = Counter(p["marca"].strip() for p in lista).most_common(1)[0][0]
        lista = sorted(lista, key=lambda p: p["precio"])[:POR_PAGINA]
        nombre_cat = PLURAL.get(cat, cat)
        archivo = f"{cat}-{slug}.html"
        url = f"{BASE}/marcas/{archivo}"
        filas = "".join(
            f"<tr><td>{html.escape(p['nombre'])}</td><td>{html.escape(p['tienda_nombre'])}</td><td><b>{_pesos(p['precio'])}</b></td>"
            f"<td><a class=\"ir\" href=\"{html.escape(p['url'])}\" target=\"_blank\" rel=\"noopener nofollow sponsored\">Ver</a></td></tr>"
            for p in lista)
        minimo, maximo = lista[0]["precio"], lista[-1]["precio"]
        titulo = f"{marca}: precios y ofertas de {nombre_cat} en Argentina | Radar de Ofertas"
        desc = (f"Comparamos {marca} ({nombre_cat}) en tiendas argentinas. Desde {_pesos(minimo)} hoy. "
                f"Actualizado {fecha_txt}.")
        cuerpo = (f"<a class=\"volver\" href=\"../#{html.escape(cat)}\">← Ver todas las ofertas en Radar de Ofertas</a>"
                  f"<h1>{html.escape(marca)}: precios en Argentina</h1>"
                  f"<p>Los {len(lista)} precios más bajos de {html.escape(marca)} ({html.escape(nombre_cat)}) hoy, "
                  f"entre {_pesos(minimo)} y {_pesos(maximo)}. <small>Actualizado el {fecha_txt}. Verificá siempre el precio en la tienda.</small></p>"
                  f"<table><thead><tr><th>Producto</th><th>Tienda</th><th>Precio</th><th></th></tr></thead><tbody>{filas}</tbody></table>"
                  f"<p><a href=\"../#{html.escape(cat)}\">Comparar más, con historial de precios y filtros →</a></p>")
        (carpeta / archivo).write_text(_pagina(titulo, desc, url, cuerpo), encoding="utf-8")
        indice[cat].append((marca, archivo, len(grupos[(cat, slug)])))
        urls.append(url)
    secciones = "".join(
        f"<h2>{html.escape(PLURAL.get(c, c).capitalize())}</h2><ul>"
        + "".join(f"<li><a href=\"{a}\">{html.escape(m)}</a> <small>({n} productos)</small></li>" for m, a, n in sorted(v, key=lambda x: x[0].lower()))
        + "</ul>" for c, v in indice.items())
    (carpeta / "index.html").write_text(_pagina(
        "Marcas y precios en Argentina | Radar de Ofertas", "Todas las marcas que comparamos en tiendas argentinas.",
        f"{BASE}/marcas/", f"<a class=\"volver\" href=\"../\">← Radar de Ofertas</a><h1>Marcas y precios</h1>{secciones}"), encoding="utf-8")
    (web / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"<url><loc>{html.escape(u)}</loc><lastmod>{fecha_txt}</lastmod></url>\n" for u in urls) + "</urlset>\n", encoding="utf-8")
    (web / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {BASE}/sitemap.xml\n", encoding="utf-8")
    print(f"✓ SEO: {len(elegidos)} páginas de marca")
    return len(elegidos)
