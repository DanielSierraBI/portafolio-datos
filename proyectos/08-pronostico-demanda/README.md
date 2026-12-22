# Pronóstico de demanda a 13 semanas

![Portada](img/portada.png)

**Demo en vivo:** https://danielsierrabi.github.io/portafolio-datos/dashboards/pronostico.html
**Stack:** Python (pandas, scikit-learn) · Random Forest · SQL Server · Chart.js · listo para Power BI
**Datos:** sintéticos, generados por `pipeline/generar_datos.py`. No representan a ninguna empresa ni persona real.

## 1. El problema
Comprar de más inmoviliza dinero; comprar de menos deja ventas perdidas. Muchas empresas planifican repitiendo lo del año anterior, sin considerar crecimiento, promociones ni feriados.

## 2. Los datos
Fuentes crudas en `data/raw/pronostico/`:
- `calendario.csv`
- `promociones.csv`
- `ventas_diarias.csv`

## 3. Limpieza aplicada (última corrida)
| Tabla | Regla | Filas | % |
|---|---|---:|---:|
| fact_demanda | Fechas en formato no estándar · fecha | 1,441 | 5.00 % |
| fact_demanda | Texto normalizado · familia | 1,165 | 4.04 % |
| fact_demanda | Texto normalizado · region | 1,223 | 4.25 % |
| fact_demanda | Números en texto convertidos · unidades | 285 | 0.99 % |
| fact_demanda | Duplicados eliminados | 229 | 0.79 % |
| fact_demanda | Ventas nulas estimadas (mediana del mismo día de la semana) | 183 | 0.64 % |
| fact_demanda | Quiebres de stock corregidos a demanda | 111 | 0.39 % |

## 4. Modelo predictivo
- **Qué predice:** unidades semanales por familia y región, 13 semanas hacia adelante (20 series, un solo modelo).
- **Venta no es demanda:** los días con quiebre de stock se corrigen antes de entrenar.
- **Variables:** forma del año anterior, crecimiento, tendencia del último mes, época del año, feriados y promociones planificadas.
- **Validación:** cuatro trimestres seguidos, cada uno pronosticado solo con datos anteriores. Los tres primeros eligen el método; el cuarto es el examen final.

## 5. Resultados en el periodo de prueba
| Método | Error promedio, trimestres 1–3 | Error en el examen final | Sesgo final |
|---|---:|---:|---:|
| Repetir año anterior | 10.0 % | 10.9 % | -4.5 % |
| Año ant. + tendencia | 9.8 % | 10.9 % | +1.1 % |
| Random Forest | 6.0 % | 6.2 % | -0.9 % |

Error = WAPE por familia, región y semana.

## 6. Tablas y vistas
En `data/processed/pronostico/` (cargables en Power BI o SQL Server):
- `dim_calendario_semanal.csv`
- `fact_demanda.csv`
- `fact_demanda_semanal.csv`
- `fact_pronostico.csv`
- `fact_validacion.csv`
- `modelo_info.csv`
- `modelo_metricas.csv`
- `modelo_variables.csv`

Vistas en SQL Server: `pronostico.vw_real_y_pronostico`

## 7. Cómo ejecutarlo
```bash
pip install -r requirements.txt
python run_pipeline.py -p pronostico
python run_pipeline.py --sql      # todos los proyectos + carga en SQL Server (requirements-sql.txt)
```

## 8. Límites
- El rango busca cubrir 80 % de los casos; en el examen final cubrió 74 % a nivel de familia y región. Es algo optimista.
- En Lácteos, repetir el año anterior fue ligeramente mejor que el modelo en el examen final.
- Los datos sintéticos son más regulares que los reales: el error con datos de una empresa será distinto.
