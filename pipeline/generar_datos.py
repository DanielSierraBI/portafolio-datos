"""
Generador de datos sintéticos para los 9 proyectos del portafolio.

Produce archivos CRUDOS en data/raw/, con los problemas típicos de datos reales
(para que el ETL tenga trabajo de verdad):
  - filas duplicadas
  - fechas en formatos mezclados (2025-03-01, 01/03/2025, 2025/03/01)
  - textos con mayúsculas/minúsculas y espacios inconsistentes
  - números como texto con separador de miles o coma decimal
  - nulos y valores imposibles (cantidades negativas, fechas invertidas)

Todos los datos son ficticios. Semilla fija → resultados reproducibles.
Uso:  python -m pipeline.generar_datos
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from pipeline.config import RAW, FECHA_INI, FECHA_FIN, SEMILLA

rng = np.random.default_rng(SEMILLA)
FECHAS = pd.date_range(FECHA_INI, FECHA_FIN, freq="D")


# ----------------------------------------------------------------------------
# Utilidades para "ensuciar" datos
# ----------------------------------------------------------------------------
def ensuciar_texto(s: pd.Series, p: float = 0.08) -> pd.Series:
    """Cambia mayúsculas y agrega espacios a una fracción p de los valores."""
    s = s.astype(object).copy()
    idx = rng.random(len(s)) < p
    variantes = [str.upper, str.lower, lambda x: f"  {x} ", lambda x: x.title() + " "]
    s[idx] = [variantes[rng.integers(len(variantes))](str(v)) for v in s[idx]]
    return s


def ensuciar_fechas(s: pd.Series, p: float = 0.15) -> pd.Series:
    """Escribe las fechas como texto, con formatos mezclados."""
    fmts = ["%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d"]
    out = s.dt.strftime("%Y-%m-%d").astype(object)
    idx = np.where(rng.random(len(s)) < p)[0]
    for i in idx:
        if pd.notna(s.iloc[i]):
            out.iloc[i] = s.iloc[i].strftime(fmts[rng.integers(1, 3)])
    return out


def ensuciar_numeros(s: pd.Series, p: float = 0.05) -> pd.Series:
    """Convierte algunos números en texto con formato local ('1.234,50' o '1,234.50')."""
    out = s.astype(object).copy()
    idx = np.where(rng.random(len(s)) < p)[0]
    for i in idx:
        v = s.iloc[i]
        if pd.isna(v):
            continue
        txt = f"{v:,.2f}"
        out.iloc[i] = txt.replace(",", "X").replace(".", ",").replace("X", ".") if rng.random() < .5 else txt
    return out


def meter_nulos(df: pd.DataFrame, cols: list[str], p: float = 0.02) -> pd.DataFrame:
    for c in cols:
        df.loc[rng.random(len(df)) < p, c] = np.nan
    return df


def duplicar(df: pd.DataFrame, p: float = 0.02) -> pd.DataFrame:
    dup = df.sample(frac=p, random_state=SEMILLA)
    return pd.concat([df, dup]).sample(frac=1, random_state=SEMILLA).reset_index(drop=True)


def estacional(fechas: pd.DatetimeIndex, amplitud=.18, pico_mes=12) -> np.ndarray:
    """Factor estacional suave: sube hacia pico_mes."""
    m = fechas.month.to_numpy()
    return 1 + amplitud * np.cos((m - pico_mes) / 12 * 2 * np.pi)


def guardar(df: pd.DataFrame, carpeta: str, nombre: str):
    destino = RAW / carpeta
    destino.mkdir(parents=True, exist_ok=True)
    df.to_csv(destino / nombre, index=False, encoding="utf-8")


ZONAS = ["Zona Norte", "Zona Sur", "Zona Centro", "Zona Península", "Zona El Oro"]


# ----------------------------------------------------------------------------
# 01 · Gerencial: pedidos por rubro y zona + plan anual
# ----------------------------------------------------------------------------
def gen_gerencial():
    rubros = {"Aireadores": 1800, "Bombas": 4200, "Motores": 2600, "Repuestos eléctricos": 320,
              "Tuberías": 540, "Lubricantes": 140, "Herramientas": 210, "Estructuras metálicas": 1500}
    proveedores = [f"Proveedor {c}" for c in "ABCDEFGHIJKL"]
    filas = []
    for f in FECHAS:
        n = rng.poisson(9 * (1.12 if f.year == 2026 else 1.0))
        for _ in range(n):
            rubro = rng.choice(list(rubros))
            cant = int(max(1, rng.lognormal(1.6, .7)))
            precio = rubros[rubro] * rng.normal(1.08 if f.year == 2026 else 1.0, .08)
            filas.append([f, rng.choice(ZONAS, p=[.26, .22, .2, .18, .14]), rubro,
                          rng.choice(proveedores, p=np.linspace(2, .4, 12) / np.linspace(2, .4, 12).sum()),
                          cant, round(cant * precio, 2), rng.choice(["Aprobado", "Entregado", "Anulado"], p=[.25, .7, .05])])
    df = pd.DataFrame(filas, columns=["fecha_pedido", "zona", "rubro", "proveedor", "cantidad", "monto_usd", "estado"])
    df.insert(0, "nro_pedido", [f"PED-{i:06d}" for i in range(1, len(df) + 1)])
    df["zona"] = ensuciar_texto(df["zona"])
    df["rubro"] = ensuciar_texto(df["rubro"])
    df["fecha_pedido"] = ensuciar_fechas(df["fecha_pedido"])
    df["monto_usd"] = ensuciar_numeros(df["monto_usd"])
    df = meter_nulos(df, ["proveedor", "zona"], .01)
    guardar(duplicar(df), "gerencial", "pedidos.csv")

    # Plan (presupuesto de compras) mensual por zona
    meses = pd.period_range(FECHA_INI, FECHA_FIN, freq="M")
    plan = []
    for m in meses:
        for z in ZONAS:
            plan.append([str(m), z, round(rng.normal(1, .05) * 455_000 * {"Zona Norte": 1.3, "Zona Sur": 1.1, "Zona Centro": 1.0,
                                                                            "Zona Península": .9, "Zona El Oro": .7}[z] * (1.1 if m.year == 2026 else 1), 2)])
    guardar(pd.DataFrame(plan, columns=["mes", "zona", "plan_usd"]), "gerencial", "plan_compras.csv")


# ----------------------------------------------------------------------------
# 02 · Supply chain / e-commerce: pedidos y entregas
# ----------------------------------------------------------------------------
def gen_entregas():
    ciudades = {"Guayaquil": (1, .30), "Quito": (2, .26), "Cuenca": (3, .12), "Manta": (3, .08), "Machala": (2, .08),
                "Ambato": (3, .06), "Loja": (4, .05), "Esmeraldas": (5, .05)}
    transp = {"Servientrega": (0.0, .35), "Tramaco": (0.4, .25), "Laar Courier": (0.8, .2), "Flota propia": (-0.3, .2)}
    cats = {"Tecnología": 180, "Hogar": 65, "Moda": 40, "Belleza": 28, "Deportes": 55, "Juguetes": 32}
    n = 42_000
    fp = rng.choice(FECHAS, n)
    fp = pd.to_datetime(fp)
    c = rng.choice(list(ciudades), n, p=[v[1] for v in ciudades.values()])
    t = rng.choice(list(transp), n, p=[v[1] for v in transp.values()])
    cat = rng.choice(list(cats), n, p=[.2, .22, .2, .14, .14, .1])
    # Picos de demanda (Black Friday / diciembre) generan retrasos
    pico = ((fp.month == 11) & (fp.day >= 20)) | (fp.month == 12)
    prep = rng.gamma(1.4, .8, n) + pico * rng.gamma(1.2, .9, n)
    transito = np.array([ciudades[x][0] for x in c]) + np.array([transp[x][0] for x in t]) + rng.gamma(1.2, .7, n) + pico * .8
    mejora = np.where(fp.year == 2026, .82, 1)  # el 2026 mejora el proceso
    f_desp = fp + pd.to_timedelta(np.round(prep * mejora), "D")
    f_ent = f_desp + pd.to_timedelta(np.round(transito * mejora), "D")
    prometida = fp + pd.to_timedelta(np.array([ciudades[x][0] for x in c]) + 3, "D")
    items = rng.integers(1, 6, n)
    df = pd.DataFrame({
        "id_pedido": [f"EC-{i:07d}" for i in range(1, n + 1)],
        "fecha_pedido": fp, "fecha_despacho": f_desp, "fecha_entrega": f_ent, "fecha_prometida": prometida,
        "ciudad": c, "transportista": t, "categoria": cat, "items": items,
        "items_entregados": np.where(rng.random(n) < .035, items - 1, items),
        "valor_pedido": np.round([cats[x] * rng.lognormal(0, .45) * k for x, k in zip(cat, items)], 2),
        "costo_envio": np.round(3.5 + np.array([ciudades[x][0] for x in c]) * 1.2 + rng.normal(0, .6, n), 2),
    }).sort_values("fecha_pedido")
    # pedidos aún no entregados (recientes) y algunos con fecha de entrega errónea
    reciente = df["fecha_entrega"] > pd.Timestamp(FECHA_FIN)
    df.loc[reciente, "fecha_entrega"] = pd.NaT
    err = rng.random(n) < .004
    df.loc[err, "fecha_entrega"] = df.loc[err, "fecha_pedido"] - pd.Timedelta(days=3)  # fecha invertida
    for col in ["fecha_pedido", "fecha_despacho", "fecha_entrega"]:
        df[col] = ensuciar_fechas(df[col], .1)
    df["fecha_prometida"] = df["fecha_prometida"].dt.strftime("%Y-%m-%d")
    df["ciudad"] = ensuciar_texto(df["ciudad"])
    df["transportista"] = ensuciar_texto(df["transportista"], .05)
    guardar(duplicar(df, .015), "entregas", "pedidos_ecommerce.csv")


# ----------------------------------------------------------------------------
# 03 · Ventas retail
# ----------------------------------------------------------------------------
def gen_ventas():
    tiendas = {"T01 Mall del Sol": 1.35, "T02 San Marino": 1.15, "T03 Riocentro Norte": 1.0, "T04 Policentro": .9,
               "T05 Quicentro": 1.25, "T06 El Recreo": .75, "T07 Mall del Río": .85}
    productos = []
    PREF = {"Calzado": "CAL", "Ropa hombre": "RHO", "Ropa mujer": "RMU", "Accesorios": "ACC", "Deportiva": "DEP", "Infantil": "INF"}
    cat_cfg = {"Calzado": (45, .48), "Ropa hombre": (28, .55), "Ropa mujer": (32, .57), "Accesorios": (15, .62),
               "Deportiva": (38, .5), "Infantil": (20, .53)}
    for cat, (precio, margen) in cat_cfg.items():
        for i in range(1, 13):
            p = round(precio * rng.lognormal(0, .35), 2)
            productos.append([f"SKU-{PREF[cat]}{i:02d}", f"{cat} modelo {i:02d}", cat, p, round(p * (1 - margen) * rng.normal(1, .05), 2)])
    dprod = pd.DataFrame(productos, columns=["sku", "producto", "categoria", "precio_lista", "costo_unitario"])
    TIER = dict(zip(tiendas, [.9, .5, 0, -.3, .7, -.7, -.1]))     # tiendas premium venden productos más caros
    PROMO = dict(zip(tiendas, [.15, .2, .25, .35, .18, .42, .3]))  # y hacen menos descuentos
    vendedores = {t: [f"Vendedor {t[:3]}-{j}" for j in range(1, 5)] for t in tiendas}
    filas = []
    est = estacional(FECHAS, .22, 12)
    for f, e in zip(FECHAS, est):
        finde = 1.35 if f.dayofweek >= 5 else 1
        for t, peso in tiendas.items():
            n = rng.poisson(38 * peso * e * finde * (1.07 if f.year == 2026 else 1))
            if n == 0:
                continue
            sel = dprod.sample(n, replace=True, weights=dprod.precio_lista ** TIER[t], random_state=int(rng.integers(1e9)))
            desc = np.where(rng.random(n) < PROMO[t], rng.choice([.1, .15, .2, .3], n), 0)
            for (_, p), d in zip(sel.iterrows(), desc):
                filas.append([f, t, rng.choice(vendedores[t]), p.sku,
                              rng.choice(["Tienda física", "Tienda física", "Tienda física", "Web", "App"]),
                              int(rng.choice([1, 1, 1, 2, 2, 3])), p.precio_lista, d])
    df = pd.DataFrame(filas, columns=["fecha", "tienda", "vendedor", "sku", "canal", "cantidad", "precio_unitario", "descuento"])
    df.insert(0, "nro_ticket", [f"TK{i:08d}" for i in range(1, len(df) + 1)])
    df["fecha"] = ensuciar_fechas(df["fecha"], .08)
    df["canal"] = ensuciar_texto(df["canal"], .06)
    df.loc[rng.random(len(df)) < .003, "cantidad"] = -1  # devoluciones mal registradas
    df["precio_unitario"] = ensuciar_numeros(df["precio_unitario"], .02)
    guardar(duplicar(df, .01), "ventas", "ventas_pos.csv")
    guardar(dprod, "ventas", "productos.csv")
    # metas mensuales
    meses = pd.period_range(FECHA_INI, FECHA_FIN, freq="M")
    metas = [[str(m), t, round(38 * 1.7 * 34 * w * estacional(pd.DatetimeIndex([m.to_timestamp()]), .22)[0] * m.days_in_month * .93
                               * (1.12 if m.year == 2026 else 1) * rng.normal(1, .04), 0)]
             for m in meses for t, w in tiendas.items()]
    guardar(pd.DataFrame(metas, columns=["mes", "tienda", "meta_usd"]), "ventas", "metas.csv")


# ----------------------------------------------------------------------------
# 04 · Inventario, compras y proveedores (un Excel por bodega y mes, como en la vida real)
# ----------------------------------------------------------------------------
def gen_inventario():
    bodegas = ["Bodega Norte", "Bodega Sur", "Bodega Central"]
    familias = {"Repuestos": (35, 60), "Lubricantes": (12, 120), "Eléctricos": (22, 80), "Ferretería": (6, 200),
                "Insumos": (18, 150), "EPP": (9, 90)}
    mats = []
    for fam, (costo, consumo) in familias.items():
        for i in range(1, 16):
            mats.append([f"MAT-{fam[:3].upper()}-{i:03d}", f"{fam} ítem {i:03d}", fam, round(costo * rng.lognormal(0, .5), 2),
                         consumo * rng.lognormal(0, .6), int(rng.integers(20, 120))])
    dmat = pd.DataFrame(mats, columns=["codigo", "descripcion", "familia", "costo_ref", "consumo_mes", "stock_minimo"])
    provs = {"Ferrisariato Industrial": (1.0, 4, 2), "Importadora Litoral": (.96, 9, 5), "Suministros Andes": (1.04, 3, 1),
             "Distribuidora Costa": (.99, 6, 3), "TecnoRepuestos": (1.07, 2, 1), "Global Parts Import": (.92, 18, 8)}
    oc, movs = [], []
    stock = {(b, c): int(rng.integers(80, 300)) for b in bodegas for c in dmat.codigo}
    guardar(pd.DataFrame([[b, c, q] for (b, c), q in stock.items()], columns=["bodega", "codigo", "stock_inicial"]),
            "inventario", "stock_inicial_2025.csv")
    oc_id = 1
    for m in pd.period_range(FECHA_INI, FECHA_FIN, freq="M"):
        dias = pd.date_range(m.start_time, m.end_time, freq="D")
        for b in bodegas:
            for _, r in dmat.iterrows():
                salida = min(int(rng.poisson(r.consumo_mes / 3)), max(stock[(b, r.codigo)], 0))  # no se despacha lo que no hay
                if salida:
                    movs.append([rng.choice(dias), b, r.codigo, "SALIDA", salida, r.costo_ref, None])
                    stock[(b, r.codigo)] -= salida
                if stock[(b, r.codigo)] < r.stock_minimo * 1.5 or rng.random() < .06:
                    p = rng.choice(list(provs))
                    fac, plazo, dev = provs[p]
                    f_oc = rng.choice(dias)
                    cant = int(r.consumo_mes * rng.uniform(.6, 1.4)) + r.stock_minimo
                    precio = round(r.costo_ref * fac * (1 + .045 * (m.year - 2025)) * rng.normal(1, .04), 2)
                    prometida = f_oc + pd.Timedelta(days=plazo)
                    recep = prometida + pd.Timedelta(days=int(max(-1, rng.normal(dev * .1, dev * .8))))
                    oc.append([f"OC-{oc_id:06d}", f_oc, p, b, r.codigo, cant, precio, prometida, recep])
                    oc_id += 1
                    if recep <= m.end_time:
                        movs.append([recep, b, r.codigo, "ENTRADA", cant, precio, p])
                        stock[(b, r.codigo)] += cant
                if rng.random() < .015:
                    aj = max(int(rng.integers(-8, 4)), -stock[(b, r.codigo)])
                    movs.append([rng.choice(dias), b, r.codigo, "AJUSTE", aj, r.costo_ref, None])
                    stock[(b, r.codigo)] += aj
    dmov = pd.DataFrame(movs, columns=["fecha", "bodega", "codigo", "tipo", "cantidad", "costo_unitario", "proveedor"])
    dmov["mes"] = dmov["fecha"].dt.to_period("M")
    # un archivo Excel por bodega y mes con encabezados "humanos" que cambian un poco
    carpeta = RAW / "inventario" / "movimientos"
    carpeta.mkdir(parents=True, exist_ok=True)
    for (b, m), g in dmov.groupby(["bodega", "mes"]):
        g = g.drop(columns="mes").copy()
        g["codigo"] = ensuciar_texto(g["codigo"], .04)
        g["tipo"] = ensuciar_texto(g["tipo"], .05)
        g.columns = ["Fecha", "Bodega", "Código", "Tipo Movimiento", "Cantidad", "Costo Unit.", "Proveedor"] \
            if rng.random() < .5 else ["FECHA", "BODEGA", "CODIGO", "TIPO", "CANT", "COSTO_UNIT", "PROVEEDOR"]
        g.to_excel(carpeta / f"mov_{b.split()[1].lower()}_{m}.xlsx", index=False)
    doc = pd.DataFrame(oc, columns=["nro_oc", "fecha_oc", "proveedor", "bodega", "codigo", "cantidad", "precio_unitario",
                                    "fecha_prometida", "fecha_recepcion"])
    doc.loc[doc["fecha_recepcion"] > pd.Timestamp(FECHA_FIN), "fecha_recepcion"] = pd.NaT
    doc["proveedor"] = ensuciar_texto(doc["proveedor"], .06)
    doc["fecha_oc"] = ensuciar_fechas(doc["fecha_oc"])
    guardar(duplicar(doc, .01), "inventario", "ordenes_compra.csv")
    guardar(dmat.drop(columns="consumo_mes"), "inventario", "materiales.csv")


# ----------------------------------------------------------------------------
# 05 · Financiero: libro mayor + presupuesto
# ----------------------------------------------------------------------------
def gen_financiero():
    cuentas = [  # código, nombre, grupo, base mensual
        ("4101", "Ventas producto nacional", "Ingresos", 1_150_000), ("4102", "Ventas exportación", "Ingresos", 2_300_000),
        ("4201", "Otros ingresos", "Ingresos", 35_000),
        ("5101", "Materia prima", "Costo de ventas", 1_250_000), ("5102", "Mano de obra directa", "Costo de ventas", 420_000),
        ("5103", "Energía y combustible", "Costo de ventas", 260_000),
        ("6101", "Sueldos administrativos", "Gastos operativos", 180_000), ("6102", "Arriendos", "Gastos operativos", 42_000),
        ("6103", "Mantenimiento", "Gastos operativos", 95_000), ("6104", "Logística y fletes", "Gastos operativos", 155_000),
        ("6105", "Marketing", "Gastos operativos", 38_000), ("6106", "Servicios profesionales", "Gastos operativos", 27_000),
        ("6201", "Depreciación", "Depreciación", 88_000), ("7101", "Intereses bancarios", "Gastos financieros", 46_000),
    ]
    centros = {"Producción": .55, "Comercial": .2, "Administración": .15, "Logística": .1}
    filas, ppto = [], []
    for m in pd.period_range(FECHA_INI, FECHA_FIN, freq="M"):
        e = estacional(pd.DatetimeIndex([m.to_timestamp()]), .12, 5)[0]
        crec = 1.09 if m.year == 2026 else 1
        for cod, nom, grupo, base in cuentas:
            vol = e if grupo in ("Ingresos", "Costo de ventas") else 1
            for cc, w in centros.items():
                b = base * w * crec * vol
                ppto.append([str(m), cod, cc, round(b * rng.normal(1.01, .02), 2)])
                real = b * rng.normal(1, .07 if grupo != "Depreciación" else .005)
                if cod == "5103" and m.year == 2026 and m.month >= 6:
                    real *= 1.14  # alza de energía en el 2do semestre 2026
                n_asientos = int(rng.integers(3, 9))
                partes = rng.dirichlet(np.ones(n_asientos)) * real
                dias = pd.date_range(m.start_time, m.end_time, freq="D")
                for monto in partes:
                    filas.append([rng.choice(dias), cod, nom, cc, round(monto, 2)])
    df = pd.DataFrame(filas, columns=["fecha", "cuenta", "nombre_cuenta", "centro_costo", "monto"])
    df.insert(0, "asiento", [f"AS-{i:07d}" for i in range(1, len(df) + 1)])
    df["fecha"] = ensuciar_fechas(df["fecha"], .1)
    df["centro_costo"] = ensuciar_texto(df["centro_costo"], .05)
    df["monto"] = ensuciar_numeros(df["monto"], .04)
    guardar(duplicar(df, .008), "financiero", "libro_mayor.csv")
    guardar(pd.DataFrame(ppto, columns=["mes", "cuenta", "centro_costo", "presupuesto"]), "financiero", "presupuesto.csv")
    guardar(pd.DataFrame([c[:3] for c in cuentas], columns=["cuenta", "nombre_cuenta", "grupo"]), "financiero", "plan_cuentas.csv")


# ----------------------------------------------------------------------------
# 06 · Operatividad y mantenimiento de maquinaria
# ----------------------------------------------------------------------------
TIPOS_EQ = {"Aireador": (40, 18, 650), "Bomba de agua": (14, 20, 1800), "Generador diésel": (8, 16, 2600),
            "Tractor": (6, 10, 3200), "Excavadora": (4, 9, 5200), "Camión": (8, 11, 2200)}


def catalogo_equipos() -> pd.DataFrame:
    r = np.random.default_rng(SEMILLA + 7)
    eq = []
    for tipo, (n, _, _) in TIPOS_EQ.items():
        for i in range(1, n + 1):
            eq.append([f"EQ-{tipo[:3].upper()}-{i:03d}", f"{tipo} {i:03d}", tipo, r.choice(ZONAS),
                       int(r.integers(2016, 2025)), round(float(r.lognormal(0, .35)), 2)])
    return pd.DataFrame(eq, columns=["id_equipo", "equipo", "tipo", "zona", "anio_compra", "factor_desgaste"])


def gen_mantenimiento():
    deq = catalogo_equipos()
    ot, horas = [], []
    ot_id = 1
    for _, e in deq.iterrows():
        _, h_dia, costo = TIPOS_EQ[e.tipo]
        edad = 2026 - e.anio_compra
        tasa_falla = .016 * e.factor_desgaste * (1 + edad * .12)
        for f in FECHAS:
            if f.day == 1 or (f.day == 15 and e.tipo in ("Aireador", "Bomba de agua")):
                # preventivo planificado; algunos se ejecutan tarde o no se ejecutan
                atraso = int(max(0, rng.normal(2, 4)))
                ejec = f + pd.Timedelta(days=atraso)
                estado = "Cerrada" if ejec <= pd.Timestamp(FECHA_FIN) and rng.random() > .07 else "Pendiente"
                hp = round(rng.gamma(2, 1.2), 1)
                ot.append([f"OT-{ot_id:06d}", e.id_equipo, "Preventivo", f, ejec if estado == "Cerrada" else None,
                           hp if estado == "Cerrada" else None, round(costo * .25 * rng.lognormal(0, .3), 2), estado])
                ot_id += 1
            if rng.random() < tasa_falla * (0.85 if f.year == 2026 else 1):
                hp = round(rng.gamma(2.4, 9) * (1 + edad * .06), 1)
                estado = "Cerrada" if rng.random() > .05 else "Pendiente"
                ot.append([f"OT-{ot_id:06d}", e.id_equipo, "Correctivo", f, f + pd.Timedelta(hours=hp) if estado == "Cerrada" else None,
                           hp if estado == "Cerrada" else None, round(costo * rng.lognormal(0, .55), 2), estado])
                ot_id += 1
        # horas de operación diarias
        hd = np.clip(rng.normal(h_dia, h_dia * .15, len(FECHAS)), 0, 24).round(1)
        horas.append(pd.DataFrame({"fecha": FECHAS, "id_equipo": e.id_equipo, "horas_operacion": hd}))
    dot = pd.DataFrame(ot, columns=["nro_ot", "id_equipo", "tipo_mantenimiento", "fecha_programada", "fecha_cierre",
                                    "horas_parada", "costo_usd", "estado"])
    dot["tipo_mantenimiento"] = ensuciar_texto(dot["tipo_mantenimiento"], .06)
    dot["fecha_programada"] = ensuciar_fechas(dot["fecha_programada"], .1)
    dot["costo_usd"] = ensuciar_numeros(dot["costo_usd"], .03)
    guardar(duplicar(dot, .01), "mantenimiento", "ordenes_trabajo.csv")
    dh = pd.concat(horas)
    dh = meter_nulos(dh, ["horas_operacion"], .01)
    dh["fecha"] = dh["fecha"].dt.strftime("%Y-%m-%d")
    guardar(dh, "mantenimiento", "horas_operacion.csv")
    guardar(deq.drop(columns="factor_desgaste"), "mantenimiento", "equipos.csv")


# ----------------------------------------------------------------------------
# 07 · Consumo de combustible y energía
# ----------------------------------------------------------------------------
def gen_consumo():
    deq = catalogo_equipos()
    # galones/hora y kWh/hora por tipo
    perfil = {"Aireador": (0, 7.5), "Bomba de agua": (0, 22), "Generador diésel": (4.8, 0),
              "Tractor": (3.2, 0), "Excavadora": (5.5, 0), "Camión": (2.6, 0)}
    filas = []
    for _, e in deq.iterrows():
        gph, kwh = perfil[e.tipo]
        h = np.clip(rng.normal(TIPOS_EQ[e.tipo][1], 2, len(FECHAS)), 0, 24)
        ef = e.factor_desgaste ** .4
        gal = h * gph * ef * rng.normal(1, .06, len(FECHAS))
        kw = h * kwh * ef * rng.normal(1, .05, len(FECHAS))
        # anomalías: picos de consumo (posible fuga, robo o falla)
        anom = rng.random(len(FECHAS)) < .006
        gal[anom] *= rng.uniform(1.6, 2.6, anom.sum())
        kw[anom] *= rng.uniform(1.5, 2.2, anom.sum())
        prod = h * rng.normal(10, .8, len(FECHAS))  # ha atendidas o m³ bombeados (unidad de producción)
        filas.append(pd.DataFrame({"fecha": FECHAS, "id_equipo": e.id_equipo, "horas": h.round(1),
                                   "galones_diesel": gal.round(2), "kwh": kw.round(1), "unidades_producidas": prod.round(1)}))
    df = pd.concat(filas)
    df = df[df[["galones_diesel", "kwh"]].sum(axis=1) > 0]
    # precios: diésel ~ USD 1.80→2.40 (2026), energía ~ USD 0.092/kWh
    precios = pd.DataFrame({"mes": [str(m) for m in pd.period_range(FECHA_INI, FECHA_FIN, freq="M")]})
    n = len(precios)
    precios["precio_galon_diesel"] = np.round(np.linspace(1.80, 2.42, n) + rng.normal(0, .03, n), 3)
    precios["precio_kwh"] = np.round(.092 + rng.normal(0, .002, n), 4)
    df = meter_nulos(df, ["galones_diesel", "kwh"], .008)
    df["fecha"] = ensuciar_fechas(df["fecha"], .05)
    guardar(duplicar(df, .005), "consumo", "lecturas_diarias.csv")
    guardar(precios, "consumo", "precios.csv")
    guardar(deq.drop(columns="factor_desgaste"), "consumo", "equipos.csv")


# ----------------------------------------------------------------------------
# 08 · Pronóstico: demanda diaria por familia y región, 4 años de historia
# ----------------------------------------------------------------------------
FERIADOS = ["01-01", "05-01", "05-24", "08-10", "10-09", "11-02", "11-03", "12-25"]           # fijos (Ecuador)
FERIADOS_MOVILES = ["2023-02-20", "2023-02-21", "2023-04-07", "2024-02-12", "2024-02-13", "2024-03-29",
                    "2025-03-03", "2025-03-04", "2025-04-18", "2026-02-16", "2026-02-17", "2026-04-03",
                    "2027-02-08", "2027-02-09", "2027-03-26"]                                   # carnaval y viernes santo


def gen_pronostico():
    global rng
    rng = np.random.default_rng(SEMILLA + 8)   # semilla propia: no altera los datos de los otros proyectos
    # el calendario llega 13 semanas más allá del corte: feriados y promociones futuras ya se conocen
    cal = pd.DataFrame({"fecha": pd.date_range("2023-01-02", "2027-02-28", freq="D")})
    cal["feriado"] = (cal.fecha.dt.strftime("%m-%d").isin(FERIADOS) | cal.fecha.dt.strftime("%Y-%m-%d").isin(FERIADOS_MOVILES)).astype(int)
    familias = {  # base diaria, crecimiento anual, amplitud estacional, mes pico, efecto promo, ruido
        "Bebidas": (520, .06, .22, 2, .30, .10), "Lácteos": (410, .03, .05, 9, .18, .07),
        "Snacks": (300, .10, .10, 12, .35, .11), "Limpieza": (230, .02, .04, 1, .28, .09),
        "Cuidado personal": (180, .07, .12, 12, .25, .10)}
    regiones = {"Costa": 1.35, "Sierra": 1.05, "Austro": .55, "Oriente": .30}
    promos = []
    for fam in familias:                       # 9 promociones por año, de 7 días
        for anio in range(2023, 2028):
            for sem in sorted(rng.choice(52, 9, replace=False)):
                ini = pd.Timestamp(f"{anio}-01-02") + pd.Timedelta(weeks=int(sem))
                promos.append([fam, ini, ini + pd.Timedelta(days=6)])
    promos = pd.DataFrame(promos, columns=["familia", "inicio", "fin"])
    promos = promos[promos.inicio <= cal.fecha.max()]
    hist = cal[cal.fecha <= FECHA_FIN]
    n = len(hist)
    dow = np.array([.92, .90, .95, 1.0, 1.18, 1.25, .80])[hist.fecha.dt.dayofweek]
    t = np.arange(n) / 365.25
    partes = []
    for fam, (base, crec, amp, pico, ef, ruido) in familias.items():
        enp = np.zeros(n, bool)
        for pr in promos[promos.familia == fam].itertuples():
            enp |= hist.fecha.between(pr.inicio, pr.fin).to_numpy()
        comun = np.convolve(rng.normal(0, .035, n + 20), np.ones(21) / 4.6, "valid")  # vaivén compartido entre regiones
        for reg, peso in regiones.items():
            dic = np.where((hist.fecha.dt.month == 12) & (hist.fecha.dt.day >= 10), 1.22, 1.0)
            y = base * peso * (1 + crec) ** t * estacional(pd.DatetimeIndex(hist.fecha), amp, pico) * dow * dic
            y = y * (1 + ef * enp) * np.where(hist.feriado == 1, .62, 1) * (1 + comun) * rng.normal(1, ruido, n)
            quiebre = rng.random(n) < .004     # quiebres de stock: la venta cae aunque haya demanda
            y[quiebre] *= rng.uniform(.05, .3, quiebre.sum())
            partes.append(pd.DataFrame({"fecha": hist.fecha.to_numpy(), "familia": fam, "region": reg,
                                        "unidades": np.maximum(y, 0).round(0), "quiebre_stock": np.where(quiebre, "SI", "NO")}))
    df = pd.concat(partes, ignore_index=True)
    df = meter_nulos(df, ["unidades"], .006)
    df["fecha"] = ensuciar_fechas(df["fecha"], .05)
    df["familia"], df["region"] = ensuciar_texto(df["familia"], .04), ensuciar_texto(df["region"], .04)
    df["unidades"] = ensuciar_numeros(df["unidades"], .02)
    guardar(duplicar(df, .008), "pronostico", "ventas_diarias.csv")
    guardar(cal, "pronostico", "calendario.csv")
    guardar(promos, "pronostico", "promociones.csv")


# ----------------------------------------------------------------------------
# 09 · Riesgo: créditos, comportamiento de pago mensual y transacciones con fraude
# ----------------------------------------------------------------------------
def gen_riesgo():
    global rng
    rng = np.random.default_rng(SEMILLA + 9)
    ciudades = np.array(["Guayaquil", "Quito", "Cuenca", "Manta", "Machala", "Ambato", "Santo Domingo", "Loja"])
    p_ciu = [.30, .26, .10, .08, .08, .07, .07, .04]
    nc = 5000
    cli = pd.DataFrame({"id_cliente": [f"CL{i:05d}" for i in range(1, nc + 1)],
                        "ciudad": rng.choice(ciudades, nc, p=p_ciu),
                        "ocupacion": rng.choice(["Dependiente", "Independiente", "Comerciante", "Jubilado"], nc, p=[.52, .22, .20, .06]),
                        "edad": np.clip(rng.normal(41, 12, nc), 19, 78).round(0),
                        "ingreso_mensual": np.clip(rng.lognormal(6.75, .48, nc), 470, 9000).round(2),
                        "antiguedad_laboral_meses": np.clip(rng.exponential(58, nc), 1, 420).round(0)})
    solvencia = rng.normal(0, 1, nc)           # calidad crediticia real, que nadie observa directamente

    # ---- créditos otorgados
    k = 7000
    ix = rng.integers(0, nc, k)
    prod = rng.choice(["Consumo", "Microcrédito", "Vehicular"], k, p=[.55, .33, .12])
    par = {"Consumo": (8.1, .55, [12, 18, 24, 36], .158), "Microcrédito": (7.7, .60, [12, 18, 24], .205), "Vehicular": (9.55, .28, [36, 48, 60], .148)}
    monto = np.array([np.exp(rng.normal(par[p][0], par[p][1])) for p in prod]).clip(300, 45000).round(-1)
    plazo = np.array([rng.choice(par[p][2]) for p in prod])
    tasa = np.array([par[p][3] for p in prod]) + rng.normal(0, .006, k)
    i = tasa / 12
    cuota = monto * i / (1 - (1 + i) ** -plazo)
    ingreso = cli.ingreso_mensual.to_numpy()[ix]
    s = solvencia[ix]
    desem = pd.Timestamp("2024-01-01") + pd.to_timedelta(rng.integers(0, 1034, k), unit="D")   # hasta oct-2026
    score = np.clip(650 + 115 * (.80 * s + .60 * rng.normal(0, 1, k)), 150, 995).round(0)
    moras = rng.poisson(np.exp(-1.35 - .75 * s))
    carga = np.clip(cuota / ingreso + rng.beta(2, 7, k), .03, 1.4)
    antig = cli.antiguedad_laboral_meses.to_numpy()[ix]
    cre = pd.DataFrame({"id_credito": [f"CR{j:05d}" for j in range(1, k + 1)], "id_cliente": cli.id_cliente.to_numpy()[ix],
                        "producto": prod, "canal": rng.choice(["Agencia", "Digital", "Fuerza de ventas"], k, p=[.5, .3, .2]),
                        "fecha_desembolso": desem, "monto": monto, "plazo_meses": plazo, "tasa_anual": tasa.round(4), "cuota": cuota.round(2),
                        "garantia": np.where(prod == "Vehicular", "Prendaria", rng.choice(["Sin garantía", "Garante"], k, p=[.7, .3])),
                        "score_buro": score, "moras_ult_12m": moras, "carga_financiera": carga.round(3)})

    # ---- comportamiento mensual: cadena de estados 0 (al día) → 4 (90+ días)
    z = (-1.05 * s + 1.5 * (carga - .35) - .0022 * np.minimum(antig, 120) + np.where(prod == "Microcrédito", .35, np.where(prod == "Vehicular", -.45, 0))
         + np.where(cre.canal == "Digital", .22, 0) + rng.normal(0, .55, k))
    # en el primer semestre de 2025 se aprobó con más laxitud: esa cosecha sale peor
    z += np.where((desem >= "2025-01-01") & (desem < "2025-07-01"), .38, 0)
    sig = lambda x: 1 / (1 + np.exp(-x))
    est, saldo, en90 = np.zeros(k, int), monto.astype(float).copy(), np.zeros(k, int)
    vivo = np.ones(k, bool)
    mes0 = pd.PeriodIndex(desem, freq="M")
    filas = []
    for m in pd.period_range("2024-01", "2026-11", freq="M"):
        mob = (m.year - mes0.year) * 12 + (m.month - mes0.month)
        act = np.asarray(vivo & (mob >= 0))
        mov = act & np.asarray(mob >= 1)
        u = rng.random(k)
        nuevo = est.copy()
        p01 = sig(-4.0 + z)
        nuevo[mov & (est == 0) & (u < p01)] = 1
        for e, cura, rueda in [(1, .56, .24), (2, .34, .42), (3, .18, .62)]:
            en = mov & (est == e)
            pr = np.clip(rueda * (1 + .35 * z), .05, .92)
            pc = np.clip(cura * (1 - .25 * z), .03, .92 - pr * .5)
            nuevo[en & (u < pr)] = e + 1
            nuevo[en & (u >= pr) & (u < pr + pc)] = 0
        nuevo[mov & (est == 4) & (u < .025)] = 0
        est = nuevo
        paga = mov & (est == 0)
        saldo[paga] = np.maximum(saldo[paga] * (1 + i[paga]) - cuota[paga], 0)
        en90 = np.where(est == 4, en90 + 1, 0)
        dias = np.select([est == 0, est == 1, est == 2, est == 3], [0, rng.integers(1, 31, k), rng.integers(31, 61, k), rng.integers(61, 91, k)], 91 + 30 * (en90 - 1))
        filas.append(pd.DataFrame({"fecha_corte": m.to_timestamp("M").normalize(), "id_credito": cre.id_credito[act], "saldo": saldo[act].round(2), "dias_mora": dias[act]}))
        vivo &= ~(act & ((saldo < 1) | (en90 >= 9) | (mov & (est == 0) & (rng.random(k) < .006))))   # pagado, castigado o precancelado
    car = pd.concat(filas, ignore_index=True)

    # ---- transacciones 2026, con tres patrones de fraude
    nt = 90000
    it = rng.choice(nc, nt, p=(w := rng.gamma(1.4, 1, nc)) / w.sum())
    tipico = np.exp(rng.normal(3.35, .55, nc))
    p_h = np.array([1, .6, .4, .3, .3, .6, 1.6, 3, 4.5, 5.5, 6, 6.5, 7.5, 7, 6, 5.8, 6, 6.8, 7.8, 8, 7, 5, 3.2, 1.8])
    hora = rng.choice(24, nt, p=p_h / p_h.sum())
    dia = rng.integers(0, 334, nt)
    canal = rng.choice(["POS", "E-commerce", "Transferencia", "Cajero"], nt, p=[.46, .22, .22, .10])
    mt = tipico[it] * np.exp(rng.normal(0, .75, nt)) * np.where(canal == "Transferencia", 2.4, 1)
    nuevo_d, exterior = rng.random(nt) < .045, rng.random(nt) < .018
    seg = hora * 3600 + rng.integers(0, 3600, nt)
    fraude, patron = np.zeros(nt, bool), np.full(nt, "", object)
    a = rng.choice(nt, 270, replace=False)     # toma de cuenta: dispositivo nuevo, transferencia alta, de noche
    canal[a] = rng.choice(["Transferencia", "E-commerce"], 270, p=[.75, .25])
    mt[a] = tipico[it[a]] * np.exp(rng.normal(1.9, .7, 270)); nuevo_d[a] = rng.random(270) < .78
    noche = rng.random(270) < .6
    seg[a] = np.where(noche, rng.integers(0, 6 * 3600, 270), seg[a])
    b = rng.choice(np.setdiff1d(np.arange(nt), a), 130, replace=False)   # tarjeta clonada en el exterior
    canal[b] = rng.choice(["POS", "Cajero", "E-commerce"], 130); exterior[b] = rng.random(130) < .7
    mt[b] = tipico[it[b]] * np.exp(rng.normal(1.3, .8, 130))
    fraude[a] = fraude[b] = True; patron[a] = "Toma de cuenta"; patron[b] = "Tarjeta clonada"
    tx = pd.DataFrame({"id_cliente": cli.id_cliente.to_numpy()[it], "fecha_hora": pd.Timestamp("2026-01-01") + pd.to_timedelta(dia * 86400 + seg, unit="s"),
                       "canal": canal, "monto": mt, "dispositivo_nuevo": nuevo_d, "exterior": exterior, "fraude": fraude, "patron_fraude": patron})
    raf = []                                   # prueba de tarjeta: ráfagas de compras pequeñas en minutos
    for c in rng.choice(nc, 55, replace=False):
        ini = pd.Timestamp("2026-01-01") + pd.to_timedelta(int(rng.integers(0, 333 * 86400)), unit="s")
        q = int(rng.integers(3, 7))
        raf.append(pd.DataFrame({"id_cliente": cli.id_cliente[c], "fecha_hora": ini + pd.to_timedelta(np.cumsum(rng.integers(20, 400, q)), unit="s"),
                                 "canal": "E-commerce", "monto": rng.uniform(1, 18, q), "dispositivo_nuevo": rng.random(q) < .5,
                                 "exterior": rng.random(q) < .35, "fraude": True, "patron_fraude": "Prueba de tarjeta"}))
    tx = pd.concat([tx] + raf, ignore_index=True).sort_values("fecha_hora").reset_index(drop=True)
    tx.insert(0, "id_transaccion", [f"TX{j:06d}" for j in range(1, len(tx) + 1)])
    tx["monto"] = tx.monto.clip(1, 12000).round(2)
    for c in ["dispositivo_nuevo", "exterior", "fraude"]:
        tx[c] = tx[c].astype(int)

    # ---- ensuciar y guardar
    cli["ciudad"], cli["ocupacion"] = ensuciar_texto(cli["ciudad"], .06), ensuciar_texto(cli["ocupacion"], .05)
    cli = meter_nulos(cli, ["antiguedad_laboral_meses"], .03)
    cre["fecha_desembolso"] = ensuciar_fechas(cre["fecha_desembolso"], .10)
    cre["producto"], cre["canal"] = ensuciar_texto(cre["producto"], .05), ensuciar_texto(cre["canal"], .05)
    cre["monto"] = ensuciar_numeros(cre["monto"], .04)
    cre = meter_nulos(cre, ["score_buro"], .025)
    tx["canal"] = ensuciar_texto(tx["canal"], .02)
    tx.loc[rng.random(len(tx)) < .001, "monto"] *= -1      # reversos mal registrados
    guardar(duplicar(cli, .01), "riesgo", "clientes.csv")
    guardar(duplicar(cre, .01), "riesgo", "creditos.csv")
    guardar(duplicar(car, .003), "riesgo", "cartera_mensual.csv")
    guardar(duplicar(tx, .004), "riesgo", "transacciones.csv")


GENERADORES = {
    "gerencial": gen_gerencial, "entregas": gen_entregas, "ventas": gen_ventas, "inventario": gen_inventario,
    "financiero": gen_financiero, "mantenimiento": gen_mantenimiento, "consumo": gen_consumo,
    "pronostico": gen_pronostico, "riesgo": gen_riesgo,
}


def main():
    for nombre, fn in GENERADORES.items():
        print(f"  generando {nombre} …", flush=True)
        fn()
    print(f"Listo. Datos crudos en {RAW}")


if __name__ == "__main__":
    main()
