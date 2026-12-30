"""Publica las mejores promos reales en el canal público de Telegram.

Variables (secrets de GitHub): TELEGRAM_BOT_TOKEN (o TELEGRAM_TOKEN) y TELEGRAM_CHAT_ID (ej: @radardeofertas_ar).
Opcionales: CANAL_MINIMO (descuento real mínimo, por defecto 0.30), CANAL_MAX (posts por vuelta, por defecto 4),
CANAL_MEGA (descuento real desde el que una oferta es "mega", por defecto 0.75) y CANAL_MEGA_MAX (tope de seguridad de
megas por vuelta, por defecto 100). Las megas NO cuentan para CANAL_MAX ni para los topes por marca/tienda del día:
se publican todas, y además las CANAL_MAX normales.
Nunca repite un producto (ni el mismo modelo en otra tienda) salvo que baje al menos 10% más desde la última vez
que se publicó. Lo publicado queda en la tabla tg_canal de data/precios.db, que el workflow guarda siempre
(aunque falle otro paso) para que la próxima corrida no vuelva a mandar lo mismo.
"""
import os
import time
from datetime import datetime, timedelta, timezone

from .telegram import _candidatas, _esc, link, modelo_de, ya_publicado


def _num(nombre, defecto):
    try:
        return float(os.environ.get(nombre, defecto))
    except ValueError:
        return float(defecto)


def _canal():
    c = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if c and not c.startswith("@") and not c.lstrip("-").isdigit():
        c = "@" + c
    return c


def _texto(p):
    pesos = lambda n: "$" + f"{round(n):,}".replace(",", ".")
    real = round((p.get("descuento_real") or 0) * 100)
    return (f"🔥 <b>-{real}% real</b>  ·  {_esc(p['tienda_nombre'])}\n"
            f"<b>{_esc(p['nombre'])}</b>\n"
            f"💰 <b>{pesos(p['precio'])}</b>"
            + (f"  <s>{pesos(p['precio_lista'])}</s>" if p["precio_lista"] > p["precio"] else "")
            + ("\n📉 Mínimo en 30 días" if p.get("minimo_historico") else "")
            + f"\n\n👉 <a href=\"{_esc(link(p))}\">Ver precios, historial y comprar</a>"
              f"\n🏬 <a href=\"{_esc(p['url'])}\">Ir directo a {_esc(p['tienda_nombre'])}</a>"
              "\n\n<i>Algunos links son de afiliados: no cuestan más.</i>")


def _enviar(bot, canal, p):
    txt = _texto(p)
    if p.get("imagen"):
        try:
            return bot.api("sendPhoto", chat_id=canal, photo=p["imagen"], caption=txt, parse_mode="HTML")
        except Exception:
            pass  # imagen que Telegram no puede bajar: va solo el texto
    return bot.texto(canal, txt)


# Categorías con tope de publicaciones por marca en el día (hora de Córdoba). El resto, sin tope.
TOPE_MARCA_DIA = {"maquillaje": 2}
# Tiendas con tope de publicaciones en el día, en cualquier categoría (Pigmento tenía todo al 40% y llenaba el canal)
TOPE_TIENDA_DIA = {"pigmento": 2}
CORDOBA = timezone(timedelta(hours=-3))


def _desde_hoy():
    return datetime.now(CORDOBA).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc).isoformat()


def _tienda_de_id(pid):
    """'pigmento:123' (perfumes) o 'maquillaje:pigmento:123' -> 'pigmento'."""
    partes = pid.split(":")
    return partes[0] if len(partes) == 2 else (partes[1] if len(partes) > 2 else "")


def _por_tienda_hoy(con):
    cuenta = {}
    for (modelo,) in con.execute("SELECT modelo FROM tg_canal WHERE fecha >= ? AND modelo LIKE 'id|%'", (_desde_hoy(),)):
        t = _tienda_de_id(modelo[3:])
        cuenta[t] = cuenta.get(t, 0) + 1
    return cuenta


def _por_marca_hoy(con, categoria):
    """Cuántas publicaciones lleva hoy cada marca de esa categoría."""
    hoy = _desde_hoy()
    cuenta = {}
    for (modelo,) in con.execute("SELECT modelo FROM tg_canal WHERE fecha >= ? AND modelo LIKE ?", (hoy, categoria + "|%")):
        partes = modelo.split("|")
        if len(partes) > 1 and partes[1] and partes[1] != "id":
            cuenta[partes[1]] = cuenta.get(partes[1], 0) + 1
    return cuenta


def publicar(con, bot, ofertas):
    canal = _canal()
    if not canal:
        return 0
    con.execute("CREATE TABLE IF NOT EXISTS tg_canal (modelo TEXT PRIMARY KEY, precio REAL, fecha TEXT)")
    minimo, tope, n = _num("CANAL_MINIMO", 0.30), int(_num("CANAL_MAX", 4)), 0
    mega, mega_max, m = _num("CANAL_MEGA", 0.75), int(_num("CANAL_MEGA_MAX", 100)), 0
    hoy = {cat: _por_marca_hoy(con, cat) for cat in TOPE_MARCA_DIA}
    tiendas_hoy = _por_tienda_hoy(con)
    for p in _candidatas(ofertas):
        es_mega = p["descuento_real"] >= mega
        if es_mega:
            if m >= mega_max:
                continue  # tope de seguridad por si un precio mal leído genera "megas" falsas en masa
        elif n >= tope or p["descuento_real"] < minimo:
            break  # están ordenadas de mayor a menor descuento: ya no quedan megas
        claves = (modelo_de(p), "id|" + p["id"])   # por modelo y por producto exacto (tienda + sku)
        previo = [r[0] for k in claves for r in con.execute("SELECT precio FROM tg_canal WHERE modelo=?", (k,))]
        if previo and ya_publicado(min(previo), p["precio"]):
            continue
        marca = (p.get("clave") or "").split("|")[0]
        if not es_mega and p["categoria"] in hoy and marca and hoy[p["categoria"]].get(marca, 0) >= TOPE_MARCA_DIA[p["categoria"]]:
            continue  # esa marca ya tuvo sus publicaciones de hoy en esta categoría
        tienda = p.get("tienda") or _tienda_de_id(p["id"])
        if not es_mega and tienda in TOPE_TIENDA_DIA and tiendas_hoy.get(tienda, 0) >= TOPE_TIENDA_DIA[tienda]:
            continue  # esa tienda ya tuvo sus publicaciones de hoy
        try:
            _enviar(bot, canal, p)
        except Exception as e:
            print(f"✗ Telegram (canal {canal}): {e}")
            break
        cuando = datetime.now(timezone.utc).isoformat()
        con.executemany("INSERT OR REPLACE INTO tg_canal VALUES (?,?,?)", [(k, p["precio"], cuando) for k in claves])
        con.commit()
        if es_mega:
            m += 1
        else:
            n += 1
        if p["categoria"] in hoy and marca:
            hoy[p["categoria"]][marca] = hoy[p["categoria"]].get(marca, 0) + 1
        tiendas_hoy[tienda] = tiendas_hoy.get(tienda, 0) + 1
        print(f"  → canal: {p['categoria']} · {p.get('marca') or '-'} · {p['nombre'][:60]} · -{round(p['descuento_real'] * 100)}% real · {p['tienda_nombre']}")
        time.sleep(3)  # Telegram limita ~20 mensajes por minuto a un canal
    print(f"✓ Telegram canal: {n} publicaciones + {m} megas (-{round(mega * 100)}% o más)")
    return n + m
