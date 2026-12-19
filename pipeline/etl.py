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


ETLS = {
    "gerencial": etl_gerencial, "entregas": etl_entregas, "ventas": etl_ventas, "inventario": etl_inventario,
    "financiero": etl_financiero, "mantenimiento": etl_mantenimiento, "consumo": etl_consumo,
}


def guardar_procesado(proyecto: str, tablas: dict[str, pd.DataFrame]):
    destino = PROCESSED / proyecto
    destino.mkdir(parents=True, exist_ok=True)
    for nombre, df in tablas.items():
        df.to_csv(destino / f"{nombre}.csv", index=False, encoding="utf-8")
