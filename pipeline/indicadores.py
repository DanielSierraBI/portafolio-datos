"""
Cálculo de KPIs y vistas para los dashboards HTML.

Cada `ind_<proyecto>(tablas)` devuelve un dict serializable a JSON:
{
  "titulo", "subtitulo", "filtro": {"nombre", "opciones"},
  "vistas": { opcion: {"kpis": [...], "graficos": [...]}, ... }
}
Los dashboards (dashboards/assets/dashboard.js) dibujan cualquier proyecto con este formato.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from pipeline.limpieza import safe_div

MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


# ----------------------------------------------------------------- utilidades
def r(x, n=2):
    """Redondeo seguro para JSON (NaN → None)."""
    if x is None:
        return None
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if np.isnan(x) or np.isinf(x) else round(x, n)


def etiqueta_mes(m: str) -> str:
    a, mm = m.split("-")
    return f"{MESES[int(mm) - 1]} {a[2:]}"


def kpi(label, valor, fmt="num", ref=None, mejor="up", nota=None):
    """fmt: usd | num | pct | dias | horas.  ref: valor del periodo de comparación."""
    d = {"label": label, "valor": r(valor), "fmt": fmt}
    if ref is not None and valor is not None and r(ref):
        d["delta"] = r((valor - ref) if fmt.startswith("pct") else (valor / ref - 1) * 100, 1)
        d["delta_tipo"] = "pp" if fmt.startswith("pct") else "%"
        d["mejor"] = mejor
    if nota:
        d["nota"] = nota
    return d


def linea(id_, titulo, labels, series, fmt="num", nota=None):
    return {"id": id_, "tipo": "linea", "titulo": titulo, "labels": labels, "fmt": fmt, "nota": nota,
            "series": [{"nombre": n, "datos": [r(v) for v in d]} for n, d in series]}


def barras(id_, titulo, labels, series, fmt="num", horizontal=False, nota=None, signo=False, ancho=1):
    return {"id": id_, "tipo": "barras", "horizontal": horizontal, "titulo": titulo, "labels": list(map(str, labels)),
            "fmt": fmt, "nota": nota, "signo": signo, "ancho": ancho,
            "series": [{"nombre": n, "datos": [r(v) for v in d]} for n, d in series]}


def tabla(id_, titulo, df: pd.DataFrame, fmts: dict, nota=None, ancho=2, colores=None, pos_bueno=None):
    """colores: {columna: modo} para pintar verde/rojo con flecha.
         "sube_bueno" → aumento verde, disminución roja
         "sube_malo"  → aumento rojo, disminución verde (costos, atrasos, precios)
         "meta"       → ≥ 100 % verde, < 100 % rojo (cumplimientos)
         "por_fila"   → aumento bueno solo en las filas de pos_bueno (estado de resultados)"""
    colores = colores or {}
    return {"id": id_, "tipo": "tabla", "titulo": titulo, "nota": nota, "ancho": ancho, "pos_bueno": pos_bueno or [],
            "columnas": [{"nombre": c, "fmt": fmts.get(c, "txt"), "color": colores.get(c)} for c in df.columns],
            "filas": [[r(v) if fmts.get(c, "txt") != "txt" else str(v) for c, v in zip(df.columns, fila)]
                      for fila in df.itertuples(index=False)]}


def por_anio(df, col_fecha, fn, extra_ref=True):
    """Vistas Todos / 2025 / 2026. La vista 2026 se compara con ene–nov 2025 (mismo periodo)."""
    ult = df[col_fecha].max()
    vistas = {"Todos": fn(df, None)}
    for anio in sorted(df[col_fecha].dt.year.unique()):
        d = df[df[col_fecha].dt.year == anio]
        ref = None
        if extra_ref and anio > df[col_fecha].dt.year.min():
            prev = df[df[col_fecha].dt.year == anio - 1]
            ref = prev[prev[col_fecha] <= ult - pd.DateOffset(years=1)]
        vistas[str(anio)] = fn(d, ref)
    return vistas


def serie_mensual(df, col_mes, valor, agg="sum"):
    s = df.groupby(col_mes)[valor].agg(agg).sort_index()
    return [etiqueta_mes(m) for m in s.index], s.values


# ======================================================= 01 GERENCIAL
def ind_gerencial(t):
    ped, plan = t["fact_pedidos"].copy(), t["fact_plan"]
    ult = ped.fecha_pedido.max()
    ped["anio"] = ped.fecha_pedido.dt.year
    # periodo comparable: mismos meses en ambos años
    comp = ped[ped.fecha_pedido.dt.month <= ult.month]

    def vista(z):
        d = ped if z is None else ped[ped.zona == z]
        c = comp if z is None else comp[comp.zona == z]
        p = plan if z is None else plan[plan.zona == z]
        a25, a26 = c[c.anio == 2025], c[c.anio == 2026]
        plan26 = p[p.mes.str.startswith("2026")].plan_usd.sum()
        m = d.groupby([d.anio, d.fecha_pedido.dt.month]).monto_usd.sum().unstack(0)
        rub = c.groupby(["rubro", "anio"]).monto_usd.sum().unstack().fillna(0).sort_values(2026, ascending=False)
        rub["var"] = (rub[2026] / rub[2025] - 1) * 100
        prov = d[d.anio == 2026].groupby("proveedor").monto_usd.sum().nlargest(10).sort_values()
        tz = c.groupby(["zona", "anio"]).monto_usd.sum().unstack().fillna(0)
        tz["Variación %"] = (tz[2026] / tz[2025] - 1) * 100
        pz = plan[plan.mes.str.startswith("2026")].groupby("zona").plan_usd.sum()
        tz["Cumplimiento plan 2026 %"] = tz[2026] / pz.reindex(tz.index) * 100
        tz = tz.sort_index(key=lambda i: i == "Sin zona")  # "Sin zona" al final
        tz = tz.reset_index().rename(columns={"zona": "Zona", 2025: f"2025 (ene–{MESES[ult.month-1]})", 2026: "2026"})
        return {
            "kpis": [
                kpi("Compras 2026", a26.monto_usd.sum(), "usd", a25.monto_usd.sum(), nota=f"vs ene–{MESES[ult.month-1]} 2025"),
                kpi("Pedidos 2026", len(a26), "num", len(a25)),
                kpi("Monto promedio por pedido", a26.monto_usd.mean(), "usd", a25.monto_usd.mean(), mejor="down"),
                kpi("Ejecución del plan 2026", safe_div(a26.monto_usd.sum(), plan26) * 100, "pct1",
                    nota="compras reales / plan anual a la fecha"),
                kpi("Proveedores activos 2026", a26.loc[a26.proveedor != "Sin proveedor", "proveedor"].nunique(), "num"),
            ],
            "graficos": [
                linea("mensual", "Compras mensuales · 2025 vs 2026", MESES,
                      [("2025", m.get(2025, pd.Series()).reindex(range(1, 13)).values),
                       ("2026", m.get(2026, pd.Series()).reindex(range(1, 13)).values)], "usd"),
                barras("rubro", f"Compras por rubro · ene–{MESES[ult.month-1]}", rub.index[::-1],
                       [("2025", rub[2025].values[::-1]), ("2026", rub[2026].values[::-1])], "usd", horizontal=True),
                barras("var_rubro", "Variación por rubro 2026 vs 2025", rub.sort_values("var").index,
                       [("Variación", rub.sort_values("var")["var"].values)], "pct1", horizontal=True, signo=True),
                barras("prov", "Top 10 proveedores 2026", prov.index, [("Compras", prov.values)], "usd", horizontal=True),
                tabla("zonas", "Resumen por zona", tz,
                      {c: ("txt" if c == "Zona" else "pct1s" if c == "Variación %" else "pct1" if "%" in c else "usd") for c in tz.columns},
                      colores={"Variación %": "sube_bueno", "Cumplimiento plan 2026 %": "meta"}),
            ]}

    zonas = [z for z in sorted(ped.zona.unique()) if z != "Sin zona"]
    return {"titulo": "Gestión anual · Comparativo 2025 vs 2026",
            "subtitulo": "Compras de maquinaria y repuestos por rubro, zona y proveedor",
            "filtro": {"nombre": "Zona", "opciones": ["Todas"] + zonas},
            "vistas": {"Todas": vista(None), **{z: vista(z) for z in zonas}}}


# ======================================================= 02 ENTREGAS
def ind_entregas(t):
    e = t["fact_entregas"]

    def vista(d, ref):
        ent = d[d.estado == "Entregado"]
        re_ = ref[ref.estado == "Entregado"] if ref is not None else None
        otif_m = ent.groupby("mes").otif.mean() * 100
        lt_m = ent.groupby("mes").lead_time_dias.mean()
        tr = ent.groupby("transportista").agg(Pedidos=("id_pedido", "count"), OTIF=("otif", "mean"),
                                              Lead=("lead_time_dias", "mean"), Atraso=("dias_atraso", lambda s: s[s > 0].mean()),
                                              Costo=("costo_envio", "mean")).sort_values("OTIF", ascending=False)
        tr["OTIF"] *= 100
        tr = tr.reset_index().rename(columns={"transportista": "Transportista", "OTIF": "OTIF %", "Lead": "Lead time (días)",
                                              "Atraso": "Atraso prom. cuando llega tarde (días)", "Costo": "Costo envío prom."})
        ci = ent.groupby("ciudad").lead_time_dias.mean().sort_values()
        cat = ent.groupby("categoria").otif.mean().sort_values() * 100
        etapas = pd.Series({"Preparación (pedido → despacho)": ent.dias_preparacion.mean(),
                            "Tránsito (despacho → entrega)": (ent.lead_time_dias - ent.dias_preparacion).mean()})
        def k(f, escala=1):
            v = f(ent) * escala
            return v, (f(re_) * escala if re_ is not None else None)
        otif, otif_r = k(lambda x: x.otif.mean(), 100)
        lt, lt_r = k(lambda x: x.lead_time_dias.mean())
        tarde, tarde_r = k(lambda x: 1 - x.a_tiempo.mean(), 100)
        ce, ce_r = k(lambda x: x.costo_envio.mean())
        return {
            "kpis": [
                kpi("Pedidos", len(d), "num", len(ref) if ref is not None else None),
                kpi("OTIF (a tiempo y completo)", otif, "pct1", otif_r),
                kpi("Lead time promedio", lt, "dias", lt_r, mejor="down"),
                kpi("Entregas tardías", tarde, "pct1", tarde_r, mejor="down"),
                kpi("Costo de envío promedio", ce, "usd2", ce_r, mejor="down"),
            ],
            "graficos": [
                linea("otif", "OTIF mensual", [etiqueta_mes(m) for m in otif_m.index], [("OTIF %", otif_m.values)], "pct1",
                      nota="Bajan en noviembre–diciembre por los picos de demanda"),
                linea("lead", "Lead time mensual (días)", [etiqueta_mes(m) for m in lt_m.index], [("Lead time", lt_m.values)], "dias"),
                barras("etapas", "¿Dónde se va el tiempo? (días promedio)", etapas.index, [("Días", etapas.values)], "dias", horizontal=True),
                barras("ciudad", "Lead time por ciudad (días)", ci.index, [("Lead time", ci.values)], "dias", horizontal=True),
                barras("cat", "OTIF por categoría", cat.index, [("OTIF %", cat.values)], "pct1", horizontal=True),
                tabla("transp", "Desempeño por transportista", tr,
                      {"Pedidos": "num", "OTIF %": "pct1", "Lead time (días)": "dias", "Atraso prom. cuando llega tarde (días)": "dias",
                       "Costo envío prom.": "usd"}),
            ]}

    return {"titulo": "Tiempos de entrega y cumplimiento de pedidos",
            "subtitulo": "E-commerce · ciclo pedido → despacho → entrega",
            "filtro": {"nombre": "Año", "opciones": ["Todos", "2025", "2026"]},
            "vistas": por_anio(e, "fecha_pedido", vista)}


# ======================================================= 03 VENTAS
def ind_ventas(t):
    v, metas = t["fact_ventas"], t["fact_metas"]

    def vista(d, ref):
        ms = d.mes.unique()
        mt = metas[metas.mes.isin(ms)]
        venta, meta = d.venta_neta.sum(), mt.meta_usd.sum()
        tickets = d.nro_ticket.nunique()
        f = lambda x: (x.venta_neta.sum(), x.nro_ticket.nunique(), x.margen.sum() / x.venta_neta.sum() * 100, x.cantidad.sum())
        rv = f(ref) if ref is not None else (None,) * 4
        vm = d.groupby("mes").venta_neta.sum()
        mm = mt.groupby("mes").meta_usd.sum().reindex(vm.index)
        ti = d.groupby("tienda").venta_neta.sum()
        ti_meta = mt.groupby("tienda").meta_usd.sum()
        tt = pd.DataFrame({"Ventas": ti, "Meta": ti_meta, "Cumplimiento %": ti / ti_meta * 100,
                           "Margen %": d.groupby("tienda").margen.sum() / ti * 100,
                           "Ticket prom.": ti / d.groupby("tienda").nro_ticket.nunique()}).sort_values("Ventas", ascending=False)
        if ref is not None:  # variación contra el mismo periodo del año anterior
            tt.insert(3, "Var. vs año anterior %", (ti / ref.groupby("tienda").venta_neta.sum() - 1) * 100)
            tt = tt.sort_values("Ventas", ascending=False)
        tt = tt.reset_index().rename(columns={"tienda": "Tienda"})
        cat = d.groupby("categoria").agg(v=("venta_neta", "sum"), m=("margen", "sum")).sort_values("v")
        canal = d.groupby("canal").venta_neta.sum().sort_values()
        top = (d.groupby(["producto", "categoria"]).agg(Unidades=("cantidad", "sum"), Ventas=("venta_neta", "sum"), m=("margen", "sum"))
               .nlargest(10, "Ventas").reset_index())
        top["Margen %"] = top.m / top.Ventas * 100
        top = top.drop(columns="m").rename(columns={"producto": "Producto", "categoria": "Categoría"})
        vend = d.groupby("vendedor").venta_neta.sum().nlargest(10).sort_values()
        return {
            "kpis": [
                kpi("Ventas netas", venta, "usd", rv[0]),
                kpi("Cumplimiento de meta", venta / meta * 100, "pct1"),
                kpi("Ticket promedio", venta / tickets, "usd", rv[0] / rv[1] if rv[1] else None),
                kpi("Margen bruto", d.margen.sum() / venta * 100, "pct1", rv[2]),
                kpi("Unidades vendidas", d.cantidad.sum(), "num", rv[3]),
            ],
            "graficos": [
                linea("mensual", "Ventas vs meta mensual", [etiqueta_mes(m) for m in vm.index],
                      [("Ventas", vm.values), ("Meta", mm.values)], "usd"),
                barras("cat", "Ventas por categoría", cat.index, [("Ventas", cat.v.values)], "usd", horizontal=True),
                barras("canal", "Ventas por canal", canal.index, [("Ventas", canal.values)], "usd", horizontal=True),
                barras("margen_cat", "Margen bruto por categoría", cat.index, [("Margen %", (cat.m / cat.v * 100).values)], "pct1", horizontal=True),
                barras("vend", "Top 10 vendedores", vend.index, [("Ventas", vend.values)], "usd", horizontal=True),
                tabla("tiendas", "Desempeño por tienda", tt, {"Ventas": "usd", "Meta": "usd", "Cumplimiento %": "pct1", "Var. vs año anterior %": "pct1s",
                                                             "Margen %": "pct1", "Ticket prom.": "usd"},
                      colores={"Cumplimiento %": "meta", "Var. vs año anterior %": "sube_bueno"}),
                tabla("top", "Top 10 productos", top, {"Unidades": "num", "Ventas": "usd", "Margen %": "pct1"}),
            ]}

    return {"titulo": "Dashboard comercial · Ventas retail",
            "subtitulo": "7 tiendas · ventas, metas, margen y canales",
            "filtro": {"nombre": "Año", "opciones": ["Todos", "2025", "2026"]},
            "vistas": por_anio(v, "fecha", vista)}


# ======================================================= 04 INVENTARIO
def ind_inventario(t):
    mv, oc, st, mat = t["fact_movimientos"], t["fact_ordenes_compra"], t["fact_stock"], t["dim_material"]
    # stock actual consolidado y materiales bajo mínimo (por bodega)
    bajo = st[st.stock_actual < st.stock_minimo].copy()
    bajo["Faltante"] = bajo.stock_minimo - bajo.stock_actual
    bajo = bajo.sort_values("Faltante", ascending=False).head(15)
    bajo_t = bajo[["codigo", "descripcion", "familia", "bodega", "stock_actual", "stock_minimo", "Faltante"]].rename(columns={
        "codigo": "Código", "descripcion": "Material", "familia": "Familia", "bodega": "Bodega",
        "stock_actual": "Stock actual", "stock_minimo": "Stock mínimo"})

    def vista(d, ref):
        o = oc[oc.mes.isin(d.mes.unique())]
        o_ref = oc[oc.mes.isin(ref.mes.unique())] if ref is not None else None
        sal = d[d.tipo == "SALIDA"]
        consumo_val = -sal.valor.sum()
        meses = d.mes.nunique()
        valor_stock = st.valor_stock.sum()
        rot = consumo_val / meses * 12 / valor_stock
        rec = o[o.recibida]
        ent_m = d[d.tipo == "ENTRADA"].groupby("mes").valor.sum()
        sal_m = -sal.groupby("mes").valor.sum()
        prov = rec.groupby("proveedor").agg(OCs=("nro_oc", "count"), Monto=("monto", "sum"), AT=("a_tiempo", "mean"),
                                           Atraso=("dias_atraso", lambda s: s[s > 0].mean()))
        # variación de precio de cada proveedor vs precio promedio del mismo material
        pm = oc.groupby("codigo").precio_unitario.mean()
        rec = rec.assign(vp=(rec.precio_unitario / rec.codigo.map(pm) - 1) * 100)
        prov["Precio vs promedio %"] = rec.groupby("proveedor").vp.mean()
        prov["AT"] *= 100
        prov = prov.sort_values("Monto", ascending=False).reset_index().rename(columns={
            "proveedor": "Proveedor", "AT": "Entregas a tiempo %", "Atraso": "Atraso prom. (días)"})
        fam_cons = -sal.merge(mat[["codigo", "familia"]], on="codigo").groupby("familia").valor.sum()
        fam_stock = st.groupby("familia").valor_stock.sum()
        rot_f = (fam_cons / meses * 12 / fam_stock).sort_values()
        dias_inv = valor_stock / (consumo_val / (meses * 30.4))
        return {
            "kpis": [
                kpi("Compras recibidas", rec.monto.sum(), "usd", o_ref[o_ref.recibida].monto.sum() if o_ref is not None else None, mejor="down"),
                kpi("Valor del inventario actual", valor_stock, "usd", nota="al cierre de los datos"),
                kpi("Rotación anual", rot, "dec", nota="consumo anualizado / inventario"),
                kpi("Días de inventario", dias_inv, "dias"),
                kpi("Entregas a tiempo de proveedores", rec.a_tiempo.mean() * 100, "pct1",
                    o_ref[o_ref.recibida].a_tiempo.mean() * 100 if o_ref is not None else None),
                kpi("Materiales bajo mínimo", int((st.stock_actual < st.stock_minimo).sum()), "num", mejor="down", nota="combinaciones material–bodega"),
            ],
            "graficos": [
                linea("flujo", "Entradas vs salidas de inventario (USD)", [etiqueta_mes(m) for m in ent_m.index],
                      [("Entradas", ent_m.values), ("Salidas", sal_m.reindex(ent_m.index).values)], "usd"),
                barras("prov", "Compras por proveedor", prov.Proveedor[::-1], [("Compras", prov.Monto[::-1].values)], "usd", horizontal=True),
                barras("rot", "Rotación anual por familia", rot_f.index, [("Rotación", rot_f.values)], "dec", horizontal=True),
                tabla("prov_t", "Desempeño de proveedores", prov, {"OCs": "num", "Monto": "usd", "Entregas a tiempo %": "pct1",
                                                                   "Atraso prom. (días)": "dias", "Precio vs promedio %": "pct1s"},
                      colores={"Precio vs promedio %": "sube_malo"},
                      nota="Precio vs promedio: cuánto cobra el proveedor frente al precio medio del mismo material"),
                tabla("bajo", "Stock crítico · materiales bajo mínimo", bajo_t,
                      {"Stock actual": "num", "Stock mínimo": "num", "Faltante": "num"}, nota="Foto al cierre; no cambia con el filtro"),
            ]}

    return {"titulo": "Inventario, compras y proveedores",
            "subtitulo": "3 bodegas · 90 materiales · 6 proveedores",
            "filtro": {"nombre": "Año", "opciones": ["Todos", "2025", "2026"]},
            "vistas": por_anio(mv, "fecha", vista)}


# ======================================================= 05 FINANCIERO
def ind_financiero(t):
    lm, pp = t["fact_libro_mayor"], t["fact_presupuesto"]
    signo = {"Ingresos": 1, "Costo de ventas": -1, "Gastos operativos": -1, "Depreciación": -1, "Gastos financieros": -1}

    def er(d_real, d_ppto):
        g = pd.DataFrame({"Real": d_real.groupby("grupo").monto.sum(), "Presupuesto": d_ppto.groupby("grupo").presupuesto.sum()})
        return g.reindex(list(signo)).fillna(0)

    def vista(d, ref):
        p = pp[pp.mes.isin(d.mes.unique())]
        g = er(d, p)
        ing, cv, go, dep, gf = g.Real.values
        ebitda = ing - cv - go
        util = ebitda - dep - gf
        gref = er(ref, pp[pp.mes.isin(ref.mes.unique())]) if ref is not None else None
        ebitda_ref = (gref.Real.iloc[0] - gref.Real.iloc[1] - gref.Real.iloc[2]) if gref is not None else None
        gasto_real = g.Real.iloc[1:].sum()
        gasto_ppto = g.Presupuesto.iloc[1:].sum()
        # estado de resultados
        filas = []
        def fila(nombre, real, ppto):
            filas.append([nombre, real, ppto, real - ppto, (real / ppto - 1) * 100 if ppto else np.nan])
        for nombre in ["Ingresos", "Costo de ventas"]:
            fila(nombre, g.Real[nombre], g.Presupuesto[nombre])
        fila("Utilidad bruta", ing - cv, g.Presupuesto.iloc[0] - g.Presupuesto.iloc[1])
        fila("Gastos operativos", go, g.Presupuesto["Gastos operativos"])
        fila("EBITDA", ebitda, g.Presupuesto.iloc[0] - g.Presupuesto.iloc[1] - g.Presupuesto.iloc[2])
        fila("Depreciación", dep, g.Presupuesto["Depreciación"])
        fila("Gastos financieros", gf, g.Presupuesto["Gastos financieros"])
        fila("Utilidad neta", util, g.Presupuesto.iloc[0] - g.Presupuesto.iloc[1:].sum())
        ert = pd.DataFrame(filas, columns=["Concepto", "Real", "Presupuesto", "Desviación", "Desviación %"])
        # mensual
        rm = d.assign(s=d.grupo.map(signo) * d.monto)
        ing_m = rm[rm.grupo == "Ingresos"].groupby("mes").monto.sum()
        ppto_m = p[p.grupo == "Ingresos"].groupby("mes").presupuesto.sum().reindex(ing_m.index)
        ebitda_m = rm[rm.grupo.isin(["Ingresos", "Costo de ventas", "Gastos operativos"])].groupby("mes").s.sum()
        # desviación por cuenta de costo/gasto
        cta = pd.DataFrame({"real": d[d.grupo != "Ingresos"].groupby("nombre_cuenta").monto.sum(),
                            "ppto": p[p.grupo != "Ingresos"].groupby("nombre_cuenta").presupuesto.sum()})
        cta["desv"] = cta.real - cta.ppto
        cta = cta.sort_values("desv")
        cc = d[d.grupo != "Ingresos"].groupby("centro_costo").monto.sum().sort_values()
        return {
            "kpis": [
                kpi("Ingresos", ing, "usd", gref.Real.iloc[0] if gref is not None else None),
                kpi("EBITDA", ebitda, "usd", ebitda_ref),
                kpi("Margen EBITDA", ebitda / ing * 100, "pct1", ebitda_ref / gref.Real.iloc[0] * 100 if gref is not None else None),
                kpi("Utilidad neta", util, "usd"),
                kpi("Gasto vs presupuesto", (gasto_real / gasto_ppto - 1) * 100, "pct1s", mejor="down",
                    nota="+ significa gasto por encima del presupuesto"),
            ],
            "graficos": [
                linea("ing", "Ingresos reales vs presupuesto", [etiqueta_mes(m) for m in ing_m.index],
                      [("Real", ing_m.values), ("Presupuesto", ppto_m.values)], "usd"),
                linea("margen", "Margen EBITDA mensual", [etiqueta_mes(m) for m in ebitda_m.index],
                      [("Margen EBITDA %", (ebitda_m / ing_m * 100).values)], "pct1"),
                barras("desv", "Desviación vs presupuesto por cuenta (USD)", cta.index, [("Desviación", cta.desv.values)], "usd",
                       horizontal=True, signo="pos_malo", nota="Rojo: gasto por encima del presupuesto"),
                barras("cc", "Costos y gastos por centro de costo", cc.index, [("Gasto", cc.values)], "usd", horizontal=True),
                tabla("er", "Estado de resultados · real vs presupuesto", ert,
                      {"Real": "usd", "Presupuesto": "usd", "Desviación": "usd", "Desviación %": "pct1s"},
                      colores={"Desviación": "por_fila", "Desviación %": "por_fila"},
                      pos_bueno=[i for i, c in enumerate(ert.Concepto) if c in ("Ingresos", "Utilidad bruta", "EBITDA", "Utilidad neta")]),
            ]}

    return {"titulo": "Dashboard financiero",
            "subtitulo": "Estado de resultados, presupuesto y centros de costo",
            "filtro": {"nombre": "Año", "opciones": ["Todos", "2025", "2026"]},
            "vistas": por_anio(lm, "fecha", vista)}


# ======================================================= 06 MANTENIMIENTO
def ind_mantenimiento(t):
    ot, h = t["fact_ordenes_trabajo"], t["fact_horas_operacion"]

    def calc(o, hh):
        corr = o[(o.tipo_mantenimiento == "Correctivo")]
        prev = o[o.tipo_mantenimiento == "Preventivo"]
        h_op = hh.horas_operacion.sum()
        parada = o.horas_parada.sum()
        return dict(disp=h_op / (h_op + parada) * 100, mtbf=safe_div(h_op, len(corr)),
                    mttr=safe_div(corr.horas_parada.sum(), corr.horas_parada.notna().sum()),
                    cumpl=prev.preventivo_a_tiempo.mean() * 100, costo=o.costo_usd.sum(),
                    pend=int((o.estado == "Pendiente").sum()), fallas=len(corr))

    def vista(d, ref):
        hh = h[h.mes.isin(d.mes.unique())]
        k = calc(d, hh)
        kr = calc(ref, h[h.mes.isin(ref.mes.unique())]) if ref is not None else {}
        g = d.groupby(["mes", "tipo_mantenimiento"]).nro_ot.count().unstack().fillna(0)
        disp_m = (hh.groupby("mes").horas_operacion.sum() /
                  (hh.groupby("mes").horas_operacion.sum() + d.groupby("mes").horas_parada.sum())) * 100
        par = d.groupby("tipo").horas_parada.sum().sort_values()
        cos = d.groupby(["tipo", "tipo_mantenimiento"]).costo_usd.sum().unstack().fillna(0)
        cos = cos.loc[cos.sum(axis=1).sort_values().index]
        corr = d[d.tipo_mantenimiento == "Correctivo"]
        top = corr.groupby(["equipo", "tipo", "zona", "anio_compra"]).agg(
            Fallas=("nro_ot", "count"), Parada=("horas_parada", "sum"), Costo=("costo_usd", "sum")).nlargest(10, "Fallas").reset_index()
        hop = hh.groupby("equipo").horas_operacion.sum()
        top["MTBF (h)"] = top.equipo.map(hop) / top.Fallas
        top = top.rename(columns={"equipo": "Equipo", "tipo": "Tipo", "zona": "Zona", "anio_compra": "Año compra",
                                  "Parada": "Horas parada", "Costo": "Costo correctivo"})
        top["Año compra"] = top["Año compra"].astype(str)
        return {
            "kpis": [
                kpi("Disponibilidad", k["disp"], "pct1", kr.get("disp")),
                kpi("MTBF", k["mtbf"], "horas", kr.get("mtbf"), nota="horas de operación entre fallas"),
                kpi("MTTR", k["mttr"], "horas", kr.get("mttr"), mejor="down", nota="horas promedio para reparar"),
                kpi("Preventivos a tiempo", k["cumpl"], "pct1", kr.get("cumpl"), nota="ejecutados hasta 3 días después de lo programado"),
                kpi("Costo de mantenimiento", k["costo"], "usd", kr.get("costo"), mejor="down"),
                kpi("Órdenes pendientes", k["pend"], "num", mejor="down"),
            ],
            "graficos": [
                linea("ots", "Órdenes de trabajo por mes", [etiqueta_mes(m) for m in g.index],
                      [("Preventivo", g.get("Preventivo", 0).values), ("Correctivo", g.get("Correctivo", 0).values)], "num"),
                linea("disp", "Disponibilidad mensual", [etiqueta_mes(m) for m in disp_m.index], [("Disponibilidad %", disp_m.values)], "pct1"),
                barras("parada", "Horas de parada por tipo de equipo", par.index, [("Horas", par.values)], "horas", horizontal=True),
                barras("costo", "Costo por tipo de equipo", cos.index,
                       [("Preventivo", cos.get("Preventivo", 0).values), ("Correctivo", cos.get("Correctivo", 0).values)], "usd", horizontal=True),
                tabla("top", "Equipos con más fallas", top, {"Fallas": "num", "Horas parada": "horas", "Costo correctivo": "usd", "MTBF (h)": "horas"}),
            ]}

    return {"titulo": "Control de operatividad y mantenimiento",
            "subtitulo": "80 equipos · preventivo vs correctivo · disponibilidad",
            "filtro": {"nombre": "Año", "opciones": ["Todos", "2025", "2026"]},
            "vistas": por_anio(ot, "fecha_programada", vista)}


# ======================================================= 07 CONSUMO
def ind_consumo(t):
    c = t["fact_consumo"]

    def vista(d, ref):
        f = lambda x: (x.galones_diesel.sum(), x.kwh.sum(), x.costo_total.sum(), x.costo_total.sum() / x.unidades_producidas.sum())
        k, kr = f(d), (f(ref) if ref is not None else (None,) * 4)
        cm = d.groupby("mes")[["costo_diesel", "costo_energia"]].sum()
        cu = d.groupby("mes").costo_total.sum() / d.groupby("mes").unidades_producidas.sum()
        pr = d.groupby("mes").precio_galon_diesel.mean()
        zona = d.groupby("zona")[["costo_diesel", "costo_energia"]].sum()
        zona = zona.loc[zona.sum(axis=1).sort_values().index]
        tipo = d.groupby("tipo").costo_total.sum().sort_values()
        al = d[d.alerta].copy()
        al["exceso_usd"] = np.where(al.recurso == "Diésel",
                                    (al.consumo - al.esperado_hora * al.horas) * al.precio_galon_diesel,
                                    (al.consumo - al.esperado_hora * al.horas) * al.precio_kwh)
        alt = al.nlargest(12, "exceso_usd")[["fecha", "equipo", "zona", "recurso", "consumo_hora", "esperado_hora", "exceso_pct", "exceso_usd"]]
        alt["fecha"] = alt.fecha.dt.strftime("%Y-%m-%d")
        alt = alt.rename(columns={"fecha": "Fecha", "equipo": "Equipo", "zona": "Zona", "recurso": "Recurso",
                                  "consumo_hora": "Consumo/hora", "esperado_hora": "Esperado/hora", "exceso_pct": "Exceso %",
                                  "exceso_usd": "Costo del exceso"})
        return {
            "kpis": [
                kpi("Diésel consumido", k[0], "gal", kr[0], mejor="down"),
                kpi("Energía eléctrica", k[1], "kwh", kr[1], mejor="down"),
                kpi("Costo total energético", k[2], "usd", kr[2], mejor="down"),
                kpi("Costo por unidad producida", k[3], "usd3", kr[3], mejor="down"),
                kpi("Alertas de consumo anómalo", int(d.alerta.sum()), "num", mejor="down", nota=f"costo del exceso: ${al.exceso_usd.sum():,.0f}"),
            ],
            "graficos": [
                linea("costo", "Costo mensual por recurso", [etiqueta_mes(m) for m in cm.index],
                      [("Diésel", cm.costo_diesel.values), ("Electricidad", cm.costo_energia.values)], "usd"),
                linea("cu", "Costo energético por unidad producida", [etiqueta_mes(m) for m in cu.index], [("USD / unidad", cu.values)], "usd3",
                      nota="Sube en 2026 por el alza del diésel"),
                linea("precio", "Precio del diésel (USD / galón)", [etiqueta_mes(m) for m in pr.index], [("USD / galón", pr.values)], "usd2"),
                barras("zona", "Costo por zona", zona.index, [("Diésel", zona.costo_diesel.values), ("Electricidad", zona.costo_energia.values)],
                       "usd", horizontal=True),
                barras("tipo", "Costo por tipo de equipo", tipo.index, [("Costo", tipo.values)], "usd", horizontal=True),
                tabla("alertas", "Alertas con mayor costo de exceso", alt,
                      {"Consumo/hora": "dec", "Esperado/hora": "dec", "Exceso %": "pct1s", "Costo del exceso": "usd"},
                      colores={"Exceso %": "sube_malo"},
                      nota="Consumo por hora > 35 % sobre la mediana de los 30 días previos del mismo equipo"),
            ]}

    return {"titulo": "Monitoreo de consumo de combustible y energía",
            "subtitulo": "Diésel y electricidad · 80 equipos · detección de consumos anómalos",
            "filtro": {"nombre": "Año", "opciones": ["Todos", "2025", "2026"]},
            "vistas": por_anio(c, "fecha", vista)}


# ======================================================= 08 PRONÓSTICO
def _semana(f):
    return f"{f.day} {MESES[f.month - 1]} {str(f.year)[2:]}"


NOMBRES_VAR = {"lag52_rel": "Forma del año anterior", "dias_promo": "Días en promoción", "cos": "Época del año", "sen": "Época del año",
               "promo_prev": "Promociones del año anterior", "crec": "Crecimiento anual", "corto": "Tendencia del último mes",
               "h": "Semanas hacia adelante", "feriados": "Feriados", "feriados_prev": "Feriados"}


def ind_pronostico(t):
    sem, fut, bt, info = t["fact_demanda_semanal"], t["fact_pronostico"], t["fact_validacion"], t["modelo_info"].iloc[0]
    cal = t["dim_calendario_semanal"]
    imp = t["modelo_variables"].assign(v=lambda d: d.variable.map(NOMBRES_VAR).fillna("Familia de producto")).groupby("v").importancia.sum().sort_values() * 100
    w = lambda d, c: 100 * (d.real - d[c]).abs().sum() / d.real.sum()
    ing, gan = "Repetir año anterior", info.ganador
    otros = [m for m in ["Repetir año anterior", "Año ant. + tendencia", "Random Forest"]]

    def vista(fam):
        f_ = lambda d: d if fam is None else d[d.familia == fam]
        s, f, b = f_(sem), f_(fut), f_(bt)
        nivel = "total" if fam is None else "familia"
        lo, hi = info[f"{nivel}_min"], info[f"{nivel}_max"]
        real = s.groupby("semana").demanda.sum().sort_index()
        pro = f.groupby("semana").pronostico.sum().sort_index()
        prev = real.reindex(pro.index - pd.Timedelta(weeks=52)).to_numpy()
        ult = real.iloc[-52:]
        na = [None] * (len(ult) - 1)
        g1 = linea("pron", "Demanda semanal y pronóstico a 13 semanas (unidades)", [_semana(x) for x in ult.index.append(pro.index)],
                   [("Demanda real", list(ult.values) + [None] * len(pro)), ("Pronóstico", na + [ult.iloc[-1]] + list(pro.values))], "num",
                   nota="Zona sombreada: rango donde cayó 8 de cada 10 veces la demanda real en las pruebas")
        g1["series"][1]["punteado"] = True
        g1["banda"] = {"min": na + [r(ult.iloc[-1])] + [r(x * (1 + lo)) for x in pro.values], "max": na + [r(ult.iloc[-1])] + [r(x * (1 + hi)) for x in pro.values]}
        g1["ancho"] = 2
        v = b.groupby("semana")[["real", "pronostico"]].sum().sort_index()
        ex = b[b.pliegue == b.pliegue.max()]
        errs = [w(ex, m) for m in otros]
        reg = pd.DataFrame({"Próximas 13 semanas": f.groupby("region").pronostico.sum()})
        reg["Mismas semanas, año anterior"] = s[s.semana.isin(pro.index - pd.Timedelta(weeks=52))].groupby("region").demanda.sum()
        reg["Variación %"] = (reg.iloc[:, 0] / reg.iloc[:, 1] - 1) * 100
        reg["Error del modelo %"] = [w(ex[ex.region == x], "pronostico") for x in reg.index]
        reg = reg.sort_values("Próximas 13 semanas", ascending=False).reset_index().rename(columns={"region": "Región"})
        c = f_(cal[cal.semana.isin(pro.index)]).groupby("semana").agg(fe=("feriados", "max"), pr=("dias_promo", lambda x: (x > 0).sum()))
        plan = pd.DataFrame({"Semana del": [_semana(x) for x in pro.index], "Mínimo": pro.values * (1 + lo), "Pronóstico": pro.values, "Máximo": pro.values * (1 + hi),
                             "Año anterior": prev, "Feriados": c.fe.values, "Familias en promoción": c.pr.values})
        pico = pro.idxmax()
        return {"kpis": [
                    kpi("Demanda próximas 13 semanas", pro.sum(), "num", np.nansum(prev), nota="unidades, vs las mismas semanas del año anterior"),
                    kpi("Semana pico", pro.max(), "num", nota=f"semana del {_semana(pico)}"),
                    kpi("Error del pronóstico", errs[otros.index(gan)], "pct1", nota="por región y semana, en el trimestre de prueba (WAPE)"),
                    kpi("Error de repetir el año anterior", errs[0], "pct1", nota="la referencia a vencer"),
                    kpi("Sesgo", 100 * (ex.pronostico.sum() / ex.real.sum() - 1), "pct1s", nota="+ pronostica de más, − pronostica de menos")],
                "graficos": [g1,
                    linea("valida", "Prueba: lo que el modelo habría dicho vs lo que pasó", [_semana(x) for x in v.index],
                          [("Demanda real", v.real.values), ("Pronóstico hecho antes", v.pronostico.values)], "num", nota="Cada trimestre se pronosticó solo con datos anteriores a él"),
                    barras("modelos", "Error por método (menos es mejor)", otros[::-1], [("Error (WAPE)", errs[::-1])], "pct1", horizontal=True, nota="Último trimestre, que no se usó para elegir el modelo"),
                    barras("vars", "¿Qué mira el modelo?", imp.index, [("Peso en la decisión", imp.values)], "pct1", horizontal=True, nota="El modelo es uno solo para todas las familias"),
                    linea("hist", "Historia completa de la demanda semanal", [_semana(x) for x in real.index], [("Demanda", real.values)], "num"),
                    tabla("region", "Pronóstico por región", reg, {"Próximas 13 semanas": "num", "Mismas semanas, año anterior": "num", "Variación %": "pct1s", "Error del modelo %": "pct1"},
                          colores={"Variación %": "sube_bueno"}),
                    tabla("plan", "Plan semanal para compras e inventario", plan, {k: "num" for k in plan.columns[1:]}, nota="Usa el máximo para productos que no pueden faltar y el pronóstico para el resto")]}

    fams = sorted(sem.familia.unique())
    return {"titulo": "Pronóstico de demanda", "subtitulo": "5 familias de producto · 4 regiones · próximas 13 semanas",
            "filtro": {"nombre": "Familia", "opciones": ["Todas"] + fams}, "vistas": {"Todas": vista(None), **{x: vista(x) for x in fams}}}


# ======================================================= 09 RIESGO Y FRAUDE
def ind_riesgo(t):
    car, tx, pe, cre, pru = t["fact_cartera"], t["fact_transacciones"], t["fact_perdida_esperada"], t["dim_credito"], t["modelo_prueba_score"]
    M = {(a, b): v for a, b, v in t["modelo_metricas"].itertuples(index=False)}
    fin, ant = car.fecha_corte.max(), car.fecha_corte.max() - pd.DateOffset(years=1)
    c26, c25 = car[car.fecha_corte == fin], car[car.fecha_corte == ant]
    par = lambda d, n: 100 * d.saldo[d.dias_mora > n].sum() / d.saldo.sum()
    por = lambda d, col, n: d.assign(m=d.saldo.where(d.dias_mora > n, 0)).groupby(col)[["m", "saldo"]].sum().pipe(lambda g: 100 * g.m / g.saldo)
    meses = sorted(car.mes.unique())[6:]                      # los primeros meses tienen muy pocos créditos
    lm = [etiqueta_mes(m) for m in meses]
    p30, p90 = por(car, "mes", 30).reindex(meses), por(car, "mes", 90).reindex(meses)
    vs = f"vs {etiqueta_mes(ant.strftime('%Y-%m'))}"
    k_mora = [kpi("Cartera total", c26.saldo.sum(), "usd", c25.saldo.sum(), nota=vs),
              kpi("Cartera con más de 30 días de mora", par(c26, 30), "pct1", par(c25, 30), mejor="down", nota=vs),
              kpi("Cartera con más de 90 días de mora", par(c26, 90), "pct1", par(c25, 90), mejor="down", nota=vs)]
    k_pe = kpi("Pérdida esperada", pe.perdida_esperada.sum(), "usd", nota=f"{100 * pe.perdida_esperada.sum() / pe.saldo.sum():.1f} % de la cartera".replace(".", ","))
    g_mora = linea("par", "Morosidad de la cartera", lm, [("Más de 30 días", p30.values), ("Más de 90 días", p90.values)], "pct1")
    fr = tx[tx.fraude == 1]
    fm = fr.groupby("mes").monto.sum()
    te = tx[tx.periodo == "Prueba"]
    ftxt = "oct–nov 2026, meses que el modelo no vio"

    # ---- resumen
    seg = pe.groupby(["producto", "canal"]).agg(n=("saldo", "size"), s=("saldo", "sum"), p=("perdida_esperada", "sum"))
    seg["mora"] = por(c26, ["producto", "canal"], 30)
    seg["pp"] = 100 * seg.p / seg.s
    seg = seg.sort_values("p", ascending=False).reset_index()
    seg.columns = ["Producto", "Canal", "Créditos", "Saldo", "Pérdida esperada", "Mora > 30 días %", "Pérdida / saldo %"]
    f_seg = {"Créditos": "num", "Saldo": "usd", "Pérdida esperada": "usd", "Mora > 30 días %": "pct1", "Pérdida / saldo %": "pct1"}
    pp = pe.groupby("producto").perdida_esperada.sum().sort_values()
    resumen = {"kpis": k_mora + [k_pe, kpi("Fraude detectado", M["Fraude · modelo", "deteccion"], "pct1", nota=f"de los casos, {ftxt}")],
               "graficos": [g_mora,
                            linea("saldo", "Saldo de la cartera", lm, [("Saldo", car.groupby("mes").saldo.sum().reindex(meses).values)], "usd"),
                            barras("pe", "Pérdida esperada por producto", pp.index, [("Pérdida esperada", pp.values)], "usd", horizontal=True,
                                   nota="Probabilidad de impago × saldo × parte que no se recupera (supuesto: 60 % consumo, 65 % microcrédito, 35 % vehicular)"),
                            barras("fm", "Monto en transacciones fraudulentas por mes", [etiqueta_mes(m) for m in fm.index], [("Monto", fm.values)], "usd"),
                            tabla("seg", "Dónde está el riesgo de crédito", seg, f_seg)]}

    # ---- cartera
    orden = ["Al día", "1–30", "31–60", "61–90", "Más de 90"]
    tr = c26.groupby("tramo").saldo.sum().reindex(orden)
    d0 = cre.set_index("id_credito").fecha_desembolso
    prim = car[car.dias_mora > 90].groupby("id_credito").meses_vida.min()
    edad = (fin.year - d0.dt.year) * 12 + fin.month - d0.dt.month
    coh = pd.Series(np.select([d0 < "2025-01-01", d0 < "2025-07-01", d0 < "2026-01-01"], ["2024", "1.er semestre 2025", "2.º semestre 2025"], ""), index=d0.index)
    curvas = []
    for c in ["2024", "1.er semestre 2025", "2.º semestre 2025"]:
        ids = coh.index[coh == c]
        tope = edad[ids].min()
        curvas.append((c, [100 * (prim.reindex(ids) <= m).mean() if m <= tope else np.nan for m in range(3, 19)]))
    x = car.sort_values(["id_credito", "fecha_corte"]).assign(previo=lambda d: d.groupby("id_credito").tramo.shift())
    x = x[(x.fecha_corte > fin - pd.DateOffset(months=6)) & x.previo.notna()]
    mig = (pd.crosstab(x.previo, x.tramo, normalize="index") * 100).reindex(index=orden, columns=orden).fillna(0).reset_index().rename(columns={"previo": "Estaba en"})
    mig.columns = ["Estaba en"] + ["→ " + o for o in orden]
    ciu = por(c26, "ciudad", 30).sort_values()
    rueda = mig.iloc[1]["→ 31–60"]
    cartera = {"kpis": k_mora + [k_pe, kpi("Pasan de 1–30 a 31–60 días", rueda, "pct1", nota="cada mes, promedio de los últimos 6")],
               "graficos": [g_mora,
                            barras("tramos", "Saldo por días de atraso", orden, [("Saldo", tr.values)], "usd"),
                            linea("cosechas", "Créditos que llegaron a 90 días de mora, según cuándo se otorgaron", [f"mes {m}" for m in range(3, 19)], curvas, "pct1",
                                  nota="Compara cada grupo a la misma edad. El primer semestre de 2025 se deteriora más rápido"),
                            barras("ciudad", "Mora de más de 30 días por ciudad", ciu.index, [("Mora", ciu.values)], "pct1", horizontal=True),
                            tabla("mig", "Migración mensual: de qué tramo a cuál pasan los créditos", mig, {c: "pct1" for c in mig.columns[1:]},
                                  nota="Cada fila suma 100 %. Promedio de los últimos 6 meses"),
                            tabla("seg", "Detalle por producto y canal", seg, f_seg)]}

    # ---- score
    b = pru.groupby("banda").agg(n=("monto", "size"), est=("pd_12m", "mean"), real=("malo_12m", "mean"))
    co = t["modelo_coeficientes"]
    co = co[co.peso.abs() > .02].sort_values("peso")
    sim, orden_b = [], list("ABCDE")
    for i in range(5):
        ap = pru[pru.banda.isin(orden_b[:i + 1])]
        sim.append(["Solo " + orden_b[0] if i == 0 else f"A hasta {orden_b[i]}" + (" (todos)" if i == 4 else ""), 100 * len(ap) / len(pru), ap.monto.sum(), 100 * ap.malo_12m.mean(), ap.malo_12m.sum()])
    sim = pd.DataFrame(sim, columns=["Bandas que se aprueban", "Solicitudes aprobadas %", "Monto colocado", "Impago real %", "Créditos impagos"])
    hoy = pe.groupby("banda").agg(n=("saldo", "size"), s=("saldo", "sum"), p=("perdida_esperada", "sum"))
    score = {"kpis": [kpi("AUC en prueba", M["Score de crédito", "auc"], "dec", nota=f"0,5 es azar; el score de buró por sí solo logra {M['Score de crédito', 'auc_buro']:.2f}".replace("0.", "0,")),
                      kpi("KS", M["Score de crédito", "ks"], "dec", nota="separación entre buenos y malos pagadores (0 a 100)"),
                      kpi("Impago en banda A", b.real["A"] * 100, "pct1", nota="las solicitudes más seguras"),
                      kpi("Impago en banda E", b.real["E"] * 100, "pct1", nota="las solicitudes más riesgosas"),
                      kpi("Créditos de prueba", len(pru), "num", nota="otorgados de abr a nov 2025")],
             "graficos": [barras("bandas", "Impago estimado vs real por banda de riesgo", b.index, [("Estimado por el modelo", b.est.values * 100), ("Real a 12 meses", b.real.values * 100)], "pct1",
                                 nota="Impago: llegar a más de 90 días de mora en los primeros 12 meses"),
                          barras("saldo_b", "Cartera actual por banda", hoy.index, [("Saldo", hoy.s.values), ("Pérdida esperada", hoy.p.values)], "usd"),
                          barras("coef", "Qué sube y qué baja el riesgo", co.variable, [("Peso", co.peso.values)], "dec", horizontal=True, signo="pos_malo",
                                    nota="Rojo: aumenta el riesgo. Azul: lo reduce. Edad y ciudad se excluyeron para no discriminar"),
                          tabla("sim", "¿Qué pasa si cambio la política de aprobación?", sim, {"Solicitudes aprobadas %": "pct1", "Monto colocado": "usd", "Impago real %": "pct1", "Créditos impagos": "num"},
                                nota="Simulación sobre los créditos de prueba")]}

    # ---- fraude
    mo, re_ = [{k: M[f"Fraude · {q}", k] for k in ("deteccion", "precision", "alertas_dia", "monto_detectado", "monto_fraude", "alertas")} for q in ("modelo", "regla")]
    pat = te[te.fraude == 1].groupby("patron_fraude").agg(m=("alerta", "mean"), r=("alerta_regla", "mean")).sort_values("m") * 100
    hora = tx.groupby(tx.fecha_hora.dt.hour).fraude.mean() * 100
    can = (tx.groupby("canal").fraude.mean() * 100).sort_values()

    def motivo(a):
        m = []
        if a.ratio_monto > 4: m.append(f"monto {a.ratio_monto:.0f} veces lo habitual")
        if a.dispositivo_nuevo: m.append("dispositivo nuevo")
        if a.exterior: m.append("en el exterior")
        if a.madrugada: m.append("de madrugada")
        if a.tx_1h >= 2: m.append(f"{a.tx_1h + 1} operaciones en una hora")
        s = ", ".join(m) or "combinación inusual de señales"
        return s[0].upper() + s[1:]
    al = te[te.alerta].nlargest(15, "puntaje")
    alt = pd.DataFrame({"Fecha": al.fecha_hora.dt.strftime("%Y-%m-%d %H:%M"), "Cliente": al.id_cliente, "Canal": al.canal, "Monto": al.monto, "Habitual": al.mediana_previa, "Puntaje": al.puntaje * 100,
                        "Por qué se marcó": [motivo(a) for a in al.itertuples()], "Resultado": np.where(al.fraude == 1, "Fraude", "Falsa alarma")})
    fraude = {"kpis": [kpi("Fraudes detectados", mo["deteccion"], "pct1", nota=ftxt), kpi("Alertas acertadas", mo["precision"], "pct1", nota="las demás son falsas alarmas"),
                       kpi("Alertas por día", mo["alertas_dia"], "dec", nota="carga de trabajo del equipo revisor"),
                       kpi("Monto detectado", mo["monto_detectado"], "usd", nota=f"de ${mo['monto_fraude']:,.0f} en fraudes".replace(",", ".")),
                       kpi("Transacciones con fraude", M["Fraude · modelo", "tasa_base"], "dec", nota="por cada 100")],
              "graficos": [barras("vs", "Modelo vs regla fija", ["Fraudes detectados", "Alertas acertadas"], [("Modelo", [mo["deteccion"], mo["precision"]]), ("Regla fija", [re_["deteccion"], re_["precision"]])], "pct1",
                                  nota="Regla: monto 5 veces lo habitual con dispositivo nuevo, compra en el exterior o 3 operaciones en una hora"),
                           barras("pat", "Detección por tipo de fraude", pat.index, [("Modelo", pat.m.values), ("Regla fija", pat.r.values)], "pct1", horizontal=True),
                           barras("hora", "Fraude por hora del día", [f"{h}h" for h in hora.index], [("% de transacciones", hora.values)], "dec", nota="% de transacciones que son fraude, ene–nov 2026"),
                           barras("canal", "Fraude por canal", can.index, [("% de transacciones", can.values)], "dec", horizontal=True, nota="% de transacciones que son fraude, ene–nov 2026"),
                           tabla("alertas", "Alertas con mayor puntaje", alt, {"Monto": "usd2", "Habitual": "usd2", "Puntaje": "num"}, nota="Una alerta pide revisión humana; no bloquea ni acusa a nadie")]}
    return {"titulo": "Riesgo de crédito y fraude", "subtitulo": "7.000 créditos · 90 mil transacciones · morosidad, score y alertas",
            "filtro": {"nombre": "Vista", "opciones": ["Resumen", "Cartera", "Score de crédito", "Fraude"]},
            "vistas": {"Resumen": resumen, "Cartera": cartera, "Score de crédito": score, "Fraude": fraude}}


INDICADORES = {
    "gerencial": ind_gerencial, "entregas": ind_entregas, "ventas": ind_ventas, "inventario": ind_inventario,
    "financiero": ind_financiero, "mantenimiento": ind_mantenimiento, "consumo": ind_consumo,
    "pronostico": ind_pronostico, "riesgo": ind_riesgo,
}
