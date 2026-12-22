# Portafolio de Datos · Daniel Sierra

**Analista de Datos** en Guayaquil, Ecuador · Power BI · SQL Server · Python · Modelos predictivos

🌐 **Sitio web:** https://danielsierrabi.github.io/portafolio-datos/
💼 **LinkedIn:** [linkedin.com/in/disierra23](https://www.linkedin.com/in/disierra23)
✉️ **Correo:** disierra23@gmail.com

---

## Dashboards

| # | Dashboard | Área | KPIs principales | Demo |
|---|-----------|------|------------------|------|
| 01 | Gestión anual · comparativo 2025 vs 2026 | Gerencial | Variación interanual, ejecución del plan, top proveedores | [abrir](https://danielsierrabi.github.io/portafolio-datos/dashboards/gerencial.html) |
| 02 | Tiempos de entrega y cumplimiento | Cadena de suministro / e-commerce | OTIF, lead time, entregas tardías por transportista | [abrir](https://danielsierrabi.github.io/portafolio-datos/dashboards/entregas.html) |
| 03 | Comercial · ventas retail | Comercial | Ventas vs meta, ticket promedio, margen, canales | [abrir](https://danielsierrabi.github.io/portafolio-datos/dashboards/ventas.html) |
| 04 | Inventario, compras y proveedores | Abastecimiento | Rotación, días de inventario, stock crítico, puntualidad de proveedores | [abrir](https://danielsierrabi.github.io/portafolio-datos/dashboards/inventario.html) |
| 05 | Financiero | Finanzas | Estado de resultados, EBITDA, presupuesto vs real | [abrir](https://danielsierrabi.github.io/portafolio-datos/dashboards/financiero.html) |
| 06 | Operatividad y mantenimiento | Operaciones | Disponibilidad, MTBF, MTTR, preventivos a tiempo | [abrir](https://danielsierrabi.github.io/portafolio-datos/dashboards/mantenimiento.html) |
| 07 | Consumo de combustible y energía | Operaciones | Diésel, kWh, costo por unidad, consumos anómalos | [abrir](https://danielsierrabi.github.io/portafolio-datos/dashboards/consumo.html) |
| 08 | Pronóstico de demanda | Predictivo / planificación | Error (WAPE), demanda a 13 semanas, rango mínimo–máximo, sesgo | [abrir](https://danielsierrabi.github.io/portafolio-datos/dashboards/pronostico.html) |
| 09 | Riesgo de crédito y fraude | Banca / crédito | Morosidad, pérdida esperada, score, fraudes detectados | [abrir](https://danielsierrabi.github.io/portafolio-datos/dashboards/riesgo.html) |

> **Sobre los datos:** todos los datos son **sintéticos**, generados con `pipeline/generar_datos.py`. Algunos casos replican la estructura de problemas reales de mi trabajo; ninguno contiene información de una empresa real.

## Pipeline ETL

```
data/raw/  ──►  Extracción  ──►  Limpieza  ──►  Modelo estrella  ──►  KPIs  ──►  Dashboards HTML + Reportes
 CSV, 69 Excel    pandas        reglas +        data/processed/     JSON      dashboards/   reportes/
                                registro de
                                calidad
```

| Etapa | Archivo | Qué hace |
|---|---|---|
| Datos sintéticos | `pipeline/generar_datos.py` | Genera ~640 mil filas con errores reales a propósito: duplicados, fechas en 3 formatos, textos inconsistentes, números como texto (`1.234,50`), nulos, cantidades negativas, fechas invertidas |
| Limpieza | `pipeline/limpieza.py` | Clase `Limpiador` encadenable; cada regla anota cuántas filas tocó en el registro de calidad |
| ETL | `pipeline/etl.py` | Una función por proyecto: consolida archivos, limpia, calcula campos y arma el modelo estrella |
| Modelos | `pipeline/modelos.py` | Pronóstico de demanda, score de crédito y detección de fraude, evaluados en periodos posteriores al entrenamiento |
| Indicadores | `pipeline/indicadores.py` | KPIs por área, comparación contra el mismo periodo del año anterior y detección de anomalías |
| Reportes | `pipeline/reportes.py` | Reporte ejecutivo HTML + Excel (KPIs y calidad de datos) en cada corrida |
| Orquestador | `run_pipeline.py` | Ejecuta todo con logging; si un proyecto falla, los demás siguen |
| Automatización | `.github/workflows/pipeline.yml` | Corre cada lunes en GitHub Actions y publica los resultados |

### Ejecutarlo localmente

```bash
pip install -r requirements.txt
python run_pipeline.py --generar      # genera datos sintéticos + ejecuta todo (~1 min)
python run_pipeline.py -p ventas      # solo un proyecto
python -m http.server                 # abrir http://localhost:8000
```

Las tablas de `data/processed/` (hechos y dimensiones) se pueden cargar directo en **Power BI** o **SQL Server**.

## Habilidades

- **BI:** Power BI, DAX, Power Query, modelado dimensional
- **Bases de datos:** SQL Server (T-SQL), CTEs, funciones de ventana
- **Python:** pandas, openpyxl, scikit-learn, automatización ETL
- **Excel:** VBA, macros, automatización de reportes
- **Enfoque:** calidad de datos, soluciones escalables, métricas operativas traducidas a impacto de negocio

## Estructura

```
portafolio-datos/
├── index.html                 ← página principal (GitHub Pages)
├── dashboards/                ← 9 dashboards HTML + motor (assets/) + datos (data/*.json)
├── pipeline/                  ← código ETL
├── run_pipeline.py            ← orquestador
├── data/raw/                  ← datos crudos sintéticos
├── reportes/                  ← reportes automáticos (HTML y Excel)
├── proyectos/NN-nombre/       ← documentación de cada caso + capturas
└── .github/workflows/         ← ejecución programada
```
