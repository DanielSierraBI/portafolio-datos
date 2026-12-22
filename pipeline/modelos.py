"""
Modelos predictivos del portafolio (scikit-learn).

  pronostico_demanda()  demanda semanal a 13 semanas por familia y región
  score_credito()       probabilidad de llegar a 90+ días de mora en los primeros 12 meses
  detectar_fraude()     puntaje de riesgo por transacción

Regla común: cada modelo se evalúa en un periodo POSTERIOR al que usó para aprender,
y solo usa datos que se conocían en el momento de la decisión.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor, HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score, roc_curve
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from pipeline.config import SEMILLA

# ============================================================ 08 · PRONÓSTICO
H = 13            # horizonte: un trimestre
PLIEGUES = 4      # orígenes de prueba, separados 13 semanas
MODELOS = ["Repetir año anterior", "Año ant. + tendencia", "Random Forest"]


def _ejemplos(mat: pd.DataFrame, cal: pd.DataFrame, origenes, con_real=True) -> pd.DataFrame:
    """Un renglón por serie × origen × semana futura. Solo mira hacia atrás del origen
    (más el calendario y las promociones, que se planifican con anticipación)."""
    semanas = mat.index
    filas = []
    for o in origenes:                       # o = posición de la última semana conocida
        nivel = mat.iloc[o - 12:o + 1].mean()
        nivel_prev = mat.iloc[o - 64:o - 51].mean()
        corto = mat.iloc[o - 3:o + 1].mean() / nivel
        for h in range(1, H + 1):
            sem = semanas[o] + pd.Timedelta(weeks=h)
            base = mat.iloc[o + h - 52]      # misma semana, un año antes
            f = pd.DataFrame({"serie": mat.columns, "origen": semanas[o], "semana": sem, "h": h,
                              "nivel": nivel.values, "crec": (nivel / nivel_prev).values, "corto": corto.values,
                              "lag52": base.values, "lag52_rel": (base / nivel_prev).values})
            f["real"] = mat.loc[sem].values if con_real and sem in mat.index else np.nan
            filas.append(f)
    d = pd.concat(filas, ignore_index=True)
    d[["familia", "region"]] = d.serie.str.split("|", expand=True)
    d = d.merge(cal, on=["familia", "semana"], how="left")
    previo = cal.assign(semana=cal.semana + pd.Timedelta(weeks=52)).rename(
        columns={"feriados": "feriados_prev", "dias_promo": "promo_prev"})[["familia", "semana", "feriados_prev", "promo_prev"]]
    d = d.merge(previo, on=["familia", "semana"], how="left").fillna({"feriados_prev": 0, "promo_prev": 0})
    dia = d.semana.dt.dayofyear
    d["sen"], d["cos"] = np.sin(2 * np.pi * dia / 365.25), np.cos(2 * np.pi * dia / 365.25)
    return d


VARS_P = ["h", "crec", "corto", "lag52_rel", "feriados", "dias_promo", "feriados_prev", "promo_prev", "sen", "cos"]


def _x(d):
    return pd.concat([d[VARS_P], pd.get_dummies(d.familia, dtype=float)], axis=1)


def _predecir(train, test):
    rf = RandomForestRegressor(300, min_samples_leaf=5, max_features=.5, random_state=SEMILLA, n_jobs=-1)
    rf.fit(_x(train), train.real / train.nivel)          # aprende proporciones: sirve igual para series grandes y chicas
    out = test.copy()
    out["Repetir año anterior"] = test.lag52
    out["Año ant. + tendencia"] = test.lag52 * test.crec
    out["Random Forest"] = rf.predict(_x(test).reindex(columns=_x(train).columns, fill_value=0)) * test.nivel
    return out, rf


def wape(real, pred):
    return 100 * np.abs(real - pred).sum() / np.abs(real).sum()


def pronostico_demanda(sem: pd.DataFrame, cal: pd.DataFrame):
    mat = sem.assign(serie=sem.familia + "|" + sem.region).pivot(index="semana", columns="serie", values="demanda").sort_index()
    n = len(mat)
    primero = 64
    pruebas = [n - 1 - H * k for k in range(PLIEGUES, 0, -1)]
    partes = []
    for i, o in enumerate(pruebas, 1):
        # solo orígenes cuyas 13 semanas ya habían ocurrido en la fecha o
        tr = _ejemplos(mat, cal, range(primero, o - H + 1, 2))
        te, _ = _predecir(tr, _ejemplos(mat, cal, [o]))
        partes.append(te.assign(pliegue=i))
    bt = pd.concat(partes, ignore_index=True)

    # el modelo ganador se elige con los tres primeros periodos; el cuarto queda como examen final
    elige = bt[bt.pliegue < PLIEGUES]
    ganador = min(MODELOS, key=lambda m: wape(elige.real, elige[m]))
    met = pd.DataFrame([{"modelo": m, "pliegue": p, "wape": wape(g.real, g[m]), "sesgo": 100 * (g[m].sum() / g.real.sum() - 1)}
                        for m in MODELOS for p, g in bt.groupby("pliegue")])

    tr = _ejemplos(mat, cal, range(primero, n - 1 - H + 1, 2))
    fut, rf = _predecir(tr, _ejemplos(mat, cal, [n - 1], con_real=False))
    imp = pd.Series(rf.feature_importances_, index=_x(tr).columns).sort_values(ascending=False)

    # intervalos: errores relativos de la validación, por nivel de agregación (sumar series compensa errores)
    def banda(claves, d):
        g = d.groupby(claves + ["pliegue", "semana"], as_index=False)[["real", ganador]].sum()
        return (g.real / g[ganador] - 1)
    q = {}
    for nombre, claves in {"total": [], "familia": ["familia"], "serie": ["serie"]}.items():
        e = banda(claves, bt)
        q[nombre] = (float(e.quantile(.1)), float(e.quantile(.9)))
        ex = banda(claves, bt[bt.pliegue < PLIEGUES])
        fin = banda(claves, bt[bt.pliegue == PLIEGUES])
        q[nombre + "_cobertura"] = float(((fin >= ex.quantile(.1)) & (fin <= ex.quantile(.9))).mean() * 100)
    fut["pronostico"] = fut[ganador]
    fut["minimo"], fut["maximo"] = fut.pronostico * (1 + q["serie"][0]), fut.pronostico * (1 + q["serie"][1])
    bt["pronostico"] = bt[ganador]
    cols = ["origen", "semana", "h", "familia", "region"]
    info = {"ganador": ganador, "q": q}
    return fut[cols + ["pronostico", "minimo", "maximo"]], bt[["pliegue"] + cols + ["real", "pronostico"] + MODELOS], met, imp, info


# ============================================================ 09 · SCORE DE CRÉDITO
# Edad y ciudad quedan fuera a propósito: usarlas para aprobar créditos puede discriminar.
VARS_C = {"score_buro": "Score de buró", "moras_ult_12m": "Moras del último año", "carga_financiera": "Carga financiera",
          "log_ingreso": "Ingreso mensual", "antiguedad_laboral_meses": "Antigüedad laboral", "log_monto": "Monto solicitado", "plazo_meses": "Plazo"}


def _xc(c):
    x = pd.DataFrame({"score_buro": c.score_buro, "moras_ult_12m": c.moras_ult_12m.clip(upper=6), "carga_financiera": c.carga_financiera.clip(upper=1.2),
                      "log_ingreso": np.log(c.ingreso_mensual), "antiguedad_laboral_meses": c.antiguedad_laboral_meses.clip(upper=180),
                      "log_monto": np.log(c.monto), "plazo_meses": c.plazo_meses}, index=c.index)
    for p in ["Microcrédito", "Vehicular"]:
        x["Producto: " + p] = (c.producto == p).astype(float)
    x["Canal: Digital"] = (c.canal == "Digital").astype(float)
    return x


def score_credito(cre: pd.DataFrame):
    """Entrena con créditos de 2024 a mar-2025 y examina con los de abr a nov-2025 (ya cumplieron 12 meses)."""
    c = cre[cre.observado_12m]
    corte = pd.Timestamp("2025-04-01")
    tr, te = c[c.fecha_desembolso < corte], c[c.fecha_desembolso >= corte]
    m = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(C=.5, max_iter=500))
    m.fit(_xc(tr), tr.malo_12m)
    p = m.predict_proba(_xc(te))[:, 1]
    fpr, tpr, _ = roc_curve(te.malo_12m, p)
    met = {"auc": roc_auc_score(te.malo_12m, p), "ks": float((tpr - fpr).max() * 100), "n_entrena": len(tr), "n_prueba": len(te),
           "auc_buro": roc_auc_score(te.malo_12m, -te.score_buro.fillna(tr.score_buro.median())),
           "pd_media": float(p.mean() * 100), "real_media": float(te.malo_12m.mean() * 100)}
    coef = pd.Series(m[-1].coef_[0], index=[VARS_C.get(v, v) for v in _xc(tr).columns]).sort_values()
    # los cortes de banda salen del entrenamiento
    pt = m.predict_proba(_xc(tr))[:, 1]
    cortes = np.quantile(pt, [.2, .4, .6, .8])
    nombres = np.array(["A", "B", "C", "D", "E"])
    pd_all = m.predict_proba(_xc(cre))[:, 1]
    out = pd.DataFrame({"id_credito": cre.id_credito.to_numpy(), "pd_12m": pd_all, "banda": nombres[np.searchsorted(cortes, pd_all)]})
    prueba = te[["id_credito", "monto", "malo_12m"]].assign(pd_12m=p, banda=nombres[np.searchsorted(cortes, p)])
    return out, prueba, met, coef


# ============================================================ 09 · FRAUDE
VARS_F = ["ratio_monto", "log_monto", "dispositivo_nuevo", "exterior", "madrugada", "tx_1h", "horas_desde_ultima", "es_transferencia", "es_ecommerce", "es_cajero"]


def variables_fraude(t: pd.DataFrame) -> pd.DataFrame:
    """Variables por transacción usando únicamente el pasado del mismo cliente."""
    t = t.sort_values(["id_cliente", "fecha_hora", "id_transaccion"]).reset_index(drop=True)
    g = t.groupby("id_cliente")
    previa = g.monto.transform(lambda s: s.shift().expanding(3).median())
    t["mediana_previa"] = previa
    t["ratio_monto"] = t.monto / previa
    t["log_monto"] = np.log(t.monto)
    t["madrugada"] = (t.fecha_hora.dt.hour < 6).astype(int)
    t["horas_desde_ultima"] = g.fecha_hora.diff().dt.total_seconds() / 3600
    # transacciones del cliente en la hora anterior (ventana deslizante por posición)
    seg = t.fecha_hora.to_numpy().astype("datetime64[s]").astype("int64")
    clave = g.ngroup().to_numpy() * 10**11 + seg
    t["tx_1h"] = np.arange(len(t)) - np.searchsorted(clave, clave - 3600)
    for c, n in [("Transferencia", "es_transferencia"), ("E-commerce", "es_ecommerce"), ("Cajero", "es_cajero")]:
        t[n] = (t.canal == c).astype(int)
    return t


def regla_fija(t):
    """Referencia: la regla simple que muchas empresas usan antes de tener un modelo."""
    return ((t.ratio_monto > 5) & (t.dispositivo_nuevo == 1)) | (t.exterior == 1) | (t.tx_1h >= 3)


def detectar_fraude(t: pd.DataFrame, alertas_dia: int = 5):
    """Entrena ene–jul, fija el umbral en ago–sep (capacidad de revisión) y examina en oct–nov 2026."""
    t = variables_fraude(t)
    m = t.fecha_hora.dt.month
    tr, va, te = t[m <= 7], t[m.isin([8, 9])], t[m >= 10]
    mod = HistGradientBoostingClassifier(max_depth=4, learning_rate=.06, max_iter=150, min_samples_leaf=40, l2_regularization=5,
                                         early_stopping=False, random_state=SEMILLA)
    mod.fit(tr[VARS_F], tr.fraude)
    t["puntaje"] = mod.predict_proba(t[VARS_F])[:, 1]
    dias_va = va.fecha_hora.dt.normalize().nunique()
    umbral = float(t.loc[va.index, "puntaje"].nlargest(alertas_dia * dias_va).iloc[-1])
    t["alerta"], t["alerta_regla"] = t.puntaje >= umbral, regla_fija(t)
    t["periodo"] = np.select([m <= 7, m <= 9], ["Entrenamiento", "Validación"], "Prueba")
    te = t[t.periodo == "Prueba"]

    def medir(d, col):
        a, f = d[col], d.fraude == 1
        return {"alertas": int(a.sum()), "alertas_dia": a.sum() / d.fecha_hora.dt.normalize().nunique(), "aciertos": int((a & f).sum()),
                "precision": 100 * (a & f).sum() / max(a.sum(), 1), "deteccion": 100 * (a & f).sum() / f.sum(),
                "monto_detectado": d.monto[a & f].sum(), "monto_fraude": d.monto[f].sum()}
    met = {"modelo": medir(te, "alerta"), "regla": medir(te, "alerta_regla"), "ap": average_precision_score(te.fraude, te.puntaje), "umbral": umbral,
           "tasa_base": 100 * te.fraude.mean()}
    return t, met
