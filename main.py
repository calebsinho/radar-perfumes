"""Corre todos los scrapers, guarda precios y genera web/data/ofertas.json.

Uso:
    python -m scraper.main                 # todas las tiendas activas
    python -m scraper.main --solo rouge    # una sola tienda (para probar)
"""
import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path

from . import db
from .adapters import mercadolibre, shopify, tiendanube, vtex
from .normalizar import clave, es_perfume, mililitros

RAIZ = Path(__file__).resolve().parent.parent
ADAPTADORES = {"vtex": vtex, "shopify": shopify, "tiendanube": tiendanube, "mercadolibre": mercadolibre}

DESCUENTO_SOSPECHOSO = 0.70   # más de 70% OFF: posible error de precio o réplica
MIN_PUNTOS_HISTORIAL = 3      # cuántos registros hacen falta para opinar sobre el "precio habitual"


def scrapear(config, solo=None):
    fecha = db.ahora()
    con = db.conectar(RAIZ / "data" / "precios.db")
    vistos, resumen = set(), {}
    for t in config["tiendas"]:
        if solo and t["id"] != solo:
            continue
        if not solo and not t.get("activa", True):
            continue
        print(f"→ {t['nombre']} ({t['plataforma']})")
        n = 0
        try:
            for p in ADAPTADORES[t["plataforma"]].scrapear(t):
                if not es_perfume(p, config["filtro"]):
                    continue
                p["tienda"] = t["id"]
                p["clave"] = clave(p["nombre"], p["marca"])
                p["ml"] = mililitros(p["nombre"])
                db.guardar(con, p, fecha)
                vistos.add(p["id"])
                n += 1
        except Exception as e:  # una tienda caída no frena al resto
            print(f"  ✗ error: {e}")
        con.commit()
        resumen[t["id"]] = n
        print(f"  {n} perfumes")
    return con, vistos, resumen, fecha


def analizar(con, vistos, config, fecha, resumen):
    nombres = {t["id"]: t["nombre"] for t in config["tiendas"]}
    filas = [dict(r) for r in con.execute("SELECT * FROM productos WHERE disponible=1")]
    filas = [f for f in filas if f["id"] in vistos]

    salida = []
    for f in filas:
        hist = db.historial(con, f["id"])
        if not hist:
            continue
        precio, lista = hist[-1]["precio"], hist[-1]["precio_lista"]
        precios = [h["precio"] for h in hist]
        desc_lista = round(1 - precio / lista, 3) if lista > precio else 0.0

        habitual = statistics.median(precios) if len(precios) >= MIN_PUNTOS_HISTORIAL else None
        desc_real = round(1 - precio / habitual, 3) if habitual and habitual > precio else (0.0 if habitual else None)

        alertas = []
        if desc_lista >= DESCUENTO_SOSPECHOSO:
            alertas.append("descuento_muy_alto")
        if habitual and lista > max(precios) * 1.15 and desc_lista > 0.1:
            alertas.append("precio_lista_inflado")

        salida.append({
            "id": f["id"], "tienda": f["tienda"], "tienda_nombre": nombres.get(f["tienda"], f["tienda"]),
            "nombre": f["nombre"], "marca": f["marca"], "url": f["url"], "imagen": f["imagen"],
            "ml": f["ml"], "clave": f["clave"],
            "precio": precio, "precio_lista": lista,
            "descuento": desc_lista, "descuento_real": desc_real,
            "minimo_30d": min(precios), "maximo_30d": max(precios), "puntos_historial": len(precios),
            "minimo_historico": len(precios) >= MIN_PUNTOS_HISTORIAL and precio <= min(precios),
            "historial": [[h["fecha"][:10], h["precio"]] for h in hist][-30:],
            "alertas": alertas,
        })

    # Comparación entre tiendas: mismo perfume (marca + nombre + concentración + ml)
    grupos = defaultdict(list)
    for p in salida:
        marca, nombre, _, ml = p["clave"].split("|")
        if marca and nombre and ml:
            grupos[p["clave"]].append(p)
    for grupo in grupos.values():
        mediana = statistics.median(x["precio"] for x in grupo)
        mas_barato = min(x["precio"] for x in grupo)
        for p in grupo:
            p["otras_tiendas"] = sorted(
                [{"tienda": x["tienda_nombre"], "precio": x["precio"], "url": x["url"]} for x in grupo if x["id"] != p["id"]],
                key=lambda x: x["precio"])
            p["es_el_mas_barato"] = len(grupo) > 1 and p["precio"] == mas_barato
            if len(grupo) >= 3 and p["precio"] < mediana * 0.35:
                p["alertas"].append("muy_por_debajo_de_otras_tiendas")

    salida.sort(key=lambda p: (p["descuento_real"] if p["descuento_real"] is not None else p["descuento"]), reverse=True)
    destino = RAIZ / "web" / "data" / "ofertas.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps({
        "generado": fecha, "categoria": config.get("categoria", "perfumes"),
        "tiendas": [{"id": k, "nombre": nombres.get(k, k), "productos": v} for k, v in resumen.items()],
        "productos": salida,
    }, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"\n✓ {len(salida)} productos → {destino.relative_to(RAIZ)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--solo", help="id de una tienda para probar")
    ap.add_argument("--config", default=str(RAIZ / "config" / "tiendas.json"))
    args = ap.parse_args()
    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    con, vistos, resumen, fecha = scrapear(config, args.solo)
    analizar(con, vistos, config, fecha, resumen)


if __name__ == "__main__":
    main()
