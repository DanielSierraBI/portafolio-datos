# Tiempos de entrega y cumplimiento de pedidos

![Portada](img/portada.png)

**Demo en vivo:** https://danielsierrabi.github.io/portafolio-datos/dashboards/entregas.html
**Stack:** Python (pandas) · modelo estrella · Chart.js · listo para Power BI
**Datos:** sintéticos, generados por `pipeline/generar_datos.py`

## 1. El problema
Un e-commerce no sabía en qué parte del ciclo pedido → despacho → entrega se retrasaban los pedidos, ni qué transportista o ciudad fallaba más. Las quejas subían en temporada alta.

## 2. Los datos
Fuentes crudas en `data/raw/entregas/`:
- `pedidos_ecommerce.csv`

## 3. Limpieza aplicada (última corrida)
| Tabla | Regla | Filas | % |
|---|---|---:|---:|
| fact_entregas | Duplicados eliminados | 630 | 1.48 % |
| fact_entregas | Fechas en formato no estándar · fecha_pedido | 4,063 | 9.67 % |
| fact_entregas | Fechas en formato no estándar · fecha_despacho | 4,108 | 9.78 % |
| fact_entregas | Fechas en formato no estándar · fecha_entrega | 4,119 | 9.81 % |
| fact_entregas | Texto normalizado · ciudad | 3,347 | 7.97 % |
| fact_entregas | Texto normalizado · transportista | 2,218 | 5.28 % |
| fact_entregas | Fecha de entrega anterior al pedido (excluida) | 157 | 0.37 % |

## 4. Modelo de datos
Tablas generadas en `data/processed/entregas/` (cargables en Power BI o SQL Server):
- `dim_ciudad.csv`
- `dim_transportista.csv`
- `fact_entregas.csv`

## 5. Indicadores principales
Definidos en `pipeline/indicadores.py` → función `ind_entregas()`. Valores 2026 de la última corrida:

| KPI | Valor |
|---|---:|
| Pedidos | 20,007.0 |
| OTIF (a tiempo y completo) | 91.78 |
| Lead time promedio | 3.58 |
| Entregas tardías | 4.92 |
| Costo de envío promedio | 6.14 |

## 6. Cómo ejecutarlo
```bash
pip install -r requirements.txt
python run_pipeline.py -p entregas
```

## 7. Siguiente paso
- [ ] Replicar el dashboard en Power BI con las tablas de `data/processed/entregas/` y guardar el `.pbix` en `powerbi/`
