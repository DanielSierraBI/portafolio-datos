# Dashboard comercial · Ventas retail

![Portada](img/portada.png)

**Demo en vivo:** https://danielsierrabi.github.io/portafolio-datos/dashboards/ventas.html
**Stack:** Python (pandas) · modelo estrella · Chart.js · listo para Power BI
**Datos:** sintéticos, generados por `pipeline/generar_datos.py`

## 1. El problema
El área comercial necesitaba saber qué tiendas, productos, vendedores y canales cumplen la meta y dónde se pierde margen por descuentos.

## 2. Los datos
Fuentes crudas en `data/raw/ventas/`:
- `metas.csv`
- `productos.csv`
- `ventas_pos.csv`

## 3. Limpieza aplicada (última corrida)
| Tabla | Regla | Filas | % |
|---|---|---:|---:|
| fact_ventas | Duplicados eliminados | 2,157 | 0.99 % |
| fact_ventas | Fechas en formato no estándar · fecha | 17,216 | 7.98 % |
| fact_ventas | Texto normalizado · canal | 12,822 | 5.94 % |
| fact_ventas | Números en texto convertidos · precio_unitario | 2,155 | 1.00 % |
| fact_ventas | Cantidades negativas o cero (devoluciones mal registradas) | 631 | 0.29 % |

## 4. Modelo de datos
Tablas generadas en `data/processed/ventas/` (cargables en Power BI o SQL Server):
- `dim_producto.csv`
- `dim_tienda.csv`
- `dim_vendedor.csv`
- `fact_metas.csv`
- `fact_ventas.csv`

## 5. Indicadores principales
Definidos en `pipeline/indicadores.py` → función `ind_ventas()`. Valores 2026 de la última corrida:

| KPI | Valor |
|---|---:|
| Ventas netas | 5,764,620.83 |
| Cumplimiento de meta | 105.92 |
| Ticket promedio | 54.79 |
| Margen bruto | 50.95 |
| Unidades vendidas | 175,448.0 |

## 6. Cómo ejecutarlo
```bash
pip install -r requirements.txt
python run_pipeline.py -p ventas
```

## 7. Siguiente paso
- [ ] Replicar el dashboard en Power BI con las tablas de `data/processed/ventas/` y guardar el `.pbix` en `powerbi/`
