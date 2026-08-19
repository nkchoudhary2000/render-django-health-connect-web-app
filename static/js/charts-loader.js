// ApexCharts Dynamic Loader for HealthConnect Studio
window.activeChartInstances = {};

function initAllWidgetCharts() {
  const chartContainers = document.querySelectorAll('[data-widget-chart]');
  chartContainers.forEach(container => {
    const widgetId = container.getAttribute('data-widget-id');
    const chartType = container.getAttribute('data-chart-type') || 'spline_area';
    loadWidgetChart(widgetId, container, chartType);
  });
}

function loadWidgetChart(widgetId, container, chartType) {
  if (!container) return;

  // Show loading spinner
  container.innerHTML = '<div class="flex items-center justify-center h-full text-slate-500 text-sm"><svg class="animate-spin -ml-1 mr-3 h-5 w-5 text-emerald-500" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24"><circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle><path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z"></path></svg>Loading telemetry...</div>';

  fetch(`/dashboard/api/widget/${widgetId}/data/`)
    .then(res => res.json())
    .then(data => {
      container.innerHTML = '';

      if (window.activeChartInstances[widgetId]) {
        try {
          window.activeChartInstances[widgetId].destroy();
        } catch (e) {}
      }

      if (!data.series || data.series.length === 0) {
        container.innerHTML = '<div class="flex flex-col items-center justify-center h-full text-slate-400 text-sm"><span>No records found</span><span class="text-xs text-slate-500 mt-1">Configure columns or upload records</span></div>';
        return;
      }

      if (data.chart_type === 'area' || data.chart_type === 'spline_area' || data.chart_type === 'line') {
        renderAreaChart(container, widgetId, data.series, data.chart_type === 'line');
      } else if (data.chart_type === 'bar' || data.chart_type === 'bar_chart') {
        renderBarChart(container, widgetId, data.series, data.categories);
      } else if (data.chart_type === 'donut' || data.chart_type === 'donut_chart') {
        renderDonutChart(container, widgetId, data.series, data.labels);
      } else if (data.chart_type === 'kpi' || data.chart_type === 'kpi_card') {
        renderKpiView(container, data.kpi);
      } else {
        renderTableView(container, data.columns, data.rows);
      }
    })
    .catch(err => {
      console.error(`Error loading chart ${widgetId}:`, err);
      container.innerHTML = `<div class="flex items-center justify-center h-full text-rose-400 text-xs">Failed to load chart</div>`;
    });
}

function _formatDateForAxis(val) {
  if (!val) return '';
  const str = String(val);
  // If already formatted (e.g. "Aug 19, 2024", "Wk 34 (Aug 19)", "Aug 2024", "2024-08-19")
  if (str.includes(',') || str.startsWith('Wk') || str.length <= 12) {
    return str;
  }
  const d = new Date(val);
  if (!isNaN(d.getTime())) {
    return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) + ' ' + d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit', hour12: false });
  }
  return str.substring(0, 16);
}

