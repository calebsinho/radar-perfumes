"""Publica las mejores promos reales en el canal público de Telegram.

Variables (secrets de GitHub): TELEGRAM_BOT_TOKEN (o TELEGRAM_TOKEN) y TELEGRAM_CHAT_ID (ej: @radardeofertas_ar).
Opcionales: CANAL_MINIMO (descuento real mínimo, por defecto 0.35) y CANAL_MAX (posts por vuelta, por defecto 4).
Nunca repite un producto (ni el mismo modelo en otra tienda) salvo que baje al menos 10% más desde la última vez
que se publicó. Lo publicado queda en la tabla tg_canal de data/precios.db, que el workflow guarda siempre
(aunque falle otro paso) para que la próxima corrida no vuelva a mandar lo mismo.
"""
import os
import time
from datetime import datetime, timezone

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


def publicar(con, bot, ofertas):
    canal = _canal()
    if not canal:
        return 0
    con.execute("CREATE TABLE IF NOT EXISTS tg_canal (modelo TEXT PRIMARY KEY, precio REAL, fecha TEXT)")
    minimo, tope, n = _num("CANAL_MINIMO", 0.35), int(_num("CANAL_MAX", 4)), 0
    for p in _candidatas(ofertas):
        if n >= tope or p["descuento_real"] < minimo:
            break  # están ordenadas de mayor a menor descuento
        claves = (modelo_de(p), "id|" + p["id"])   # por modelo y por producto exacto (tienda + sku)
        previo = [r[0] for k in claves for r in con.execute("SELECT precio FROM tg_canal WHERE modelo=?", (k,))]
        if previo and ya_publicado(min(previo), p["precio"]):
            continue
        try:
            _enviar(bot, canal, p)
        except Exception as e:
            print(f"✗ Telegram (canal {canal}): {e}")
            break
        cuando = datetime.now(timezone.utc).isoformat()
        con.executemany("INSERT OR REPLACE INTO tg_canal VALUES (?,?,?)", [(k, p["precio"], cuando) for k in claves])
        con.commit()
        n += 1
        time.sleep(3)  # Telegram limita ~20 mensajes por minuto a un canal
    print(f"✓ Telegram canal: {n} publicaciones")
    return n
