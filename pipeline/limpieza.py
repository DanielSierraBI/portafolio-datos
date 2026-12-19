"""
Funciones de limpieza reutilizables + registro de calidad de datos.

Cada función de limpieza anota en el registro cuántas filas tocó, para que
cada corrida del pipeline deje evidencia de qué se corrigió.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass
class RegistroCalidad:
    filas: list = field(default_factory=list)

    def anotar(self, proyecto: str, tabla: str, regla: str, afectadas: int, total: int):
        self.filas.append({"proyecto": proyecto, "tabla": tabla, "regla": regla,
                           "filas_afectadas": int(afectadas), "filas_totales": int(total),
                           "pct": round(100 * afectadas / total, 2) if total else 0.0})

    def df(self) -> pd.DataFrame:
        return pd.DataFrame(self.filas, columns=["proyecto", "tabla", "regla", "filas_afectadas", "filas_totales", "pct"])


CAL = RegistroCalidad()


class Limpiador:
    """Aplica reglas sobre un DataFrame y las registra. Uso encadenado:

        df = (Limpiador(df, "ventas", "fact_ventas", CAL)
                .duplicados(["nro_ticket"])
                .fechas(["fecha"])
                .texto(["canal"])
                .numeros(["precio_unitario"])
                .df)
    """

    def __init__(self, df: pd.DataFrame, proyecto: str, tabla: str, registro: RegistroCalidad = CAL):
        self.df = df.copy()
        self.p, self.t, self.r = proyecto, tabla, registro

    def _log(self, regla, n):
        self.r.anotar(self.p, self.t, regla, n, len(self.df))

    # --- reglas -------------------------------------------------------------
    def columnas(self, mapa: dict[str, str]):
        """Estandariza encabezados: minúsculas, sin tildes, y aplica un mapa de sinónimos."""
        def norm(c):
            c = c.strip().lower()
            for a, b in zip("áéíóúñ", "aeioun"):
                c = c.replace(a, b)
            return re.sub(r"[^a-z0-9]+", "_", c).strip("_")
        self.df.columns = [mapa.get(norm(c), norm(c)) for c in self.df.columns]
        return self

    def duplicados(self, clave: list[str] | None = None):
        n0 = len(self.df)
        self.df = self.df.drop_duplicates(subset=clave)
        self.r.anotar(self.p, self.t, "Duplicados eliminados", n0 - len(self.df), n0)
        return self

    def texto(self, cols: list[str]):
        """Quita espacios y unifica mayúsculas usando la forma más frecuente de cada valor."""
        for c in cols:
            s = self.df[c]
            limpio = s.astype("string").str.strip().str.replace(r"\s+", " ", regex=True)
            clave = limpio.str.casefold()
            canon = limpio.groupby(clave).agg(lambda x: x.value_counts().index[0])
            nuevo = clave.map(canon)
            cambios = int((nuevo.fillna("") != s.astype("string").fillna("")).sum())
            self.df[c] = nuevo
            self._log(f"Texto normalizado · {c}", cambios)
        return self

    def fechas(self, cols: list[str]):
        """Convierte fechas en formatos mezclados (ISO, dd/mm/aaaa, aaaa/mm/dd)."""
        for c in cols:
            s = self.df[c]
            if pd.api.types.is_datetime64_any_dtype(s):
                continue
            txt = s.astype("string").str.strip()
            out = pd.to_datetime(txt.where(txt.str.match(r"^\d{4}-\d{2}-\d{2}")), format="ISO8601", errors="coerce")
            dmy = txt.str.match(r"^\d{2}/\d{2}/\d{4}$", na=False)
            out[dmy] = pd.to_datetime(txt[dmy], format="%d/%m/%Y", errors="coerce")
            ymd = txt.str.match(r"^\d{4}/\d{2}/\d{2}$", na=False)
            out[ymd] = pd.to_datetime(txt[ymd], format="%Y/%m/%d", errors="coerce")
            self._log(f"Fechas en formato no estándar · {c}", int((dmy | ymd).sum()))
            invalidas = int((out.isna() & txt.notna()).sum())
            if invalidas:
                self._log(f"Fechas inválidas → nulo · {c}", invalidas)
            self.df[c] = out
        return self

    def numeros(self, cols: list[str]):
        """Convierte números escritos como texto ('1.234,50' o '1,234.50') a float."""
        for c in cols:
            s = self.df[c]
            if pd.api.types.is_numeric_dtype(s):
                continue
            txt = s.astype("string").str.strip()
            es_txt = txt.str.contains(r"[.,]\d{3}|,\d{1,2}$", regex=True, na=False)
            coma_dec = txt.str.match(r"^-?\d{1,3}(\.\d{3})*,\d+$", na=False)
            txt = txt.where(~coma_dec, txt.str.replace(".", "", regex=False).str.replace(",", ".", regex=False))
            txt = txt.where(coma_dec, txt.str.replace(",", "", regex=False))
            self.df[c] = pd.to_numeric(txt, errors="coerce")
            self._log(f"Números en texto convertidos · {c}", int(es_txt.sum()))
        return self

    def nulos(self, cols: list[str], accion: str = "eliminar", valor=None):
        for c in cols:
            m = self.df[c].isna()
            n = int(m.sum())
            if accion == "eliminar":
                self.df = self.df[~m]
                self._log(f"Nulos eliminados · {c}", n)
            else:
                self.df[c] = self.df[c].fillna(valor)
                self._log(f"Nulos imputados ({valor}) · {c}", n)
        return self

    def filtro(self, mascara_valida: pd.Series, regla: str):
        """Elimina filas que no cumplen una regla de negocio."""
        mascara_valida = mascara_valida.reindex(self.df.index).fillna(False)
        n = int((~mascara_valida).sum())
        self._log(regla, n)
        self.df = self.df[mascara_valida]
        return self


def mes(s: pd.Series) -> pd.Series:
    return s.dt.to_period("M").astype(str)


def safe_div(a, b):
    """División segura: devuelve NaN si el denominador es 0 o nulo."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.where((b == 0) | np.isnan(b), np.nan, a / b)
    return out if out.ndim else float(out)
