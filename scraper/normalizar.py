"""Convierte nombres distintos del mismo perfume en una misma clave para comparar entre tiendas.

"Perfume Hombre 1 Million EDT x 100 ml - Paco Rabanne" y
"1 MILLION Eau de Toilette 100ML" -> "paco rabanne|1 million|edt|100"
"""
import re
import unicodedata

CONCENTRACIONES = [
    (r"\b(extrait|extracto)( de parfum)?\b", "extrait"),
    (r"\b(eau de parfum|edp)\b", "edp"),
    (r"\b(eau de toilette|edt)\b", "edt"),
    (r"\b(eau de cologne|edc|colonia)\b", "edc"),
    (r"\b(parfum|perfume oil)\b", "parfum"),
]
RUIDO = {
    "perfume", "perfumes", "fragancia", "para", "hombre", "mujer", "unisex", "de", "x", "ml", "con",
    "vaporizador", "spray", "vapo", "original", "importado", "el", "la", "men", "women", "pour",
    "homme", "femme", "him", "her", "for", "the", "y", "and", "intense",
}


def _plano(texto):
    texto = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9. ]+", " ", texto.lower())


def mililitros(nombre):
    m = re.search(r"(\d{2,4})\s*(ml|mls|cc)\b", _plano(nombre))
    return int(m.group(1)) if m else None


# Mismo fabricante escrito distinto según la tienda ("Dsquared2" / "DSQUARED")
ALIAS_MARCA = {
    "dsquared2": "dsquared", "dsquared 2": "dsquared", "d squared": "dsquared", "d squared2": "dsquared",
}


def _sin_repetidos(tokens):
    """Algunas tiendas anteponen la línea al nombre ("Red Wood Red Wood EDT"): se deja una sola vez."""
    for k in range(len(tokens) // 2, 0, -1):
        if tokens[:k] == tokens[k:2 * k]:
            return tokens[:k] + tokens[2 * k:]
    return tokens


def clave(nombre, marca):
    n = _plano(nombre)
    m = _plano(marca).strip()
    m = ALIAS_MARCA.get(m, m)
    ml = mililitros(nombre)
    conc = ""
    for patron, valor in CONCENTRACIONES:
        if re.search(patron, n):
            conc = valor
            n = re.sub(patron, " ", n)
            break
    n = re.sub(r"\d{2,4}\s*(ml|mls|cc)\b", " ", n)
    if m:
        n = n.replace(m, " ")
    tokens = _sin_repetidos([t for t in n.split() if t not in RUIDO and t not in m.split()])
    return f"{m}|{' '.join(tokens)}|{conc}|{ml or ''}"


def _buscar(palabra, texto):
    """Busca una palabra/frase en el texto y devuelve el match (o None).
    - termina en "$": palabra completa, con plural opcional ("tablet$" matchea "tablets" pero no "tableta")
    - hasta 4 letras: palabra completa ("top" no matchea "Topper")
    - más largas: alcanza con el comienzo ("femenin" matchea "femenina")"""
    exacta = palabra.strip().endswith("$")
    p = _plano(palabra.strip().rstrip("$")).strip()
    if not p:
        return None
    if exacta:
        patron = r"\b" + re.escape(p) + r"(s|es)?\b"
    else:
        patron = r"\b" + re.escape(p) + (r"\b" if len(p) <= 4 else "")
    return re.search(patron, texto)


def _coincide(palabra, texto):
    return _buscar(palabra, texto) is not None


def subcategoria(prod, subcats):
    """Elige la subcategoría cuya palabra aparece PRIMERO en el nombre (el tipo de producto va al principio:
    "Mochila porta notebook" es una mochila, "Mini PC ... SSD" es una PC). Si el nombre no alcanza,
    se prueba con las categorías de la tienda. Empate: gana la que está primero en la lista."""
    if not subcats:
        return None
    for campo in ("nombre", "categorias"):
        texto = " " + _plano(prod.get(campo, "") or "") + " "
        mejor = None
        for orden, sc in enumerate(subcats):
            for w in sc["palabras"]:
                m = _buscar(w, texto)
                if m and (mejor is None or (m.start(), orden) < mejor[0]):
                    mejor = ((m.start(), orden), sc["id"])
        if mejor:
            return mejor[1]
    return subcats[-1]["id"]


def _esta(termino, texto):
    """Filtros: texto suelto = contiene (como siempre); con "$" al final = palabra completa."""
    if termino.strip().endswith("$"):
        return _buscar(termino, texto) is not None
    return _plano(termino).strip() in texto


def pasa_filtro(prod, filtro):
    # Si la tienda informa su categoría, tiene que ser una de las esperadas (evita "toallitas con perfume")
    cats_tienda = _plano(prod.get("categorias", ""))
    if filtro.get("categoria_tienda") and cats_tienda.strip() and not any(
            _plano(x).strip() in cats_tienda for x in filtro["categoria_tienda"]):
        return False
    texto = _plano(f"{prod.get('nombre', '')} {prod.get('categorias', '')}")
    if any(_esta(x, texto) for x in filtro.get("excluir", [])):
        return False
    if not filtro.get("incluir"):
        return True   # categoría sin lista de "incluir" (ej. supermercado): vale todo lo que no esté excluido
    return any(_esta(x, texto) for x in filtro["incluir"])
