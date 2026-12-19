# Control de operatividad y mantenimiento

![Portada](img/portada.png)

**Demo en vivo:** https://danielsierrabi.github.io/portafolio-datos/dashboards/mantenimiento.html
**Stack:** Python (pandas) · modelo estrella · Chart.js · listo para Power BI
**Datos:** sintéticos, generados por `pipeline/generar_datos.py`

## 1. El problema
No había una vista única de la disponibilidad de los 80 equipos, de qué mantenimientos preventivos estaban atrasados, ni de qué equipos fallan más y cuánto cuestan sus paradas.

## 2. Los datos
Fuentes crudas en `data/raw/mantenimiento/`:
- `equipos.csv`
- `horas_operacion.csv`
- `ordenes_trabajo.csv`

## 3. Limpieza aplicada (última corrida)
| Tabla | Regla | Filas | % |
|---|---|---:|---:|
| fact_ordenes_trabajo | Duplicados eliminados | 45 | 0.98 % |
| fact_ordenes_trabajo | Fechas en formato no estándar · fecha_programada | 437 | 9.62 % |
| fact_ordenes_trabajo | Texto normalizado · tipo_mantenimiento | 264 | 5.81 % |
| fact_ordenes_trabajo | Números en texto convertidos · costo_usd | 88 | 1.94 % |
| fact_horas_operacion | Nulos imputados (0) · horas_operacion | 543 | 0.97 % |

## 4. Modelo de datos
Tablas generadas en `data/processed/mantenimiento/` (cargables en Power BI o SQL Server):
- `dim_equipo.csv`
- `fact_horas_operacion.csv`
- `fact_ordenes_trabajo.csv`

## 5. Indicadores principales
Definidos en `pipeline/indicadores.py` → función `ind_mantenimiento()`. Valores 2026 de la última corrida:

| KPI | Valor |
|---|---:|
| Disponibilidad | 95.39 |
| MTBF | 683.73 |
| MTTR | 29.22 |
| Preventivos a tiempo | 64.18 |
| Costo de mantenimiento | 1,673,083.72 |
| Órdenes pendientes | 135.0 |

## 6. Cómo ejecutarlo
```bash
pip install -r requirements.txt
python run_pipeline.py -p mantenimiento
```

## 7. Siguiente paso
- [ ] Replicar el dashboard en Power BI con las tablas de `data/processed/mantenimiento/` y guardar el `.pbix` en `powerbi/`
