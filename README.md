# Radar de Perfumes 🇦🇷

Compara precios de perfumes entre tiendas argentinas y muestra las mejores promos,
distinguiendo **descuentos reales** de **precios tachados inflados**.

## Tiendas incluidas

| Tienda | Plataforma | Estado |
|---|---|---|
| Farmacity | VTEX | ✅ activa |
| Simplicity | VTEX | ✅ activa |
| Juleriaque | VTEX | ✅ activa |
| Rouge | VTEX | ✅ activa |
| Beauty24 | VTEX | ✅ activa |
| Pigmento | VTEX | ✅ activa |
| Mercado Libre | API oficial | ⏸ necesita `ML_TOKEN` |
| Cualquier Shopify | `/products.json` | plantilla lista |
| Cualquier Tiendanube | sitemap + página | experimental |

## Correrlo en tu PC

```bash
pip install -r requirements.txt
python -m scraper.main --solo rouge   # probar una tienda (rápido)
python -m scraper.main                # todas (tarda unos minutos)
python -m http.server 8000 -d web     # abrir http://localhost:8000
```

## Sumar una tienda

1. Fijate la plataforma: si `https://TIENDA/api/catalog_system/pub/products/search?ft=perfume`
   devuelve JSON → es **VTEX**. Si `https://TIENDA/products.json` devuelve JSON → es **Shopify**.
   Si en el código fuente aparece `tiendanube` o `nuvemshop` → es **Tiendanube**.
2. Agregá una línea en `config/tiendas.json`.

## Cambiar de categoría (ropa, tecnología…)

Copiá `config/tiendas.json` como `config/tecnologia.json`, cambiá `filtro` y los `terminos`
de búsqueda de cada tienda, y corré `python -m scraper.main --config config/tecnologia.json`.

## Cómo detecta las promos reales

- **Descuento**: precio actual vs. precio tachado de la tienda.
- **Descuento real**: precio actual vs. lo que la tienda cobró normalmente en los últimos 30 días
  (necesita al menos 3 días de historial; por eso al principio dice "Sin historial aún").
- **Alertas**: más de 70% OFF, precio tachado más alto que cualquier precio real cobrado,
  o un precio menor al 35% de lo que cobran otras tiendas.

## Publicarlo gratis con actualización automática

1. Subí la carpeta a un repo de GitHub.
2. Settings → Pages → Source: **GitHub Actions**.
3. Actions → "Actualizar ofertas" → **Run workflow**. Después corre solo cada 6 horas.

## Tests

```bash
python tests/test_pipeline.py
```

> Respetá a las tiendas: el scraper espera entre pedidos y corre cada 6 horas. Si alguna te bloquea,
> desactivala en el config.
