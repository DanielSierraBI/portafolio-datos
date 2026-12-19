# Dashboard financiero

![Portada](img/portada.png)

**Demo en vivo:** https://danielsierrabi.github.io/portafolio-datos/dashboards/financiero.html
**Stack:** Python (pandas) · modelo estrella · Chart.js · listo para Power BI
**Datos:** sintéticos, generados por `pipeline/generar_datos.py`

## 1. El problema
Finanzas necesitaba ver rápido el estado de resultados contra el presupuesto, en qué cuentas y centros de costo se desvía el gasto y cómo evoluciona el margen EBITDA.

## 2. Los datos
Fuentes crudas en `data/raw/financiero/`:
- `libro_mayor.csv`
- `plan_cuentas.csv`
- `presupuesto.csv`

## 3. Limpieza aplicada (última corrida)
| Tabla | Regla | Filas | % |
|---|---|---:|---:|
| fact_libro_mayor | Duplicados eliminados | 57 | 0.79 % |
| fact_libro_mayor | Fechas en formato no estándar · fecha | 673 | 9.41 % |
| fact_libro_mayor | Texto normalizado · centro_costo | 367 | 5.13 % |
| fact_libro_mayor | Números en texto convertidos · monto | 276 | 3.86 % |

## 4. Modelo de datos
Tablas generadas en `data/processed/financiero/` (cargables en Power BI o SQL Server):
- `dim_cuenta.csv`
- `fact_libro_mayor.csv`
- `fact_presupuesto.csv`

## 5. Indicadores principales
Definidos en `pipeline/indicadores.py` → función `ind_financiero()`. Valores 2026 de la última corrida:

| KPI | Valor |
|---|---:|
| Ingresos | 42,485,951.95 |
| EBITDA | 12,379,589.84 |
| Margen EBITDA | 29.14 |
| Utilidad neta | 10,758,486.77 |
| Gasto vs presupuesto | 0.15 |

## 6. Cómo ejecutarlo
```bash
pip install -r requirements.txt
python run_pipeline.py -p financiero
```

## 7. Siguiente paso
- [ ] Replicar el dashboard en Power BI con las tablas de `data/processed/financiero/` y guardar el `.pbix` en `powerbi/`
