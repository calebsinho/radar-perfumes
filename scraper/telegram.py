"""Avisos de ofertas por Telegram.

Cómo se usa (una sola vez):
  1. En Telegram, hablale a @BotFather → /newbot → te da un TOKEN.
  2. En GitHub: Settings → Secrets and variables → Actions → New secret: TELEGRAM_TOKEN = ese token.
  3. Mandale /start a tu bot. En la próxima actualización (cada 30 min) queda suscripto y empiezan los avisos.

Comandos del bot (se procesan en cada actualización, no al instante):
  /start          suscribirse            /stop       dejar de recibir
  /minimo 40      solo ofertas de 40% OFF real o más (por defecto 30)
  /buscar perfume dior   solo avisar productos que contengan esas palabras (/buscar sin nada = todo)
  /alarma         ráfaga de 20 mensajes cuando sale una promo real de 75%+      /alarmaoff   apagarla
  Botón "Avisame" de la web: abre el bot con /start a<id>_<precio> y queda una alerta de ese producto:
                         se avisa UNA vez cuando baja a ese precio o menos.

Solo avisa PROMOS REALES (precio por debajo de lo que la tienda cobró los últimos 30 días), nunca el mismo
producto dos veces salvo que baje un 10% más. Si no hay TELEGRAM_TOKEN, no hace nada.
"""
import os
import struct
import unicodedata
from datetime import datetime, timezone

import requests

SITIO = os.environ.get("SITIO_URL", "https://calebsinho.github.io/radar-perfumes/")
MINIMO_DEFECTO = 0.30
MAX_POR_VUELTA = 8
# Un producto ya publicado solo se vuelve a mandar si su precio bajó al menos esto desde la última vez (10%).
# Antes era 3% y cualquier movimiento chico de precio hacía que la misma oferta se repitiera.
REPETIR_SI_BAJA = 0.10


def ya_publicado(precio_anterior, precio):
    """True si ya se mandó y no bajó lo suficiente como para volver a avisarlo."""
    return precio_anterior is not None and precio > precio_anterior * (1 - REPETIR_SI_BAJA)

ESQUEMA = """
CREATE TABLE IF NOT EXISTS tg_chats (chat_id INTEGER PRIMARY KEY, activo INTEGER DEFAULT 1,
                                     minimo REAL DEFAULT 0.3, buscar TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS tg_enviados (chat_id INTEGER, modelo TEXT, precio REAL, fecha TEXT,
                                        PRIMARY KEY (chat_id, modelo));
CREATE TABLE IF NOT EXISTS tg_estado (clave TEXT PRIMARY KEY, valor TEXT);
CREATE TABLE IF NOT EXISTS tg_alertas (chat_id INTEGER, h TEXT, objetivo REAL, nombre TEXT, activa INTEGER DEFAULT 1,
                                       creada TEXT, PRIMARY KEY (chat_id, h));
"""

AYUDA = ("📡 <b>Radar de Ofertas</b>\n\nTe aviso cuando aparece una <b>promo real</b> (precio más bajo que lo que la tienda "
         "cobró el último mes, no solo un precio tachado).\n\n"
         "/minimo 40 → solo ofertas de 40% o más (ahora: {minimo}%)\n"
         "/buscar zapatillas nike → solo lo que contenga esas palabras (ahora: {buscar})\n"
         "/buscar → volver a avisar de todo\n/stop → dejar de recibir\n\n"
         "⏱ Reviso cada 30 minutos, así que las respuestas pueden tardar un rato.\n{sitio}")


def _sin_tildes(s):
    return "".join(c for c in unicodedata.normalize("NFD", (s or "").lower()) if unicodedata.category(c) != "Mn")


def modelo_de(p):
    """Misma clave de grupo que usa la web (modeloDe en index.html), para que el link abra la tarjeta justa."""
    partes = (p.get("clave") or "").split("|")
    m, n, c = (partes + ["", "", ""])[:3]
    return f"{p['categoria']}|{m}|{n}|{c}" if m and n else f"{p['categoria']}|id|{p['id']}"


def hid(clave_modelo):
    """Id corto de un modelo (16 hex). Es la MISMA cuenta que hid() en index.html: el botón "Avisame" de la web
    manda este id y el bot lo busca entre los productos actuales. FNV-1a de 32 bits + una segunda pasada."""
    a, b = 0x811C9DC5, (0x01000193 ^ 0x9747B28C) & 0xFFFFFFFF
    datos = clave_modelo.encode("utf-16-le")  # la web recorre unidades UTF-16 (charCodeAt)
    for c in struct.unpack(f"<{len(datos) // 2}H", datos):
        a = ((a ^ c) * 16777619) & 0xFFFFFFFF
        b = ((b ^ c) * 2246822519) & 0xFFFFFFFF
        b ^= b >> 15
    return f"{a:08x}{b:08x}"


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


