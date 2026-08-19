// GridStack.js Initialization & Position Persistence Engine
let gridInstance = null;
let saveDebounceTimer = null;

function initHealthDashboardGrid() {
  const gridEl = document.querySelector('.grid-stack');
  if (!gridEl) return;

  if (gridInstance) {
    gridInstance.destroy(false);
  }

  gridInstance = GridStack.init({
    column: 12,
    cellHeight: 90,
    animate: true,
    margin: 14,
    handle: '.widget-drag-handle',
    resizable: {
      handles: 'se'
    },
    minRow: 4
  });

  // Debounced layout persistence
  gridInstance.on('change', function(event, items) {
    clearTimeout(saveDebounceTimer);
    saveDebounceTimer = setTimeout(() => {
      persistCurrentGridLayout();
    }, 600);
  });

  // Trigger chart resize on widget resize
  gridInstance.on('resizestop', function(event, el) {
    const chartContainer = el.querySelector('[data-widget-chart]');
    if (chartContainer && window.ApexCharts) {
      const widgetId = chartContainer.getAttribute('data-widget-id');
      if (window.activeChartInstances && window.activeChartInstances[widgetId]) {
        setTimeout(() => {
          window.activeChartInstances[widgetId].resize();
        }, 150);
      }
    }
  });
}

function persistCurrentGridLayout() {
  if (!gridInstance) return;

  const items = gridInstance.save(false);
  const payload = items.map(item => {
    const el = item.el;
    const widgetId = el.getAttribute('data-widget-id');
    const chartType = el.getAttribute('data-chart-type') || 'spline_area';
    return {
      id: widgetId,
      x: item.x,
      y: item.y,
      w: item.w,
      h: item.h,
      chart_type: chartType,
      visible: true
    };
  });

  const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]')?.value || getCookie('csrftoken');

  fetch('/dashboard/api/save-layout/', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': csrfToken
    },
    body: JSON.stringify({ items: payload })
  })
  .then(res => res.json())
  .then(data => {
    if (data.status === 'success') {
      const indicator = document.getElementById('save-status-indicator');
      if (indicator) {
        indicator.innerText = 'Layout Saved';
        indicator.classList.remove('opacity-0');
        setTimeout(() => indicator.classList.add('opacity-0'), 2000);
      }
    }
  })
  .catch(err => console.error('Failed to save layout:', err));
}

function getCookie(name) {
  let cookieValue = null;
  if (document.cookie && document.cookie !== '') {
    const cookies = document.cookie.split(';');
    for (let i = 0; i < cookies.length; i++) {
      const cookie = cookies[i].trim();
      if (cookie.substring(0, name.length + 1) === (name + '=')) {
        cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
        break;
      }
    }
  }
  return cookieValue;
}

document.addEventListener('DOMContentLoaded', () => {
  initHealthDashboardGrid();
});
