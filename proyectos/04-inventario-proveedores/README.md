# Inventario, compras y proveedores

![Portada](img/portada.png)

**Demo en vivo:** https://danielsierrabi.github.io/portafolio-datos/dashboards/inventario.html
**Stack:** Python (pandas) · modelo estrella · Chart.js · listo para Power BI
**Datos:** sintéticos, generados por `pipeline/generar_datos.py`

## 1. El problema
Los movimientos llegaban en un Excel por bodega y por mes, con encabezados distintos. Sin consolidarlos no se veía la rotación, el stock crítico ni qué proveedor entrega tarde o cobra más caro.

## 2. Los datos
Fuentes crudas en `data/raw/inventario/`:
- `materiales.csv`
- `ordenes_compra.csv`
- `stock_inicial_2025.csv`
- `movimientos/*.xlsx` — 69 archivos Excel (uno por bodega y mes)

## 3. Limpieza aplicada (última corrida)
| Tabla | Regla | Filas | % |
|---|---|---:|---:|
| fact_movimientos | Archivos Excel consolidados (69) | 69 | 100.00 % |
| fact_movimientos | Texto normalizado · codigo | 219 | 2.91 % |
| fact_movimientos | Texto normalizado · tipo | 261 | 3.47 % |
| fact_ordenes_compra | Duplicados eliminados | 17 | 0.97 % |
| fact_ordenes_compra | Fechas en formato no estándar · fecha_oc | 266 | 15.33 % |
| fact_ordenes_compra | Texto normalizado · proveedor | 99 | 5.71 % |

## 4. Modelo de datos
Tablas generadas en `data/processed/inventario/` (cargables en Power BI o SQL Server):
- `dim_material.csv`
- `dim_proveedor.csv`
- `fact_movimientos.csv`
- `fact_ordenes_compra.csv`
- `fact_stock.csv`

## 5. Indicadores principales
Definidos en `pipeline/indicadores.py` → función `ind_inventario()`. Valores 2026 de la última corrida:

| KPI | Valor |
|---|---:|
| Compras recibidas | 3,289,969.5 |
| Valor del inventario actual | 1,031,413.54 |
| Rotación anual | 2.61 |
| Días de inventario | 139.65 |
| Entregas a tiempo de proveedores | 71.57 |
| Materiales bajo mínimo | 9.0 |

## 6. Cómo ejecutarlo
```bash
pip install -r requirements.txt
python run_pipeline.py -p inventario
```

## 7. Siguiente paso
- [ ] Replicar el dashboard en Power BI con las tablas de `data/processed/inventario/` y guardar el `.pbix` en `powerbi/`
