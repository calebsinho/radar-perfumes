"""Corre todos los scrapers, guarda precios y genera los JSON de la web.

Uso:
    python -m scraper.main                         # todo
    python -m scraper.main --categoria ropa        # una categoría
    python -m scraper.main --tienda grid           # una tienda (en todas sus categorías)
"""
import argparse
import json
import statistics
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import db, iconos, telegram
from .http import pedidos
from .adapters import (compragamer, digitalsport, fullh4rd, gezatek, magento, maximus, megatone, mercadolibre, sfcc, sfcc_pwa,
                       shopify, tiendanube, tiendanube_busqueda, vaypol, vtex)
from .normalizar import clave, mililitros, pasa_filtro, subcategoria

RAIZ = Path(__file__).resolve().parent.parent
ADAPTADORES = {"vtex": vtex, "sfcc": sfcc, "sfcc_pwa": sfcc_pwa, "magento": magento, "megatone": megatone, "shopify": shopify,
               "tiendanube": tiendanube, "mercadolibre": mercadolibre, "compragamer": compragamer, "fullh4rd": fullh4rd,
               "maximus": maximus, "gezatek": gezatek, "digitalsport": digitalsport, "vaypol": vaypol,
               "tiendanube_busqueda": tiendanube_busqueda}

DESCUENTO_SOSPECHOSO = 0.70   # más de 70% OFF: posible error de precio o réplica
MIN_PUNTOS_HISTORIAL = 3      # cuántos registros hacen falta para opinar sobre el "precio habitual"
TOP_OFERTAS = 200


def cargar_config(dir_config):
    d = Path(dir_config)
    tiendas = {t["id"]: t for t in json.loads((d / "tiendas.json").read_text(encoding="utf-8"))["tiendas"]}
    cats = json.loads((d / "categorias.json").read_text(encoding="utf-8"))["categorias"]
    return tiendas, cats


def id_producto(cat_id, tienda_id, sku):
    # Los perfumes conservan el formato viejo para no perder el historial ya guardado
    return f"{tienda_id}:{sku}" if cat_id == "perfumes" else f"{cat_id}:{tienda_id}:{sku}"


HILOS = 16            # cuántas búsquedas (tienda + categoría) corren a la vez
POR_TIENDA = 2        # como mucho 2 categorías de la misma tienda a la vez, para no saturarla


def _scrapear_categoria(tienda, cat):
    """Corre en su propio hilo: una tienda en una categoría."""
    salida, n, error = [], 0, None
    t0, q0 = time.time(), pedidos()
    try:
        for p in ADAPTADORES[tienda["plataforma"]].scrapear(tienda, cat):
            if not pasa_filtro(p, cat["filtro"]):
                continue
            if p["precio"] >= 90_000_000:            # precio "de relleno" de vendedores de marketplace ($99.999.999)
                continue
            if p["precio_lista"] > p["precio"] * 9:   # tachado imposible (>89% OFF): error de lectura, se ignora
                p["precio_lista"] = p["precio"]
            p.update({
                "id": id_producto(cat["id"], tienda["id"], p.pop("sku")),
                "tienda": tienda["id"], "categoria": cat["id"],
                "subcategoria": subcategoria(p, cat.get("subcategorias")),
                "clave": clave(p["nombre"], p["marca"]), "ml": mililitros(p["nombre"]),
            })
            salida.append(p)
            n += 1
    except Exception as e:  # una tienda caída no frena al resto
        error = f"{type(e).__name__}: {e}"[:200]
    return salida, n, error, time.time() - t0, pedidos() - q0


