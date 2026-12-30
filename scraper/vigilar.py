"""Vigilados: productos puntuales que querés que te avisen a lo loco apenas aparezcan en una tienda.

Se definen en config/vigilar.json (lista de {nombre, tienda, contiene:[palabras], rafaga}). Un producto coincide si es de
esa tienda y su nombre contiene TODAS las palabras (sin importar mayúsculas, espacios ni guiones). Aparece = está en el
listado de la tienda; no hace falta que tenga descuento.

Avisa con ntfy (NTFY_TOPIC) y con una ráfaga de Telegram (la `rafaga` del vigilado, ej. 40 mensajes) a quienes
mandaron /alarma al bot y a ALARMA_CHAT_ID, sin importar el precio. Avisa una vez por aparición (tabla `vigilados`): si el
producto sigue publicado no repite, pero si desaparece de la tienda y se vuelve a publicar, avisa de nuevo.
"""
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

from .alarma import _pesos
from .telegram import _esc, link

ARCHIVO = Path(__file__).resolve().parent.parent / "config" / "vigilar.json"


def _n(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def _tienda(p):
    if p.get("tienda"):
        return p["tienda"]
    partes = p["id"].split(":")
    return partes[0] if len(partes) == 2 else (partes[1] if len(partes) > 2 else "")


def coincide(p, v):
    if _tienda(p) != v["tienda"]:
        return False
    nombre = _n(p["nombre"])
    return all(_n(w) in nombre for w in v["contiene"])


def _enviar(token, chat, txt, preview=False):
    api = f"https://api.telegram.org/bot{token}/sendMessage"
    for _ in range(3):
        r = requests.post(api, json={"chat_id": chat, "text": txt, "parse_mode": "HTML",
                                     "disable_web_page_preview": not preview}, timeout=20)
        if r.status_code == 429:  # Telegram pide esperar
            time.sleep(float(r.json().get("parameters", {}).get("retry_after", 3)) + 1)
            continue
        r.raise_for_status()
        return
    raise RuntimeError("Telegram 429 repetido")


def _rafaga(p, v, token, chat, n):
    primero = (f"🚨🚨 <b>¡APARECIÓ!</b> {_esc(v['nombre'])}\n<b>{_esc(p['nombre'])}</b>\n"
               f"💰 <b>{_pesos(p['precio'])}</b>"
               + (f" <s>{_pesos(p['precio_lista'])}</s>" if p.get("precio_lista", 0) > p["precio"] else "")
               + f" · {_esc(p['tienda_nombre'])}\n\n🏬 <a href=\"{_esc(p['url'])}\">Ir directo a la tienda</a>"
               f"\n👉 <a href=\"{_esc(link(p))}\">Ver en Radar</a>")
    for i in range(n):
        _enviar(token, chat, primero if i == 0 else f"🚨 {i + 1}/{n} · APARECIÓ: {_esc(v['nombre'][:60])} · {_pesos(p['precio'])}",
                preview=(i == 0))
        time.sleep(1.1)


def _ntfy(p, v, topic):
    r = requests.post("https://ntfy.sh/", timeout=20, json={
        "topic": topic, "title": f"🚨 APARECIÓ · {p['tienda_nombre']}",
        "message": f"{p['nombre']}\n{_pesos(p['precio'])}", "priority": 5, "tags": ["rotating_light"], "click": p["url"]})
    r.raise_for_status()


def avisar(con, ofertas, archivo=ARCHIVO):
    try:
        vigilados = json.loads(Path(archivo).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    token = os.environ.get("TELEGRAM_BOT_TOKEN") or os.environ.get("TELEGRAM_TOKEN") or ""
    con.execute("CREATE TABLE IF NOT EXISTS vigilados (id TEXT PRIMARY KEY, precio REAL, fecha TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS tg_alarma (chat_id INTEGER PRIMARY KEY)")
    chats = {str(r[0]) for r in con.execute("SELECT chat_id FROM tg_alarma")}
    if os.environ.get("ALARMA_CHAT_ID", "").strip():
        chats.add(os.environ["ALARMA_CHAT_ID"].strip())
    n = 0
    # Los que ya no están publicados se olvidan (solo si esa tienda sí se leyó esta vuelta), así que si vuelven, suena de nuevo.
    tiendas_leidas = {_tienda(p) for p in ofertas}
    ahora = {p["id"] for v in vigilados for p in ofertas if coincide(p, v)}
    for (pid,) in con.execute("SELECT id FROM vigilados").fetchall():
        if pid not in ahora and (pid.split(":")[0] if pid.count(":") == 1 else pid.split(":")[1]) in tiendas_leidas:
            con.execute("DELETE FROM vigilados WHERE id=?", (pid,))
    con.commit()
    for v in vigilados:
        for p in ofertas:
            if not coincide(p, v):
                continue
            if con.execute("SELECT 1 FROM vigilados WHERE id=?", (p["id"],)).fetchone():
                continue  # sigue publicado: ya se avisó
            ok = False
            if topic:
                try:
                    _ntfy(p, v, topic)
                    ok = True
                except Exception as e:
                    print(f"✗ Vigilado ntfy: {e}")
            for chat in sorted(chats) if token else []:
                try:
                    _rafaga(p, v, token, chat, int(v.get("rafaga", 40)))
                    ok = True
                except Exception as e:
                    print(f"✗ Vigilado Telegram ({chat}): {e}")
            if ok:
                con.execute("INSERT OR REPLACE INTO vigilados VALUES (?,?,?)",
                            (p["id"], p["precio"], datetime.now(timezone.utc).isoformat()))
                con.commit()
                n += 1
                print(f"  👀 vigilado apareció: {p['nombre'][:70]} · {_pesos(p['precio'])} · {p['tienda_nombre']}")
    print(f"✓ Vigilados: {n}")
    return n
