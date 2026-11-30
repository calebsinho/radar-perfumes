"""Ayudas comunes para tiendas que se leen desde el HTML."""
import re


def pesos(txt):
    """'$1.429.999' -> 1429999.0 ; '$181806.82' -> 181806.82"""
    t = re.sub(r"[^\d,.]", "", txt or "")
    if not t:
        return None
    if re.search(r"[.,]\d{2}$", t) and not re.search(r"\.\d{3}$", t):   # decimales al final
        t, dec = t[:-3], t[-2:]
        return float(re.sub(r"[.,]", "", t) + "." + dec)
    return float(re.sub(r"[.,]", "", t))


def lista_real(precio, lista, tienda):
    """Muchas tiendas de tecnología muestran SIEMPRE el precio de lista (tarjeta) tachado contra el de transferencia,
    que no es una oferta. Con "descuento_fijo" en la tienda, ese tachado se ignora."""
    if not lista or lista <= precio:
        return precio
    fijo = tienda.get("descuento_fijo", 0)
    if fijo and 1 - precio / lista <= fijo + 0.02:
        return precio
    return lista