def scrapear(tiendas, cats, solo_cat=None, solo_tienda=None):
    fecha = db.ahora()
    con = db.conectar(RAIZ / "data" / "precios.db")
    cats = [c for c in cats if not solo_cat or c["id"] == solo_cat]

    trabajos = defaultdict(list)  # tienda -> categorías que le tocan
    for c in cats:
        for tid in c["tiendas"]:
            if tid in tiendas and (not solo_tienda or tid == solo_tienda):
                trabajos[tid].append(c)

    # Cada tienda+categoría es un trabajo aparte. Primero arrancan los que más tardaron la vez anterior
    # (así los largos no quedan para el final); los que nunca corrieron van primero.
    anteriores = {(r["tienda"], r["categoria"]): r["segundos"] for r in con.execute("SELECT * FROM tiempos")}
    pendientes = sorted(((tid, c) for tid, cs in trabajos.items() for c in cs),
                        key=lambda tc: -anteriores.get((tc[0], tc[1]["id"]), float("inf")))
    faltan = {tid: len(cs) for tid, cs in trabajos.items()}
    activos = defaultdict(int)   # tienda -> categorías corriendo ahora
    resultados = defaultdict(dict)

    vistos, resumen, estado = set(), defaultdict(dict), []
    with ThreadPoolExecutor(max_workers=HILOS) as pool:
        corriendo = {}

        def lanzar():
            for tc in list(pendientes):
                if len(corriendo) >= HILOS:
                    return
                tid, c = tc
                if activos[tid] < POR_TIENDA:
                    pendientes.remove(tc)
                    activos[tid] += 1
                    corriendo[pool.submit(_scrapear_categoria, tiendas[tid], c)] = (tid, c["id"])

        lanzar()
        while corriendo:
            listo = next(as_completed(corriendo))
            tid, cid = corriendo.pop(listo)
            activos[tid] -= 1
            lanzar()
            productos, n, error, segundos, n_pedidos = listo.result()
            for p in productos:
                db.guardar(con, p, fecha)
                vistos.add(p["id"])
            con.execute("INSERT OR REPLACE INTO tiempos VALUES (?,?,?)", (tid, cid, round(segundos, 1)))
            con.commit()
            resumen[cid][tid] = n
            resultados[tid][cid] = (n, error, round(segundos), n_pedidos)
            faltan[tid] -= 1
            if faltan[tid]:
                continue
            # La tienda terminó todas sus categorías: misma línea de diagnóstico que antes
            res = {c["id"]: resultados[tid][c["id"]] for c in trabajos[tid]}
            errs = {k: v[1] for k, v in res.items() if v[1]}
            detalle = ", ".join(f"{k} {v[0]}" + (f" ✗ {v[1]}" if v[1] else "") for k, v in res.items())
            print(f"{'✓' if any(v[0] for v in res.values()) else '✗'} {tiendas[tid]['nombre']}: {detalle}", flush=True)
            print("  ⏱ " + ", ".join(f"{k} {v[2]}s/{v[3]} pedidos" for k, v in res.items()), flush=True)
            estado.append({"tienda": tiendas[tid]["nombre"], "plataforma": tiendas[tid]["plataforma"],
                           "productos": sum(v[0] for v in res.values()), "errores": errs})
    # Diagnóstico por tienda: queda en el log y en web/data/estado.json
    destino = RAIZ / "web" / "data"
    destino.mkdir(parents=True, exist_ok=True)
    (destino / "estado.json").write_text(json.dumps({"generado": fecha, "tiendas": sorted(estado, key=lambda x: -x["productos"])},
                                                   ensure_ascii=False, indent=1), encoding="utf-8")
    return con, vistos, resumen, fecha


def _cambios(hist):
    """Historial compacto para la web: solo los momentos en que cambió el precio (más el primero y el último).
    Cada punto: [fecha ISO, precio, precio_lista]."""
    out = []
    for h in hist:
        if not out or h["precio"] != out[-1][1] or h["precio_lista"] != out[-1][2]:
            out.append([h["fecha"], h["precio"], h["precio_lista"]])
    if hist and out[-1][0] != hist[-1]["fecha"]:
        out.append([hist[-1]["fecha"], hist[-1]["precio"], hist[-1]["precio_lista"]])
    return out[-40:]


def _oferta_desde(hist):
    """Cuándo empezó la oferta que se ve hoy: la fecha de la última baja hasta el precio actual (o cuándo
    apareció el producto, si nunca bajó). Una suba no cuenta como oferta nueva. La web la usa para "Más recientes"."""
    i = len(hist) - 1
    while i > 0 and hist[i - 1]["precio"] == hist[-1]["precio"]:
        i -= 1
    if i > 0 and hist[i - 1]["precio"] < hist[i]["precio"]:
        return hist[0]["fecha"]   # el precio actual llegó por una suba: no es una oferta nueva
    return hist[i]["fecha"]


