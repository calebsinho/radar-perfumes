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


def clave(nombre, marca):
    n = _plano(nombre)
    m = _plano(marca).strip()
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
    tokens = [t for t in n.split() if t not in RUIDO and t not in m.split()]
    return f"{m}|{' '.join(tokens)}|{conc}|{ml or ''}"


def es_perfume(prod, filtro):
    texto = _plano(f"{prod.get('nombre', '')} {prod.get('categorias', '')}")
    if any(_plano(x).strip() in texto for x in filtro.get("excluir", [])):
        return False
    return any(_plano(x).strip() in texto for x in filtro.get("incluir", []))
