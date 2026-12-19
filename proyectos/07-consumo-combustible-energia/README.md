# Monitoreo de consumo de combustible y energía

![Portada](img/portada.png)

**Demo en vivo:** https://danielsierrabi.github.io/portafolio-datos/dashboards/consumo.html
**Stack:** Python (pandas) · modelo estrella · Chart.js · listo para Power BI
**Datos:** sintéticos, generados por `pipeline/generar_datos.py`

## 1. El problema
El diésel y la electricidad son de los mayores costos operativos. Un consumo anormal suele indicar una fuga, una falla o mal uso, pero sin monitoreo diario se detecta tarde.

## 2. Los datos
Fuentes crudas en `data/raw/consumo/`:
- `equipos.csv`
- `lecturas_diarias.csv`
- `precios.csv`

## 3. Limpieza aplicada (última corrida)
| Tabla | Regla | Filas | % |
|---|---|---:|---:|
| fact_consumo | Duplicados eliminados | 280 | 0.50 % |
| fact_consumo | Fechas en formato no estándar · fecha | 2,849 | 5.09 % |
| fact_consumo | Lecturas nulas imputadas (mediana móvil 15 días) · galones_diesel | 432 | 0.77 % |
| fact_consumo | Lecturas nulas imputadas (mediana móvil 15 días) · kwh | 422 | 0.75 % |

## 4. Modelo de datos
Tablas generadas en `data/processed/consumo/` (cargables en Power BI o SQL Server):
- `dim_equipo.csv`
- `dim_precios.csv`
- `fact_consumo.csv`

## 5. Indicadores principales
Definidos en `pipeline/indicadores.py` → función `ind_consumo()`. Valores 2026 de la última corrida:

| KPI | Valor |
|---|---:|
| Diésel consumido | 414,192.8 |
| Energía eléctrica | 3,802,310.5 |
| Costo total energético | 1,293,168.11 |
| Costo por unidad producida | 0.29 |
| Alertas de consumo anómalo | 154.0 |

## 6. Cómo ejecutarlo
```bash
pip install -r requirements.txt
python run_pipeline.py -p consumo
```

## 7. Siguiente paso
- [ ] Replicar el dashboard en Power BI con las tablas de `data/processed/consumo/` y guardar el `.pbix` en `powerbi/`