def _analizar_producto(con, f, nombres, oficiales=frozenset()):
    hist60 = db.historial(con, f["id"], dias=60)
    if not hist60:
        return None
    limite30 = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
    hist = [h for h in hist60 if h["fecha"] >= limite30] or hist60[-1:]
    precio, lista = hist[-1]["precio"], hist[-1]["precio_lista"]
    precios = [h["precio"] for h in hist]
    minimo = min(hist60, key=lambda h: (h["precio"], h["fecha"]))
    desc_lista = round(1 - precio / lista, 3) if lista > precio else 0.0
    habitual = statistics.median(precios) if len(precios) >= MIN_PUNTOS_HISTORIAL else None
    desc_real = round(1 - precio / habitual, 3) if habitual and habitual > precio else (0.0 if habitual else None)

    alertas = []
    oficial = f["tienda"] in oficiales
    # Tienda oficial/verificada con descuento enorme: es una oferta, no un error → "súper descuento" en vez de alerta
    if desc_lista >= DESCUENTO_SOSPECHOSO and not oficial:
        alertas.append("descuento_muy_alto")
    if habitual and lista > max(precios) * 1.15 and desc_lista > 0.1:
        alertas.append("precio_lista_inflado")

    return {
        "id": f["id"], "tienda": f["tienda"], "tienda_nombre": nombres.get(f["tienda"], f["tienda"]),
        "categoria": f["categoria"], "subcategoria": f["subcategoria"],
        "nombre": f["nombre"], "marca": f["marca"], "url": f["url"], "imagen": f["imagen"],
        "ml": f["ml"], "clave": f["clave"], "variantes": json.loads(f["variantes"] or "[]"),
        "stock": f.get("stock"), "cuotas": f.get("cuotas") or 0, "envio_gratis": bool(f.get("envio_gratis")),
        "precio": precio, "precio_lista": lista,
        "descuento": desc_lista, "descuento_real": desc_real,
        "minimo_30d": min(precios), "puntos_historial": len(precios),
        "minimo_historico": len(precios) >= MIN_PUNTOS_HISTORIAL and precio <= min(precios),
        "historial": _cambios(hist60),
        "desde": hist60[0]["fecha"], "oferta_desde": _oferta_desde(hist60), "minimo_60d": minimo["precio"], "minimo_60d_fecha": minimo["fecha"],
        "alertas": alertas, "oficial": oficial,
    }


def _comparar_tiendas(salida, por_ml):
    grupos = defaultdict(list)
    for p in salida:
        marca, nombre, _, ml = p["clave"].split("|")
        if marca and nombre and (ml or not por_ml):
            grupos[p["clave"]].append(p)
    for grupo in grupos.values():
        if len({x["tienda"] for x in grupo}) < 2:
            continue
        mediana = statistics.median(x["precio"] for x in grupo)
        mas_barato = min(x["precio"] for x in grupo)
        for p in grupo:
            p["otras_tiendas"] = sorted(
                [{"tienda": x["tienda_nombre"], "precio": x["precio"], "url": x["url"]} for x in grupo if x["tienda"] != p["tienda"]],
                key=lambda x: x["precio"])[:4]
            p["es_el_mas_barato"] = p["precio"] == mas_barato
            if len(grupo) >= 3 and p["precio"] < mediana * 0.35 and not p.get("oficial"):
                p["alertas"].append("muy_por_debajo_de_otras_tiendas")


def _orden(p):
    return p["descuento_real"] if p["descuento_real"] is not None else p["descuento"]


def _ultima_baja(p, horas=48):
    """Si el último cambio de precio fue una baja dentro de las últimas `horas`, devuelve cuánto bajó (0.12 = 12%)."""
    h = p.get("historial") or []
    limite = (datetime.now(timezone.utc) - timedelta(hours=horas)).isoformat()
    for i in range(len(h) - 1, 0, -1):
        if h[i][1] != h[i - 1][1]:
            if h[i][1] < h[i - 1][1] and h[i][0] >= limite:
                return round(1 - h[i][1] / h[i - 1][1], 3)
            return None
    return None