def _comandos(con, bot, ofertas=()):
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
        if cmd == "/start" and arg.strip().startswith("a") and "_" in arg:
            _crear_alerta(con, bot, chat, arg.strip(), ofertas)
            continue
        if cmd in ("/alarma", "/alarmaoff"):  # ráfaga de mensajes cuando sale una promo real extrema (ver alarma.py)
            con.execute("CREATE TABLE IF NOT EXISTS tg_alarma (chat_id INTEGER PRIMARY KEY)")
            if cmd == "/alarmaoff":
                con.execute("DELETE FROM tg_alarma WHERE chat_id=?", (chat,))
                bot.texto(chat, "Alarma desactivada. /alarma para volver a activarla.")
            elif con.execute("SELECT COUNT(*) FROM tg_alarma WHERE chat_id<>?", (chat,)).fetchone()[0] >= 5:
                bot.texto(chat, "La alarma ya tiene el máximo de personas anotadas.")
            else:
                con.execute("INSERT OR IGNORE INTO tg_alarma VALUES (?)", (chat,))
                bot.texto(chat, "🚨 Alarma activada: cuando aparezca una promo real de 75% o más te mando 20 mensajes seguidos "
                                "para que el celular vibre. /alarmaoff para apagarla.")
            continue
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


def _crear_alerta(con, bot, chat, payload, ofertas):
    """/start a<id16>_<precio>: llega desde el botón "Avisame" de un producto en la web."""
    try:
        h, _, precio = payload[1:].partition("_")
        objetivo = float(int(precio))
        assert len(h) == 16 and objetivo > 0
    except (ValueError, AssertionError):
        bot.texto(chat, "Ese link de alerta no es válido. Probá de nuevo desde el botón 🔔 Avisame de la web.")
        return
    mejor = _mejores_por_hash(ofertas).get(h)
    if not mejor:
        bot.texto(chat, "No encontré ese producto en la última actualización. Abrilo de nuevo en la web y apretá 🔔 Avisame.")
        return
    # quien solo pide una alerta no queda suscripto a las promos generales (activo=0 si el chat es nuevo)
    con.execute("INSERT OR IGNORE INTO tg_chats (chat_id, activo, minimo) VALUES (?, 0, ?)", (chat, MINIMO_DEFECTO))
    con.execute("INSERT OR REPLACE INTO tg_alertas VALUES (?,?,?,?,1,?)",
                (chat, h, objetivo, mejor["nombre"], datetime.now(timezone.utc).isoformat()))
    pesos = lambda n: "$" + f"{round(n):,}".replace(",", ".")
    hoy = ("Ya está a ese precio o menos: te lo mando en la próxima revisión."
           if mejor["precio"] <= objetivo else f"Hoy está {pesos(mejor['precio'])}.")
    bot.texto(chat, f"🔔 Listo. Te aviso una vez cuando <b>{_esc(mejor['nombre'])}</b> baje a "
                    f"<b>{pesos(objetivo)}</b> o menos.\n{hoy}\n\n(Reviso cada 30 minutos. Para recibir también las promos "
                    f"reales del día mandá /start.)")


def _mejores_por_hash(ofertas):
    """El producto más barato de cada modelo (cualquier tienda), indexado por su id corto."""
    mejores = {}
    for p in ofertas:
        h = hid(modelo_de(p))
        if h not in mejores or p["precio"] < mejores[h]["precio"]:
            mejores[h] = p
    return mejores


def _revisar_alertas(con, bot, ofertas):
    """Manda las alertas cuyo precio objetivo ya se alcanzó (una sola vez cada una)."""
    mejores, n = None, 0
    for chat, h, objetivo in con.execute("SELECT chat_id, h, objetivo FROM tg_alertas WHERE activa=1").fetchall():
        mejores = mejores or _mejores_por_hash(ofertas)
        p = mejores.get(h)
        if not p or p["precio"] > objetivo:
            continue
        try:
            bot.texto(chat, "🔔 <b>Bajó al precio que pediste</b>")
            bot.oferta(chat, p)
        except Exception as e:
            print(f"✗ Telegram (alerta, chat {chat}): {e}")
            if "blocked" in str(e) or "not found" in str(e):
                con.execute("UPDATE tg_alertas SET activa=0 WHERE chat_id=?", (chat,))
            continue
        con.execute("UPDATE tg_alertas SET activa=0 WHERE chat_id=? AND h=?", (chat, h))
        n += 1
    return n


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
        _comandos(con, bot, ofertas)
    except Exception as e:
        print(f"✗ Telegram (comandos): {e}")
        return 0
    try:
        enviados += _revisar_alertas(con, bot, ofertas)
    except Exception as e:
        print(f"✗ Telegram (alertas): {e}")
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
            if ya and ya_publicado(ya[0], p["precio"]):
                continue  # ya se lo mandé y no bajó (al menos 10%) desde entonces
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
