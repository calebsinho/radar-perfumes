"""Avisos de ofertas por Telegram.

Cómo se usa (una sola vez):
  1. En Telegram, hablale a @BotFather → /newbot → te da un TOKEN.
  2. En GitHub: Settings → Secrets and variables → Actions → New secret: TELEGRAM_TOKEN = ese token.
  3. Mandale /start a tu bot. En la próxima actualización (cada 2 h) queda suscripto y empiezan los avisos.

Comandos del bot (se procesan en cada actualización, no al instante):
  /start          suscribirse            /stop       dejar de recibir
  /minimo 40      solo ofertas de 40% OFF real o más (por defecto 30)
  /buscar perfume dior   solo avisar productos que contengan esas palabras (/buscar sin nada = todo)

Solo avisa PROMOS REALES (precio por debajo de lo que la tienda cobró los últimos 30 días), nunca el mismo
producto dos veces salvo que baje todavía más. Si no hay TELEGRAM_TOKEN, no hace nada.
"""
import os
import unicodedata
from datetime import datetime, timezone

import requests

SITIO = os.environ.get("SITIO_URL", "https://calebsinho.github.io/radar-perfumes/")
MINIMO_DEFECTO = 0.30
MAX_POR_VUELTA = 8

ESQUEMA = """
CREATE TABLE IF NOT EXISTS tg_chats (chat_id INTEGER PRIMARY KEY, activo INTEGER DEFAULT 1,
                                     minimo REAL DEFAULT 0.3, buscar TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS tg_enviados (chat_id INTEGER, modelo TEXT, precio REAL, fecha TEXT,
                                        PRIMARY KEY (chat_id, modelo));
CREATE TABLE IF NOT EXISTS tg_estado (clave TEXT PRIMARY KEY, valor TEXT);
"""

AYUDA = ("📡 <b>Radar de Ofertas</b>\n\nTe aviso cuando aparece una <b>promo real</b> (precio más bajo que lo que la tienda "
         "cobró el último mes, no solo un precio tachado).\n\n"
         "/minimo 40 → solo ofertas de 40% o más (ahora: {minimo}%)\n"
         "/buscar zapatillas nike → solo lo que contenga esas palabras (ahora: {buscar})\n"
         "/buscar → volver a avisar de todo\n/stop → dejar de recibir\n\n"
         "⏱ Reviso cada 2 horas, así que las respuestas pueden tardar un rato.\n{sitio}")


def _sin_tildes(s):
    return "".join(c for c in unicodedata.normalize("NFD", (s or "").lower()) if unicodedata.category(c) != "Mn")


def modelo_de(p):
    """Misma clave de grupo que usa la web (modeloDe en index.html), para que el link abra la tarjeta justa."""
    partes = (p.get("clave") or "").split("|")
    m, n, c = (partes + ["", "", ""])[:3]
    return f"{p['categoria']}|{m}|{n}|{c}" if m and n else f"{p['categoria']}|id|{p['id']}"


def link(p):
    from urllib.parse import quote
    return f"{SITIO}#{p['categoria']}/{quote(modelo_de(p), safe='')}"


class Bot:
    def __init__(self, token):
        self.url = f"https://api.telegram.org/bot{token}/"

    def api(self, metodo, **datos):
        r = requests.post(self.url + metodo, json=datos, timeout=20)
        j = r.json()
        if not j.get("ok"):
            raise RuntimeError(f"{metodo}: {j.get('description', r.status_code)}")
        return j["result"]

    def texto(self, chat, txt):
        return self.api("sendMessage", chat_id=chat, text=txt, parse_mode="HTML", disable_web_page_preview=True)

    def oferta(self, chat, p):
        pesos = lambda n: "$" + f"{round(n):,}".replace(",", ".")
        real = round((p.get("descuento_real") or 0) * 100)
        txt = (f"🔥 <b>-{real}% real</b>  ·  {_esc(p['tienda_nombre'])}\n"
               f"<b>{_esc(p['nombre'])}</b>\n"
               f"💰 <b>{pesos(p['precio'])}</b>"
               + (f"  <s>{pesos(p['precio_lista'])}</s>" if p["precio_lista"] > p["precio"] else "")
               + (f"\n📉 Mínimo en 30 días" if p.get("minimo_historico") else "")
               + f"\n\n<a href=\"{_esc(p['url'])}\">Comprar en {_esc(p['tienda_nombre'])}</a>  ·  "
                 f"<a href=\"{_esc(link(p))}\">Ver historial</a>")
        if p.get("imagen"):
            try:
                return self.api("sendPhoto", chat_id=chat, photo=p["imagen"], caption=txt, parse_mode="HTML")
            except Exception:
                pass  # imagen que Telegram no puede bajar: va solo el texto
        return self.texto(chat, txt)


