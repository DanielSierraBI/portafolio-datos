"""
ETL por proyecto: Extracción → Limpieza → Modelo estrella (data/processed/).

Cada función `etl_<proyecto>()` lee los archivos crudos, aplica las reglas de
limpieza (registradas en CAL) y devuelve un dict {nombre_tabla: DataFrame}.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from pipeline.config import RAW, PROCESSED, FECHA_FIN
from pipeline.limpieza import CAL, Limpiador, mes

CORTE = pd.Timestamp(FECHA_FIN)


def leer_csv(carpeta: str, archivo: str) -> pd.DataFrame:
    return pd.read_csv(RAW / carpeta / archivo, dtype=str, keep_default_na=True)


def dim_fecha(ini: pd.Timestamp, fin: pd.Timestamp) -> pd.DataFrame:
    meses = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
    d = pd.DataFrame({"fecha": pd.date_range(ini, fin, freq="D")})
    d["anio"] = d.fecha.dt.year
    d["mes_num"] = d.fecha.dt.month
    d["mes"] = mes(d.fecha)
    d["mes_nombre"] = d.mes_num.map(lambda m: meses[m - 1])
    d["trimestre"] = "T" + d.fecha.dt.quarter.astype(str)
    d["dia_semana"] = d.fecha.dt.dayofweek + 1
    return d


# ---------------------------------------------------------------- 01 gerencial
def etl_gerencial():
    p = "gerencial"
    lim =(Limpiador(leer_csv(p, "pedidos.csv"), p, "fact_pedidos")
           .duplicados(["nro_pedido"]).fechas(["fecha_pedido"]).texto(["zona", "rubro", "estado"])
           .numeros(["monto_usd", "cantidad"])
           .nulos(["zona"], "imputar", "Sin zona").nulos(["proveedor"], "imputar", "Sin proveedor"))
    lim.filtro(lim.df["estado"] != "Anulado", "Pedidos anulados excluidos")
    ped = lim.df
    ped["mes"] = mes(ped.fecha_pedido)
    plan = leer_csv(p, "plan_compras.csv")
    plan["plan_usd"] = plan.plan_usd.astype(float)
    return {"fact_pedidos": ped, "fact_plan": plan,
            "dim_rubro": ped[["rubro"]].drop_duplicates().sort_values("rubro"),
            "dim_zona": ped[["zona"]].drop_duplicates().sort_values("zona")}


# ---------------------------------------------------------------- 02 entregas
def etl_entregas():
    p = "entregas"
    fechas = ["fecha_pedido", "fecha_despacho", "fecha_entrega", "fecha_prometida"]
    lim = (Limpiador(leer_csv(p, "pedidos_ecommerce.csv"), p, "fact_entregas")
           .duplicados(["id_pedido"]).fechas(fechas).texto(["ciudad", "transportista", "categoria"])
           .numeros(["items", "items_entregados", "valor_pedido", "costo_envio"]))
    d = lim.df
    lim.filtro(d.fecha_entrega.isna() | (d.fecha_entrega >= d.fecha_pedido), "Fecha de entrega anterior al pedido (excluida)")
    d = lim.df
    d["estado"] = np.where(d.fecha_entrega.isna(), "En tránsito", "Entregado")
    d["lead_time_dias"] = (d.fecha_entrega - d.fecha_pedido).dt.days
    d["dias_preparacion"] = (d.fecha_despacho - d.fecha_pedido).dt.days
    d["a_tiempo"] = d.fecha_entrega <= d.fecha_prometida
    d["completo"] = d["items_entregados"] >= d["items"]
    d["otif"] = d.a_tiempo & d.completo
    d["dias_atraso"] = (d.fecha_entrega - d.fecha_prometida).dt.days.clip(lower=0)
    d["mes"] = mes(d.fecha_pedido)
    return {"fact_entregas": d,
            "dim_ciudad": d[["ciudad"]].drop_duplicates(),
            "dim_transportista": d[["transportista"]].drop_duplicates()}


# ---------------------------------------------------------------- 03 ventas
def etl_ventas():
    p = "ventas"
    prod = leer_csv(p, "productos.csv")
    prod[["precio_lista", "costo_unitario"]] = prod[["precio_lista", "costo_unitario"]].astype(float)
    lim = (Limpiador(leer_csv(p, "ventas_pos.csv"), p, "fact_ventas")
           .duplicados(["nro_ticket"]).fechas(["fecha"]).texto(["canal", "tienda"])
           .numeros(["cantidad", "precio_unitario", "descuento"]))
    lim.filtro(lim.df.cantidad > 0, "Cantidades negativas o cero (devoluciones mal registradas)")
    v = lim.df.merge(prod[["sku", "categoria", "producto", "costo_unitario"]], on="sku", how="left")
    v["venta_bruta"] = v.cantidad * v.precio_unitario
    v["venta_neta"] = v.venta_bruta * (1 - v.descuento)
    v["costo"] = v.cantidad * v.costo_unitario
    v["margen"] = v.venta_neta - v.costo
    v["mes"] = mes(v.fecha)
    metas = leer_csv(p, "metas.csv")
    metas["meta_usd"] = metas.meta_usd.astype(float)
    return {"fact_ventas": v, "fact_metas": metas, "dim_producto": prod,
            "dim_tienda": v[["tienda"]].drop_duplicates(), "dim_vendedor": v[["vendedor", "tienda"]].drop_duplicates()}


# ---------------------------------------------------------------- 04 inventario
def etl_inventario():
    p = "inventario"
    mapa = {"codigo": "codigo", "tipo_movimiento": "tipo", "cant": "cantidad", "costo_unit": "costo_unitario"}
    archivos = sorted((RAW / p / "movimientos").glob("*.xlsx"))
    partes = []
    for a in archivos:  # extracción de N archivos Excel con encabezados distintos
        x = Limpiador(pd.read_excel(a, dtype=str), p, "fact_movimientos").columnas(mapa).df
        x["archivo_origen"] = a.name
        partes.append(x)
    CAL.anotar(p, "fact_movimientos", f"Archivos Excel consolidados ({len(archivos)})", len(archivos), len(archivos))
    lim = (Limpiador(pd.concat(partes, ignore_index=True), p, "fact_movimientos")
           .fechas(["fecha"]).texto(["codigo", "tipo", "bodega"]).numeros(["cantidad", "costo_unitario"]))
    lim.df["codigo"] = lim.df.codigo.str.upper()
    m = lim.df
    m["tipo"] = m.tipo.str.upper()
    # SALIDA resta; ENTRADA suma; AJUSTE ya trae su signo
    m["cantidad_neta"] = np.where(m.tipo == "SALIDA", -m.cantidad, m.cantidad)
    m["valor"] = m.cantidad_neta * m.costo_unitario
    m["mes"] = mes(m.fecha)
    mat = leer_csv(p, "materiales.csv")
    mat[["costo_ref", "stock_minimo"]] = mat[["costo_ref", "stock_minimo"]].astype(float)
    ini = leer_csv(p, "stock_inicial_2025.csv")
    ini["stock_inicial"] = ini.stock_inicial.astype(float)
    lim2 = (Limpiador(leer_csv(p, "ordenes_compra.csv"), p, "fact_ordenes_compra")
            .duplicados(["nro_oc"]).fechas(["fecha_oc", "fecha_prometida", "fecha_recepcion"])
            .texto(["proveedor"]).numeros(["cantidad", "precio_unitario"]))
    oc = lim2.df
    oc["monto"] = oc.cantidad * oc.precio_unitario
    oc["recibida"] = oc.fecha_recepcion.notna()
    oc["dias_atraso"] = (oc.fecha_recepcion - oc.fecha_prometida).dt.days
    oc["a_tiempo"] = oc.dias_atraso <= 0
    oc["mes"] = mes(oc.fecha_oc)
    # stock actual por bodega y material
    stock = ini.merge(m.groupby(["bodega", "codigo"], as_index=False).cantidad_neta.sum(), on=["bodega", "codigo"], how="left")
    stock["stock_actual"] = stock.stock_inicial + stock.cantidad_neta.fillna(0)
    stock = stock.merge(mat, on="codigo", how="left")
    stock["valor_stock"] = stock.stock_actual * stock.costo_ref
    return {"fact_movimientos": m, "fact_ordenes_compra": oc, "fact_stock": stock, "dim_material": mat,
            "dim_proveedor": oc[["proveedor"]].drop_duplicates()}


# ---------------------------------------------------------------- 05 financiero
def etl_financiero():
    p = "financiero"
    lim = (Limpiador(leer_csv(p, "libro_mayor.csv"), p, "fact_libro_mayor")
           .duplicados(["asiento"]).fechas(["fecha"]).texto(["centro_costo"]).numeros(["monto"]))
    lm = lim.df
    pc = leer_csv(p, "plan_cuentas.csv")
    lm = lm.merge(pc[["cuenta", "grupo"]], on="cuenta", how="left")
    lm["mes"] = mes(lm.fecha)
    pp = leer_csv(p, "presupuesto.csv").merge(pc, on="cuenta", how="left")
    pp["presupuesto"] = pp.presupuesto.astype(float)
    return {"fact_libro_mayor": lm, "fact_presupuesto": pp, "dim_cuenta": pc}


# ---------------------------------------------------------------- 06 mantenimiento
def etl_mantenimiento():
    p = "mantenimiento"
    eq = leer_csv(p, "equipos.csv")
    lim = (Limpiador(leer_csv(p, "ordenes_trabajo.csv"), p, "fact_ordenes_trabajo")
           .duplicados(["nro_ot"]).fechas(["fecha_programada", "fecha_cierre"])
           .texto(["tipo_mantenimiento", "estado"]).numeros(["horas_parada", "costo_usd"]))
    ot = lim.df.merge(eq, on="id_equipo", how="left")
    ot["dias_atraso"] = (ot.fecha_cierre.dt.normalize() - ot.fecha_programada).dt.days
    ot["preventivo_a_tiempo"] = (ot.tipo_mantenimiento == "Preventivo") & (ot.dias_atraso <= 3)
    ot["mes"] = mes(ot.fecha_programada)
    lim2 = (Limpiador(leer_csv(p, "horas_operacion.csv"), p, "fact_horas_operacion")
            .fechas(["fecha"]).numeros(["horas_operacion"]).nulos(["horas_operacion"], "imputar", 0))
    h = lim2.df.merge(eq, on="id_equipo", how="left")
    h["mes"] = mes(h.fecha)
    return {"fact_ordenes_trabajo": ot, "fact_horas_operacion": h, "dim_equipo": eq}


# ---------------------------------------------------------------- 07 consumo
def etl_consumo():
    p = "consumo"
    eq = leer_csv(p, "equipos.csv")
    lim = (Limpiador(leer_csv(p, "lecturas_diarias.csv"), p, "fact_consumo")
           .duplicados(["fecha", "id_equipo"]).fechas(["fecha"])
           .numeros(["horas", "galones_diesel", "kwh", "unidades_producidas"]))
    c = lim.df.merge(eq, on="id_equipo", how="left").sort_values(["id_equipo", "fecha"])
    c["mes"] = mes(c.fecha)
    pr = leer_csv(p, "precios.csv").astype({"precio_galon_diesel": float, "precio_kwh": float})
    c = c.merge(pr, on="mes", how="left")
    # imputación de lecturas nulas con la mediana móvil del propio equipo (no con cero)
    for col in ["galones_diesel", "kwh"]:
        nul = c[col].isna()
        med = c.groupby("id_equipo")[col].transform(lambda s: s.rolling(15, min_periods=3, center=True).median())
        c.loc[nul, col] = med[nul]
        CAL.anotar(p, "fact_consumo", f"Lecturas nulas imputadas (mediana móvil 15 días) · {col}", int(nul.sum()), len(c))
    c["costo_diesel"] = c.galones_diesel * c.precio_galon_diesel
    c["costo_energia"] = c.kwh * c.precio_kwh
    c["costo_total"] = c.costo_diesel + c.costo_energia
    # detección de anomalías: rendimiento por hora vs mediana móvil de 30 días del mismo equipo
    c["recurso"] = np.where(c.galones_diesel > 0, "Diésel", "Electricidad")
    c["consumo"] = np.where(c.recurso == "Diésel", c.galones_diesel, c.kwh)
    c["consumo_hora"] = c.consumo / c.horas.replace(0, np.nan)
    c["esperado_hora"] = c.groupby("id_equipo").consumo_hora.transform(lambda s: s.rolling(30, min_periods=7).median().shift(1))
    c["exceso_pct"] = (c.consumo_hora / c.esperado_hora - 1) * 100
    c["alerta"] = c.exceso_pct > 35
    return {"fact_consumo": c, "dim_equipo": eq, "dim_precios": pr}


# ---------------------------------------------------------------- 08 pronóstico
def etl_pronostico():
    from pipeline.modelos import pronostico_demanda
    p = "pronostico"
    lim = (Limpiador(leer_csv(p, "ventas_diarias.csv"), p, "fact_demanda")
           .fechas(["fecha"]).texto(["familia", "region", "quiebre_stock"]).numeros(["unidades"])
           .duplicados(["fecha", "familia", "region"]))
    d = lim.df.sort_values(["familia", "region", "fecha"]).reset_index(drop=True)
    cal = leer_csv(p, "calendario.csv")
    cal["fecha"], cal["feriado"] = pd.to_datetime(cal.fecha), cal.feriado.astype(int)
    pro = leer_csv(p, "promociones.csv")
    pro[["inicio", "fin"]] = pro[["inicio", "fin"]].apply(pd.to_datetime)
    promo = pd.concat([pd.DataFrame({"familia": x.familia, "fecha": pd.date_range(x.inicio, x.fin)}) for x in pro.itertuples()]).assign(promo=1)
    cal_f = cal.merge(pd.DataFrame({"familia": sorted(d.familia.unique())}), how="cross").merge(promo, on=["familia", "fecha"], how="left").fillna({"promo": 0})
    d = d.merge(cal_f, on=["familia", "fecha"], how="left")
    # venta ≠ demanda: en un quiebre de stock (o lectura nula) se estima con las semanas vecinas del mismo día
    d["dow"] = d.fecha.dt.dayofweek
    sin_dato, quiebre = d.unidades.isna(), d.quiebre_stock.str.upper() == "SI"
    d["demanda"] = d.unidades.where(~(sin_dato | quiebre))
    vecina = d.groupby(["familia", "region", "dow"]).demanda.transform(lambda s: s.rolling(9, min_periods=3, center=True).median())
    d["demanda"] = d.demanda.fillna(vecina)
    CAL.anotar(p, "fact_demanda", "Ventas nulas estimadas (mediana del mismo día de la semana)", int(sin_dato.sum()), len(d))
    CAL.anotar(p, "fact_demanda", "Quiebres de stock corregidos a demanda", int((quiebre & ~sin_dato).sum()), len(d))
    # semanas de lunes a domingo; la última semana incompleta se descarta
    lunes = lambda f: f - pd.to_timedelta(f.dt.dayofweek, unit="D")
    d["semana"], cal_f["semana"] = lunes(d.fecha), lunes(cal_f.fecha)
    sem = d.groupby(["semana", "familia", "region"], as_index=False).agg(demanda=("demanda", "sum"), venta=("unidades", "sum"), dias=("fecha", "nunique"))
    sem = sem[sem.dias == 7].drop(columns="dias")
    cal_s = cal_f.groupby(["semana", "familia"], as_index=False).agg(feriados=("feriado", "sum"), dias_promo=("promo", "sum"))
    fut, bt, met, imp, info = pronostico_demanda(sem, cal_s)
    return {"fact_demanda": d.drop(columns=["dow"]), "fact_demanda_semanal": sem, "fact_pronostico": fut, "fact_validacion": bt,
            "modelo_metricas": met, "modelo_variables": imp.rename_axis("variable").reset_index(name="importancia"),
            "modelo_info": pd.DataFrame([{"ganador": info["ganador"], **{f"{k}_{x}": v for k, q in info["q"].items() if isinstance(q, tuple) for x, v in zip(["min", "max"], q)},
                                          **{k: v for k, v in info["q"].items() if not isinstance(v, tuple)}}]),
            "dim_calendario_semanal": cal_s}


# ---------------------------------------------------------------- 09 riesgo
# Pérdida si el crédito cae (LGD): supuestos ilustrativos, se reemplazan con el historial de recuperación de cada entidad
LGD = {"Consumo": .60, "Microcrédito": .65, "Vehicular": .35}


def etl_riesgo():
    from pipeline.modelos import score_credito, detectar_fraude
    p = "riesgo"
    cli = (Limpiador(leer_csv(p, "clientes.csv"), p, "dim_cliente").duplicados(["id_cliente"]).texto(["ciudad", "ocupacion"])
           .numeros(["edad", "ingreso_mensual", "antiguedad_laboral_meses"]).df)
    cre = (Limpiador(leer_csv(p, "creditos.csv"), p, "dim_credito").duplicados(["id_credito"]).fechas(["fecha_desembolso"]).texto(["producto", "canal"])
           .numeros(["monto"]).df)
    num = ["plazo_meses", "tasa_anual", "cuota", "score_buro", "moras_ult_12m", "carga_financiera"]
    cre[num] = cre[num].astype(float)
    CAL.anotar(p, "dim_credito", "Score de buró ausente (el modelo usa la mediana)", int(cre.score_buro.isna().sum()), len(cre))
    cre = cre.merge(cli, on="id_cliente", how="left").sort_values("id_credito").reset_index(drop=True)
    car = (Limpiador(leer_csv(p, "cartera_mensual.csv"), p, "fact_cartera").duplicados(["fecha_corte", "id_credito"]).fechas(["fecha_corte"])
           .numeros(["saldo", "dias_mora"]).df)
    car = car.merge(cre[["id_credito", "producto", "canal", "ciudad", "fecha_desembolso", "monto"]], on="id_credito", how="left").sort_values(["id_credito", "fecha_corte"])
    car["mes"] = mes(car.fecha_corte)
    car["meses_vida"] = (car.fecha_corte.dt.year - car.fecha_desembolso.dt.year) * 12 + car.fecha_corte.dt.month - car.fecha_desembolso.dt.month
    car["tramo"] = pd.cut(car.dias_mora, [-1, 0, 30, 60, 90, 1e6], labels=["Al día", "1–30", "31–60", "61–90", "Más de 90"]).astype(str)
    # objetivo del modelo: ¿llegó a 90+ días en sus primeros 12 meses? Solo se conoce si ya pasaron 12 meses
    malo = car[(car.meses_vida <= 12) & (car.dias_mora > 90)].id_credito.unique()
    fin = car.fecha_corte.max()
    cre["malo_12m"] = cre.id_credito.isin(malo).astype(int)
    cre["observado_12m"] = ((fin.year - cre.fecha_desembolso.dt.year) * 12 + fin.month - cre.fecha_desembolso.dt.month) >= 12
    pds, prueba, met, coef = score_credito(cre)
    cre = cre.merge(pds, on="id_credito")
    # pérdida esperada del último corte = PD × LGD × saldo (si ya pasó de 90 días, PD = 100 %)
    ult = car[car.fecha_corte == fin].merge(cre[["id_credito", "pd_12m", "banda"]], on="id_credito")
    ult["pd"] = np.where(ult.dias_mora > 90, 1.0, np.where(ult.dias_mora > 0, np.maximum(ult.pd_12m, ult.dias_mora.map(lambda x: .15 if x <= 30 else .45 if x <= 60 else .75)), ult.pd_12m))
    ult["lgd"] = ult.producto.map(LGD)
    ult["perdida_esperada"] = ult.pd * ult.lgd * ult.saldo

    lim = (Limpiador(leer_csv(p, "transacciones.csv"), p, "fact_transacciones").duplicados(["id_transaccion"]).fechas(["fecha_hora"]).texto(["canal"])
           .numeros(["monto", "dispositivo_nuevo", "exterior", "fraude"]))
    lim.filtro(lim.df.monto > 0, "Montos negativos (reversos mal registrados)")
    tx, met_f = detectar_fraude(lim.df)
    tx = tx.merge(cli[["id_cliente", "ciudad"]], on="id_cliente", how="left")
    tx["mes"] = mes(tx.fecha_hora)
    tx["patron_fraude"] = tx.patron_fraude.fillna("")
    metricas = pd.DataFrame([{"modelo": "Score de crédito", "metrica": k, "valor": v} for k, v in met.items()] +
                            [{"modelo": f"Fraude · {m}", "metrica": k, "valor": v} for m in ("modelo", "regla") for k, v in met_f[m].items()] +
                            [{"modelo": "Fraude · modelo", "metrica": k, "valor": met_f[k]} for k in ("ap", "umbral", "tasa_base")])
    return {"fact_cartera": car, "fact_transacciones": tx, "fact_perdida_esperada": ult, "dim_credito": cre, "dim_cliente": cli,
            "modelo_prueba_score": prueba, "modelo_metricas": metricas, "modelo_coeficientes": coef.rename_axis("variable").reset_index(name="peso")}


ETLS = {
    "gerencial": etl_gerencial, "entregas": etl_entregas, "ventas": etl_ventas, "inventario": etl_inventario,
    "financiero": etl_financiero, "mantenimiento": etl_mantenimiento, "consumo": etl_consumo,
    "pronostico": etl_pronostico, "riesgo": etl_riesgo,
}


def guardar_procesado(proyecto: str, tablas: dict[str, pd.DataFrame]):
    destino = PROCESSED / proyecto
    destino.mkdir(parents=True, exist_ok=True)
    for nombre, df in tablas.items():
        df.to_csv(destino / f"{nombre}.csv", index=False, encoding="utf-8")
