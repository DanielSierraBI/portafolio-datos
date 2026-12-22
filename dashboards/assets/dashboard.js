/* Motor de dashboards: dibuja cualquier proyecto a partir de data/<proyecto>.json
   (generado por el pipeline). Requiere Chart.js 4. */
(() => {
  const css = getComputedStyle(document.querySelector('.viz-root'));
  const V = n => css.getPropertyValue(n).trim();
  const SERIES = [V('--series-1'), V('--series-2'), V('--series-3')];
  const C = { text: V('--text-primary'), muted: V('--text-secondary'), grid: V('--grid'), surface: V('--surface-1'),
              pos: V('--pos'), neg: V('--neg') };

  // ---------------------------------------------------------------- formatos
  const nf = (d) => new Intl.NumberFormat('es-EC', { minimumFractionDigits: d, maximumFractionDigits: d });
  const abrev = v => {
    const a = Math.abs(v);
    if (a >= 1e6) return nf(a >= 1e7 ? 1 : 2).format(v / 1e6) + ' M';
    if (a >= 1e3) return nf(a >= 1e4 ? 0 : 1).format(v / 1e3) + ' K';
    return nf(0).format(v);
  };
  function fmt(v, f, corto = false) {
    if (v === null || v === undefined || Number.isNaN(v)) return '—';
    switch (f) {
      case 'usd': return (v < 0 ? '−$' : '$') + (corto || Math.abs(v) >= 1e6 ? abrev(Math.abs(v)) : nf(Math.abs(v) < 100 ? 2 : 0).format(Math.abs(v)));
      case 'usd2': return '$' + nf(2).format(v);
      case 'usd3': return '$' + nf(3).format(v);
      case 'pct1': return nf(1).format(v) + ' %';
      case 'pct1s': return (v > 0 ? '+' : '') + nf(1).format(v) + ' %';
      case 'dias': return nf(1).format(v) + (corto ? '' : ' días');
      case 'horas': return (corto ? abrev(v) : nf(1).format(v)) + ' h';
      case 'gal': return (corto ? abrev(v) : nf(0).format(v)) + ' gal';
      case 'kwh': return (corto ? abrev(v) : nf(0).format(v)) + ' kWh';
      case 'dec': return nf(2).format(v);
      case 'num': return corto ? abrev(v) : nf(0).format(v);
      default: return String(v);
    }
  }
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  // ---------------------------------------------------------------- Chart.js defaults
  Chart.defaults.color = C.muted;
  Chart.defaults.font.family = 'Inter, system-ui, sans-serif';
  Chart.defaults.font.size = 12;
  Chart.defaults.plugins.legend.display = false;   // leyenda propia en HTML
  Chart.defaults.plugins.tooltip.backgroundColor = '#0b1220';
  Chart.defaults.plugins.tooltip.borderColor = '#2a3858';
  Chart.defaults.plugins.tooltip.borderWidth = 1;
  Chart.defaults.plugins.tooltip.titleColor = C.text;
  Chart.defaults.plugins.tooltip.bodyColor = C.text;
  Chart.defaults.plugins.tooltip.padding = 10;
  Chart.defaults.plugins.tooltip.boxPadding = 4;
  Chart.defaults.animation.duration = 350;

  // línea vertical que sigue al cursor (crosshair)
  const crosshair = {
    id: 'crosshair',
    afterDatasetsDraw(ch) {
      const a = ch.tooltip?.getActiveElements?.();
      if (!a || !a.length || ch.config.type !== 'line') return;
      const x = a[0].element.x, { top, bottom } = ch.chartArea, g = ch.ctx;
      g.save(); g.strokeStyle = '#3b4a6b'; g.lineWidth = 1; g.beginPath(); g.moveTo(x, top); g.lineTo(x, bottom); g.stroke(); g.restore();
    }
  };

  const graficos = [];
  const destruir = () => { graficos.forEach(g => g.destroy()); graficos.length = 0; };

  function leyenda(series, tipo) {
    if (series.length < 2) return '';
    return '<div class="legend">' + series.map((s, i) =>
      `<span><i class="${tipo === 'linea' ? 'l' : ''}" style="background:${SERIES[i]}"></i>${esc(s.nombre)}</span>`).join('') + '</div>';
  }

  // verde = bueno, rojo = malo; la flecha indica si sube o baja (no depende solo del color)
  function semaforo(v, modo, fila, posBueno) {
    if (!modo || v === null || v === undefined || v === 0) return { cls: '', flecha: '' };
    if (modo === 'meta') return v >= 100 ? { cls: 'pos', flecha: '▲ ' } : { cls: 'negv', flecha: '▼ ' };
    const sube = v > 0;
    const subeBueno = modo === 'sube_bueno' || (modo === 'por_fila' && posBueno.includes(fila));
    return { cls: sube === subeBueno ? 'pos' : 'negv', flecha: sube ? '▲ ' : '▼ ' };
  }

  function tablaHTML(cols, filas, posBueno = []) {
    const th = cols.map(c => `<th class="${c.fmt !== 'txt' ? 'n' : ''}">${esc(c.nombre)}</th>`).join('');
    const tb = filas.map((f, r) => '<tr>' + f.map((v, i) => {
      const c = cols[i];
      if (c.fmt === 'txt') return `<td>${esc(v)}</td>`;
      const s = semaforo(v, c.color, r, posBueno);
      return `<td class="n ${s.cls}"><span class="fl">${s.flecha}</span>${fmt(v, c.fmt)}</td>`;
    }).join('') + '</tr>').join('');
    return `<div class="tbl"><table><thead><tr>${th}</tr></thead><tbody>${tb}</tbody></table></div>`;
  }

  // tabla equivalente de un gráfico (vista accesible)
  function tablaDeGrafico(g) {
    const extra = g.banda ? [{ nombre: 'Mínimo', datos: g.banda.min }, { nombre: 'Máximo', datos: g.banda.max }] : [];
    g = { ...g, series: [...g.series, ...extra] };
    const cols = [{ nombre: '', fmt: 'txt' }, ...g.series.map(s => ({ nombre: s.nombre, fmt: g.fmt }))];
    const filas = g.labels.map((l, i) => [l, ...g.series.map(s => s.datos[i])]);
    return tablaHTML(cols, filas);
  }

  function dibujar(g, canvas) {
    const horizontal = g.tipo === 'barras' && g.horizontal;
    const datasets = g.series.map((s, i) => {
      const base = { label: s.nombre, data: s.datos };
      if (g.tipo === 'linea') return {
        ...base, borderColor: SERIES[i], backgroundColor: SERIES[i], borderWidth: 2, tension: .25,
        pointRadius: g.labels.length > 14 ? 0 : 3, pointHoverRadius: 5, pointHitRadius: 12,
        pointBorderColor: C.surface, pointBorderWidth: 2, spanGaps: false, borderDash: s.punteado ? [6, 4] : []
      };
      let color = SERIES[i];
      if (g.signo) color = s.datos.map(v => (v >= 0) === (g.signo !== 'pos_malo') ? C.pos : C.neg);
      return { ...base, backgroundColor: color, borderRadius: 4, borderSkipped: false, maxBarThickness: 26,
               borderColor: C.surface, borderWidth: g.series.length > 1 ? 1 : 0 };
    });
    // intervalo (mínimo–máximo) sombreado detrás de las líneas
    if (g.banda) datasets.push(
      { label: 'Máximo esperado', data: g.banda.max, borderWidth: 0, pointRadius: 0, pointHoverRadius: 0, tension: .25, fill: '+1', backgroundColor: SERIES[1] + '33', order: 9 },
      { label: 'Mínimo esperado', data: g.banda.min, borderWidth: 0, pointRadius: 0, pointHoverRadius: 0, tension: .25, fill: false, backgroundColor: SERIES[1] + '33', order: 9 });
    const ejeValor = {
      grid: { color: C.grid, drawTicks: false }, border: { display: false },
      ticks: { padding: 6, callback: v => fmt(v, g.fmt, true), maxTicksLimit: 6 }
    };
    const ejeCat = { grid: { display: false }, border: { color: C.grid },
                     ticks: { padding: 4, autoSkip: true, maxRotation: 0, color: C.muted } };
    const ch = new Chart(canvas, {
      type: g.tipo === 'linea' ? 'line' : 'bar',
      data: { labels: g.labels, datasets },
      options: {
        responsive: true, maintainAspectRatio: false, indexAxis: horizontal ? 'y' : 'x',
        interaction: { mode: 'index', intersect: false, axis: horizontal ? 'y' : 'x' },
        scales: horizontal ? { x: ejeValor, y: ejeCat } : { x: ejeCat, y: { ...ejeValor, beginAtZero: g.tipo !== 'linea' || ['usd', 'num'].includes(g.fmt) } },
        plugins: { tooltip: { filter: c => c.raw !== null, callbacks: { label: c => ` ${c.dataset.label}: ${fmt(c.raw, g.fmt)}` } } }
      },
      plugins: [crosshair]
    });
    graficos.push(ch);
  }

  function render(data, opcion) {
    destruir();
    const v = data.vistas[opcion];
    document.getElementById('kpis').innerHTML = v.kpis.map(k => {
      let d = '';
      if (k.delta !== undefined && k.delta !== null) {
        const sube = k.delta >= 0, bueno = sube === (k.mejor !== 'down');
        const ref = opcion === '2026' ? ' vs 2025' : '';
        d = `<span class="d ${bueno ? 'ok' : 'bad'}">${sube ? '▲' : '▼'} ${nf(1).format(Math.abs(k.delta))} ${k.delta_tipo}${ref}</span>`;
      }
      return `<div class="kpi"><small>${esc(k.label)}</small><b>${fmt(k.valor, k.fmt)}</b>${d}${k.nota ? `<span class="n">${esc(k.nota)}</span>` : ''}</div>`;
    }).join('');

    const cont = document.getElementById('graficos');
    cont.innerHTML = '';
    const nGraf = v.graficos.filter(g => g.tipo !== 'tabla').length;
    v.graficos.forEach((g0, idx) => {
      // barras horizontales: el valor mayor arriba (los datos vienen en orden ascendente)
      const g = (g0.tipo === 'barras' && g0.horizontal)
        ? { ...g0, labels: [...g0.labels].reverse(), series: g0.series.map(s => ({ ...s, datos: [...s.datos].reverse() })) } : g0;
      if (idx === 0 && nGraf % 2 === 1 && g.tipo !== 'tabla') g.ancho = 2;  // evita un hueco en la cuadrícula
      const card = document.createElement('section');
      const ancho = g.tipo === 'tabla' ? (g.ancho ?? 2) : (g.ancho ?? 1);
      card.className = 'card' + (ancho === 2 ? ' w2' : '');
      const alto = g.tipo === 'barras' && g.horizontal && g.labels.length > 7 ? ' tall' : '';
      card.innerHTML = `<div class="card-h"><h3>${esc(g.titulo)}</h3>${g.tipo !== 'tabla' ? '<button class="tview" aria-pressed="false">Ver tabla</button>' : ''}</div>` +
        (g.tipo === 'tabla' ? tablaHTML(g.columnas, g.filas, g.pos_bueno)
          : `${leyenda(g.series, g.tipo)}<div class="chart${alto}"><canvas role="img" aria-label="${esc(g.titulo)}"></canvas></div><div class="alt" hidden>${tablaDeGrafico(g)}</div>`) +
        (g.nota ? `<p class="nota">${esc(g.nota)}</p>` : '');
      cont.appendChild(card);
      if (g.tipo !== 'tabla') {
        dibujar(g, card.querySelector('canvas'));
        const b = card.querySelector('.tview');
        b.addEventListener('click', () => {
          const on = b.getAttribute('aria-pressed') !== 'true';
          b.setAttribute('aria-pressed', on); b.textContent = on ? 'Ver gráfico' : 'Ver tabla';
          card.querySelector('.chart').hidden = on; card.querySelector('.alt').hidden = !on;
        });
      }
    });
  }

  async function init() {
    const proyecto = document.body.dataset.proyecto;
    const data = await (await fetch(`data/${proyecto}.json`)).json();
    document.getElementById('titulo').textContent = data.titulo;
    document.getElementById('subtitulo').textContent = data.subtitulo;
    document.getElementById('upd').textContent = `Actualizado por el pipeline: ${data.actualizado} · datos sintéticos`;
    document.title = `${data.titulo} · Daniel Sierra`;
    const f = document.getElementById('filtro');
    f.innerHTML = `<span>${esc(data.filtro.nombre)}:</span>` + data.filtro.opciones.map((o, i) =>
      `<button aria-pressed="${i === 0}">${esc(o)}</button>`).join('');
    f.querySelectorAll('button').forEach(b => b.addEventListener('click', () => {
      f.querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', 'false'));
      b.setAttribute('aria-pressed', 'true');
      render(data, b.textContent);
    }));
    render(data, data.filtro.opciones[0]);
  }
  init().catch(e => {
    document.getElementById('graficos').innerHTML =
      `<p class="sub">No se pudieron cargar los datos (${esc(e.message)}). Si abriste el archivo directamente, sírvelo con <code>python -m http.server</code>.</p>`;
  });
})();
