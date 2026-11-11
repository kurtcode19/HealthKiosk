/* Chart.js wrappers shared by citizen history, citizen view and BHW dashboard. */
(function () {
  'use strict';

  const registry = {};
  Chart.defaults.font.size = 13;

  function fresh(id) {           // destroy old instance before re-rendering
    if (registry[id]) { registry[id].destroy(); }
    return registry[id];
  }

  function palette(kind) {
    return ({
      line: '#0e7490',
      systolic: '#1d4ed8',
      diastolic: '#0e7490',
      temp: '#c2410c',
      normal: '#4ade80', warn: '#facc15', bad: '#f87171',
      neutral: '#93c5fd',
    })[kind] || '#93c5fd';
  }

  function line(ctx, label, data, labels, opts) {
    opts = opts || {};
    fresh(ctx.id);
    registry[ctx.id] = new Chart(ctx, {
      type: 'line',
      data: {
        labels: labels,
        datasets: [Object.assign({
          label: label, data: data, borderColor: opts.color || palette('line'),
          backgroundColor: opts.color || palette('line'), tension: .3, pointRadius: 2,
        }, opts.extra || {})],
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: { legend: { display: !!opts.legend } },
        scales: opts.beginAtZero ? { y: { beginAtZero: true } } : {},
        ...(opts.options || {}),
      },
    });
  }

  function dualLine(ctx, datasets, labels) {
    fresh(ctx.id);
    registry[ctx.id] = new Chart(ctx, {
      type: 'line',
      data: { labels: labels, datasets: datasets },
      options: { responsive: true, maintainAspectRatio: false, tension: .3, pointRadius: 2 },
    });
  }

  function dist(ctx, type, labels, data, colors) {
    fresh(ctx.id);
    registry[ctx.id] = new Chart(ctx, {
      type: type,
      data: {
        labels: labels,
        datasets: [{ data: data, backgroundColor: colors, borderWidth: 1 }],
      },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: type === 'pie' || type === 'doughnut' ? { position: 'right' } : { display: false } } },
    });
  }

  function trend(ctx, points) {   // [[date, count]...] fever alerts
    fresh(ctx.id);
    registry[ctx.id] = new Chart(ctx, {
      type: 'bar',
      data: {
        labels: points.map(function (p) { return p[0]; }),
        datasets: [{ label: 'Fever readings', data: points.map(function (p) { return p[1]; }),
          backgroundColor: palette('bad') }],
      },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } },
        scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } },
    });
  }

  window.HKcharts = { line: line, dualLine: dualLine, dist: dist, trend: trend, palette: palette };
})();
