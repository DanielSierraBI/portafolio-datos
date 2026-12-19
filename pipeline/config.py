"""Rutas y parámetros compartidos por todo el pipeline."""
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
RAW = RAIZ / "data" / "raw"              # datos crudos (como llegan de las fuentes)
PROCESSED = RAIZ / "data" / "processed"  # datos limpios, modelo estrella
DASH_DATA = RAIZ / "dashboards" / "data" # JSON que leen los dashboards HTML
REPORTES = RAIZ / "reportes"             # reportes automáticos generados
LOGS = RAIZ / "logs"

FECHA_INI = "2025-01-01"
FECHA_FIN = "2026-11-30"
SEMILLA = 2026
