"""
Carga el modelo estrella de data/processed/ en SQL Server, listo para Power BI.

    python -m pipeline.cargar_sqlserver                                  # LocalDB por defecto
    python -m pipeline.cargar_sqlserver --servidor "localhost\\SQLEXPRESS"
    python run_pipeline.py --sql "(localdb)\\MSSQLLocalDB"               # pipeline completo + carga

Crea la base PortafolioDatos con un esquema por proyecto (ventas.fact_ventas,
finanzas.fact_libro_mayor, …), una dimensión de fechas compartida (dbo.dim_fecha)
y vistas de apoyo. Usa autenticación de Windows (sin contraseñas).
"""
from __future__ import annotations

import argparse
import logging
import time
import urllib.parse

import pandas as pd
from sqlalchemy import create_engine, text

from pipeline.config import PROCESSED, FECHA_INI, FECHA_FIN
from pipeline.etl import dim_fecha

log = logging.getLogger("pipeline")

BASE = "PortafolioDatos"
ESQUEMAS = {"gerencial": "gerencial", "entregas": "entregas", "ventas": "ventas", "inventario": "inventario",
            "financiero": "finanzas", "mantenimiento": "mantenimiento", "consumo": "consumo",
            "pronostico": "pronostico", "riesgo": "riesgo"}

VISTAS = {
    # vistas que simplifican el modelo en Power BI y muestran T-SQL en el portafolio
    "ventas.vw_ventas_mensual_tienda": """
        SELECT v.mes, v.tienda,
               SUM(v.venta_neta) AS venta_neta, SUM(v.margen) AS margen,
               COUNT(DISTINCT v.nro_ticket) AS tickets, MAX(m.meta_usd) AS meta_usd,
               SUM(v.venta_neta) / NULLIF(MAX(m.meta_usd), 0) AS cumplimiento
        FROM ventas.fact_ventas v
        LEFT JOIN ventas.fact_metas m ON m.mes = v.mes AND m.tienda = v.tienda
        GROUP BY v.mes, v.tienda""",
    "entregas.vw_desempeno_transportista": """
        SELECT transportista, mes,
               COUNT(*) AS pedidos,
               AVG(CAST(otif AS float)) AS otif,
               AVG(CAST(lead_time_dias AS float)) AS lead_time_dias
        FROM entregas.fact_entregas
        WHERE estado = 'Entregado'
        GROUP BY transportista, mes""",
    "finanzas.vw_real_vs_presupuesto": """
        WITH r AS (SELECT mes, cuenta, centro_costo, SUM(monto) AS real
                   FROM finanzas.fact_libro_mayor GROUP BY mes, cuenta, centro_costo)
        SELECT p.mes, p.cuenta, p.nombre_cuenta, p.grupo, p.centro_costo,
               COALESCE(r.real, 0) AS real, p.presupuesto,
               COALESCE(r.real, 0) - p.presupuesto AS desviacion
        FROM finanzas.fact_presupuesto p
        LEFT JOIN r ON r.mes = p.mes AND r.cuenta = p.cuenta AND r.centro_costo = p.centro_costo""",
    "consumo.vw_alertas": """
        SELECT fecha, id_equipo, equipo, tipo, zona, recurso, consumo_hora, esperado_hora, exceso_pct
        FROM consumo.fact_consumo WHERE alerta = 1""",
    "pronostico.vw_real_y_pronostico": """
        SELECT semana, familia, region, 'Real' AS tipo, demanda AS unidades,
               CAST(NULL AS float) AS minimo, CAST(NULL AS float) AS maximo
        FROM pronostico.fact_demanda_semanal
        UNION ALL
        SELECT semana, familia, region, 'Pronóstico', pronostico, minimo, maximo
        FROM pronostico.fact_pronostico""",
    "riesgo.vw_morosidad_mensual": """
        SELECT mes, producto, canal, ciudad,
               COUNT(*) AS creditos, SUM(saldo) AS saldo,
               SUM(CASE WHEN dias_mora > 30 THEN saldo ELSE 0 END) AS saldo_mora_30,
               SUM(CASE WHEN dias_mora > 90 THEN saldo ELSE 0 END) AS saldo_mora_90,
               SUM(CASE WHEN dias_mora > 30 THEN saldo ELSE 0 END) / NULLIF(SUM(saldo), 0) AS morosidad_30
        FROM riesgo.fact_cartera
        GROUP BY mes, producto, canal, ciudad""",
    "riesgo.vw_migracion_mora": """
        WITH t AS (SELECT id_credito, fecha_corte, tramo,
                          LAG(tramo) OVER (PARTITION BY id_credito ORDER BY fecha_corte) AS tramo_anterior
                   FROM riesgo.fact_cartera)
        SELECT fecha_corte, tramo_anterior, tramo, COUNT(*) AS creditos
        FROM t WHERE tramo_anterior IS NOT NULL
        GROUP BY fecha_corte, tramo_anterior, tramo""",
    "riesgo.vw_alertas_fraude": """
        SELECT id_transaccion, id_cliente, fecha_hora, ciudad, canal, monto, mediana_previa, ratio_monto,
               dispositivo_nuevo, exterior, tx_1h, puntaje, fraude, patron_fraude, periodo
        FROM riesgo.fact_transacciones WHERE alerta = 1""",
}


