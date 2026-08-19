from django.db import models
from django.conf import settings
from apps.ingestion.models import IngestedTableMetadata

class DashboardWidget(models.Model):
    CHART_TYPES = [
        ('spline_area', 'Spline Area Chart'),
        ('bar_chart', 'Bar / Column Chart'),
        ('donut_chart', 'Donut Chart'),
        ('kpi_card', 'KPI Metric Card'),
        ('table_view', 'Data Table Preview'),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='dashboard_widgets')
    table_metadata = models.ForeignKey(IngestedTableMetadata, on_delete=models.CASCADE, related_name='widgets')
    title = models.CharField(max_length=200, blank=True)
    chart_type = models.CharField(max_length=50, choices=CHART_TYPES, default='spline_area')
    
    # GridStack parameters (12-column grid)
    x = models.IntegerField(default=0)
    y = models.IntegerField(default=0)
    w = models.IntegerField(default=6)
    h = models.IntegerField(default=4)
    min_w = models.IntegerField(default=3)
    min_h = models.IntegerField(default=2)
    
    visible = models.BooleanField(default=True)
    pinned = models.BooleanField(default=False)
    order = models.IntegerField(default=0)
    custom_config = models.JSONField(default=dict, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['order', 'y', 'x']

    def __str__(self):
        return f"Widget: {self.title or self.table_metadata.display_title} ({self.user.email})"