def _esc(s):
    return str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _comandos(con, bot):
    """Lee los mensajes que le mandaron al bot desde la última vez y actualiza los suscriptores."""
    fila = con.execute("SELECT valor FROM tg_estado WHERE clave='offset'").fetchone()
    offset = int(fila[0]) if fila else 0
    for u in bot.api("getUpdates", offset=offset, timeout=0, allowed_updates=["message"]):
        offset = max(offset, u["update_id"] + 1)
        msg = u.get("message") or {}
        chat, txt = (msg.get("chat") or {}).get("id"), (msg.get("text") or "").strip()
        if not chat or not txt.startswith("/"):
            continue
        cmd, _, arg = txt.partition(" ")
        cmd = cmd.split("@")[0].lower()
        con.execute("INSERT OR IGNORE INTO tg_chats (chat_id, minimo) VALUES (?, ?)", (chat, MINIMO_DEFECTO))
        if cmd == "/stop":
            con.execute("UPDATE tg_chats SET activo=0 WHERE chat_id=?", (chat,))
            bot.texto(chat, "Listo, no te mando más avisos. /start para volver.")
            continue
        con.execute("UPDATE tg_chats SET activo=1 WHERE chat_id=?", (chat,))
        if cmd == "/minimo":
            try:
                v = min(90, max(5, float(arg.replace("%", "").strip())))
                con.execute("UPDATE tg_chats SET minimo=? WHERE chat_id=?", (v / 100, chat))
            except ValueError:
                bot.texto(chat, "Usalo así: /minimo 40")
                continue
        elif cmd == "/buscar":
            con.execute("UPDATE tg_chats SET buscar=? WHERE chat_id=?", (_sin_tildes(arg).strip(), chat))
        c = con.execute("SELECT minimo, buscar FROM tg_chats WHERE chat_id=?", (chat,)).fetchone()
        bot.texto(chat, AYUDA.format(minimo=round(c[0] * 100), buscar=_esc(c[1]) or "todo", sitio=SITIO))
    con.execute("INSERT OR REPLACE INTO tg_estado VALUES ('offset', ?)", (str(offset),))
    con.commit()


def _candidatas(ofertas):
    """Una sola por modelo (la más barata) y solo promos reales sin alertas."""
    mejores = {}
    for p in ofertas:
        if p.get("alertas") or not p.get("descuento_real"):
            continue
        k = modelo_de(p)
        if k not in mejores or p["precio"] < mejores[k]["precio"]:
            mejores[k] = p
    return sorted(mejores.values(), key=lambda p: -p["descuento_real"])


def avisar(con, ofertas, token=None):
    token = token or os.environ.get("TELEGRAM_TOKEN") or os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        return 0
    con.executescript(ESQUEMA)
    bot, enviados = Bot(token), 0
    try:  # canal público (TELEGRAM_CHAT_ID); si falla no afecta a los suscriptores
        from . import canal
        enviados += canal.publicar(con, bot, ofertas)
    except Exception as e:
        print(f"✗ Telegram (canal): {e}")
    try:
        _comandos(con, bot)
    except Exception as e:
        print(f"✗ Telegram (comandos): {e}")
        return 0
    candidatas = _candidatas(ofertas)
    for chat, minimo, buscar in con.execute("SELECT chat_id, minimo, buscar FROM tg_chats WHERE activo=1").fetchall():
        palabras = (buscar or "").split()
        n = 0
        for p in candidatas:
            if n >= MAX_POR_VUELTA:
                break
            if p["descuento_real"] < minimo:
                break  # están ordenadas: las que siguen tienen menos descuento
            texto = _sin_tildes(f"{p['nombre']} {p['marca']} {p.get('subcategoria', '')} {p['categoria']}")
            if palabras and not all(w in texto for w in palabras):
                continue
            k = modelo_de(p)
            ya = con.execute("SELECT precio, fecha FROM tg_enviados WHERE chat_id=? AND modelo=?", (chat, k)).fetchone()
            if ya and p["precio"] >= ya[0] * 0.97:
                continue  # ya se lo mandé y no bajó (al menos 3%) desde entonces
            try:
                bot.oferta(chat, p)
            except Exception as e:
                print(f"✗ Telegram (chat {chat}): {e}")
                if "blocked" in str(e) or "not found" in str(e):
                    con.execute("UPDATE tg_chats SET activo=0 WHERE chat_id=?", (chat,))
                break
            con.execute("INSERT OR REPLACE INTO tg_enviados VALUES (?,?,?,?)",
                        (chat, k, p["precio"], datetime.now(timezone.utc).isoformat()))
            n += 1
        enviados += n
    con.commit()
    print(f"✓ Telegram: {enviados} avisos")
    return enviados
