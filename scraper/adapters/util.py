"""Ayudas comunes para tiendas que se leen desde el HTML."""
import re


def pesos(txt):
    """'$1.429.999' -> 1429999.0 ; '$181806.82' -> 181806.82 ; '$106237.5' -> 106237.5 ; '$1.299,90' -> 1299.9"""
    t = re.sub(r"[^\d,.]", "", txt or "").strip(".,")
    if not t:
        return None
    m = re.search(r"[.,](\d{1,2})$", t)          # 1 o 2 dígitos después del último separador = decimales
    if m:
        entero = re.sub(r"[.,]", "", t[:m.start()])
        return float(f"{entero or 0}.{m.group(1)}")
    return float(re.sub(r"[.,]", "", t))          # si no, los puntos/comas son de miles


def lista_real(precio, lista, tienda):
    """Muchas tiendas de tecnología muestran SIEMPRE el precio de lista (tarjeta) tachado contra el de transferencia,
    que no es una oferta. Con "descuento_fijo" en la tienda, ese tachado se ignora."""
    if not lista or lista <= precio:
        return precio
    fijo = tienda.get("descuento_fijo", 0)
    if fijo and 1 - precio / lista <= fijo + 0.02:
        return precio
    return lista
