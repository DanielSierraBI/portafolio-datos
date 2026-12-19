# Gestión anual · Comparativo 2025 vs 2026

![Portada](img/portada.png)

**Demo en vivo:** https://danielsierrabi.github.io/portafolio-datos/dashboards/gerencial.html
**Stack:** Python (pandas) · modelo estrella · Chart.js · listo para Power BI
**Datos:** sintéticos, generados por `pipeline/generar_datos.py`

## 1. El problema
La gerencia necesitaba ver la gestión del año y compararla con el periodo anterior sin juntar varios reportes por separado: cuánto se compró por rubro y zona, a qué proveedores y si se está dentro del plan.

## 2. Los datos
Fuentes crudas en `data/raw/gerencial/`:
- `pedidos.csv`
- `plan_compras.csv`

## 3. Limpieza aplicada (última corrida)
| Tabla | Regla | Filas | % |
|---|---|---:|---:|
| fact_pedidos | Duplicados eliminados | 135 | 1.96 % |
| fact_pedidos | Fechas en formato no estándar · fecha_pedido | 1,042 | 15.47 % |
| fact_pedidos | Texto normalizado · zona | 560 | 8.31 % |
| fact_pedidos | Texto normalizado · rubro | 505 | 7.50 % |
| fact_pedidos | Números en texto convertidos · monto_usd | 325 | 4.82 % |
| fact_pedidos | Nulos imputados (Sin zona) · zona | 75 | 1.11 % |
| fact_pedidos | Nulos imputados (Sin proveedor) · proveedor | 85 | 1.26 % |
| fact_pedidos | Pedidos anulados excluidos | 322 | 4.78 % |

## 4. Modelo de datos
Tablas generadas en `data/processed/gerencial/` (cargables en Power BI o SQL Server):
- `dim_rubro.csv`
- `dim_zona.csv`
- `fact_pedidos.csv`
- `fact_plan.csv`

## 5. Indicadores principales
Definidos en `pipeline/indicadores.py` → función `ind_gerencial()`. Valores 2026 de la última corrida:

| KPI | Valor |
|---|---:|
| Compras 2026 | 26,789,567.19 |
| Pedidos 2026 | 3,177.0 |
| Monto promedio por pedido | 8,432.35 |
| Ejecución del plan 2026 | 96.86 |
| Proveedores activos 2026 | 12.0 |

## 6. Cómo ejecutarlo
```bash
pip install -r requirements.txt
python run_pipeline.py -p gerencial
```

## 7. Siguiente paso
- [ ] Replicar el dashboard en Power BI con las tablas de `data/processed/gerencial/` y guardar el `.pbix` en `powerbi/`
