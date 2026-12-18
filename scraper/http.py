import threading
import time

import requests

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept-Language": "es-AR,es;q=0.9",
    "Accept": "application/json, text/html;q=0.9, */*;q=0.8",
}

_local = threading.local()  # una sesión por hilo (cada tienda corre en su propio hilo)


def pedidos():
    """Cuántos pedidos hizo este hilo (para el diagnóstico de tiempos)."""
    return getattr(_local, "n", 0)


def _session():
    if not hasattr(_local, "s"):
        _local.s = requests.Session()
        _local.s.headers.update(HEADERS)
    return _local.s


def get(url, params=None, headers=None, reintentos=3, pausa=0.6):
    """GET con reintentos y una pausa entre pedidos para no saturar a las tiendas."""
    for intento in range(reintentos):
        _local.n = getattr(_local, "n", 0) + 1
        try:
            r = _session().get(url, params=params, headers=headers, timeout=25)
            time.sleep(pausa)
            if r.status_code in (200, 206):
                return r
            if r.status_code in (429, 500, 502, 503):
                time.sleep(5 * (intento + 1))
                continue
            return r
        except requests.RequestException:
            time.sleep(3 * (intento + 1))
    return None
