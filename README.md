# Radar de Ofertas 🇦🇷

Compara precios entre tiendas argentinas y muestra las mejores promos,
distinguiendo **descuentos reales** de **precios tachados inflados**.

🌐 **calebsinho.github.io/radar-perfumes**

## Categorías

| Categoría | Subcategorías | Tiendas |
|---|---|---|
| 🌸 Perfumes | Mujer, Hombre, Unisex | Farmacity, Simplicity, Juleriaque, Rouge, Beauty24, Pigmento |
| 💄 Maquillaje y skincare | Rostro, Ojos, Labios, Skincare, Protector solar, Uñas | las mismas perfumerías |
| 📱 Tecnología | (todo junto) | Naldo, OnCity, Carrefour, Megatone*, Cetrogar*, Musimundo* |
| 🏠 Electrodomésticos | — | las mismas de tecnología |
| 👟 Ropa y zapatillas | Zapatillas, Remeras, Buzos y camperas, Pantalones, Shorts, Medias, Accesorios | Grid, Sporting, Dexter*, Moov*, Stock Center*, Solo Deportes*, Open Sports*, Digital Sport*, Nike*, Kevingston*, Rapsodia* |

\* sin verificar: si la tienda no responde, se saltea sola. En el log de cada corrida (pestaña Actions) se ve cuántos productos trajo cada una.

## Cómo se configura

- `config/tiendas.json`: lista de tiendas y su plataforma.
- `config/categorias.json`: qué buscar en cada categoría, en qué tiendas, filtros y subcategorías.

**Sumar una tienda**: si `https://TIENDA/api/catalog_system/pub/products/search?ft=algo` devuelve JSON es VTEX;
agregala a `tiendas.json` y poné su `id` en las categorías que correspondan.

**Sumar una categoría**: copiá un bloque de `categorias.json` y cambiá términos, filtros y tiendas.

## Correrlo en tu PC

```bash
pip install -r requirements.txt
python -m scraper.main --tienda grid          # probar una tienda
python -m scraper.main --categoria ropa       # una categoría
python -m scraper.main                        # todo
python -m http.server 8000 -d web             # abrir http://localhost:8000
python tests/test_pipeline.py                 # tests
```

## Cómo detecta las promos reales

- **Descuento**: precio actual vs. precio tachado de la tienda.
- **Descuento real**: precio actual vs. lo que la tienda cobró normalmente en los últimos 30 días.
- **Alertas**: más de 70% OFF, precio tachado más alto que cualquier precio real cobrado,
  o un precio menor al 35% de lo que cobran otras tiendas.

El historial se guarda en `data/precios.db` (SQLite) y se conserva entre corridas con la caché de GitHub Actions.
