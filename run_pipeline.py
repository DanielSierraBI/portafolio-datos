"""
Orquestador del pipeline.

    python run_pipeline.py                 # ETL + indicadores + reportes (usa data/raw existente)
    python run_pipeline.py --generar       # regenera primero los datos sintéticos
    python run_pipeline.py -p ventas       # solo un proyecto
    python run_pipeline.py --sql           # además carga todo en SQL Server (LocalDB)

Etapas:
  1. Extracción   data/raw/*          (CSV y Excel crudos)
  2. Limpieza     pipeline/limpieza.py (duplicados, fechas, textos, números, nulos, reglas de negocio)
  3. Carga        data/processed/*     (modelo estrella listo para Power BI)
  4. Indicadores  dashboards/data/*.json
  5. Reportes     reportes/reporte_AAAA-MM-DD.html y .xlsx
"""
from __future__ import annotations

import argparse
import json
import logging
import time
from datetime import datetime

from pipeline.config import DASH_DATA, LOGS
from pipeline.etl import ETLS, guardar_procesado
from pipeline.indicadores import INDICADORES
from pipeline.limpieza import CAL
from pipeline import reportes


def configurar_log():
    LOGS.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s",
                        handlers=[logging.StreamHandler(), logging.FileHandler(LOGS / "pipeline.log", encoding="utf-8")])
    return logging.getLogger("pipeline")


def main():
    ap = argparse.ArgumentParser(description="Pipeline ETL del portafolio")
    ap.add_argument("--generar", action="store_true", help="regenerar datos sintéticos antes del ETL")
    ap.add_argument("-p", "--proyecto", choices=list(ETLS), help="ejecutar solo un proyecto")
    ap.add_argument("--sql", metavar="SERVIDOR", nargs="?", const=r"(localdb)\MSSQLLocalDB",
                    help=r"cargar el modelo en SQL Server (por defecto (localdb)\MSSQLLocalDB)")
    args = ap.parse_args()
    log = configurar_log()
    t0 = time.time()

    if args.generar:
        from pipeline import generar_datos
        log.info("Generando datos sintéticos…")
        generar_datos.main()

    proyectos = [args.proyecto] if args.proyecto else list(ETLS)
    DASH_DATA.mkdir(parents=True, exist_ok=True)
    datos, fallos = {}, []
    for p in proyectos:
        t = time.time()
        try:
            tablas = ETLS[p]()
            guardar_procesado(p, tablas)
            ind = INDICADORES[p](tablas)
            ind["actualizado"] = datetime.now().strftime("%d/%m/%Y %H:%M")
            (DASH_DATA / f"{p}.json").write_text(json.dumps(ind, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            datos[p] = ind
            log.info("✔ %-13s %s  (%.1f s)", p, ", ".join(f"{k}={len(v):,}" for k, v in tablas.items() if k.startswith("fact")), time.time() - t)
        except Exception:  # un proyecto que falla no detiene a los demás
            log.exception("✘ %s falló", p)
            fallos.append(p)

    calidad = CAL.df()
    calidad.to_csv(LOGS / "calidad_datos.csv", index=False, encoding="utf-8")
    if datos:
        out = reportes.generar(datos, calidad, time.time() - t0)
        log.info("Reportes: %s | %s", out["html"].name, out["xlsx"].name)
    if args.sql and datos:
        from pipeline.cargar_sqlserver import cargar
        cargar(args.sql)
    log.info("Pipeline terminado en %.1f s · %d ok · %d con error", time.time() - t0, len(datos), len(fallos))
    if fallos:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
