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


def _coincide(palabra, texto):
    """Palabras cortas (<=4 letras) tienen que ser palabra completa ("top" no matchea "Topper");
    las largas alcanzan con el comienzo ("femenin" matchea "femenina")."""
    p = _plano(palabra).strip()
    if not p:
        return False
    fin = r"\b" if len(p) <= 4 else ""
    return re.search(r"\b" + re.escape(p) + fin, texto) is not None


def subcategoria(prod, subcats):
    if not subcats:
        return None
    texto = " " + _plano(f"{prod.get('nombre', '')} {prod.get('categorias', '')}") + " "
    for sc in subcats:
        if not sc["palabras"] or any(_coincide(w, texto) for w in sc["palabras"]):
            return sc["id"]
    return subcats[-1]["id"]


def pasa_filtro(prod, filtro):
    # Si la tienda informa su categoría, tiene que ser una de las esperadas (evita "toallitas con perfume")
    cats_tienda = _plano(prod.get("categorias", ""))
    if filtro.get("categoria_tienda") and cats_tienda.strip() and not any(
            _plano(x).strip() in cats_tienda for x in filtro["categoria_tienda"]):
        return False
    texto = _plano(f"{prod.get('nombre', '')} {prod.get('categorias', '')}")
    if any(_plano(x).strip() in texto for x in filtro.get("excluir", [])):
        return False
    if not filtro.get("incluir"):
        return True   # categoría sin lista de "incluir" (ej. supermercado): vale todo lo que no esté excluido
    return any(_plano(x).strip() in texto for x in filtro["incluir"])