function _formatDateForTooltip(val) {
  if (!val) return '';
  const str = String(val);
  if (str.includes(',') || str.startsWith('Wk')) {
    return str;
  }
  const d = new Date(val);
  if (!isNaN(d.getTime())) {
    return d.toLocaleString(undefined, { year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
  }
  return str;
}

function renderAreaChart(container, widgetId, series, isLineOnly = false) {
  const options = {
    series: series,
    chart: {
      type: isLineOnly ? 'line' : 'area',
      height: '100%',
      toolbar: { show: false },
      background: 'transparent',
      animations: { enabled: true, easing: 'easeinout', speed: 600 }
    },
    colors: ['#10b981', '#0ea5e9', '#f59e0b', '#ec4899'],
    dataLabels: { enabled: false },
    stroke: { curve: 'smooth', width: 2.5 },
    fill: isLineOnly ? { type: 'solid' } : {
      type: 'gradient',
      gradient: {
        shadeIntensity: 1,
        opacityFrom: 0.45,
        opacityTo: 0.05,
        stops: [0, 90, 100]
      }
    },
    xaxis: {
      type: 'category',
      labels: {
        style: { colors: '#94a3b8', fontSize: '10px' },
        rotate: -25,
        formatter: _formatDateForAxis
      },
      axisBorder: { show: false },
      axisTicks: { show: false }
    },
    yaxis: {
      labels: {
        style: { colors: '#94a3b8', fontSize: '11px' }
      }
    },
    grid: {
      borderColor: 'rgba(255, 255, 255, 0.06)',
      strokeDashArray: 4
    },
    theme: { mode: 'dark' },
    tooltip: {
      theme: 'dark',
      x: {
        formatter: _formatDateForTooltip
      }
    }
  };

  const chart = new ApexCharts(container, options);
  chart.render();
  window.activeChartInstances[widgetId] = chart;
}

function renderBarChart(container, widgetId, series, categories) {
  const formattedCats = (categories || []).map(_formatDateForAxis);
  const options = {
    series: series,
    chart: {
      type: 'bar',
      height: '100%',
      toolbar: { show: false },
      background: 'transparent'
    },
    colors: ['#3b82f6', '#10b981', '#f59e0b'],
    plotOptions: {
      bar: {
        borderRadius: 4,
        columnWidth: '55%',
        distributed: false
      }
    },
    dataLabels: { enabled: false },
    xaxis: {
      categories: formattedCats,
      labels: {
        style: { colors: '#94a3b8', fontSize: '10px' },
        rotate: -30
      },
      axisBorder: { show: false }
    },
    yaxis: {
      labels: {
        style: { colors: '#94a3b8', fontSize: '11px' }
      }
    },
    grid: {
      borderColor: 'rgba(255, 255, 255, 0.06)',
      strokeDashArray: 4
    },
    theme: { mode: 'dark' },
    tooltip: { 
      theme: 'dark',
      x: {
        formatter: (val, opts) => {
          const raw = categories && categories[opts.dataPointIndex] ? categories[opts.dataPointIndex] : val;
          return _formatDateForTooltip(raw);
        }
      }
    }
  };

  const chart = new ApexCharts(container, options);
  chart.render();
  window.activeChartInstances[widgetId] = chart;
}

function renderDonutChart(container, widgetId, series, labels) {
  const options = {
    series: series,
    labels: labels,
    chart: {
      type: 'donut',
      height: '100%',
      background: 'transparent'
    },
    colors: ['#6366f1', '#a855f7', '#ec4899', '#3b82f6', '#10b981'],
    stroke: { width: 0 },
    legend: {
      position: 'bottom',
      labels: { colors: '#94a3b8' }
    },
    dataLabels: { enabled: true },
    theme: { mode: 'dark' },
    tooltip: { theme: 'dark' }
  };

  const chart = new ApexCharts(container, options);
  chart.render();
  window.activeChartInstances[widgetId] = chart;
}

function renderKpiView(container, kpi) {
  container.innerHTML = `
    <div class="grid grid-cols-2 gap-3 p-3 h-full items-center">
      <div class="bg-slate-800/50 p-3 rounded-xl border border-slate-700/50">
        <div class="text-xs text-slate-400">Average</div>
        <div class="text-xl font-bold text-emerald-400 mt-1">${kpi.avg}</div>
      </div>
      <div class="bg-slate-800/50 p-3 rounded-xl border border-slate-700/50">
        <div class="text-xs text-slate-400">Latest</div>
        <div class="text-xl font-bold text-sky-400 mt-1">${kpi.latest}</div>
      </div>
      <div class="bg-slate-800/50 p-3 rounded-xl border border-slate-700/50">
        <div class="text-xs text-slate-400">Peak / Max</div>
        <div class="text-xl font-bold text-amber-400 mt-1">${kpi.max}</div>
      </div>
      <div class="bg-slate-800/50 p-3 rounded-xl border border-slate-700/50">
        <div class="text-xs text-slate-400">Total Count</div>
        <div class="text-xl font-bold text-purple-400 mt-1">${kpi.count}</div>
      </div>
    </div>
  `;
}

function renderTableView(container, columns, rows) {
  if (!rows || rows.length === 0) {
    container.innerHTML = '<div class="text-slate-400 text-sm text-center py-4">No records available.</div>';
    return;
  }

  let ths = columns.slice(0, 4).map(c => `<th class="py-2 px-3 text-left font-semibold text-slate-300">${c}</th>`).join('');
  let trs = rows.map(r => {
    let tds = columns.slice(0, 4).map(c => `<td class="py-2 px-3 text-slate-400 truncate max-w-[120px]">${r[c] !== null ? r[c] : '-'}</td>`).join('');
    return `<tr class="border-b border-slate-800 hover:bg-slate-800/30">${tds}</tr>`;
  }).join('');

  container.innerHTML = `
    <div class="overflow-x-auto p-2">
      <table class="w-full text-xs">
        <thead class="border-b border-slate-700 text-slate-300"><tr>${ths}</tr></thead>
        <tbody>${trs}</tbody>
      </table>
    </div>
  `;
}

document.addEventListener('DOMContentLoaded', () => {
  if (window.ApexCharts) {
    initAllWidgetCharts();
  }
});
