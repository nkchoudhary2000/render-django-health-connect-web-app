// HealthConnect Studio Global UI & Alpine Setup

window.toastManager = {
  toasts: [],
  add(message, type = 'info') {
    const id = Date.now();
    this.toasts.push({ id, message, type });
    setTimeout(() => {
      this.remove(id);
    }, 4000);
  },
  remove(id) {
    this.toasts = this.toasts.filter(t => t.id !== id);
  }
};

// Listen for HTMX custom events
document.addEventListener('htmx:afterOnLoad', function(evt) {
  // Check if HX-Trigger included showToast
  const triggerHeader = evt.detail.xhr.getResponseHeader('HX-Trigger');
  if (triggerHeader) {
    try {
      const triggers = JSON.parse(triggerHeader);
      if (triggers.showToast) {
        window.toastManager.add(triggers.showToast.message, triggers.showToast.type);
      }
    } catch (e) {}
  }
});

// Re-init charts if new widget loaded via HTMX
document.addEventListener('htmx:afterSwap', function(evt) {
  if (window.initAllWidgetCharts) {
    window.initAllWidgetCharts();
  }
});
