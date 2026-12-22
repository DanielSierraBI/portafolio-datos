# Riesgo de crédito y detección de fraude

![Portada](img/portada.png)

**Demo en vivo:** https://danielsierrabi.github.io/portafolio-datos/dashboards/riesgo.html
**Stack:** Python (pandas, scikit-learn) · regresión logística · gradient boosting · SQL Server · Chart.js · listo para Power BI
**Datos:** sintéticos, generados por `pipeline/generar_datos.py`. No representan a ninguna empresa ni persona real.

## 1. El problema
Quien presta dinero necesita responder tres preguntas: ¿cuánta cartera está en problemas?, ¿a quién conviene aprobar? y ¿qué transacciones hay que revisar hoy?

## 2. Los datos
Fuentes crudas en `data/raw/riesgo/`:
- `cartera_mensual.csv`
- `clientes.csv`
- `creditos.csv`
- `transacciones.csv`

## 3. Limpieza aplicada (última corrida)
| Tabla | Regla | Filas | % |
|---|---|---:|---:|
| dim_cliente | Duplicados eliminados | 50 | 0.99 % |
| dim_cliente | Texto normalizado · ciudad | 308 | 6.16 % |
| dim_cliente | Texto normalizado · ocupacion | 222 | 4.44 % |
| dim_credito | Duplicados eliminados | 70 | 0.99 % |
| dim_credito | Fechas en formato no estándar · fecha_desembolso | 670 | 9.57 % |
| dim_credito | Texto normalizado · producto | 328 | 4.69 % |
| dim_credito | Texto normalizado · canal | 353 | 5.04 % |
| dim_credito | Números en texto convertidos · monto | 260 | 3.71 % |
| dim_credito | Score de buró ausente (el modelo usa la mediana) | 187 | 2.67 % |
| fact_cartera | Duplicados eliminados | 315 | 0.30 % |
| fact_transacciones | Duplicados eliminados | 361 | 0.40 % |
| fact_transacciones | Texto normalizado · canal | 1,614 | 1.79 % |
| fact_transacciones | Montos negativos (reversos mal registrados) | 98 | 0.11 % |

## 4. Modelo predictivo
**Score de crédito** (regresión logística, fácil de explicar a un comité)
- Predice si un crédito pasará de 90 días de mora en sus primeros 12 meses, solo con datos de la solicitud.
- Aprende con créditos de ene-2024 a mar-2025 y se prueba con los de abr a nov-2025.
- Edad y ciudad se excluyen para no discriminar.

**Fraude** (gradient boosting)
- Compara cada transacción con el pasado del mismo cliente: monto habitual, dispositivo, exterior, hora y número de operaciones en la última hora.
- Aprende con ene–jul 2026, fija el umbral en ago–sep y se prueba en oct–nov.

**Pérdida esperada** = probabilidad de impago × saldo × parte que no se recupera.

## 5. Resultados en el periodo de prueba
| Score de crédito | Valor |
|---|---:|
| AUC | 0.77 (score de buró solo: 0.75) |
| KS | 44.8 |
| Impago estimado / real | 9.8 % / 10.8 % |

| Fraude | Modelo | Regla fija |
|---|---:|---:|
| Fraudes detectados | 85 % | 58 % |
| Alertas acertadas | 31 % | 15 % |
| Alertas por día | 4.6 | 6.5 |

## 6. Tablas y vistas
En `data/processed/riesgo/` (cargables en Power BI o SQL Server):
- `dim_cliente.csv`
- `dim_credito.csv`
- `fact_cartera.csv`
- `fact_perdida_esperada.csv`
- `fact_transacciones.csv`
- `modelo_coeficientes.csv`
- `modelo_metricas.csv`
- `modelo_prueba_score.csv`

Vistas en SQL Server: `riesgo.vw_morosidad_mensual`, `riesgo.vw_migracion_mora`, `riesgo.vw_alertas_fraude`

## 7. Cómo ejecutarlo
```bash
pip install -r requirements.txt
python run_pipeline.py -p riesgo
python run_pipeline.py --sql      # todos los proyectos + carga en SQL Server (requirements-sql.txt)
```

## 8. Límites
- La parte que no se recupera (60 % consumo, 65 % microcrédito, 35 % vehicular) y las probabilidades de los créditos ya atrasados son supuestos; cada entidad debe calcularlos con su historial.
- No es un cálculo regulatorio de provisiones.
- La regla fija detecta mejor las tarjetas clonadas; en la práctica conviene usar modelo y regla juntos.
- Los patrones de fraude son simulados: con datos reales la detección será distinta, y cada alerta requiere revisión humana.
