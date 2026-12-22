"""
Reportes automáticos de cada corrida:
  - reportes/reporte_AAAA-MM-DD.html : resumen ejecutivo de los 9 proyectos + calidad de datos
  - reportes/reporte_AAAA-MM-DD.xlsx : KPIs y registro de calidad en Excel
  - reportes/ultimo.html             : copia del más reciente (enlace fijo para la web)
"""
from __future__ import annotations

import html
from datetime import datetime

import pandas as pd

from pipeline.config import REPORTES

ARCHIVO_DASH = {"gerencial": "gerencial", "entregas": "entregas", "ventas": "ventas", "inventario": "inventario",
                "financiero": "financiero", "mantenimiento": "mantenimiento", "consumo": "consumo",
                "pronostico": "pronostico", "riesgo": "riesgo"}


def fmt(v, f):
    if v is None:
        return "—"
    if f.startswith("usd"):
        return f"${v:,.2f}" if f in ("usd2", "usd3") or abs(v) < 100 else f"${v:,.0f}"
    if f.startswith("pct"):
        return f"{v:+.1f} %" if f == "pct1s" else f"{v:.1f} %"
    return {"dias": f"{v:,.1f} días", "horas": f"{v:,.1f} h", "gal": f"{v:,.0f} gal", "kwh": f"{v:,.0f} kWh",
            "dec": f"{v:,.2f}"}.get(f, f"{v:,.0f}")


def generar(datos: dict[str, dict], calidad: pd.DataFrame, duracion_s: float) -> dict:
    REPORTES.mkdir(parents=True, exist_ok=True)
    hoy = datetime.now()
    sello = hoy.strftime("%Y-%m-%d")

    # ---------- Excel
    filas = []
    for p, d in datos.items():
        v = d["vistas"].get("2026", d["vistas"][d["filtro"]["opciones"][0]])
        for k in v["kpis"]:
            filas.append([d["titulo"], k["label"], k["valor"], k.get("delta"), k.get("delta_tipo"), k.get("nota", "")])
    kpis = pd.DataFrame(filas, columns=["Proyecto", "Indicador", "Valor 2026", "Variación vs 2025", "Unidad variación", "Nota"])
    xlsx = REPORTES / f"reporte_{sello}.xlsx"
    with pd.ExcelWriter(xlsx, engine="openpyxl") as w:
        kpis.to_excel(w, sheet_name="KPIs 2026", index=False)
        calidad.to_excel(w, sheet_name="Calidad de datos", index=False)
        for ws in w.book.worksheets:
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = min(60, max(12, max(len(str(c.value or "")) for c in col) + 2))

    # ---------- HTML
    bloques = []
    for p, d in datos.items():
        v = d["vistas"].get("2026", d["vistas"][d["filtro"]["opciones"][0]])
        tarjetas = []
        for k in v["kpis"]:
            delta = ""
            if k.get("delta") is not None:
                bueno = (k["delta"] >= 0) == (k.get("mejor", "up") == "up")
                delta = f'<span class="d {"ok" if bueno else "bad"}">{"▲" if k["delta"] >= 0 else "▼"} {abs(k["delta"]):.1f} {k["delta_tipo"]}</span>'
            tarjetas.append(f'<div class="k"><small>{html.escape(k["label"])}</small><b>{fmt(k["valor"], k["fmt"])}</b>{delta}</div>')
        bloques.append(f'''<section><h2>{html.escape(d["titulo"])} <a href="../dashboards/{ARCHIVO_DASH[p]}.html">abrir dashboard →</a></h2>
<div class="ks">{"".join(tarjetas)}</div></section>''')

    cal = calidad[calidad.filas_afectadas > 0]
    res = cal.groupby("proyecto").filas_afectadas.sum()
    filas_cal = "".join(f"<tr><td>{html.escape(r.proyecto)}</td><td>{html.escape(r.tabla)}</td><td>{html.escape(r.regla)}</td>"
                        f"<td class='n'>{r.filas_afectadas:,}</td><td class='n'>{r.pct:.2f} %</td></tr>" for r in cal.itertuples())
    doc = f'''<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Reporte automático · {sello}</title>
<style>
body{{font-family:Inter,system-ui,sans-serif;background:#0b1220;color:#e6ecf5;margin:0;padding:32px;line-height:1.5}}
.w{{max-width:1100px;margin:0 auto}} h1{{margin:0 0 4px}} .sub{{color:#8fa0bd;margin-bottom:28px}}
section{{background:#111a2e;border:1px solid #1f2b45;border-radius:14px;padding:20px;margin-bottom:16px}}
h2{{font-size:1.05rem;margin:0 0 14px;display:flex;justify-content:space-between;gap:12px}} h2 a{{font-size:.85rem;color:#2dd4bf;font-weight:500}}
.ks{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px}}
.k{{background:#0e1628;border-radius:10px;padding:12px}} .k small{{display:block;color:#8fa0bd;font-size:.78rem}}
.k b{{font-size:1.2rem;display:block}} .d{{font-size:.78rem}} .ok{{color:#2dd4bf}} .bad{{color:#f08a8b}}
table{{width:100%;border-collapse:collapse;font-size:.85rem}} th,td{{text-align:left;padding:7px 8px;border-bottom:1px solid #1f2b45}}
th{{color:#8fa0bd;font-weight:500}} .n{{text-align:right;font-variant-numeric:tabular-nums}}
.meta{{display:flex;gap:24px;flex-wrap:wrap;color:#8fa0bd;font-size:.88rem;margin-bottom:24px}} .meta b{{color:#e6ecf5}}
</style></head><body><div class="w">
<h1>Reporte automático de indicadores</h1>
<div class="sub">Generado por el pipeline el {hoy.strftime("%d/%m/%Y %H:%M")} · KPIs 2026 vs mismo periodo 2025 · datos sintéticos</div>
<div class="meta"><span>Proyectos: <b>{len(datos)}</b></span><span>Reglas de calidad aplicadas: <b>{len(cal)}</b></span>
<span>Filas corregidas o excluidas: <b>{int(res.sum()):,}</b></span><span>Duración de la corrida: <b>{duracion_s:.1f} s</b></span></div>
{"".join(bloques)}
<section><h2>Calidad de datos de esta corrida</h2><table><thead><tr><th>Proyecto</th><th>Tabla</th><th>Regla</th><th class="n">Filas</th><th class="n">% del total</th></tr></thead>
<tbody>{filas_cal}</tbody></table></section>
</div></body></html>'''
    ruta = REPORTES / f"reporte_{sello}.html"
    ruta.write_text(doc, encoding="utf-8")
    (REPORTES / "ultimo.html").write_text(doc, encoding="utf-8")
    return {"html": ruta, "xlsx": xlsx}
