"""Alarma fuerte para promos reales EXTREMAS (por defecto 75% real o más).

Manda dos cosas, cada una opcional (si falta su variable, se saltea):
  1. ntfy (app gratis en el celular): aviso de prioridad máxima -> suena fuerte, vibra largo y puede saltarse "No molestar".
     Variable: NTFY_TOPIC (secret de GitHub; es el "nombre secreto" del canal de ntfy).
  2. Telegram: ráfaga de ALARMA_RAFAGA mensajes (por defecto 20) a quien le mandó /alarma al bot (máx. 5 chats)
     y, si existe, al chat ALARMA_CHAT_ID.
Otras: ALARMA_MINIMO (por defecto 0.75). Usa el mismo TELEGRAM_BOT_TOKEN que el canal.

Solo cuenta el descuento REAL (contra lo que la tienda cobró los últimos 30 días). Un producto no se vuelve a avisar
salvo que baje 10% más. Los productos con alertas (precio sospechoso) SÍ suenan, pero con un ⚠️ "verificá antes de comprar".
"""
import os
import time
from datetime import datetime, timezone

import requests

from .telegram import _esc, link, modelo_de, ya_publicado


def _num(nombre, defecto):
    try:
        return float(os.environ.get(nombre, defecto))
    except ValueError:
        return float(defecto)


def _pesos(n):
    return "$" + f"{round(n):,}".replace(",", ".")


def _candidatas(ofertas, minimo):
    """Una por modelo (la más barata) con descuento real >= minimo, de mayor a menor."""
    mejores = {}
    for p in ofertas:
        if (p.get("descuento_real") or 0) < minimo:
            continue
        k = modelo_de(p)
        if k not in mejores or p["precio"] < mejores[k]["precio"]:
            mejores[k] = p
    return sorted(mejores.values(), key=lambda p: -p["descuento_real"])


def _texto(p):
    real = round(p["descuento_real"] * 100)
    aviso = "\n⚠️ Precio muy raro: verificá en la tienda antes de comprar." if p.get("alertas") else ""
    return (f"🚨 OFERTA EXTREMA -{real}% real\n{p['nombre']}\n{_pesos(p['precio'])} (antes {_pesos(p['precio_lista'])})"
            f" · {p['tienda_nombre']}{aviso}")


def _ntfy(p, topic):
    r = requests.post("https://ntfy.sh/", timeout=20, json={
        "topic": topic, "title": f"🚨 -{round(p['descuento_real'] * 100)}% real · {p['tienda_nombre']}",
        "message": _texto(p), "priority": 5, "tags": ["rotating_light", "fire"], "click": link(p)})
    r.raise_for_status()


def _rafaga(p, token, chat, n):
    api = f"https://api.telegram.org/bot{token}/sendMessage"
    real = round(p["descuento_real"] * 100)
    primero = (f"🚨 <b>OFERTA EXTREMA -{real}% real</b>\n<b>{_esc(p['nombre'])}</b>\n💰 <b>{_pesos(p['precio'])}</b> "
               f"<s>{_pesos(p['precio_lista'])}</s> · {_esc(p['tienda_nombre'])}"
               + ("\n⚠️ Precio muy raro: verificá antes de comprar." if p.get("alertas") else "")
               + f"\n\n👉 <a href=\"{_esc(link(p))}\">Ver y comprar</a>\n🏬 <a href=\"{_esc(p['url'])}\">Ir a la tienda</a>")
    for i in range(n):
        txt = primero if i == 0 else f"🚨 -{real}% REAL · {_esc(p['nombre'][:50])}"
        requests.post(api, json={"chat_id": chat, "text": txt, "parse_mode": "HTML", "disable_web_page_preview": i > 0}, timeout=20)
        time.sleep(1.2)


def avisar(con, ofertas):
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    token = os.environ.get("TELEGRAM_BOT_TOKEN") or os.environ.get("TELEGRAM_TOKEN") or ""
    con.execute("CREATE TABLE IF NOT EXISTS alarmas (modelo TEXT PRIMARY KEY, precio REAL, fecha TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS tg_alarma (chat_id INTEGER PRIMARY KEY)")  # los que mandaron /alarma al bot
    chats = {str(r[0]) for r in con.execute("SELECT chat_id FROM tg_alarma")}
    if os.environ.get("ALARMA_CHAT_ID", "").strip():
        chats.add(os.environ["ALARMA_CHAT_ID"].strip())
    if not topic and not (token and chats):
        return 0
    n = 0
    for p in _candidatas(ofertas, _num("ALARMA_MINIMO", 0.75)):
        clave = "id|" + p["id"]
        previo = con.execute("SELECT precio FROM alarmas WHERE modelo=?", (clave,)).fetchone()
        if previo and ya_publicado(previo[0], p["precio"]):
            continue
        ok = False
        if topic:
            try:
                _ntfy(p, topic)
                ok = True
            except Exception as e:
                print(f"✗ Alarma ntfy: {e}")
        for chat in sorted(chats) if token else []:
            try:
                _rafaga(p, token, chat, int(_num("ALARMA_RAFAGA", 20)))
                ok = True
            except Exception as e:
                print(f"✗ Alarma Telegram ({chat}): {e}")
        if ok:  # solo se marca como avisada si salió por al menos un camino
            con.execute("INSERT OR REPLACE INTO alarmas VALUES (?,?,?)", (clave, p["precio"], datetime.now(timezone.utc).isoformat()))
            con.commit()
            n += 1
            print(f"  🚨 alarma: {p['nombre'][:60]} · -{round(p['descuento_real'] * 100)}% real · {p['tienda_nombre']}")
        if n >= 3:
            break  # tope por vuelta, por si una tienda carga un catálogo entero mal
    print(f"✓ Alarmas: {n}")
    return n