def motor(servidor: str, base: str = "master"):
    odbc = (f"DRIVER={{ODBC Driver 17 for SQL Server}};SERVER={servidor};DATABASE={base};"
            "Trusted_Connection=yes;TrustServerCertificate=yes;")
    return create_engine("mssql+pyodbc:///?odbc_connect=" + urllib.parse.quote_plus(odbc), fast_executemany=True)


def preparar(df: pd.DataFrame) -> pd.DataFrame:
    """Tipos correctos para SQL: fechas como DATETIME, booleanos como BIT."""
    for c in df.columns:
        if c.startswith("fecha"):
            df[c] = pd.to_datetime(df[c], errors="coerce")
        elif df[c].dropna().isin([True, False, "True", "False"]).all() and df[c].notna().any():
            df[c] = df[c].map({True: 1, False: 0, "True": 1, "False": 0})
    return df


def cargar(servidor: str = r"(localdb)\MSSQLLocalDB"):
    t0 = time.time()
    with motor(servidor).connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        # LocalDB puede "olvidar" una base al reiniciarse aunque sus archivos sigan en disco:
        # si los archivos existen se vuelve a adjuntar; si no, se crea.
        if c.execute(text(f"SELECT DB_ID('{BASE}')")).scalar() is None:
            ruta = c.execute(text("SELECT CAST(SERVERPROPERTY('InstanceDefaultDataPath') AS nvarchar(400))")).scalar()
            mdf, ldf = f"{ruta}{BASE}.mdf", f"{ruta}{BASE}_log.ldf"
            existe = c.execute(text("EXEC master.dbo.xp_fileexist :p"), {"p": mdf}).first()[0]
            if existe:
                c.execute(text(f"CREATE DATABASE [{BASE}] ON (FILENAME = N'{mdf}'), (FILENAME = N'{ldf}') FOR ATTACH"))
                log.info("Base %s re-adjuntada desde %s", BASE, mdf)
            else:
                c.execute(text(f"CREATE DATABASE [{BASE}]"))
    eng = motor(servidor, BASE)
    with eng.begin() as c:
        for esq in ESQUEMAS.values():
            c.execute(text(f"IF SCHEMA_ID('{esq}') IS NULL EXEC('CREATE SCHEMA [{esq}]')"))
    total = 0
    for proyecto, esq in ESQUEMAS.items():
        for f in sorted((PROCESSED / proyecto).glob("*.csv")):
            df = preparar(pd.read_csv(f, low_memory=False))
            df.to_sql(f.stem, eng, schema=esq, if_exists="replace", index=False, chunksize=5000)
            total += len(df)
            log.info("  SQL ← %s.%s (%s filas)", esq, f.stem, f"{len(df):,}")
    dim_fecha(pd.Timestamp(FECHA_INI), pd.Timestamp(FECHA_FIN)).to_sql("dim_fecha", eng, schema="dbo", if_exists="replace", index=False)
    with eng.begin() as c:
        for nombre, sql in VISTAS.items():
            c.execute(text(f"CREATE OR ALTER VIEW {nombre} AS {sql}"))
    log.info("SQL Server %s · base %s · %s filas · %d vistas · %.1f s", servidor, BASE, f"{total:,}", len(VISTAS), time.time() - t0)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--servidor", default=r"(localdb)\MSSQLLocalDB")
    cargar(ap.parse_args().servidor)
