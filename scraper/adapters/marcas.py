"""Cuando la tienda no informa la marca, se busca una conocida dentro del nombre."""
import re

MARCAS = [
    "adidas originals", "adidas", "nike sportswear", "nike", "jordan", "puma", "topper", "reebok", "fila", "new balance",
    "asics", "converse", "vans", "under armour", "le coq sportif", "kappa", "umbro", "diadora", "saucony", "mizuno",
    "hoka", "on running", "salomon", "the north face", "columbia", "montagne", "lotto", "atomik", "john foos",
    "skechers", "crocs", "havaianas", "everlast", "olympikus", "penalty", "athix", "gola", "kevingston", "levi's",
    "champion", "dc shoes", "quiksilver", "billabong", "rip curl", "joma", "head", "wilson", "babolat",
    # tecnología
    "asus", "lenovo", "hp", "dell", "acer", "msi", "gigabyte", "samsung", "lg", "xiaomi", "motorola", "apple", "logitech",
    "redragon", "hyperx", "razer", "corsair", "kingston", "western digital", "seagate", "crucial", "adata", "xpg",
    "cooler master", "thermaltake", "nzxt", "aerocool", "sentey", "noga", "genius", "philips", "aoc", "viewsonic",
    "benq", "sony", "jbl", "steelseries", "glorious", "trust", "tp-link", "intel", "amd", "nvidia", "zotac", "palit",
    "pny", "evga", "sapphire", "powercolor", "asrock", "lexar", "patriot", "team group", "deepcool", "lian li",
    "fantech", "havit", "epson", "brother", "canon", "kanji", "noblex", "tcl", "bgh", "philco", "hisense",
]
_RE = [(m, re.compile(r"\b" + re.escape(m) + r"\b", re.I)) for m in MARCAS]


def adivinar_marca(nombre):
    for m, rx in _RE:
        if rx.search(nombre or ""):
            return (m.upper() if len(m) <= 3 else m.title()) if m.islower() else m   # LG, HP, MSI
    return ""