def analizar(con, vistos, tiendas, cats, fecha, resumen):
    nombres = {k: t["nombre"] for k, t in tiendas.items()}
    oficiales = frozenset(k for k, t in tiendas.items() if t.get("verificada"))
    destino = RAIZ / "web" / "data"
    destino.mkdir(parents=True, exist_ok=True)
    indice, top, todas = [], [], []

    for cat in cats:
        filas = [dict(r) for r in con.execute(
            "SELECT * FROM productos WHERE disponible=1 AND categoria=?", (cat["id"],)) if r["id"] in vistos]
        if not filas and cat["id"] not in resumen:
            # categoría no corrida esta vez (--categoria / --tienda): se deja el JSON anterior
            viejo = destino / f"{cat['id']}.json"
            if viejo.exists():
                indice.append(json.loads(viejo.read_text(encoding="utf-8"))["resumen"])
            continue
        salida = [x for x in (_analizar_producto(con, f, nombres, oficiales) for f in filas) if x]
        _comparar_tiendas(salida, cat.get("comparar_por_ml", False))
        salida.sort(key=_orden, reverse=True)

        conteo_sub = defaultdict(int)
        for p in salida:
            conteo_sub[p["subcategoria"]] += 1
        res = {
            "id": cat["id"], "nombre": cat["nombre"], "emoji": cat.get("emoji", ""), "productos": len(salida),
            "subcategorias": [{"id": s["id"], "nombre": s["nombre"], "productos": conteo_sub.get(s["id"], 0)}
                              for s in cat.get("subcategorias", [])],
            "tiendas": [{"id": t, "nombre": nombres.get(t, t), "productos": n}
                        for t, n in sorted(resumen.get(cat["id"], {}).items()) if n],
        }
        (destino / f"{cat['id']}.json").write_text(json.dumps(
            {"generado": fecha, "resumen": res, "productos": salida},
            ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        indice.append(res)
        top += [p for p in salida if not p["alertas"] and _orden(p) >= 0.15]
        todas += salida
        print(f"✓ {cat['nombre']}: {len(salida)} productos")

    # Top ofertas de todas las categorías: primero las promos reales, después las de precio tachado
    top.sort(key=lambda p: (p["descuento_real"] or 0, p["descuento"]), reverse=True)
    (destino / "ofertas.json").write_text(json.dumps(
        {"generado": fecha, "resumen": {"id": "top", "nombre": "Top ofertas", "emoji": "🔥", "productos": len(top[:TOP_OFERTAS]),
                                         "subcategorias": [], "tiendas": []},
         "productos": top[:TOP_OFERTAS]}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    # "Bajó hoy": productos cuyo último cambio de precio fue una baja en las últimas 48 h
    bajas = sorted(((b, p) for p in todas if not p["alertas"] for b in [_ultima_baja(p)] if b and b >= 0.03),
                   key=lambda x: -x[0])
    bajaron = [p for _, p in bajas[:TOP_OFERTAS]]
    (destino / "bajaron.json").write_text(json.dumps(
        {"generado": fecha, "resumen": {"id": "bajaron", "nombre": "Bajó hoy", "emoji": "📉", "productos": len(bajaron),
                                        "subcategorias": [], "tiendas": []},
         "productos": bajaron}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (destino / "indice.json").write_text(json.dumps(
        {"generado": fecha, "terminado": db.ahora(), "categorias": indice}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return todas


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--categoria", help="id de una categoría (ej: ropa)")
    ap.add_argument("--tienda", help="id de una tienda (ej: grid)")
    ap.add_argument("--config", default=str(RAIZ / "config"))
    args = ap.parse_args()
    tiendas, cats = cargar_config(args.config)
    t0 = time.time()

    def marca(paso):
        print(f"⏱ {paso}: {round(time.time() - t0)}s desde el inicio", flush=True)

    iconos.escribir(RAIZ / "web")
    con, vistos, resumen, fecha = scrapear(tiendas, cats, args.categoria, args.tienda)
    marca("scrapear")
    todas = analizar(con, vistos, tiendas, cats, fecha, resumen)
    marca("analizar")
    try:
        telegram.avisar(con, todas)
    except Exception as e:  # un problema con Telegram nunca frena la actualización de la web
        print(f"✗ Telegram: {e}")
    marca("telegram")
    try:  # alarma fuerte (ntfy + ráfaga de Telegram) para promos reales de 75% o más
        from . import alarma
        alarma.avisar(con, todas)
    except Exception as e:
        print(f"✗ Alarma: {e}")
    try:  # productos puntuales vigilados (config/vigilar.json): ráfaga cuando aparecen en la tienda
        from . import vigilar
        vigilar.avisar(con, todas)
    except Exception as e:
        print(f"✗ Vigilados: {e}")
    try:
        from . import seo
        seo.generar(todas, RAIZ / "web", fecha)   # páginas por marca + sitemap para Google
    except Exception as e:
        print(f"✗ SEO: {e}")
    marca("seo")
    try:
        from . import exterior
        exterior.main()   # productos del exterior (si hay feed configurado); nunca frena lo demás
    except Exception as e:
        print(f"✗ Exterior: {e}")
    marca("exterior")
    db.podar(con)
    marca("podar")


if __name__ == "__main__":
    main()
